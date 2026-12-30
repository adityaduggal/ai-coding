#!/usr/bin/env python3
"""Render standards/WORKFLOWS.md from standards/workflows.yml.

Usage:
    render-workflows.py            write standards/WORKFLOWS.md
    render-workflows.py --check    exit 1 if the file is out of date (for CI)

Needs PyYAML (pip install pyyaml). Python 3.8.
"""

import sys
from pathlib import Path

import yaml

STANDARDS = Path(__file__).resolve().parent.parent / "standards"
TARGET = STANDARDS / "WORKFLOWS.md"
HEADER = """# Workflows

Generated from `workflows.yml` by `scripts/render-workflows.py`. Do not edit.
Model tiers map to models in `models.yml`. Run a step in an agent of its tier
(small `chores`, `digest`, `Explore`, `patcher`, `writer`; mid `builder`; large
`thinker`, `reviewer`; data in `agents.yml`). Step 1 is always the env check
(`rules/env-check.md`). The agent asks before each commit. Steps marked
`user` are run by the user. A `scripts/` path below is relative to the
ai-coding root. In another repo, run `python3 <ai-coding root>/scripts/<name>`.
"""


def render(data):
    lines = [HEADER]
    for name, workflow in data["workflows"].items():
        lines += ["## " + name, "", "| Step | Tier | Skills | Who | Does |", "|---|---|---|---|---|"]
        for step in workflow["steps"]:
            skills = ", ".join(step.get("skills", [])) or "-"
            who = "user" if step.get("user_only") else "agent"
            lines.append(
                "| `%s` | %s | %s | %s | %s |" % (step["id"], step.get("tier", "-"), skills, who, step["do"])
            )
        lines.append("")
    return "\n".join(lines)


def main(argv):
    text = render(yaml.safe_load((STANDARDS / "workflows.yml").read_text()))
    if argv[1:] == ["--check"]:
        if not TARGET.is_file() or TARGET.read_text() != text:
            print("standards/WORKFLOWS.md is out of date: run python3 scripts/render-workflows.py")
            return 1
        return 0
    TARGET.write_text(text)
    print("wrote: " + str(TARGET))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
