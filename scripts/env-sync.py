#!/usr/bin/env python3
"""Keep <repo>/.env in step with <repo>/.env.example.

Usage:
	env-sync.py [repo] [--check]    add missing keys to .env, report extra keys
	env-sync.py [repo] --init       write .env.example from the repo (GH_REPO, remote, branch)

Sync: creates .env from the example when it is missing, appends each key that
is missing (with the example value, which you then review), keeps your own
values and extra keys, and adds `.env` to .gitignore. Prints one line for each
change, and nothing when .env is in step. --check changes nothing and exits 1
when it would change something.

Init: for an app that has no .env.example yet. It never overwrites one.
Values that depend on the machine (BENCH_PATH, SITE) are the v13 defaults:
edit them, then commit the file.

Python 3.8, no third-party dependencies.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import env  # noqa: E402

PAIR = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=(.*)$")
DEFAULTS = [
	("BENCH_PATH", "~/v12"),
	("SITE", "dev-rigpl-v12"),
	("FRAPPE_MAJOR", "13"),
	("PYTHON_VERSION", "3.8"),
	("NODE_VERSION", "14.21"),
]


def pairs(text):
	return [(m.group(1), m.group(2).strip()) for m in map(PAIR.match, text.splitlines()) if m]


def git(repo, *args):
	result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
	return result.stdout.strip() if result.returncode == 0 else ""


def detect_remote(repo):
	"""(remote name, owner/name) of the first GitHub remote, preferring upstream, then origin."""
	found = {}
	for line in git(repo, "remote", "-v").splitlines():
		parts = line.split()
		match = re.search(r"github\.com[:/](.+?)(?:\.git)?/?$", parts[1]) if len(parts) > 1 else None
		if match:
			found.setdefault(parts[0], match.group(1))
	for name in ["upstream", "origin"] + sorted(found):
		if name in found:
			return name, found[name]
	return "origin", "OWNER/NAME"


def init(repo):
	target = repo / ".env.example"
	if target.exists():
		print(".env.example exists: edit it, or delete it to start again")
		return 1
	remote, gh_repo = detect_remote(repo)
	branch = git(repo, "symbolic-ref", "--short", "HEAD")
	found = re.match(r"^version-(\d+)", branch)
	base = found.group(0) if found else "version-13"
	values = dict(DEFAULTS, FRAPPE_MAJOR=found.group(1) if found else "13", GH_REPO=gh_repo, GIT_REMOTE=remote, BASE_BRANCH=base)
	order = [k for k, _ in DEFAULTS] + ["GH_REPO", "GIT_REMOTE", "BASE_BRANCH"]
	target.write_text("".join("%s=%s\n" % (k, values[k]) for k in order))
	print("created .env.example (review the values, then commit it)")
	return 0


def sync(repo, check):
	example = repo / ".env.example"
	if not example.is_file():
		print(".env.example not found: run env-sync.py %s --init" % repo)
		return 1
	wanted = pairs(example.read_text())
	path = env.env_file(repo) or repo / ".env"
	existing = path.read_text() if path.is_file() else ""
	have = {k for k, _ in pairs(existing)}
	messages, additions = [], [(k, v) for k, v in wanted if k not in have]
	if not path.is_file():
		messages.append("created %s from .env.example" % path.name)
	for key, _ in additions:
		messages.append("added %s (example value, review it)" % key)
	known = {k for k, _ in wanted}
	for key in sorted(have - known):
		messages.append("extra key %s is not in .env.example" % key)
	ignore = repo / ".gitignore"
	ignored = ".env" in (ignore.read_text().splitlines() if ignore.is_file() else [])
	if not ignored:
		messages.append("added .env to .gitignore")
	if not check:
		if additions or not path.is_file():
			prefix = existing if not existing or existing.endswith("\n") else existing + "\n"
			path.write_text(prefix + "".join("%s=%s\n" % item for item in additions))
		if not ignored:
			text = ignore.read_text() if ignore.is_file() else ""
			ignore.write_text(text + ("" if not text or text.endswith("\n") else "\n") + ".env\n")
	for message in messages:
		print(message)
	changes = [m for m in messages if not m.startswith("extra key")]
	return 1 if check and changes else 0


def main(argv):
	args = [a for a in argv[1:] if not a.startswith("--")]
	repo = Path(args[0] if args else ".").resolve()
	if "--init" in argv:
		return init(repo)
	return sync(repo, "--check" in argv)


if __name__ == "__main__":
	sys.exit(main(sys.argv))
