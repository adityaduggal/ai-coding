#!/usr/bin/env python3
"""List the staged files, grouped, before a commit.

The agent runs this before each commit, then tells the user which files
changed, which were added, deleted or renamed, and why, in brief. The user
agrees before the commit (rules/gh-workflow.md).

Usage:
    commit-summary.py [repo]

Prints the groups Changed, Added, Deleted and Renamed with line counts, and
a last line that says what to tell the user. Exits 1 when nothing is staged.
Python 3.8, no third-party dependencies.
"""

import subprocess
import sys

GROUPS = [("M", "Changed"), ("A", "Added"), ("D", "Deleted"), ("R", "Renamed")]


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True).stdout


def counts(repo):
    """{path: (added, removed)} from numstat. A rename is keyed by its new path."""
    result = {}
    for line in git(repo, "diff", "--cached", "--numstat", "-M").splitlines():
        added, removed, path = line.split("\t", 2)
        path = path.split(" => ")[-1].replace("{", "").replace("}", "") if " => " in path else path
        result[path] = (added, removed)
    return result


def main(argv):
    repo = argv[1] if len(argv) > 1 else "."
    status = [line.split("\t") for line in git(repo, "diff", "--cached", "--name-status", "-M").splitlines()]
    if not status:
        print("nothing staged: git add the files of one logical change first")
        return 1
    numbers = counts(repo)
    groups = {letter: [] for letter, _ in GROUPS}
    for parts in status:
        letter = parts[0][0]
        if letter == "R":
            groups["R"].append("%s -> %s" % (parts[1], parts[2]))
        else:
            added, removed = numbers.get(parts[1], ("0", "0"))
            groups.setdefault(letter, []).append(
                "%s (+%s -%s)" % (parts[1], added, removed) if letter != "D" else parts[1]
            )
    for letter, title in GROUPS:
        if groups.get(letter):
            print("%s (%d):" % (title, len(groups[letter])))
            for item in groups[letter]:
                print("  " + item)
    print("Tell the user what changed in each file and why, in one line each. Commit after they agree.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
