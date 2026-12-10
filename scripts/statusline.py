#!/usr/bin/env python3
"""Claude Code status line: repo, branch, model, effort and context use.

Claude Code sends the session state as JSON on stdin and shows the first line
printed. Python only, so it does not need jq. Example:

	ai-coding (master) | Opus 5.5 | effort:medium | ctx 42% 85k/200k

The context part turns red with "/compact" at the auto-compact threshold
(CLAUDE_AUTOCOMPACT_PCT_OVERRIDE, else 80%), yellow 15 points before it,
and is green below that. Set NO_COLOR to print it without colors.
"""
import json
import os
import subprocess
import sys

try:
	CRITICAL = float(os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", "80"))
except ValueError:
	CRITICAL = 80.0
WARN = CRITICAL - 15


def color(text, code):
	return text if os.environ.get("NO_COLOR") else f"\033[{code}m{text}\033[0m"


def kilo(tokens):
	return f"{round(tokens / 1000)}k" if tokens >= 1000 else str(tokens)


def branch(cwd):
	out = subprocess.run(["git", "-C", cwd, "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True)
	return out.stdout.strip()


def context_part(window):
	used = window.get("used_percentage")
	if used is None:
		return color("ctx n/a", "2")
	text = f"ctx {used:.0f}%"
	if window.get("total_input_tokens") is not None and window.get("context_window_size"):
		text += f" {kilo(window['total_input_tokens'])}/{kilo(window['context_window_size'])}"
	if used >= CRITICAL:
		return color(text + " /compact", "31")
	return color(text, "33" if used >= WARN else "32")


def render(data):
	cwd = (data.get("workspace") or {}).get("current_dir") or os.getcwd()
	where = os.path.basename(cwd.rstrip("/")) or cwd
	name = branch(cwd)
	if name:
		where += f" ({name})"
	parts = [color(where, "34"), (data.get("model") or {}).get("display_name") or "model ?"]
	effort = (data.get("effort") or {}).get("level")
	if effort:
		parts.append(f"effort:{effort}")
	parts.append(context_part(data.get("context_window") or {}))
	return " | ".join(parts)


def main():
	try:
		data = json.load(sys.stdin)
	except ValueError:
		data = {}
	print(render(data))
	return 0


if __name__ == "__main__":
	sys.exit(main())
