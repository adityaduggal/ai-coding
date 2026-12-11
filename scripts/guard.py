#!/usr/bin/env python3
"""Check an agent command or file edit against the guardrail rules of its layers.

The rules are in standards/guardrails.json, grouped by layer. The layers of
the working repo come from scripts/lib/layers.py (global, repo type,
type:version), the same layers that load skills.

A command is split into shell segments (&&, ||, ;, |, newlines) with shlex,
so quoted text, such as an issue body that names a command, never matches.
Leading env assignments and the prefixes sudo, env, rtk, rtk bypass, command,
time and nohup are dropped. The string of `bash -c` is checked too.

Modes:
	guard.py                          Claude Code PreToolUse hook: JSON on stdin
	guard.py --check "<command>" [--cwd DIR]
	guard.py --check-edit <file path> [--cwd DIR]
	guard.py --test                   run the inline tests of every rule

--check and --check-edit exit 0 (allow), 1 (ask) or 2 (deny), for agent
tools that have no Claude Code hooks.

If the guard itself fails, it allows the action and prints the error on
stderr, so a bug cannot lock the agent out.
"""
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import layers  # noqa: E402

SEPARATORS = set("();<>|&\n")
PREFIXES = {"sudo", "env", "rtk", "bypass", "command", "time", "nohup", "exec"}
SHELLS = {"bash", "sh", "zsh"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
RANK = {"allow": 0, "ask": 1, "deny": 2}


def tokens(command):
	lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
	lex.whitespace = " \t\r"
	lex.whitespace_split = True
	try:
		return list(lex)
	except ValueError:
		return command.split()


def strip_heredocs(command):
	"""Drop heredoc bodies: they are data, not commands."""
	out, delimiter = [], None
	for line in command.split("\n"):
		if delimiter is not None:
			if line.strip() == delimiter:
				delimiter = None
			continue
		out.append(line)
		match = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
		if match:
			delimiter = match.group(1)
	return "\n".join(out)


def segments(command):
	"""Return each simple command as a token list, prefixes removed."""
	result, current, skip_next = [], [], False
	for token in tokens(strip_heredocs(command)) + [";"]:
		if skip_next:
			skip_next = False
		elif token and set(token) <= set("<>&") and set(token) & set("<>"):
			skip_next = True  # a redirect: the next word is a file, not a command
		elif token and set(token) <= SEPARATORS:
			if current:
				result.append(current)
			current = []
		else:
			current.append(token)
	cleaned = []
	for seg in result:
		while seg and (seg[0] in PREFIXES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0])):
			seg = seg[1:]
		if not seg:
			continue
		if seg[0] in SHELLS and "-c" in seg[1:-1]:
			cleaned += segments(seg[seg.index("-c") + 1])
			continue
		cleaned.append(seg)
	return cleaned


def segment_text(seg):
	return " ".join(shlex.quote(t) if re.search(r"\s", t) else t for t in seg)


def current_branch(cwd):
	out = subprocess.run(["git", "-C", str(cwd), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True)
	return out.stdout.strip()


def repo_root(cwd):
	out = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
	return Path(out.stdout.strip()) if out.returncode == 0 else Path(cwd)


def args_after(seg, word):
	if word not in seg:
		return []
	return [t for t in seg[seg.index(word) + 1 :] if not t.startswith("-")]


def temp_roots():
	roots = {tempfile.gettempdir(), "/tmp"}
	for var in ("CLAUDE_JOB_DIR", "TMPDIR"):
		if os.environ.get(var):
			roots.add(os.environ[var])
	return [Path(r).resolve() for r in roots]


def check_worktree_merged(seg, cwd):
	"""Fire when worktree-check.py does not say the worktree is safe to remove."""
	paths = args_after(seg, "remove")
	if not paths:
		return True
	path = (Path(cwd) / os.path.expanduser(paths[0])).resolve()
	result = subprocess.run([sys.executable, str(ROOT / "scripts" / "worktree-check.py"), str(path)], capture_output=True)
	return result.returncode != 0


def check_paths_outside_temp(seg, cwd):
	"""Fire when a path to delete is outside every temp root."""
	roots = temp_roots()
	paths = [t for t in seg[1:] if not t.startswith("-")]
	for raw in paths or ["."]:
		path = (Path(cwd) / os.path.expanduser(raw)).resolve()
		if not any(path == r or r in path.parents for r in roots):
			return True
	return False


def check_no_pii(seg, cwd):
	"""Fire when the command text, or a file it posts, holds a secret or a personal ID number.

	gitleaks does the scan with .gitleaks.toml. Without the binary the check does not
	fire: pre-commit and CI still catch it (docs/specs/gitleaks-pii.md).
	"""
	binary = os.environ.get("GITLEAKS_BIN") or shutil.which("gitleaks")
	if not binary:
		return False
	texts = [" ".join(seg)]
	for flag in ("--body-file", "-F", "--file"):
		if flag in seg[:-1]:
			path = Path(cwd) / os.path.expanduser(seg[seg.index(flag) + 1])
			if path.is_file():
				texts.append(path.read_text(errors="replace"))
	command = [binary, "stdin", "--config", str(ROOT / ".gitleaks.toml"), "--no-banner", "--redact", "--log-level", "error"]
	return any(subprocess.run(command, input=text, capture_output=True, text=True).returncode == 1 for text in texts)


def check_old_branches(seg, cwd):
	"""Fire when branch-check.py finds an unfinished branch. If it cannot run, do not fire."""
	result = subprocess.run([sys.executable, str(ROOT / "scripts" / "branch-check.py"), str(cwd)], capture_output=True, text=True)
	return result.returncode == 1


CHECKS = {
	"old-branches": check_old_branches,
	"worktree-merged": check_worktree_merged,
	"paths-outside-temp": check_paths_outside_temp,
	"no-pii": check_no_pii,
}


def load_rules(layer_names):
	config = json.loads((ROOT / "standards" / "guardrails.json").read_text())
	return [rule for name in layer_names for rule in config["layers"].get(name, [])]


def rule_fires(rule, seg, cwd):
	if rule.get("tool", "bash") != "bash" or not re.search(rule["match"], segment_text(seg)):
		return False
	if rule.get("when_branch") and not re.search(rule["when_branch"], current_branch(cwd)):
		return False
	if rule.get("check"):
		return CHECKS[rule["check"]](seg, cwd)
	return True


def decide(hits):
	"""Combine rule hits into (action, reason). deny beats ask."""
	if not hits:
		return "allow", ""
	action = max((rule["action"] for rule in hits), key=RANK.get)
	reason = " ".join(f"[{rule['id']}] {rule['message']}" for rule in hits if rule["action"] == action)
	return action, reason


def check_command(command, cwd):
	rules = load_rules(layers.resolve(repo_root(cwd)))
	hits = [rule for seg in segments(command) for rule in rules if rule_fires(rule, seg, cwd)]
	return decide(hits)


def edit_env_failures(path, cwd):
	"""Failure lines of check-env.py for an edit inside the repo, or [] (also when the script cannot run)."""
	root = repo_root(cwd).resolve()
	target = Path(os.path.expanduser(str(path)))
	target = (Path(cwd) / target).resolve()
	if root != target and root not in target.parents:
		return []
	result = subprocess.run([sys.executable, str(ROOT / "scripts" / "check-env.py"), str(root)], capture_output=True, text=True)
	return result.stdout.strip().splitlines() if result.returncode == 1 else []


def edit_linter_failures(path, cwd):
	"""One line when the repo defines no linter for the file, else []. Files outside the repo are free."""
	root = repo_root(cwd).resolve()
	target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
	if root not in target.parents:
		return []
	config = json.loads((ROOT / "standards" / "linters.json").read_text())
	if any(fnmatch.fnmatch(target.name, pattern) for pattern in config["exempt"]):
		return []
	ids = config["extensions"].get(target.suffix.lower())
	where = "%s files" % target.suffix if target.suffix else "file %s" % target.name
	if ids is None:
		return ["no linter is defined for %s. Do not edit it: add a linter hook to .pre-commit-config.yaml and its extension to standards/linters.json" % where]
	if "builtin" in ids:
		return []
	precommit = root / ".pre-commit-config.yaml"
	text = precommit.read_text() if precommit.is_file() else ""
	if not any(re.search(r"\bid:\s*%s\s*$" % re.escape(hook), text, re.M) for hook in ids):
		return ["no linter is defined for %s: .pre-commit-config.yaml needs a hook with id %s" % (where, " or ".join(ids))]
	return []


def edit_new_file(path, cwd):
	"""One line when the file does not exist yet, else []."""
	target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
	return [] if target.exists() else ["new file"]


EDIT_CHECKS = {"env-check": edit_env_failures, "linter-defined": edit_linter_failures, "new-file": edit_new_file}


def check_edit(path, cwd):
	rules = load_rules(layers.resolve(repo_root(cwd)))
	hits = []
	for rule in rules:
		if rule.get("tool") != "edit" or not re.search(rule["path"], str(path)):
			continue
		if rule.get("check"):
			lines = EDIT_CHECKS[rule["check"]](path, cwd)
			if not lines:
				continue
			rule = dict(rule, message=rule["message"] + " " + "; ".join(lines))
		hits.append(rule)
	return decide(hits)


def run_tests():
	"""Run each rule's inline tests against the rule's regex only (no checks, no branch)."""
	config = json.loads((ROOT / "standards" / "guardrails.json").read_text())
	failures, count = [], 0
	for layer, rules in config["layers"].items():
		for rule in rules:
			tests = rule.get("tests", {})
			if not tests:
				failures.append(f"{layer}/{rule['id']}: no tests")
			for expect, cases in tests.items():
				for case in cases:
					count += 1
					if rule.get("tool") == "edit":
						hit = bool(re.search(rule["path"], case))
					else:
						hit = any(re.search(rule["match"], segment_text(seg)) for seg in segments(case))
					if hit != (expect != "allow"):
						failures.append(f"{layer}/{rule['id']}: expected {expect} for {case!r}")
					if expect in ("deny", "ask") and expect != rule["action"]:
						failures.append(f"{layer}/{rule['id']}: test says {expect}, rule action is {rule['action']}")
	for failure in failures:
		print(f"guard: FAIL {failure}")
	print(f"guard: {count - len(failures)}/{count} tests passed")
	return 1 if failures else 0


def hook():
	data = json.load(sys.stdin)
	cwd = data.get("cwd") or os.getcwd()
	tool, tool_input = data.get("tool_name"), data.get("tool_input", {})
	if tool == "Bash":
		action, reason = check_command(tool_input.get("command", ""), cwd)
	elif tool in EDIT_TOOLS:
		action, reason = check_edit(tool_input.get("file_path") or tool_input.get("notebook_path", ""), cwd)
	else:
		return 0
	if action != "allow":
		print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": action, "permissionDecisionReason": reason}}))
	return 0


def main(argv):
	if argv[:1] == ["--test"]:
		return run_tests()
	cwd = argv[argv.index("--cwd") + 1] if "--cwd" in argv else os.getcwd()
	if argv[:1] in (["--check"], ["--check-edit"]):
		fn = check_command if argv[0] == "--check" else check_edit
		action, reason = fn(argv[1], cwd)
		print(f"guard: {action}{': ' + reason if reason else ''}")
		return RANK[action]
	try:
		return hook()
	except Exception as error:  # fail open: a guard bug must not block all work
		print(f"guard: error, action allowed: {error}", file=sys.stderr)
		return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
