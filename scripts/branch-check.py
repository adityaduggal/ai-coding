#!/usr/bin/env python3
"""List old branches that are not finished, and print the commands to finish them.

Run it before the next issue. A branch is finished when its pull request is
merged on GitHub and the branch is gone. By default the script changes
nothing: it prints the commands, and the user runs them (rules/git-branches.md).

For each local branch that is not long-lived (master, main, version-N,
version-N-hotfix) it says one of:

- merged, no later commits: the cleanup commands
- open pull request: merge it on GitHub
- closed without a merge, or commits after the merge: decide what to do
- no pull request: push it and open one, or delete it

It also lists remote branches that have no local branch and a merged pull
request, with the command to delete them.

Usage:
	branch-check.py [repo path]

Exits 0 when no old branch is left, or 1 and lists them. To delete all merged
branches in one step the user runs `gh poi` (gh extension seachicken/gh-poi).

Set WORKTREE_CHECK_GH to use another gh binary (for tests).
"""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

LONG_LIVED = re.compile(r"^(master|main|version-\d+(-hotfix)?)$")
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("worktree_check", HERE / "worktree-check.py")
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)


def main(argv):
	repo = Path(argv[0] if argv else ".").resolve()
	repos = wc.github_repos(repo)
	if not repos:
		print("branch-check: no GitHub remote found")
		return 2
	worktrees = worktree_paths(repo)
	results = [(branch, *advice(repo, branch, repos, worktrees)) for branch in old_branches(repo)]
	results += remote_only_results(repo, repos)
	for branch, _, problem, commands in results:
		print(f"{branch}: {problem}")
		print("\n".join(f"  {command}" for command in commands))
	if not results:
		print("branch-check: no old branches. Start the next issue.")
		return 0
	if any(kind == "merged" for _, kind, _, _ in results):
		print("\nTo delete every merged branch in one step, the user runs: gh poi")
	print("Then update the base branch: git fetch --prune && git pull")
	print("Finish these before the next issue.")
	return 1


def advice(repo, branch, repos, worktrees):
	"""Return (kind, problem, commands) for one branch. kind is merged, open or stuck."""
	prs = [pr for name in repos for pr in wc.pull_requests(name, branch)]
	merged = [pr for pr in prs if pr["state"] == "MERGED"]
	head = wc.git(repo, "rev-parse", branch)
	if not prs:
		return "stuck", "no pull request", [f"git push -u origin {branch}", "# then open a pull request, or delete the branch"]
	open_prs = [pr for pr in prs if pr["state"] == "OPEN"]
	if open_prs:
		return "open", f"pull request #{open_prs[0]['number']} is open", ["# merge it on GitHub"]
	if not merged:
		return "stuck", f"pull request #{prs[0]['number']} was closed without a merge", ["# decide: reopen it or delete the branch"]
	if head not in {pr["headRefOid"] for pr in merged}:
		return "stuck", "it has commits after the merge", ["# open a new pull request for them, or delete the branch"]
	return "merged", f"pull request #{merged[0]['number']} is merged", cleanup(branch, worktrees, remotes_with(repo, branch))


def cleanup(branch, worktrees, remotes):
	commands = []
	if branch in worktrees:
		commands += [f"python3 scripts/worktree-check.py {worktrees[branch]}", f"git worktree remove {worktrees[branch]}"]
	commands.append(f"git branch -D {branch}")
	commands += [f"git push {remote} --delete {branch}" for remote in remotes]
	return commands


def remote_only_results(repo, repos):
	"""Remote branches with no local branch whose pull request is merged: delete them."""
	local = set(wc.git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())
	results = []
	for ref in wc.git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/remotes").splitlines():
		short, head = ref.split()
		remote, _, branch = short.partition("/")
		if not branch or branch == "HEAD" or branch in local or LONG_LIVED.match(branch):
			continue
		merged = [pr for name in repos for pr in wc.pull_requests(name, branch) if pr["state"] == "MERGED"]
		if not merged or head not in {pr["headRefOid"] for pr in merged}:
			continue
		if remote in remotes_with(repo, branch):
			results.append((f"{short} (remote only)", "merged", f"pull request #{merged[0]['number']} is merged", [f"git push {remote} --delete {branch}"]))
	return results


def old_branches(repo):
	names = wc.git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
	return [name for name in names if not LONG_LIVED.match(name)]


def worktree_paths(repo):
	"""Map branch name to the path of a linked worktree that has it checked out."""
	paths, current = {}, None
	blocks = wc.git(repo, "worktree", "list", "--porcelain").split("\n\n")
	for block in blocks[1:]:  # the first block is the main checkout
		for line in block.splitlines():
			if line.startswith("worktree "):
				current = line[len("worktree ") :]
			elif line.startswith("branch refs/heads/"):
				paths[line[len("branch refs/heads/") :]] = current
	return paths


def remotes_with(repo, branch):
	"""Remotes that really have the branch. Ask the remote: local refs can be stale."""
	env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
	found = []
	for remote in wc.git(repo, "remote").split():
		try:
			out = subprocess.run(
				["git", "-C", str(repo), "ls-remote", "--heads", remote, branch],
				capture_output=True, text=True, env=env, timeout=20,
			).stdout  # fmt: skip
		except subprocess.TimeoutExpired:
			continue
		if out.strip():
			found.append(remote)
	return found


if __name__ == "__main__":
	try:
		sys.exit(main(sys.argv[1:]))
	except subprocess.CalledProcessError as error:
		print(f"branch-check: {' '.join(error.cmd)} failed: {error.stderr}")
		sys.exit(2)
