#!/usr/bin/env python3
"""Search GitHub for an existing tool before you build one. Most stars first.

Rule: rules/reuse-first.md. Run this before you write a new skill, script or
action. If a better or similar one exists, use it, and prefer the repo with
more stars. Check the last push date: a popular repo that nobody maintains is
not a good base.

Usage:
    find-existing.py <keyword> [<keyword> ...] [--limit 10]

Exits 0 with a table, 1 when nothing is found, 2 when gh fails or no keyword
is given. Set FIND_EXISTING_GH to use another gh binary (for tests).
Python 3.8, no third-party dependencies.
"""

import json
import os
import subprocess
import sys


def main(argv):
    sys.stdout.reconfigure(errors="replace")  # a console code page cannot print every description
    args = argv[1:]
    limit = "10"
    if "--limit" in args:
        at = args.index("--limit")
        limit = args[at + 1] if at + 1 < len(args) else limit
        args = args[:at] + args[at + 2 :]
    if not args:
        print("give at least one keyword, for example: find-existing.py frappe skill")
        return 2
    command = [
        os.environ.get("FIND_EXISTING_GH", "gh"),
        "search",
        "repos",
        *args,
        "--sort",
        "stars",
        "--order",
        "desc",
        "--limit",
        limit,
        "--json",
        "fullName,stargazersCount,description,pushedAt,url",
    ]
    try:
        result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        found = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        found = None
    if found is None:
        print("gh search failed: is gh installed and logged in? (gh auth status)")
        return 2
    if not found:
        print("no repo found for: " + " ".join(args))
        return 1
    for repo in sorted(found, key=lambda r: r["stargazersCount"], reverse=True):
        pushed = (repo.get("pushedAt") or "")[:10] or "unknown"
        print(
            "%7d stars  pushed %s  %s  %s"
            % (
                repo["stargazersCount"],
                pushed,
                repo["fullName"],
                (repo.get("description") or "").strip()[:80],
            )
        )
    print(
        "Use the best fit with the most stars and a recent push. Build only what none covers (rules/reuse-first.md)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
