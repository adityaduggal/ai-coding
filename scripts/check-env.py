#!/usr/bin/env python3
"""Check that .env matches the real environment, before the first code change.

The rule is in rules/env-check.md. The variables are in standards/env.md.

Usage:
	check-env.py [repo path]

Prints one line per failure and exits 1. Prints nothing and exits 0 when
every value matches. Python 3.8, no third-party dependencies.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import env  # noqa: E402

REQUIRED = [
	"BENCH_PATH", "SITE", "FRAPPE_MAJOR", "PYTHON_VERSION",
	"NODE_VERSION", "GH_REPO", "GIT_REMOTE", "BASE_BRANCH",
]
KEY = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=", re.M)


def run(args, cwd=None):
	"""Output of a command, or None when it fails."""
	try:
		result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
	except (OSError, subprocess.TimeoutExpired):
		return None
	return result.stdout.strip() if result.returncode == 0 else None


def bench_of(values):
	return Path(os.path.expanduser(values["BENCH_PATH"]))


def check_bench_path(values, repo):
	if not (bench_of(values) / "apps" / "frappe").is_dir():
		return ["BENCH_PATH: %s has no apps/frappe" % values["BENCH_PATH"]]
	return []


def check_site(values, repo):
	if not (bench_of(values) / "sites" / values["SITE"]).is_dir():
		return ["SITE: %s is not in %s/sites" % (values["SITE"], values["BENCH_PATH"])]
	return []


def check_frappe_major(values, repo):
	init = bench_of(values) / "apps" / "frappe" / "frappe" / "__init__.py"
	found = re.search(r'^__version__\s*=\s*["\'](\d+)', init.read_text(), re.M) if init.is_file() else None
	if not found:
		return ["FRAPPE_MAJOR: cannot read frappe.__version__ in the bench"]
	if found.group(1) != values["FRAPPE_MAJOR"]:
		return ["FRAPPE_MAJOR: .env says %s, the bench has frappe %s" % (values["FRAPPE_MAJOR"], found.group(1))]
	return []


def same_prefix(wanted, actual):
	"""True when actual is wanted or starts with wanted at a dot: 3.8 matches 3.8.10."""
	return actual == wanted or actual.startswith(wanted + ".")


def check_python_version(values, repo):
	out = run([str(bench_of(values) / "env" / "bin" / "python"), "--version"])
	found = re.search(r"Python (\d+\.\d+(?:\.\d+)?)", out or "")
	if not found:
		return ["PYTHON_VERSION: cannot run %s/env/bin/python --version" % values["BENCH_PATH"]]
	if not same_prefix(values["PYTHON_VERSION"], found.group(1)):
		return ["PYTHON_VERSION: .env says %s, the bench python is %s" % (values["PYTHON_VERSION"], found.group(1))]
	return []


def check_node_version(values, repo):
	nvmrc = Path(repo) / ".nvmrc"
	if not nvmrc.is_file():
		return ["NODE_VERSION: .nvmrc not found in the repo"]
	wanted = nvmrc.read_text().strip().lstrip("v")
	given = values["NODE_VERSION"].lstrip("v")
	if not (same_prefix(given, wanted) or same_prefix(wanted, given)):
		return ["NODE_VERSION: .env says %s, .nvmrc says %s" % (values["NODE_VERSION"], wanted)]
	return []


def check_git_remote(values, repo):
	if run(["git", "remote", "get-url", values["GIT_REMOTE"]], repo) is None:
		return ["GIT_REMOTE: no remote named %s" % values["GIT_REMOTE"]]
	return []


def check_gh_repo(values, repo):
	url = run(["git", "remote", "get-url", values["GIT_REMOTE"]], repo)
	if url is None:
		return []  # check_git_remote reports it
	found = re.search(r"github\.com[:/](.+?)(?:\.git)?/?$", url)
	if not found or found.group(1).lower() != values["GH_REPO"].lower():
		return ["GH_REPO: .env says %s, remote %s is %s" % (values["GH_REPO"], values["GIT_REMOTE"], url)]
	return []


def check_base_branch(values, repo):
	ref = "refs/remotes/%s/%s" % (values["GIT_REMOTE"], values["BASE_BRANCH"])
	if run(["git", "rev-parse", "--verify", "-q", ref], repo) is None:
		return ["BASE_BRANCH: %s/%s does not exist" % (values["GIT_REMOTE"], values["BASE_BRANCH"])]
	if run(["git", "merge-base", "--is-ancestor", ref, "HEAD"], repo) is None:
		return ["BASE_BRANCH: HEAD does not contain %s/%s" % (values["GIT_REMOTE"], values["BASE_BRANCH"])]
	return []


CHECKS = [
	check_site, check_frappe_major, check_python_version, check_node_version,
	check_git_remote, check_gh_repo, check_base_branch,
]
# A wrong BENCH_PATH is reported once. The checks that read the bench are skipped.
CHECKS_WITHOUT_BENCH = [check_node_version, check_git_remote, check_gh_repo, check_base_branch]


def failures(repo):
	repo = Path(repo)
	example = repo / ".env.example"
	if not env.env_file(repo):
		return [".env not found: copy .env.example to .env and set the values"]
	if not example.is_file():
		return [".env.example not found: run python3 ~/ai-coding/scripts/env-sync.py %s --init" % repo]
	names = REQUIRED + [k for k in KEY.findall(example.read_text()) if k not in REQUIRED]
	try:
		values = env.require(repo, names)
	except env.EnvError as error:
		return [str(error)]
	lines = check_bench_path(values, repo)
	checks = CHECKS if not lines else CHECKS_WITHOUT_BENCH
	for check in checks:
		lines.extend(check(values, repo))
	return lines


def main(argv):
	lines = failures(argv[1] if len(argv) > 1 else ".")
	for line in lines:
		print(line)
	return 1 if lines else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv))
