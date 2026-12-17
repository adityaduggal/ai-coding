#!/usr/bin/env python3
"""Print the commands that finish a pushed branch, for the user's second terminal.

Usage:
	finish-commands.py <branch>

Run it after the push, once the agent has left the worktree. It only prints;
it never runs a merge, a removal or a delete. It prints, in this order:

1. `gh pr ready N && gh pr merge N --squash`, with `--auto` only when the base
   repo (where the PR is) allows auto-merge
2. a comment: run the rest after GitHub shows the PR merged and the session that
   owns the worktree has ended
3. `gh poi` (merged branches and their clean, unlocked worktrees). Without that
   gh extension, or when gh fails: `git worktree remove <path>` (when the branch
   has a worktree) and `git branch -D <branch>`
4. `git push <remote> --delete <branch>` (only when the remote branch is still
   there and the base repo does not delete it at the merge, or that cannot be read)
5. `git fetch --prune && git pull`

It runs worktree-check.py on the worktree first and shows the result. That check
passes only after the merge, so before the merge it lists what is left. When a
running session still holds the worktree lock, it prints the pid and
`git worktree unlock <path>`. Run the printed commands from the main checkout.

Exit 0 when it printed the commands, 1 when it cannot (no such branch).
The remote is the one the branch tracks, else the base branch's one
(scripts/lib/remotes.py). Set WORKTREE_CHECK_GH to use another gh binary (for
tests), GIT_REMOTE to force a remote name. Python 3.8, no third-party dependencies.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import poi  # noqa: E402
import remotes  # noqa: E402


def load_check():
	spec = importlib.util.spec_from_file_location("worktree_check", HERE / "worktree-check.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def git(*args):
	return subprocess.run(["git", *args], capture_output=True, text=True)


def worktree_of(branch):
	"""Path of the worktree that has the branch checked out, or None."""
	path = None
	for line in git("worktree", "list", "--porcelain").stdout.splitlines():
		if line.startswith("worktree "):
			path = line[len("worktree ") :]
		elif line == "branch refs/heads/" + branch:
			return path
	return None


def main_checkout():
	common = git("rev-parse", "--git-common-dir").stdout.strip()
	return str(Path(common).resolve().parent)


def base_of(repo):
	try:
		return json.loads((Path(repo) / "ai-coding.json").read_text()).get("base_branch", "master")
	except (OSError, ValueError):
		return "master"


def repo_settings(gh, repo):
	"""GitHub settings of owner/name, or {} when they cannot be read."""
	if not repo:
		return {}
	try:
		result = subprocess.run([gh, "api", "repos/" + repo], capture_output=True, text=True, timeout=20)
		data = json.loads(result.stdout) if result.returncode == 0 else {}
	except (OSError, ValueError, subprocess.TimeoutExpired):
		return {}
	return data if isinstance(data, dict) else {}


def base_repo(check, main_path):
	"""owner/name behind the remote of the base branch, or None."""
	base = base_of(main_path)
	url = git("-C", main_path, "remote", "get-url", remotes.remote_of(main_path, base, base)).stdout.strip()
	match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(\.git)?/?$", url)
	repos = check.github_repos(main_path)
	if match and match.group(1) in repos:
		return match.group(1)
	return repos[0] if repos else None


def run_check(check, path):
	"""Lines that worktree-check.py prints for the worktree, and the lock reason."""
	result = subprocess.run([sys.executable, str(HERE / "worktree-check.py"), path], capture_output=True, text=True)
	return result.stdout.strip().splitlines(), check.lock_reason(path)


def main(argv):
	if len(argv) != 1:
		print(__doc__)
		return 2
	branch = argv[0]
	if git("rev-parse", "--verify", "--quiet", "refs/heads/" + branch).returncode != 0:
		print("finish-commands: no local branch %s" % branch)
		return 1
	check = load_check()
	path = worktree_of(branch)
	main_path = main_checkout()
	remote = os.environ.get("GIT_REMOTE") or remotes.remote_of(main_path, branch, base_of(main_path))
	if path and Path(path).resolve() == Path(main_path).resolve():
		path = None
	open_prs = [(repo, pr) for repo in check.github_repos(main_path) for pr in check.pull_requests(repo, branch) if pr["state"] == "OPEN"]
	gh = os.environ.get("WORKTREE_CHECK_GH", "gh")
	# the repo with the PR is the base repo: in a fork setup it is not the remote of the branch
	settings = repo_settings(gh, open_prs[0][0] if open_prs else base_repo(check, main_path))
	auto = settings.get("allow_auto_merge") is True

	if path:
		lines, lock = run_check(check, path)
		print("# worktree-check (it passes only after the merge):")
		print("\n".join("#   " + line for line in lines))
		if lock:
			pid = re.search(r"pid (\d+)", lock)
			who = "pid %s" % pid.group(1) if pid else "a running session"
			print("# The worktree is locked by %s. End that session first. If the process is dead:" % who)
			print("git worktree unlock %s" % path)
		print()
	print("# Run these in order, from the main checkout, in a second terminal.")
	print("cd %s" % main_path)
	if open_prs:
		number = open_prs[0][1]["number"]
		print("gh pr ready %s && gh pr merge %s --squash%s" % (number, number, " --auto" if auto else ""))
	else:
		print("# No open pull request for %s: create one first, then merge it on GitHub." % branch)
	has_poi = poi.installed(gh)
	print("# Run the next commands after GitHub shows the PR merged and the session that owns the worktree has ended")
	if auto:
		print("# (--auto may wait for checks).")
	if path:
		# a dirty worktree is not removed: drop what the settings sync wrote
		clean = poi.clean_command(check, path)
		if clean:
			print(clean)
	if has_poi:
		print("gh poi")
	else:
		if path:
			print("git worktree remove %s" % path)
		print("git branch -D %s" % branch)
	if git("ls-remote", "--exit-code", "--heads", remote, branch).returncode == 0:
		if settings.get("delete_branch_on_merge") is not True:
			print("git push %s --delete %s   # only if GitHub did not delete it at the merge" % (remote, branch))
	print("git fetch --prune && git pull")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
