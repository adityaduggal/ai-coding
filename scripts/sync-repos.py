#!/usr/bin/env python3
"""Update ai-coding and the repos that depend on it, at the start of a session.

The list is standards/repos.json. For each repo that is on this machine:

- Fetch the base branch from its remote (upstream, else origin).
- On the base branch with no uncommitted changes: fast-forward it.
- On another branch: fast-forward the local base branch without a checkout,
  so the work in progress is not touched.
- Dirty, diverged or checked out elsewhere: change nothing and say why.
- A dependent app also gets a report of drift from the ai-coding settings and
  skills, with the command that fixes it.

The rules in ai-coding reach the apps this way: ai-coding is pulled first, so
every hook and rule is current, then each app is told what to sync.

Usage:
	sync-repos.py [--check]    print what was done, or with --check what would be done
	sync-repos.py --hook       Claude Code SessionStart hook: JSON on stdin

Exits 1 when a repo could not be updated. The hook always exits 0 and prints
nothing when there is nothing to say. Python 3.8, no third-party dependencies.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import ghssh  # noqa: E402


def git(path, *args, timeout=40):
	return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=timeout)


def commits(count):
	return "%d commit%s" % (count, "" if count == 1 else "s")


def first_line(result):
	"""The line that gives the cause: a denial or error line if there is one, else the first line."""
	lines = [line for line in (result.stderr + result.stdout).strip().splitlines() if line.strip()]
	for line in lines:
		if any(word in line for word in ("denied", "fatal:", "error:", "Could not resolve", "not found")):
			return line
	return lines[0] if lines else "no output"


def remote_of(path):
	for name in ("upstream", "origin"):
		if git(path, "remote", "get-url", name).returncode == 0:
			return name
	return None


def sync_branch(name, path, base, remote, check):
	"""(lines, problems, fetch_failed) for one repo."""
	try:
		fetched = git(path, "fetch", "-q", remote, base)
	except subprocess.TimeoutExpired:
		return ["%s: cannot fetch %s: timed out" % (name, remote)], True, True
	if fetched.returncode != 0:
		return ["%s: cannot fetch %s: %s" % (name, remote, first_line(fetched))], True, True
	if git(path, "rev-parse", "--verify", "-q", "refs/heads/" + base).returncode != 0:
		return [], False, False
	behind = int(git(path, "rev-list", "--count", "%s..FETCH_HEAD" % base).stdout.strip() or 0)
	ahead = int(git(path, "rev-list", "--count", "FETCH_HEAD..%s" % base).stdout.strip() or 0)
	if behind == 0:
		return [], False, False
	if ahead:
		return ["%s: local %s has diverged from %s (ahead %d, behind %d): not pulled" % (name, base, remote, ahead, behind)], True, False
	current = git(path, "branch", "--show-current").stdout.strip()
	if current == base:
		if git(path, "status", "--porcelain", "--untracked-files=no").stdout.strip():
			return ["%s: %s is %s behind %s; not pulled: uncommitted changes" % (name, base, commits(behind), remote)], True, False
		if check:
			return ["%s: would pull %s into %s" % (name, commits(behind), base)], False, False
		merged = git(path, "merge", "--ff-only", "-q", "FETCH_HEAD")
		if merged.returncode != 0:
			return ["%s: not pulled: %s" % (name, first_line(merged))], True, False
		return ["%s: pulled %s into %s" % (name, commits(behind), base)], False, False
	if check:
		return ["%s: would update local %s (%s behind)" % (name, base, commits(behind))], False, False
	moved = git(path, "fetch", "-q", remote, "%s:%s" % (base, base))
	if moved.returncode != 0:
		return ["%s: %s is %s behind %s; not updated: %s" % (name, base, commits(behind), remote, first_line(moved))], True, False
	return ["%s: updated local %s (%s). Branch %s was not touched." % (name, base, commits(behind), current or "(detached)")], False, False


def drift_lines(name, path):
	lines = []
	for script, what in (("sync-settings.py", "Claude settings differ from ai-coding"), ("sync-skills.py", "skills differ from ai-coding")):
		result = subprocess.run([sys.executable, str(ROOT / "scripts" / script), str(path), "--check"], capture_output=True, text=True)
		if result.returncode == 1:
			lines.append("%s: %s: `python3 %s/scripts/%s %s`" % (name, what, ROOT, script, path))
	return lines


def load_repos():
	config = Path(os.environ.get("SYNC_REPOS_CONFIG") or ROOT / "standards" / "repos.json")
	return json.loads(config.read_text())["repos"]


def sync_all(check):
	"""(lines, problems)."""
	lines, problems, ssh_repo = [], False, None
	for repo in load_repos():
		path = Path(os.path.expanduser(repo["path"]))
		if not (path / ".git").exists():
			continue
		remote = remote_of(path)
		if not remote:
			lines.append("%s: no remote to fetch from" % repo["name"])
			problems = True
			continue
		found, bad, fetch_failed = sync_branch(repo["name"], path, repo["base"], remote, check)
		lines += found
		problems = problems or bad
		if fetch_failed and ssh_repo is None:
			ssh_repo = path
		if repo.get("dependent"):
			lines += drift_lines(repo["name"], path)
	if ssh_repo is not None:
		ssh = ghssh.diagnose(ssh_repo)
		if ssh:
			lines.append("GitHub SSH problem: %s.\n%s" % (ssh[1], ghssh.guide(ssh[0], ghssh.key_of(ssh[1]))))
	return lines, problems


def main(argv):
	if "--hook" in argv:
		try:
			json.load(sys.stdin)
			lines, _ = sync_all(False)
		except Exception as error:  # fail open: a hook bug must not block a session
			print("sync-repos: error, skipped: %s" % error, file=sys.stderr)
			return 0
		if lines:
			text = "Session start sync (ai-coding rules, scripts/sync-repos.py). Tell the user what was pulled and what needs their action:\n" + "\n".join("- " + line for line in lines)
			print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
		return 0
	lines, problems = sync_all("--check" in argv)
	for line in lines:
		print(line)
	return 1 if problems else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv))
