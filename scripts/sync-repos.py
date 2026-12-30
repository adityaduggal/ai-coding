#!/usr/bin/env python3
"""Update ai-coding and the repos that depend on it, at the start of a session.

The list is standards/repos.json; standards/repos.local.json (git-ignored) or CODE_ROOT
says where the repos are on this machine (scripts/lib/repos.py). For each repo that is on this machine:

- Fetch the base branch from its remote (upstream, else origin).
- On the base branch with no uncommitted changes: fast-forward it.
- On another branch: fast-forward the local base branch without a checkout,
  so the work in progress is not touched.
- Dirty, diverged or checked out elsewhere: change nothing and say why.
- Remove the worktree and branch of each merged pull request, when that is safe
  (scripts/lib/cleanup.py).
- After the pulls, sync-settings.py writes the global settings, the settings of
  each dependent app and of the session's project or worktree. An uncommitted
  .claude/settings.json that only the sync changed does not block a pull, and
  is reported so it gets committed. --check writes nothing.
- A dependent app also gets a report of skills drift, with the command that
  fixes it.

The rules in ai-coding reach the apps this way: ai-coding is pulled first, so
every hook and rule is current, then each app is told what to sync.

Usage:
    sync-repos.py [--check]    print what was done, or with --check what would be done
    sync-repos.py --hook       Claude Code SessionStart hook: JSON on stdin
    sync-repos.py --copy-shared <repo> [checkout]
                               write the shared files of a repo ("copies" in repos.json)

A repo with "copies" gets a report when a shared file in it differs from ai-coding.

Exits 1 when a repo could not be updated. The hook always exits 0 and prints
nothing when there is nothing to say. Python 3.8, no third-party dependencies.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import cleanup  # noqa: E402
import ghssh  # noqa: E402
import repos as repo_list  # noqa: E402

spec = importlib.util.spec_from_file_location("sync_settings", ROOT / "scripts" / "sync-settings.py")
sync_settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_settings)


def git(path, *args, timeout=40):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=timeout)


def commits(count):
    return "%d commit%s" % (count, "" if count == 1 else "s")


def first_line(result):
    """The line that gives the cause: a denial or error line if there is one, else the first line."""
    lines = [line for line in (result.stderr + result.stdout).strip().splitlines() if line.strip()]
    for line in lines:
        if any(word in line for word in ("denied", "fatal:", "error:", "Could not resolve", "not found")):
            return line
    return lines[0] if lines else "no output"


def remote_of(path):
    for name in ("upstream", "origin"):
        if git(path, "remote", "get-url", name).returncode == 0:
            return name
    return None


def sync_branch(name, path, base, remote, check):
    """(lines, problems, fetch_failed) for one repo."""
    try:
        fetched = git(path, "fetch", "-q", remote, base)
    except subprocess.TimeoutExpired:
        return ["%s: cannot fetch %s: timed out" % (name, remote)], True, True
    if fetched.returncode != 0:
        return ["%s: cannot fetch %s: %s" % (name, remote, first_line(fetched))], True, True
    if git(path, "rev-parse", "--verify", "-q", "refs/heads/" + base).returncode != 0:
        return [], False, False
    behind = int(git(path, "rev-list", "--count", "%s..FETCH_HEAD" % base).stdout.strip() or 0)
    ahead = int(git(path, "rev-list", "--count", "FETCH_HEAD..%s" % base).stdout.strip() or 0)
    if behind == 0:
        return [], False, False
    if ahead:
        return (
            [
                "%s: local %s has diverged from %s (ahead %d, behind %d): not pulled"
                % (name, base, remote, ahead, behind)
            ],
            True,
            False,
        )
    current = git(path, "branch", "--show-current").stdout.strip()
    if current == base:
        exclude = [":(exclude).claude/settings.json"] if sync_settings.auto_applied(path) else []
        if git(path, "status", "--porcelain", "--untracked-files=no", "--", ".", *exclude).stdout.strip():
            return (
                [
                    "%s: %s is %s behind %s; not pulled: uncommitted changes"
                    % (name, base, commits(behind), remote)
                ],
                True,
                False,
            )
        if check:
            return ["%s: would pull %s into %s" % (name, commits(behind), base)], False, False
        merged = git(path, "merge", "--ff-only", "-q", "FETCH_HEAD")
        if merged.returncode != 0:
            return ["%s: not pulled: %s" % (name, first_line(merged))], True, False
        return ["%s: pulled %s into %s" % (name, commits(behind), base)], False, False
    if check:
        return ["%s: would update local %s (%s behind)" % (name, base, commits(behind))], False, False
    moved = git(path, "fetch", "-q", remote, "%s:%s" % (base, base))
    if moved.returncode != 0:
        return (
            [
                "%s: %s is %s behind %s; not updated: %s"
                % (name, base, commits(behind), remote, first_line(moved))
            ],
            True,
            False,
        )
    return (
        [
            "%s: updated local %s (%s). Branch %s was not touched."
            % (name, base, commits(behind), current or "(detached)")
        ],
        False,
        False,
    )


def run_script(script, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *args], capture_output=True, text=True
    )


def drift_lines(name, path):
    if run_script("sync-skills.py", str(path), "--check").returncode != 1:
        return []
    return ["%s: skills differ from ai-coding: `python3 %s/scripts/sync-skills.py %s`" % (name, ROOT, path)]


def copy_text(source):
    """The content of the copy of `source` (a path in ai-coding) in another repo."""
    header = "# Generated by ai-coding (scripts/sync-repos.py --copy-shared) from %s. Do not edit.\n"
    return header % source + (ROOT / source).read_text(encoding="utf-8")


def copy_lines(repo):
    """A line for each shared file in the repo that differs from ai-coding.

    A repo without the file does not use it yet. An app may indent with tabs, so a tab counts
    as 4 spaces.
    """
    lines = []
    for source, target in repo.get("copies", {}).items():
        path = repo["path"] / target
        if path.is_file() and path.read_text(encoding="utf-8").expandtabs(4) != copy_text(source):
            lines.append(
                "%s: %s differs from ai-coding: `python3 %s/scripts/sync-repos.py --copy-shared %s`"
                % (repo["name"], target, ROOT, repo["name"])
            )
    return lines


def copy_shared(name, checkout=None):
    """Write the shared files of one repo into its folder, or into `checkout`."""
    repo = next((repo for repo in repo_list.load() if repo["name"] == name), None)
    if not repo or not repo.get("copies"):
        print("sync-repos: %s has no shared files in %s" % (name, repo_list.config_file()))
        return 1
    path = Path(checkout) if checkout else repo["path"]
    branch = git(path, "branch", "--show-current").stdout.strip()
    if branch == repo["base"]:
        print("sync-repos: %s is on %s: make a branch first" % (path, branch))
        return 1
    for source, target in repo["copies"].items():
        (path / target).parent.mkdir(parents=True, exist_ok=True)
        (path / target).write_text(copy_text(source), encoding="utf-8")
        print("sync-repos: wrote %s" % (path / target))
    return 0


def settings_lines(targets, check):
    """Write the settings of each target ("--global" or a repo path), and say what changed."""
    lines = []
    for name, target in targets:
        result = run_script("sync-settings.py", target, *(["--check"] if check else []))
        changed = [line for line in result.stdout.splitlines() if " updated: " in line or " needs: " in line]
        if result.returncode not in (0, 1):
            lines.append("%s: settings not synced: %s" % (name, first_line(result)))
        lines += ["%s: %s" % (name, line.replace("sync-settings: ", "")) for line in changed]
        if target != "--global" and sync_settings.auto_applied(target):
            lines.append(
                "%s: %s/.claude/settings.json was updated by the sync and is not committed: commit it"
                % (name, target)
            )
    return lines


def cleanup_lines(name, path):
    """Remove the worktrees and branches of pull requests that were merged since the last session."""
    try:
        return ["%s: %s" % (name, line) for line in cleanup.sweep(path, cleanup.load_check())]
    except (OSError, subprocess.SubprocessError) as error:
        return ["%s: merged branches not checked: %s" % (name, error)]


def project_root(cwd):
    found = git(cwd, "rev-parse", "--show-toplevel") if cwd and Path(cwd).is_dir() else None
    return found.stdout.strip() if found and found.returncode == 0 else None


def sync_all(check, cwd=None):
    """(lines, problems)."""
    lines, problems, ssh_repo = [], False, None
    targets = [("global", "--global")]
    for repo in repo_list.load():
        path = repo["path"]
        if not (path / ".git").exists():
            continue
        remote = remote_of(path)
        if not remote:
            lines.append("%s: no remote to fetch from" % repo["name"])
            problems = True
            continue
        found, bad, fetch_failed = sync_branch(repo["name"], path, repo["base"], remote, check)
        lines += found
        problems = problems or bad
        if not check and not fetch_failed:
            lines += cleanup_lines(repo["name"], path)
        if fetch_failed and ssh_repo is None:
            ssh_repo = path
        if repo.get("dependent"):
            targets.append((repo["name"], str(path.resolve())))
            lines += drift_lines(repo["name"], path)
        lines += copy_lines(repo)
    current = project_root(cwd)
    if current and current not in [target for _, target in targets]:
        targets.append((Path(current).name, current))
    lines += settings_lines(targets, check)
    if ssh_repo is not None:
        ssh = ghssh.diagnose(ssh_repo)
        if ssh:
            lines.append("GitHub SSH problem: %s.\n%s" % (ssh[1], ghssh.guide(ssh[0], ghssh.key_of(ssh[1]))))
    return lines, problems


def main(argv):
    if argv[1:2] == ["--copy-shared"] and len(argv) in (3, 4):
        return copy_shared(*argv[2:])
    if "--hook" in argv:
        try:
            data = json.load(sys.stdin)
            lines, _ = sync_all(False, data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR"))
        except Exception as error:  # fail open: a hook bug must not block a session
            print("sync-repos: error, skipped: %s" % error, file=sys.stderr)
            return 0
        if lines:
            text = (
                "Session start sync (ai-coding rules, scripts/sync-repos.py). Tell the user what was pulled and what needs their action:\n"
                + "\n".join("- " + line for line in lines)
            )
            print(
                json.dumps(
                    {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
                )
            )
        return 0
    lines, problems = sync_all("--check" in argv)
    for line in lines:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
