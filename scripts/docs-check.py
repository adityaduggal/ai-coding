#!/usr/bin/env python3
"""Check the docs of an app: asset sizes, and that a change of code changes docs too.

Usage:
    docs-check.py [--base COMMIT] [--no-docs-needed]

Run it in the root of the repo. --base also checks the files that changed since COMMIT.
--no-docs-needed skips that check, for a pull request with the label of the same name.
Spec: docs/specs/doc-generator.md.

Exit codes: 0 passed, 1 failed with the reasons, 2 an error. Python 3.8.
"""

import argparse
import subprocess
import sys
from pathlib import Path

MB = 1024 * 1024
IMAGE_LIMIT = 2 * MB
GIF_LIMIT = 5 * MB
CODE = {".py", ".js", ".ts", ".vue", ".html", ".css", ".scss", ".json"}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base")
    parser.add_argument("--no-docs-needed", action="store_true")
    args = parser.parse_args(argv)
    failures = large_assets()
    if args.base and not args.no_docs_needed:
        failures += missing_docs(changed_files(args.base))
    for failure in failures:
        print(failure)
    return 1 if failures else 0


def large_assets():
    failures = []
    for path in sorted(Path("docs/assets").rglob("*")):
        limit = GIF_LIMIT if path.suffix.lower() == ".gif" else IMAGE_LIMIT
        if path.is_file() and path.stat().st_size > limit:
            failures.append("%s is over %d MB" % (path.as_posix(), limit // MB))
    return failures


def changed_files(base):
    command = ["git", "diff", "--name-only", "-z", "%s...HEAD" % base, "--"]
    done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
    return [Path(name) for name in done.stdout.split("\0") if name]


def missing_docs(changed):
    if any(is_docs(path) for path in changed) or not any(is_code(path) for path in changed):
        return []
    return ["app code changed, but no docs or README. Update them, or add the label no-docs-needed"]


def is_docs(path):
    return "docs" in path.parts[:-1] or path.name.startswith("README")


def is_code(path):
    return path.suffix in CODE and not any(part.startswith(".") for part in path.parts)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
