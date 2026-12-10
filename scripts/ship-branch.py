#!/usr/bin/env python3
"""Push the current branch and open a draft pull request, after each commit.

Runs from the git post-commit hook (.githooks/post-commit). It never merges:
it prints the commands, and the user merges (rules/git-branches.md).

Does nothing on master, main, version-N or version-N-hotfix, on a detached
HEAD, during a rebase, cherry-pick or merge, or when SHIP_BRANCH=0.

A failure prints one line and exits 0. The hook must never fail a commit.

Usage:
	ship-branch.py              run in the repo, on the branch to ship
Set SHIP_BRANCH_GH to use another gh binary (for tests).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LONG_LIVED = re.compile(r"^(master|main|version-\d+(-hotfix)?)$")
BUSY_MARKERS = ("rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "MERGE_HEAD", "REVERT_HEAD")
GH = os.environ.get("SHIP_BRANCH_GH", "gh")


def main():
	branch = shippable_branch()
	if not branch:
		return
	if not push(branch):
		return
	prs = pull_requests(branch)
	open_prs = [pr for pr in prs if pr["state"] == "OPEN"]
	if open_prs:
		report(open_prs[0]["number"], open_prs[0]["url"], "updated")
	elif prs:
		print(f"ship-branch: pull request #{prs[0]['number']} is {prs[0]['state'].lower()}. Start a new branch for new work.")
	else:
		number, url = open_pull_request(branch)
		if number:
			report(number, url, "opened")


def shippable_branch():
	if os.environ.get("SHIP_BRANCH") == "0":
		return None
	branch = run("git", "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
	if not branch or LONG_LIVED.match(branch):
		return None
	git_dir = Path(run("git", "rev-parse", "--absolute-git-dir").stdout.strip())
	if any((git_dir / marker).exists() for marker in BUSY_MARKERS):
		return None
	return branch


def push(branch):
	result = run("git", "push", "-q", "-u", "origin", branch)
	if result.returncode:
		print(f"ship-branch: push failed, nothing opened. {last_line(result.stderr)}")
	return result.returncode == 0


def pull_requests(branch):
	out = run(GH, "pr", "list", "--head", branch, "--state", "all", "--json", "number,state,url").stdout
	return json.loads(out or "[]")


def open_pull_request(branch):
	base = run(GH, "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name").stdout.strip()
	subjects = commit_subjects(base)
	result = run(
		GH, "pr", "create", "--draft", "--base", base, "--head", branch,
		"--title", subjects[0], "--body", body(branch, subjects),
	)  # fmt: skip
	if result.returncode:
		print(f"ship-branch: pushed, but the pull request failed. {last_line(result.stderr)}")
		return None, None
	url = result.stdout.strip().splitlines()[-1]
	return url.rstrip("/").rsplit("/", 1)[-1], url


def commit_subjects(base):
	"""Subjects of the branch commits, oldest first. Falls back to the last commit."""
	log = run("git", "log", "--reverse", "--format=%s", f"origin/{base}..HEAD")
	subjects = log.stdout.splitlines() if log.returncode == 0 else []
	return subjects or run("git", "log", "-1", "--format=%s").stdout.splitlines()


def body(branch, subjects):
	"""The PR template (if the repo has one) with the issue filled in, then the commit list."""
	issue = re.match(r"^[a-z]+/(\d+)-", branch)
	template = Path(run("git", "rev-parse", "--show-toplevel").stdout.strip()) / ".github" / "pull_request_template.md"
	if template.is_file():
		text = template.read_text()
		text = re.sub(r"(?m)^Closes #$", f"Closes #{issue.group(1)}" if issue else "Closes #", text)
	else:
		text = f"Closes #{issue.group(1)}\n" if issue else ""
	commits = "\n".join(f"- {subject}" for subject in subjects)
	return f"{text.rstrip()}\n\n## Commits\n\n{commits}".lstrip()


def report(number, url, what):
	print(f"ship-branch: pull request #{number} {what}: {url}")
	print(f"ship-branch: when ready, merge with: gh pr ready {number} && gh pr merge {number} --squash")


def last_line(text):
	lines = text.strip().splitlines()
	return lines[-1] if lines else ""


def run(*command):
	try:
		return subprocess.run(command, capture_output=True, text=True)
	except OSError as error:
		return subprocess.CompletedProcess(command, 127, "", str(error))


if __name__ == "__main__":
	try:
		main()
	except Exception as error:  # noqa: BLE001 - a hook must not fail the commit
		print(f"ship-branch: {error}")
	sys.exit(0)
