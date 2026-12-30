#!/usr/bin/env python3
"""Suggest the next issues to work on (docs/specs/next-issue.md).

Usage:
    next-issue.py [--repo owner/repo] [--closed N]...

--closed names an issue that was just closed: an issue of the same epic goes first
among equals. Starts nothing and edits no issue. Exits 0, or 2 when gh fails.
Set NEXT_ISSUE_GH to use another gh binary (for tests). Python 3.8, no
third-party dependencies.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import autonomy  # noqa: E402

TOP = 3
DEFAULT_PRIORITY = "P2"
SIZES = ("XS", "S", "M", "L")
TASK = re.compile(r"^\s*[-*] \[[ xX]\].*$", re.M)
REFERENCE = re.compile(r"(?<![\w/])#(\d+)\b")
FIELDS = "number,title,body,labels,url"


def open_issues(repo=None):
    """The open issues, or None when gh fails."""
    command = [os.environ.get("NEXT_ISSUE_GH", "gh"), "issue", "list", "--state", "open"]
    command += ["--limit", "500", "--json", FIELDS] + (["--repo", repo] if repo else [])
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def labels(issue, prefix):
    """The values of the labels that start with `prefix:`."""
    return [l["name"][len(prefix) + 1 :] for l in issue["labels"] if l["name"].startswith(prefix + ":")]


def priority(issue):
    return min(labels(issue, "priority") or [DEFAULT_PRIORITY])


def size(issue):
    found = [SIZES.index(s) for s in labels(issue, "size") if s in SIZES]
    return min(found) if found else len(SIZES)


def same_epic(epics, closed):
    """The issues that share an epic checklist with a closed issue."""
    found = set()
    for epic in epics:
        tasks = TASK.findall(autonomy.visible(epic.get("body") or ""))
        numbers = {int(n) for n in REFERENCE.findall("\n".join(tasks))}
        if numbers & closed:
            found |= numbers
    return found


def rank(issues, closed=frozenset()):
    """The issues that can start now, best first."""
    epics = [i for i in issues if "epic" in labels(i, "type")]
    still_open = {i["number"] for i in issues} - closed
    near = same_epic(epics, closed)
    ready = [
        i
        for i in issues
        if i["number"] in still_open
        and i not in epics
        and not i["title"].startswith("Later:")
        and not autonomy.depends_on(i.get("body") or "") & still_open
    ]
    return sorted(
        ready,
        key=lambda i: (
            priority(i),
            "bug" not in labels(i, "type"),
            size(i),
            i["number"] not in near,
            i["number"],
        ),
    )


def describe(issue):
    words = ["#%d" % issue["number"], "priority:" + priority(issue)]
    if not labels(issue, "priority"):
        words.append("(no priority label)")
    words += ["type:" + t for t in labels(issue, "type")] + ["size:" + s for s in labels(issue, "size")]
    return "  %s  %s" % (" ".join(words), issue["title"])


def report(issues, closed=frozenset()):
    """The lines to print for a list of open issues."""
    best = rank(issues, closed)[:TOP]
    if not best:
        return ["Next issue: none can start now."]
    slug = "/".join(best[0]["url"].split("/")[-4:-2])
    return (
        ["Next issues, best first. The user chooses:"]
        + [describe(i) for i in best]
        + ["Start a new session (or put another number):"]
        + ['  claude "work on %s#%d"' % (slug, best[0]["number"])]
    )


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo")
    parser.add_argument("--closed", type=int, action="append", default=[])
    args = parser.parse_args(argv)
    issues = open_issues(args.repo)
    if issues is None:
        print("next-issue: gh could not list the issues")
        return 2
    print("\n".join(report(issues, set(args.closed))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
