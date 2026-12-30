"""Remove what a merged pull request left on this machine. Each step that is not safe is skipped.

Used by approved-pr.py and after-merge.py (run) and by sync-repos.py (sweep). A pr is a dict with
headRefName, headRefOid and baseRefName (default master). Set WORKTREE_CHECK_GH to use another gh
binary (for tests). Python 3.8, no third-party dependencies.
"""

import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import remotes

LONG_LIVED = re.compile(r"^(master|main|version-\d+(-hotfix)?)$")
# Ignored files that a tool or the session start writes again.
REBUILT = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.ruff_cache|\.claude)/$")
# The keys that sync-skills.py writes. Another key, such as an approved permission, is the user's.
SYNCED_KEYS = {"enabledPlugins", "skillOverrides"}
LOCAL_SETTINGS = "settings.local.json"


class Skipped(Exception):
    """The step is not safe. The text is the reason."""


def load_check():
    path = Path(__file__).resolve().parent.parent / "worktree-check.py"
    spec = importlib.util.spec_from_file_location("worktree_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(repo, *args, timeout=90):
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    return done.stdout.strip()


def run(pr, repo, check, base=True):
    """Remove the worktree and the branch of pr, and with base update its base branch.

    Returns the reason of each step that was skipped."""
    steps = [remove_worktree, delete_branch] + ([update_base] if base else [])
    problems = []
    for step in steps:
        try:
            step(pr, repo, check)
        except Skipped as reason:
            problems.append(str(reason))
        except (OSError, subprocess.SubprocessError) as error:
            detail = (getattr(error, "stderr", None) or str(error)).strip()
            problems.append("%s: %s" % (step.__name__, detail))
    for problem in problems:
        print("not cleaned up: %s" % problem)
    return problems


def worktrees(repo):
    """(path, branch) of each worktree. The first one is the main checkout."""
    found = []
    for block in git(repo, "worktree", "list", "--porcelain").split("\n\n"):
        lines = dict(line.partition(" ")[::2] for line in block.splitlines())
        found.append((lines["worktree"], lines.get("branch", "").replace("refs/heads/", "", 1)))
    return found


def rebuilt(worktree, ignored):
    """True when the ignored path holds nothing that is lost with the worktree."""
    path = Path(worktree) / ignored
    if path.name == LOCAL_SETTINGS and path.parent.name == ".claude":
        return only_synced_keys(path)
    if not REBUILT.search(ignored):
        return False
    return path.name != ".claude" or only_synced_keys(path / LOCAL_SETTINGS)


def only_synced_keys(path):
    try:
        settings = json.loads(path.read_text())
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    return isinstance(settings, dict) and set(settings) <= SYNCED_KEYS


def remove_worktree(pr, repo, check):
    branch = pr["headRefName"]
    if LONG_LIVED.match(branch):
        return  # the head of a release pull request stays
    main, *linked = worktrees(repo)
    if main[1] == branch:
        raise Skipped("the main checkout is on %s" % branch)
    for path, name in linked:
        if name != branch:
            continue
        here = Path.cwd().resolve()
        if Path(path).resolve() in [here, *here.parents]:
            raise Skipped("this command runs in the worktree %s. Leave it first" % path)
        problems = check.problems(path)
        if problems:
            raise Skipped("the worktree %s stays: %s" % (path, "; ".join(problems)))
        ignored = git(path, "status", "--porcelain", "--ignored").splitlines()
        private = [line[3:] for line in ignored if line[:2] == "!!" and not rebuilt(path, line[3:])]
        if private:  # git worktree remove deletes ignored files without a question
            raise Skipped("the worktree %s stays, it holds ignored files: %s" % (path, ", ".join(private)))
        git(repo, "worktree", "remove", path)
        print("removed: worktree %s" % path)


def delete_branch(pr, repo, check):
    branch = pr["headRefName"]
    if LONG_LIVED.match(branch) or not git(repo, "branch", "--list", branch):
        return
    if git(repo, "rev-parse", "refs/heads/" + branch) != pr.get("headRefOid"):
        raise Skipped("the branch %s has commits that are not in the pull request" % branch)
    if branch in [name for _, name in worktrees(repo)]:
        raise Skipped("the branch %s stays, a worktree has it checked out" % branch)
    git(repo, "branch", "-D", branch)
    print("removed: branch %s" % branch)


def update_base(pr, repo, check):
    base = pr.get("baseRefName") or "master"
    main, current = worktrees(repo)[0]
    if current != base:
        raise Skipped("the main checkout is on %s, not on %s" % (current or "no branch", base))
    git(main, "pull", "-q", "--ff-only", "--prune", remotes.remote_of(main, base, base), base)
    print("updated: %s" % base)


def merged_pr(repo, slugs, branch):
    """The merged pull request whose head is the tip of branch, or None."""
    tip = git(repo, "rev-parse", "refs/heads/" + branch)
    for slug in slugs:
        command = [os.environ.get("WORKTREE_CHECK_GH", "gh"), "pr", "list", "-R", slug, "--head", branch]
        command += ["--state", "merged", "--json", "headRefName,headRefOid,baseRefName"]
        out = subprocess.run(command, capture_output=True, text=True, check=True, timeout=15).stdout
        for pr in json.loads(out or "[]"):
            if pr["headRefOid"] == tip:
                return pr
    return None


def sweep(repo, check):
    """Clean up each local branch of repo that a pull request merged. Lines that say what was done."""
    names = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
    names = [name for name in names if not LONG_LIVED.match(name)]
    slugs = check.github_repos(repo) if names else []
    lines = []
    for branch in names if slugs else []:
        try:
            pr = merged_pr(repo, slugs, branch)
        except (OSError, ValueError, subprocess.SubprocessError):
            return lines + ["merged branches not checked: gh failed"]
        if pr is None:
            continue
        problems = run(pr, repo, check, base=False)
        lines += ["not cleaned up: %s" % problem for problem in problems]
        if not problems:
            lines.append("removed the merged branch %s and its worktree" % branch)
    return lines
