#!/usr/bin/env python3
"""Enforce the size caps on agent files and the hard rules on skills.

Caps: standards/CLAUDE-MD-STANDARD.md. Skill rules: docs/specs/skill-guidelines.md.

These files load into every agent session, so each line costs tokens on
every session. The script checks:

- AGENTS.md names rules/gh-workflow.md, so every repo follows the same steps.
- AGENTS.md and CLAUDE.md: at most --max-lines lines, and at most
  --max-chars characters when --max-chars is given.
- Each SKILL.md in .claude/skills, .agents/skills and skills:
  - at most --max-skill-lines lines.
  - name: 1-64 lowercase letters, digits or hyphens, the same as the folder,
    with no version in it.
  - description: present, at most 1024 characters, contains "Use when" or
    "Use this skill when".
  - no /home/ or C:\\ path.
  - each link to references/ points to an existing file.
  A symlinked skill is external and is skipped. A vendored skill (a real folder
  with SOURCE.md next to SKILL.md) only warns.

Usage:
    agent-docs-lint.py [repo root] [--max-lines 80] [--max-chars N] [--max-skill-lines 500]

Exits 0 when all checks hold and 1 when one fails. No third-party dependencies,
Python 3.8 or later.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from frontmatter import frontmatter  # noqa: E402

AGENT_FILES = ("AGENTS.md", "CLAUDE.md")
SKILL_GLOBS = (".claude/skills/*/SKILL.md", ".agents/skills/*/SKILL.md", "skills/*/SKILL.md")
NAME = re.compile(r"(?=.{1,64}$)[a-z0-9]+(-[a-z0-9]+)*")
VERSION = re.compile(r"(^|-)(v|version-?)\d+(-|$)|-\d+$|(frappe|erpnext)-?\d+")
TRIGGERS = ("Use when", "Use this skill when")
MAX_DESCRIPTION = 1024
WORKFLOW_RULE = "rules/gh-workflow.md"
LOCAL_PATH = re.compile(r"/home/|\b[A-Za-z]:\\")
REFERENCE = re.compile(r"\]\(\s*<?((?:\./)?references/[^)#>\s]+)")


def count_lines(path):
    with path.open(encoding="utf-8") as f:
        return sum(1 for _ in f)


def skill_failures(skill, max_lines):
    """The hard rules that one SKILL.md breaks."""
    failures = []
    lines = count_lines(skill)
    if lines > max_lines:
        failures.append(f"{lines} lines, cap is {max_lines}")
    fields = frontmatter(skill)
    name, description = fields.get("name", ""), fields.get("description", "")
    if not NAME.fullmatch(name):
        failures.append(f"name {name!r} must be 1-64 lowercase letters, digits or hyphens")
    if name != skill.parent.name:
        failures.append(f"name {name!r} does not match the folder {skill.parent.name!r}")
    if VERSION.search(name):
        failures.append(f"name {name!r} holds a version")
    if not description:
        failures.append("description is missing")
    elif len(description) > MAX_DESCRIPTION:
        failures.append(f"description is {len(description)} characters, cap is {MAX_DESCRIPTION}")
    if description and not any(trigger in description for trigger in TRIGGERS):
        failures.append('description needs "Use when" or "Use this skill when"')
    text = skill.read_text(encoding="utf-8", errors="replace")
    if LOCAL_PATH.search(text):
        failures.append("holds a local path (/home/ or a Windows drive)")
    for link in REFERENCE.findall(text):
        if not (skill.parent / link).is_file():
            failures.append(f"link to a missing file: {link}")
    return failures


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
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
        if name == "AGENTS.md" and WORKFLOW_RULE not in path.read_text(encoding="utf-8"):
            failures.append(
                f"AGENTS.md: add a pointer to {WORKFLOW_RULE} (adityaduggal/ai-coding), the steps for every change"
            )
        if name == "AGENTS.md" and args.max_chars is not None:
            chars = len(path.read_text(encoding="utf-8"))
            if chars > args.max_chars:
                failures.append(f"{name}: {chars} chars, cap is {args.max_chars}")

    seen = set()
    for pattern in SKILL_GLOBS:
        for skill in sorted(root.glob(pattern)):
            # A symlinked skill folder is external (sync-skills.py links it in).
            # A symlinked skills folder is not: resolve it, and report each skill once.
            real = skill.resolve()
            if skill.parent.is_symlink() or real in seen:
                continue
            seen.add(real)
            found = [f"{skill.relative_to(root)}: {f}" for f in skill_failures(skill, args.max_skill_lines)]
            if (skill.parent / "SOURCE.md").is_file():
                for warning in found:
                    print(f"agent-docs-lint: warning (vendored): {warning}")
            else:
                failures += found

    for failure in failures:
        print(f"agent-docs-lint: {failure}")
    if failures:
        print(
            "Fix each line. Over a size cap: move content to rules/, standards/ or docs/ and leave a pointer."
        )
        return 1
    print("agent-docs-lint: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
