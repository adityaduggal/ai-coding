#!/usr/bin/env python3
"""Claude Code UserPromptSubmit hook: check the environment before each message.

Only a frappe-app repo is checked. Silent when all is well.

- Major: `check-env.py` fails. The agent sees the failures on every prompt,
  and is told to stop and tell the user. The guard also denies edits.
- Optional: commands the user may want to run (pre-commit install, nvm use,
  settings, skills, .env drift). They are shown once per session, so they
  cost no tokens on later prompts.

If the hook itself fails, it prints nothing and exits 0.
Python 3.8, no third-party dependencies. See docs/developer/env-check.md.
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import layers  # noqa: E402

spec = importlib.util.spec_from_file_location("check_env", ROOT / "scripts" / "check-env.py")
check_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_env)


def run(args, cwd=None):
	try:
		return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
	except (OSError, subprocess.TimeoutExpired):
		return None


def script_drifts(name, repo):
	"""True when `<script> <repo> --check` exits 1."""
	result = run([sys.executable, str(ROOT / "scripts" / name), str(repo), "--check"])
	return bool(result) and result.returncode == 1


def optional_hints(repo):
	hints = []
	if (repo / ".pre-commit-config.yaml").is_file():
		out = run(["git", "-C", str(repo), "rev-parse", "--git-path", "hooks/pre-commit"])
		hook = Path(repo) / out.stdout.strip() if out and out.returncode == 0 else None
		if hook and not hook.exists():
			hints.append(("pre-commit hooks are not installed", "pre-commit install"))
	nvmrc = repo / ".nvmrc"
	if nvmrc.is_file():
		wanted = nvmrc.read_text().strip().lstrip("v")
		node = run(["node", "--version"])
		have = node.stdout.strip().lstrip("v") if node and node.returncode == 0 else ""
		if not have or not (have == wanted or have.startswith(wanted + ".") or wanted.startswith(have + ".")):
			hints.append(("node is %s, .nvmrc says %s" % (have or "missing", wanted), "nvm install && nvm use"))
	if script_drifts("sync-settings.py", repo):
		hints.append(("Claude settings differ from standards/claude-settings.json", "python3 %s/scripts/sync-settings.py %s" % (ROOT, repo)))
	if script_drifts("sync-skills.py", repo):
		hints.append(("skills are not linked for this repo", "python3 %s/scripts/sync-skills.py %s" % (ROOT, repo)))
	if script_drifts("env-sync.py", repo):
		hints.append((".env differs from .env.example", "python3 %s/scripts/env-sync.py %s" % (ROOT, repo)))
	return hints


def first_time(session, repo):
	"""True once for each session and repo. Without a session id, always true."""
	if not session:
		return True
	state = Path(os.environ.get("ENV_PROMPT_STATE") or tempfile.gettempdir()) / "ai-coding-env-prompt"
	marker = state / hashlib.sha1(("%s|%s" % (session, repo)).encode()).hexdigest()
	if marker.exists():
		return False
	state.mkdir(parents=True, exist_ok=True)
	marker.write_text("")
	return True


def message(repo, session):
	parts = []
	failed = check_env.failures(repo)
	if failed:
		parts.append(
			"ENV CHECK FAILED (rules/env-check.md). Do not change code. Tell the user these lines, "
			"and the fix: edit .env (standards/env.md), or run python3 %s/scripts/env-sync.py %s\n%s"
			% (ROOT, repo, "\n".join("- " + line for line in failed))
		)
	if first_time(session, repo):
		hints = optional_hints(repo)
		if hints:
			parts.append("Optional, for the user to run if wanted:\n" + "\n".join("- %s: `%s`" % item for item in hints))
	return "\n\n".join(parts)


def main():
	data = json.load(sys.stdin)
	out = run(["git", "-C", data.get("cwd") or os.getcwd(), "rev-parse", "--show-toplevel"])
	if not out or out.returncode != 0:
		return 0
	repo = Path(out.stdout.strip())
	if "frappe-app" not in layers.resolve(repo):
		return 0
	text = message(repo, data.get("session_id", ""))
	if text:
		print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
	return 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except Exception as error:  # fail open: a hook bug must not block a prompt
		print("env-prompt: error, skipped: %s" % error, file=sys.stderr)
		sys.exit(0)
