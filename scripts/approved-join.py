#!/usr/bin/env python3
"""List the approved issues that can join the pull request of the current branch.

Usage:
    approved-join.py      run it in the worktree of the branch

A pull request takes at most 3 issues and about 400 changed lines. An issue can join when it
is approved (itself, or as an open task of an approved epic) and has no open issue in a line
`Depends on: #N` or `Blocked by: #N`. The highest priority is first, then the lowest number.
Rules: rules/gh-workflow.md, "Work on an approved issue". Python 3.8.

Exit codes: 0 at least one can join, 1 none can.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import approval  # noqa: E402
import autonomy  # noqa: E402

MAX_ISSUES = 3
MAX_LINES = 400
BASE = "origin/master"
DEPENDS = re.compile(r"^(?:depends on|blocked by)\b:?(.*)$", re.I | re.M)
OPEN_TASK = re.compile(r"^\s*[-*] \[ \] #(\d+)\b", re.M)


def main(argv):
    branch = git("symbolic-ref", "--short", "HEAD")
    subjects = git("log", "--format=%s", BASE + "..HEAD").splitlines()
    done = autonomy.issue_numbers(branch, subjects) if subjects else []
    lines = changed_lines(git("diff", "--numstat", BASE + "...HEAD"))
    print(
        "this pull request: %d of %d issues, %d of %d changed lines"
        % (len(done), MAX_ISSUES, lines, MAX_LINES)
    )
    if len(done) >= MAX_ISSUES or lines >= MAX_LINES:
        print("full: open the pull request, and start no other issue on this branch")
        return 1
    found = joinable(set(done))
    for issue in found:
        print("#%d %s %s" % (issue["number"], priority(issue), issue["title"]))
    if not found:
        print("none can join: ask the owner to approve more issues, and do not wait for the answer")
    return 0 if found else 1


def joinable(done):
    approved = {}
    for issue in approval.candidates():
        if approval.refusal(issue, approval.events(issue["number"])) is not None:
            continue
        if approval.EPIC not in approval.label_names(issue):
            approved[issue["number"]] = issue
            continue
        for number in OPEN_TASK.findall(autonomy.visible(issue["body"])):
            task = open_issue(int(number))
            if task:
                approved[task["number"]] = task
    free = [issue for number, issue in approved.items() if number not in done and not waits(issue, done)]
    return sorted(free, key=lambda issue: (priority(issue), issue["number"]))


def waits(issue, done):
    """True when an issue that this one depends on is open and not done on this branch."""
    text = " ".join(DEPENDS.findall(autonomy.visible(issue["body"])))
    return any(int(n) not in done and open_issue(int(n)) for n in re.findall(r"#(\d+)", text))


def open_issue(number):
    """The issue in the form of approval.candidates(), or None when it is not open."""
    fields = "number,title,state,body,labels"
    found = json.loads(approval.gh("issue", "view", str(number), "--repo", slug(), "--json", fields))
    if found["state"] != "OPEN":
        return None
    return dict(found, labels={"nodes": found["labels"]})


def slug():
    return "%s/%s" % (approval.OWNER, approval.REPO)


def priority(issue):
    found = [name[9:] for name in approval.label_names(issue) if name.startswith("priority:")]
    return min(found) if found else "P9"


def changed_lines(numstat):
    counts = [line.split("\t")[:2] for line in numstat.splitlines()]
    return sum(int(number) for pair in counts for number in pair if number.isdigit())  # "-": a binary file


def git(*args):
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True, timeout=60, stdin=subprocess.DEVNULL
    )
    return done.stdout.strip()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
