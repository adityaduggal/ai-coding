#!/usr/bin/env python3
"""Before you start an issue: is the work already on the base branch?

The rule is in rules/gh-workflow.md (step 1). A squash merge can carry more
than one issue in its message body (an issue closed by no keyword stays open).
This script finds those commits, so nobody builds twice.

Usage:
    issue-status.py <issue number> [repo path]

Prints the issue state, its open tasks, and the commits on the base branch
whose message names the issue (#N). Exits 1 when such commits exist: read them
and the issue before you write code. Exits 0 when none exist, 2 on bad input
or when gh fails. Set ISSUE_STATUS_GH to use another gh binary (for tests).
Python 3.8, no third-party dependencies.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("branch_check", HERE / "branch-check.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)

OPEN_TASK = re.compile(r"^\s*- \[ \]", re.M)


def main(argv):
    if not argv or not argv[0].isdigit():
        print("usage: issue-status.py <issue number> [repo path]")
        return 2
    number, repo = argv[0], Path(argv[1] if len(argv) > 1 else ".").resolve()
    try:
        result = subprocess.run(
            [os.environ.get("ISSUE_STATUS_GH", "gh"), "issue", "view", number, "--json", "title,state,body"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
        )
        issue = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        issue = None
    if issue is None:
        print("issue-status: gh could not read issue #%s" % number)
        return 2
    print(
        "#%s %s (%s), open tasks: %d"
        % (number, issue["title"], issue["state"].lower(), len(OPEN_TASK.findall(issue["body"] or "")))
    )
    ref = bc.base_ref(repo)
    if ref is None:
        print("issue-status: no base branch found")
        return 2
    commits = bc.wc.git(
        repo, "log", "--oneline", "--extended-regexp", "--grep=#%s([^0-9]|$)" % number, ref
    ).splitlines()
    if not commits:
        print("No commit on %s names #%s. Start the issue." % (ref, number))
        return 0
    print("Commits on %s that name #%s. The work may be there already:" % (ref, number))
    print("\n".join("  " + line for line in commits))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
