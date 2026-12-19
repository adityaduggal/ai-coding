#!/usr/bin/env python3
"""Stop hook: make the agent leave a worktree once its branch is pushed.

rules/gh-workflow.md step 5: after the push, the agent calls ExitWorktree
(action keep). A running session locks its worktree, and `gh poi` cannot remove
a locked worktree.

The hook blocks the stop, once, when all of these are true:

- the session folder is a linked worktree, not the main checkout
- the working tree is clean (a .claude/settings.json change is ignored)
- a remote branch of the same name holds HEAD, so every commit is pushed

The reason tells the agent to call ExitWorktree with action keep. A second stop
(stop_hook_active) always passes, so a worktree that ExitWorktree does not own
(made with `git worktree add`) never traps the session. It prints nothing and
exits 0 in every other case, and on any error.

Usage: Stop hook, JSON on stdin.

Python 3.8, no third-party dependencies.
"""

import json
import os
import subprocess
import sys

REASON = (
    "The branch %s is pushed and the worktree is clean. Rules step 5 "
    "(rules/gh-workflow.md): call ExitWorktree with action keep now, so gh poi can "
    "remove the worktree later. Then give the user the finish commands."
)


def git(cwd, *args):
    result = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10)
    return result.returncode, result.stdout.strip()


def is_linked_worktree(cwd):
    code, git_dir = git(cwd, "rev-parse", "--git-dir")
    code2, common = git(cwd, "rev-parse", "--git-common-dir")
    if code or code2:
        return False
    return os.path.realpath(os.path.join(cwd, git_dir)) != os.path.realpath(os.path.join(cwd, common))


def is_clean(cwd):
    code, out = git(cwd, "status", "--porcelain")
    lines = [line for line in out.splitlines() if ".claude/settings.json" not in line]
    return code == 0 and not lines


def is_pushed(cwd, branch):
    code, refs = git(cwd, "for-each-ref", "--format=%(refname)", "refs/remotes/*/" + branch)
    for ref in refs.splitlines() if code == 0 else []:
        if ref.endswith("/HEAD"):
            continue
        if git(cwd, "merge-base", "--is-ancestor", "HEAD", ref)[0] == 0:
            return True
    return False


def should_block(cwd):
    if not is_linked_worktree(cwd):
        return None
    code, branch = git(cwd, "branch", "--show-current")
    if code != 0 or not branch:
        return None
    if is_clean(cwd) and is_pushed(cwd, branch):
        return branch
    return None


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("stop_hook_active"):
            return 0
        branch = should_block(data.get("cwd") or ".")
    except Exception:
        return 0
    if branch:
        print(json.dumps({"decision": "block", "reason": REASON % branch}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
