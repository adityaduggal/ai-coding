#!/usr/bin/env python3
"""Report the always-on tokens of a Claude Code session in a repo.

Always-on tokens load into every session before any work starts. The script
counts:

- agent files: CLAUDE.md in the repo and its parent dirs, ~/.claude/CLAUDE.md,
  and every file they import with @path. Each file counts once.
- skills: the name and description of each skill in ~/.claude/skills and
  <repo>/.claude/skills. A skill with disable-model-invocation: true counts 0,
  because it loads only when the user calls it.
- agents: the name and description of each agent in ~/.claude/agents.
- plugins: for each enabled plugin, the name and description of its skills,
  agents and commands. Project settings override user settings.

Not counted: MCP tool lists, the system prompt, and SessionStart hook output.
Measure those with /context in a session.

A description over 1024 characters is flagged. It does not change the exit code.

Tokens are estimated as characters / 4, rounded up per item. Use the numbers
to compare setups, not as exact counts.

Usage:
    token-report.py [repo root] [--repo-only] [--max N] [--json]

--repo-only  count only files in the repo (for CI, where there is no home setup)
--max N      exit 1 when the total is over N tokens
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from frontmatter import frontmatter  # noqa: E402

MAX_DESCRIPTION = 1024
IMPORT = re.compile(r"(?:^|\s)@([~\w./-]+\.md)\b", re.MULTILINE)


def tokens(chars):
    return math.ceil(chars / 4)


def description_tokens(path, flagged=None):
    fields = frontmatter(path)
    length = len(fields.get("description", ""))
    if length > MAX_DESCRIPTION and flagged is not None:
        flagged.append(f"{path}: description is {length} characters, cap is {MAX_DESCRIPTION}")
    if fields.get("disable-model-invocation", "").lower() == "true":
        return 0
    return tokens(len(fields.get("name", "")) + len(fields.get("description", "")))


def agent_files(repo, repo_only):
    roots = [p / "CLAUDE.md" for p in [repo, *repo.parents]]
    if not (repo / "CLAUDE.md").exists():
        roots.insert(0, repo / "AGENTS.md")
    if not repo_only:
        roots.append(Path.home() / ".claude" / "CLAUDE.md")

    seen, total, queue = set(), 0, [p for p in roots if p.is_file()]
    while queue:
        path = queue.pop().resolve()
        if path in seen or not path.is_file():
            continue
        if repo_only and repo.resolve() not in path.parents:
            continue
        seen.add(path)
        text = path.read_text(encoding="utf-8", errors="replace")
        total += tokens(len(text))
        for ref in IMPORT.findall(text):
            queue.append((path.parent / Path(ref).expanduser()).resolve())
    return total


def skills(dirs, flagged=None):
    return sum(description_tokens(p, flagged) for d in dirs for p in sorted(d.glob("*/SKILL.md")))


def descriptions(folder, flagged=None):
    return sum(description_tokens(p, flagged) for p in sorted(folder.glob("*.md")))


def load_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def enabled_plugins(repo):
    enabled = {}
    for settings in (
        Path.home() / ".claude" / "settings.json",
        repo / ".claude" / "settings.json",
        repo / ".claude" / "settings.local.json",
    ):
        enabled.update(load_json(settings).get("enabledPlugins", {}))
    return [name for name, on in enabled.items() if on]


def plugin_tokens(install_path, flagged=None):
    root = Path(install_path)
    total = skills([root / "skills"], flagged)
    for sub in ("agents", "commands"):
        total += descriptions(root / sub, flagged)
    return total


def report(repo, repo_only, flagged):
    components = {
        "agent files": agent_files(repo, repo_only),
        "skills": skills(
            [repo / ".claude" / "skills"] + ([] if repo_only else [Path.home() / ".claude" / "skills"]),
            flagged,
        ),
    }
    if not repo_only:
        components["agents"] = descriptions(Path.home() / ".claude" / "agents", flagged)
        installed = load_json(Path.home() / ".claude" / "plugins" / "installed_plugins.json").get(
            "plugins", {}
        )
        for name in enabled_plugins(repo):
            for install in installed.get(name, [])[:1]:
                components[f"plugin {name}"] = plugin_tokens(install["installPath"], flagged)
    return components


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("repo", nargs="?", default=".")
    parser.add_argument("--repo-only", action="store_true")
    parser.add_argument("--max", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    flagged = []
    components = report(Path(args.repo).resolve(), args.repo_only, flagged)
    total = sum(components.values())
    over = args.max is not None and total > args.max

    if args.json:
        print(
            json.dumps(
                {"components": components, "total": total, "max": args.max, "long_descriptions": flagged},
                indent=1,
            )
        )
    else:
        for name, count in sorted(components.items(), key=lambda kv: -kv[1]):
            print(f"{count:>7}  {name}")
        print(f"{total:>7}  total (estimate, chars / 4)")
        for line in flagged:
            print(f"token-report: {line}")
        if over:
            print(f"token-report: total {total} is over the budget of {args.max}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
