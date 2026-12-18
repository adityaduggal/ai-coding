#!/usr/bin/env python3
"""Check that a git worktree is safe to remove.

A worktree is safe to remove only when all of these are true:

1. It is a linked worktree, not the main checkout.
2. It has no uncommitted or untracked changes. A .claude/settings.json that
   only sync-settings.py changed does not count.
3. Its branch has a merged pull request on GitHub.
4. Its HEAD is the head commit of that pull request, so no commit was made
   after the merge.
5. It is not locked. A running Claude session locks its worktree, and
   `git worktree remove` fails on a lock.

A squash merge makes new commits on the base branch, so "is the branch an
ancestor of the base" does not work. The script asks GitHub instead.

Usage:
    worktree-check.py <worktree path>

Prints "safe to remove" and exits 0, or prints one line per problem and
exits 1. Set WORKTREE_CHECK_GH to use another gh binary (for tests).
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def git(path, *args):
    return subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def auto_applied(path):
    spec = importlib.util.spec_from_file_location(
        "sync_settings", Path(__file__).resolve().parent / "sync-settings.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.auto_applied(path)


def github_repos(path):
    """GH_REPO from the environment, else every GitHub remote of the worktree."""
    if os.environ.get("GH_REPO"):
        return [os.environ["GH_REPO"]]
    repos = []
    for remote in git(path, "remote").split():
        url = git(path, "remote", "get-url", remote)
        match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(\.git)?/?$", url)
        if match and match.group(1) not in repos:
            repos.append(match.group(1))
    return repos


def pull_requests(repo, branch):
    gh = os.environ.get("WORKTREE_CHECK_GH", "gh")
    out = subprocess.run(
        [
            gh,
            "pr",
            "list",
            "-R",
            repo,
            "--head",
            branch,
            "--state",
            "all",
            "--json",
            "number,state,headRefOid",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out or "[]")


def lock_reason(path):
    """The lock reason of a linked worktree, or None when it is not locked.

    Reads the lock file: `git worktree list --porcelain` shows locks only from git 2.31."""
    lock = Path(git(path, "rev-parse", "--absolute-git-dir")) / "locked"
    if not lock.is_file():
        return None
    return lock.read_text().strip() or "no reason given"


def lock_problem(reason):
    pid = re.search(r"pid (\d+)", reason)
    who = f" (pid {pid.group(1)})" if pid else ""
    return f"it is locked: {reason}. End the session{who} that owns it, or run `git worktree unlock <path>` when the process is dead"


def problems(path):
    path = Path(path).resolve()
    if git(path, "rev-parse", "--git-dir") == git(path, "rev-parse", "--git-common-dir"):
        return [f"{path} is the main checkout, not a linked worktree"]

    found = []
    exclude = [":(exclude).claude/settings.json"] if auto_applied(path) else []
    if git(path, "status", "--porcelain", "--untracked-files=all", "--", ".", *exclude):
        found.append("it has uncommitted or untracked changes")
    reason = lock_reason(path)
    if reason:
        found.append(lock_problem(reason))

    branch = git(path, "rev-parse", "--abbrev-ref", "HEAD")
    head = git(path, "rev-parse", "HEAD")
    repos = github_repos(path)
    if not repos:
        return [*found, "no GitHub remote found"]

    prs = [pr for repo in repos for pr in pull_requests(repo, branch)]
    repo = ", ".join(repos)
    merged = [pr for pr in prs if pr["state"] == "MERGED"]
    if not prs:
        found.append(f"no pull request for branch {branch} in {repo}")
    elif not merged:
        states = ", ".join(f"#{pr['number']} {pr['state']}" for pr in prs)
        found.append(f"the pull request is not merged ({states})")
    elif head not in {pr["headRefOid"] for pr in merged}:
        found.append(f"HEAD {head[:7]} is not in the merged pull request: commits were made after the merge")
    return found


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    found = problems(argv[0])
    for problem in found:
        print(f"worktree-check: {problem}")
    if found:
        print("Do not remove this worktree.")
        return 1
    print(f"worktree-check: {argv[0]} is safe to remove")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
