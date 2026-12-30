#!/usr/bin/env python3
"""Check the Frappe rules that ruff, eslint and semgrep miss (docs/specs/frappe-lint.md).

Run it in an app repo. It checks the given files, or all tracked files.
"""

import re
import subprocess
import sys
from pathlib import Path


def patch_lines(path):
    """Yield a message for each line of patches.txt that names no module of this app."""
    package = path.resolve().parent.name
    root = path.resolve().parent.parent
    for number, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(("#", "[", "execute:")):
            continue
        module = re.split(r"[\s#]", line)[0]
        parts = module.split(".")
        target = root.joinpath(*parts)
        if parts[0] != package or target.with_name(target.name + ".py").is_file():
            continue
        if not (target / "__init__.py").is_file():
            yield f"{path}:{number}: no module {module}"


def check(path):
    if path.name == "patches.txt":
        yield from patch_lines(path)
    if path.suffix != ".py":
        return
    copy = re.fullmatch(r"(.+)_v\d+", path.stem)
    if copy and "patches" in path.parts and path.with_name(copy[1] + ".py").is_file():
        yield f"{path}: copy of {copy[1]}.py. Edit that file and bump its suffix in patches.txt"
    if {"www", "templates"} & set(path.parts[:-1]) and not (path.parent / "__init__.py").is_file():
        yield f"{path.parent}: no __init__.py"


def main():
    names = sys.argv[1:]
    if not names:
        out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, text=True, check=True)
        names = out.stdout.split("\0")
    found = dict.fromkeys(m for n in names if n and Path(n).is_file() for m in check(Path(n)))
    for message in found:
        print(message)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
