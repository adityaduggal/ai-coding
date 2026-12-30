#!/usr/bin/env python3
"""Check the Frappe rules that ruff, eslint and semgrep miss (docs/specs/frappe-lint.md).

Run it in an app repo. It checks the given files, or all tracked files.
A DocType layout finding is a warning: it does not change the exit code.
"""

import json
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


FULL_WIDTH = {"Table", "Table MultiSelect", "Text", "Small Text", "Long Text"}
FULL_WIDTH |= {"Text Editor", "Code", "HTML Editor", "Markdown Editor"}


def sections(doc):
    """Yield (Section Break or None, field list of each column) in form order."""
    fields = {field["fieldname"]: field for field in doc.get("fields", [])}
    head, columns = None, [[]]
    for name in doc.get("field_order") or list(fields):
        field = fields.get(name, {})
        kind = field.get("fieldtype")
        if kind in ("Section Break", "Tab Break"):
            yield head, columns
            head, columns = field if kind == "Section Break" else None, [[]]
        elif kind == "Column Break":
            columns.append([])
        elif field:
            columns[-1].append(field)
    yield head, columns


def layout_warnings(path):
    """Yield the DocType layout rules 1 and 2 of skills/frappe-app-rules that a DocType breaks."""
    if path.suffix != ".json" or "doctype" not in path.parts:
        return
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return
    if not isinstance(doc, dict) or doc.get("doctype") != "DocType":
        return
    for head, columns in sections(doc):
        label = (head or {}).get("label")
        if label and not head.get("collapsible"):
            yield f"{path}: warning: section '{label}' is not collapsible"
        if len(columns) < 2 or any(f["fieldtype"] in FULL_WIDTH for c in columns for f in c):
            continue
        counts = [sum(not f.get("hidden") for f in column) for column in columns]
        if max(counts) - min(counts) > 2:
            name = label or (head or {}).get("fieldname") or "first section"
            yield f"{path}: warning: section '{name}' has unbalanced columns: {counts}"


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
    paths = [Path(n) for n in names if n and Path(n).is_file()]
    found = dict.fromkeys(m for path in paths for m in check(path))
    for message in [*found, *(m for path in paths for m in layout_warnings(path))]:
        print(message)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
