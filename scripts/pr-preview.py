#!/usr/bin/env python3
"""Show what a pull request will hold, before the agent creates it.

The rule is in rules/gh-workflow.md (step 5). The agent runs this, shows the
user the result, and asks one follow-up question: include anything else in
this PR, add the work to an open draft PR of the user (one PR can close several
issues), or go ahead? Only then does it run `gh pr create --draft`. The guard
asks the user again when the command runs.

Usage:
    pr-preview.py [repo]

Prints the commits and the files against the base branch (base_branch in
ai-coding.json, default master), the files that are not in the PR (uncommitted
or untracked), whether the branch is pushed, whether tests and docs are
touched, and the linked issue with its open tasks (the issue number is in the
branch name). Exits 1 when the branch has no commit that the base does not have.
Set PR_PREVIEW_GH to use another gh binary (for tests).
Python 3.8, no third-party dependencies.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

GROUPS = [("M", "Changed"), ("A", "Added"), ("D", "Deleted"), ("R", "Renamed")]
sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import remotes  # noqa: E402

BRANCH_ISSUE = re.compile(r"^[a-z]+/(\d+)-")
OPEN_TASK = re.compile(r"^\s*- \[ \]", re.M)
DOCS = re.compile(r"(^|/)(docs|rules|standards)/|\.md$")
TESTS = re.compile(r"(^|/)tests?/|(^|/)test_[^/]*\.py$")


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


def base_ref(repo):
    manifest = Path(repo) / "ai-coding.json"
    base = "master"
    if manifest.is_file():
        try:
            base = json.loads(manifest.read_text()).get("base_branch", base)
        except ValueError:
            pass
    for ref in (remotes.remote_of(repo, "", base) + "/" + base, base):
        if git(repo, "rev-parse", "--verify", "-q", ref).returncode == 0:
            return ref
    return base


def issue_lines(repo, branch):
    found = BRANCH_ISSUE.match(branch)
    if not found:
        return ["Issue: the branch name has no issue number (make a gh issue first, rules/gh-workflow.md)"]
    number = found.group(1)
    try:
        result = subprocess.run(
            [
                os.environ.get("PR_PREVIEW_GH", "gh"),
                "issue",
                "view",
                number,
                "--json",
                "number,title,state,body",
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=30,
        )
        issue = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        issue = None
    if not issue:
        return ["Issue #%s: could not read it with gh" % number]
    return [
        "Issue #%s: %s (%s), open tasks: %d"
        % (number, issue["title"], issue["state"].lower(), len(OPEN_TASK.findall(issue.get("body") or "")))
    ]


def draft_lines(repo, branch):
    """Open draft PRs of the user, other than this branch. One PR can close several issues: offer to add to one."""
    try:
        result = subprocess.run(
            [
                os.environ.get("PR_PREVIEW_GH", "gh"),
                "pr",
                "list",
                "--state",
                "open",
                "--draft",
                "--author",
                "@me",
                "--json",
                "number,title,headRefName",
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=30,
        )
        drafts = json.loads(result.stdout) if result.returncode == 0 else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        drafts = []
    drafts = [d for d in drafts if isinstance(d, dict) and d.get("headRefName") != branch]
    if not drafts:
        return []
    lines = ["Open draft PRs (one PR can close several issues, rules/gh-workflow.md step 5):"]
    lines += ["  #%s %s (branch %s)" % (d["number"], d["title"], d["headRefName"]) for d in drafts]
    lines.append(
        "To add this work to one of them instead of a new PR (the user decides), with its number N and branch B:"
    )
    lines.append("  git switch B && git cherry-pick <base>..%s && git push" % (branch or "<this branch>"))
    lines.append(
        '  gh pr edit N --body "<old body>, closes #<this issue>"   # one closing keyword for each issue'
    )
    return lines


def main(argv):
    repo = argv[1] if len(argv) > 1 else "."
    base = base_ref(repo)
    branch = git(repo, "branch", "--show-current").stdout.strip()
    commits = git(repo, "log", "--format=%h %s", "%s..HEAD" % base).stdout.strip().splitlines()
    if not commits:
        print("no commits on %s that %s does not have: nothing to put in a PR" % (branch or "HEAD", base))
        return 1
    print("Branch %s against %s" % (branch, base))
    print("Commits (%d):" % len(commits))
    for line in commits:
        print("  " + line)
    status = [
        line.split("\t")
        for line in git(repo, "diff", "--name-status", "-M", "%s...HEAD" % base).stdout.splitlines()
    ]
    groups = {letter: [] for letter, _ in GROUPS}
    paths = []
    for parts in status:
        letter = parts[0][0]
        paths.append(parts[-1])
        groups.setdefault(letter, []).append("%s -> %s" % (parts[1], parts[2]) if letter == "R" else parts[1])
    for letter, title in GROUPS:
        if groups.get(letter):
            print("%s (%d):" % (title, len(groups[letter])))
            for item in groups[letter]:
                print("  " + item)
    loose = [line[3:] for line in git(repo, "status", "--porcelain").stdout.splitlines()]
    if loose:
        print("Not in the PR (uncommitted or untracked):")
        for item in loose:
            print("  " + item)
    upstream = git(repo, "rev-parse", "--abbrev-ref", "@{u}")
    if upstream.returncode != 0:
        print("Push: the branch is not pushed yet")
    else:
        ahead = git(repo, "rev-list", "--count", "@{u}..HEAD").stdout.strip()
        print(
            "Push: %s commit(s) not pushed" % ahead
            if ahead != "0"
            else "Push: up to date with %s" % upstream.stdout.strip()
        )
    print(
        "tests touched: %s, docs touched: %s"
        % (
            "yes" if any(TESTS.search(p) for p in paths) else "no",
            "yes" if any(DOCS.search(p) for p in paths) else "no",
        )
    )
    for line in issue_lines(repo, branch):
        print(line)
    drafts = draft_lines(repo, branch)
    print("\n".join(drafts))
    if drafts:
        print(
            "Open draft PR(s) exist: do not create a new PR. Ask the user: add this work to one of them, or create a new PR? Create a new PR only after the user says so."
        )
    else:
        print(
            "Ask the user: include anything else in this PR (other files, tests, docs, linked issues), or go ahead? Create the PR with gh pr create --draft after the answer."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
