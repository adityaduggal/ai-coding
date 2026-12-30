#!/usr/bin/env python3
"""List old branches that are not finished, and print the commands to finish them.

Run it before the next issue. A branch is finished when its pull request is
merged on GitHub and the branch is gone. By default the script changes
nothing: it prints the commands, and the user runs them (rules/git-branches.md).

For each local branch that is not long-lived (master, main, version-N,
version-N-hotfix) it says one of:

- merged, no later commits: the cleanup commands
- open pull request: merge it on GitHub (listed, but it does not block the next issue)
- closed without a merge, or commits after the merge: the commits that the
  base branch lacks, and the command to open a draft pull request
- no pull request, with commits of its own: the same list and command
- no pull request and no commits of its own (an empty branch, such as the one
  Claude Code makes for a worktree): the delete commands
- parked: the branch is in "parked_branches" of ai-coding.json, so it stays
  unmerged on purpose. It is listed with its reason and does not block the
  next issue. A parked branch that is gone gets a warning.

It also lists remote branches that have no local branch and a merged pull
request, with the command to delete them.

Usage:
    branch-check.py [repo path]

Exits 0 when no old branch is left, or only branches with an open pull request
or parked branches remain. Exits 1 and lists the others. To delete all merged
branches and their clean, unlocked worktrees in one step the user runs `gh poi`
(gh extension seachicken/gh-poi). With it, a merged branch gets no worktree
remove or branch delete command of its own. When the extension is missing, the
script prints those commands and the install command.

Set WORKTREE_CHECK_GH to use another gh binary (for tests).
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LONG_LIVED = re.compile(r"^(master|main|version-\d+(-hotfix)?)$")
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("worktree_check", HERE / "worktree-check.py")
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)
sys.path.insert(0, str(HERE / "lib"))
import poi  # noqa: E402
import remotes as remote_lookup  # noqa: E402


def main(argv):
    repo = Path(argv[0] if argv else ".").resolve()
    repos = wc.github_repos(repo)
    if not repos:
        print("branch-check: no GitHub remote found")
        return 2
    worktrees = worktree_paths(repo)
    parked = manifest(repo).get("parked_branches") or {}
    has_poi = poi.installed(os.environ.get("WORKTREE_CHECK_GH", "gh"))
    results = [
        (branch, "parked", f"parked ({parked[branch]})", [])
        if branch in parked
        else (branch, *advice(repo, branch, repos, worktrees, has_poi))
        for branch in old_branches(repo)
    ]
    current = wc.git(repo, "branch", "--show-current")
    results = [r for r in results if not (r[0] == current and r[1] == "empty")]  # new work, nothing to finish
    results += remote_only_results(repo, repos, parked)
    for name in gone(repo, parked):
        print(
            f"branch-check: warning: parked branch {name} is gone. Remove it from parked_branches in ai-coding.json."
        )
    for branch, _, problem, commands in results:
        print(f"{branch}: {problem}")
        for command in commands:
            print(f"  {command}")
    if not results:
        print("branch-check: no old branches. Start the next issue.")
        return 0
    if all(kind in ("open", "parked") for _, kind, _, _ in results):
        print("\nbranch-check: only open pull requests or parked branches. They do not block the next issue.")
        return 0
    if any(kind == "merged" for _, kind, _, _ in results):
        print("\nTo delete every merged branch in one step, the user runs: gh poi")
        if poi.warning(repo):
            print(poi.warning(repo))
        if has_poi is False:
            print(f"gh poi is not installed. The user installs it once: {poi.INSTALL}")
    print("Then update the base branch: git fetch --prune && git pull")
    print("Finish these before the next issue.")
    return 1


def advice(repo, branch, repos, worktrees, has_poi):
    """Return (kind, problem, commands) for one branch. kind is merged, open or stuck."""
    prs = [pr for name in repos for pr in wc.pull_requests(name, branch)]
    merged = [pr for pr in prs if pr["state"] == "MERGED"]
    head = wc.git(repo, "rev-parse", branch)
    if not prs:
        own = own_commits(repo, branch)
        if own == []:
            return (
                "empty",
                "no pull request and no commits of its own",
                cleanup(branch, worktrees, remotes_with(repo, branch)),
            )
        return "stuck", "no pull request", pr_commands(repo, branch, own)
    open_prs = [pr for pr in prs if pr["state"] == "OPEN"]
    if open_prs:
        return "open", f"pull request #{open_prs[0]['number']} is open", ["# merge it on GitHub"]
    if not merged:
        return (
            "stuck",
            f"pull request #{prs[0]['number']} was closed without a merge",
            ["# decide: reopen it or delete the branch"],
        )
    if head not in {pr["headRefOid"] for pr in merged}:
        return (
            "stuck",
            "it has commits after the merge",
            pr_commands(repo, branch, own_commits(repo, branch, {pr["headRefOid"] for pr in merged})),
        )
    return (
        "merged",
        f"pull request #{merged[0]['number']} is merged",
        cleanup(branch, worktrees, remotes_with(repo, branch), has_poi),
    )


def manifest(repo):
    """The repo policy ai-coding.json as a dict, or {} if the repo has none."""
    path = Path(repo) / "ai-coding.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def gone(repo, parked):
    """Parked branch names with no local branch and no <remote>/<name> ref."""
    remote = remote_lookup.remote_of(repo, "", manifest(repo).get("base_branch", ""))
    refs = set(
        wc.git(
            repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", f"refs/remotes/{remote}"
        ).split()
    )
    return [name for name in parked if name not in refs and f"{remote}/{name}" not in refs]


def base_ref(repo):
    """The base branch from ai-coding.json (else master or main), as <remote>/<name> or local <name>."""
    base = manifest(repo).get("base_branch")
    names = [base] if base else ["master", "main"]
    for ref in [ref for name in names for ref in (f"{remote_lookup.remote_of(repo, '', name)}/{name}", name)]:
        if (
            subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "--verify", "-q", ref], capture_output=True
            ).returncode
            == 0
        ):
            return ref
    return None


def own_commits(repo, branch, merged_heads=()):
    """Commits on the branch that the base branch lacks, as "<sha> <subject>" lines. None if there is no base.

    A squash merge leaves the merged commits out of the base branch, so commits that
    are ancestors of a merged pull request head are not counted."""
    ref = base_ref(repo)
    if ref is None:
        return None
    known = [
        h
        for h in merged_heads
        if subprocess.run(
            ["git", "-C", str(repo), "cat-file", "-e", f"{h}^{{commit}}"], capture_output=True
        ).returncode
        == 0
    ]
    exclude = [f"^{head}" for head in known]
    return wc.git(repo, "log", "--oneline", f"{ref}..{branch}", *exclude).splitlines()


def pr_commands(repo, branch, own):
    commands = [f"# not in the base branch: {line}" for line in own or []]
    remote = remote_lookup.remote_of(repo, branch, manifest(repo).get("base_branch", ""))
    return commands + [
        f"git push -u {remote} {branch}",
        f"gh pr create --draft --head {branch}",
        "# or delete the branch if you do not need these commits",
    ]


def cleanup(branch, worktrees, remotes, has_poi=False):
    """Delete commands for a branch. has_poi: gh poi removes the merged branch and its worktree."""
    commands = []
    if has_poi:
        if branch in worktrees:
            commands.append("# end the Claude session that owns the worktree: it locks the worktree")
            clean = poi.clean_command(wc, worktrees[branch])
            commands += [clean] if clean else []
    elif branch in worktrees:
        commands += [
            f"python3 scripts/worktree-check.py {worktrees[branch]}",
            "# end the Claude session that owns the worktree: it locks the worktree",
            f"git worktree remove {worktrees[branch]}",
        ]
    if not has_poi:
        commands.append(f"git branch -D {branch}")
    commands += [f"git push {remote} --delete {branch}" for remote in remotes]
    return commands


def remote_only_results(repo, repos, parked):
    """Remote branches with no local branch whose pull request is merged: delete them. Parked branches are skipped."""
    local = set(wc.git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())
    results = []
    for ref in wc.git(
        repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/remotes"
    ).splitlines():
        short, head = ref.split()
        remote, _, branch = short.partition("/")
        if not branch or branch == "HEAD" or branch in local or branch in parked or LONG_LIVED.match(branch):
            continue
        merged = [pr for name in repos for pr in wc.pull_requests(name, branch) if pr["state"] == "MERGED"]
        if not merged or head not in {pr["headRefOid"] for pr in merged}:
            continue
        if remote in remotes_with(repo, branch):
            results.append(
                (
                    f"{short} (remote only)",
                    "merged",
                    f"pull request #{merged[0]['number']} is merged",
                    [f"git push {remote} --delete {branch}"],
                )
            )
    return results


def old_branches(repo):
    names = wc.git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
    return [name for name in names if not LONG_LIVED.match(name)]


def worktree_paths(repo):
    """Map branch name to the path of a linked worktree that has it checked out."""
    paths, current = {}, None
    blocks = wc.git(repo, "worktree", "list", "--porcelain").split("\n\n")
    for block in blocks[1:]:  # the first block is the main checkout
        for line in block.splitlines():
            if line.startswith("worktree "):
                current = line[len("worktree ") :]
            elif line.startswith("branch refs/heads/"):
                paths[line[len("branch refs/heads/") :]] = current
    return paths


def remotes_with(repo, branch):
    """Remotes that really have the branch. Ask the remote: local refs can be stale."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    found = []
    for remote in wc.git(repo, "remote").split():
        try:
            out = subprocess.run(
                ["git", "-C", str(repo), "ls-remote", "--heads", remote, branch],
                capture_output=True, text=True, env=env, timeout=20,
            ).stdout  # fmt: skip
        except subprocess.TimeoutExpired:
            continue
        if out.strip():
            found.append(remote)
    return found


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except subprocess.CalledProcessError as error:
        print(f"branch-check: {' '.join(error.cmd)} failed: {error.stderr}")
        sys.exit(2)
