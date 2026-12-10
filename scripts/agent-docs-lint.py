#!/usr/bin/env python3
"""Enforce the size caps on agent files (standards/CLAUDE-MD-STANDARD.md).

These files load into every agent session, so each line costs tokens on
every session. The script checks:

- AGENTS.md and CLAUDE.md: at most --max-lines lines, and at most
  --max-chars characters when --max-chars is given.
- Each SKILL.md in .claude/skills, .agents/skills and skills: at most
  --max-skill-lines lines.

Usage:
	agent-docs-lint.py [repo root] [--max-lines 80] [--max-chars N] [--max-skill-lines 500]

Exits 0 when all caps hold and 1 when one fails. No third-party dependencies,
Python 3.8 or later.
"""
import argparse
import sys
from pathlib import Path

AGENT_FILES = ("AGENTS.md", "CLAUDE.md")
SKILL_GLOBS = (".claude/skills/*/SKILL.md", ".agents/skills/*/SKILL.md", "skills/*/SKILL.md")


def count_lines(path):
	with path.open(encoding="utf-8") as f:
		return sum(1 for _ in f)


def main(argv):
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("root", nargs="?", default=".")
	parser.add_argument("--max-lines", type=int, default=80)
	parser.add_argument("--max-chars", type=int)
	parser.add_argument("--max-skill-lines", type=int, default=500)
	args = parser.parse_args(argv)
	root = Path(args.root)

	failures = []
	for name in AGENT_FILES:
		path = root / name
		if not path.is_file():
			continue
		lines = count_lines(path)
		if lines > args.max_lines:
			failures.append(f"{name}: {lines} lines, cap is {args.max_lines}")
		if name == "AGENTS.md" and args.max_chars is not None:
			chars = len(path.read_text(encoding="utf-8"))
			if chars > args.max_chars:
				failures.append(f"{name}: {chars} chars, cap is {args.max_chars}")

	for pattern in SKILL_GLOBS:
		for skill in sorted(root.glob(pattern)):
			lines = count_lines(skill)
			if lines > args.max_skill_lines:
				failures.append(f"{skill.relative_to(root)}: {lines} lines, cap is {args.max_skill_lines}")

	for failure in failures:
		print(f"agent-docs-lint: {failure}")
	if failures:
		print("Move content to rules/, standards/ or docs/ and leave a pointer instead.")
		return 1
	print("agent-docs-lint: OK")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
