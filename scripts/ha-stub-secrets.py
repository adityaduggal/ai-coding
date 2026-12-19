#!/usr/bin/env python3
"""Write a stub secrets.yaml so that `hass --script check_config` can read every !secret.

Usage:
    ha-stub-secrets.py <config dir>

Finds each `!secret <name>` in the YAML files of the folder and adds `<name>: stub`
for each name that secrets.yaml does not have. An existing key keeps its value. A
second run changes nothing. Folders that start with a dot are skipped. It prints
the key names it adds, never a value. secrets.yaml is git-ignored
(standards/gitignore-home-assistant.txt), so the stubs never reach a commit.
Spec: docs/specs/home-assistant-lint-ci.md. Python 3.8, no third-party dependencies.
"""

import re
import sys
from pathlib import Path

SECRET = re.compile(r"!secret\s+([A-Za-z0-9_]+)")
KEY = re.compile(r"^([A-Za-z0-9_]+)\s*:", re.M)


def yaml_files(config):
    for path in sorted(config.rglob("*.y*ml")):
        relative = path.relative_to(config)
        if path.suffix not in (".yaml", ".yml") or relative.name == "secrets.yaml":
            continue
        if any(part.startswith(".") for part in relative.parts):
            continue
        yield path


def used_names(config):
    names = []
    for path in yaml_files(config):
        for line in path.read_text(errors="replace").splitlines():
            code = line.split("#", 1)[0]
            for name in SECRET.findall(code):
                if name not in names:
                    names.append(name)
    return names


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().split("\n\n")[0])
        return 1
    config = Path(argv[1])
    if not config.is_dir():
        print("error: %s is not a folder" % config, file=sys.stderr)
        return 1
    path = config / "secrets.yaml"
    text = path.read_text() if path.is_file() else ""
    have = set(KEY.findall(text))
    missing = [name for name in used_names(config) if name not in have]
    if not missing:
        print("secrets.yaml: nothing to add")
        return 0
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "".join("%s: stub\n" % name for name in missing))
    print("secrets.yaml: added %s" % ", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
