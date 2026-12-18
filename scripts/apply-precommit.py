#!/usr/bin/env python3
"""Write the lint files into an app: frappe base + the overlay for FRAPPE_MAJOR.

Usage:
    apply-precommit.py <app path>            write the files
    apply-precommit.py <app path> --check    write nothing; exit 1 if a file differs

Reads FRAPPE_MAJOR and BASE_BRANCH from the app .env. The overlay is
standards/frappe/v<FRAPPE_MAJOR>/overlay.json. With no overlay, only the base applies.
Files written: .pre-commit-config.yaml, .editorconfig, .eslintrc, .gitleaks.toml
and the [tool.ruff*] sections of pyproject.toml. The v13 tools are removed: the
.flake8 file and the [tool.black] and [tool.isort] sections of pyproject.toml.
Output depends only on base, overlay and .env, so a second run changes nothing.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import env  # noqa: E402
import pin as pin_module  # noqa: E402

BASE = ROOT / "standards" / "frappe" / "base"
COPIED = [".editorconfig", ".eslintrc"]
REMOVED = [".flake8"]
OLD_TOOLS = ("[tool.black", "[tool.isort")
GITLEAKS_HOOK = """
  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.30.1
    hooks:
      - id: gitleaks
"""


INDENT_HOOK = """
  - repo: https://github.com/adityaduggal/ai-coding
    rev: %s
    hooks:
      - id: indent-format
"""
RUFF_FORMAT = '\n      - id: ruff-format\n        name: "Run ruff formatter"\n'
AI_CODING_REV = re.compile(r"repo: https://github\.com/adityaduggal/ai-coding\n\s+rev: (\S+)")
LOOKUP = object()


FORBID_HOOK = """
  - repo: local
    hooks:
      - id: forbid-secret-files
        name: Never commit .env, keys or backups (standards/gitignore.txt)
        language: fail
        entry: Remove the file from the index with git rm --cached
        files: '(^|/)\\.env(\\..*)?$|\\.(pem|key|bak)$'
        exclude: '(^|/)\\.env\\.example$'
"""


def build(app, root=ROOT, pin=LOOKUP):
    """Return {relative path: text} for every file the app should have.

    `pin` is the ai-coding commit of the indent-format hook. By default the commit
    that the app already pins, else the newest one that has the hook. With none,
    the plain ruff-format hook stays (rerun after ai-coding has the hook).
    """
    values = env.require(app, ["FRAPPE_MAJOR", "BASE_BRANCH"])
    overlay = load_overlay(root, values["FRAPPE_MAJOR"])
    files = {name: (BASE / name).read_text() for name in COPIED}
    files[".gitleaks.toml"] = (root / ".gitleaks.toml").read_text()
    files[".pre-commit-config.yaml"] = precommit(
        (BASE / ".pre-commit-config.yaml").read_text(),
        values["BASE_BRANCH"],
        overlay.get("precommit", {}),
        hook_rev(app, root) if pin is LOOKUP else pin,
    )
    ruff = ruff_sections((BASE / "ruff.toml").read_text(), overlay.get("ruff", {}))
    current = app / "pyproject.toml"
    files["pyproject.toml"] = merge_ruff(current.read_text() if current.is_file() else "", ruff)
    return files


def load_overlay(root, major):
    path = root / "standards" / "frappe" / f"v{major}" / "overlay.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def hook_rev(app, root):
    """The ai-coding commit for the indent-format hook: the one in the app now, else the newest."""
    config = app / ".pre-commit-config.yaml"
    found = AI_CODING_REV.search(config.read_text()) if config.is_file() else None
    return found.group(1) if found else pin_module.pin_sha(root, ".pre-commit-hooks.yaml")


def precommit(text, branch, overlay, rev=None):
    """Make the frappe config fit an app: drop what only works in the frappe repo."""
    text = drop_block(text, r"  - repo: local\n", r"\n\n")
    text = re.sub(r"(?m)^ci:.*(\n[ \t]+.*)*\n?", "", text)
    text = re.sub(r"(?m)^[ \t]+files: \"frappe\.\*\"\n", "", text)
    text = re.sub(r"(?m)^[ \t]+exclude: \^frappe/.*\n", "", text)
    text = re.sub(r"(?m)^[ \t]+additional_dependencies:.*\n", "", text)
    text = re.sub(r"(?m)^[ \t]+(?:frappe/(?!public/dist)|studio/|flow/).*\n", "", text)
    text = text.replace("frappe/public/dist/.*|", ".*/public/dist/.*|")
    text = re.sub(r"\|\n([ \t]*\)\$)", r"\n\1", text)
    text = text.replace("'develop'", f"'{branch}'")
    version = overlay.get("default_language_version")
    if version:
        text = text.replace("\n\nrepos:", f"\ndefault_language_version:\n  python: {version}\n\nrepos:", 1)
    if rev:
        text = text.replace(RUFF_FORMAT, INDENT_HOOK % rev, 1)
    return text.rstrip("\n") + "\n" + GITLEAKS_HOOK + FORBID_HOOK


def drop_block(text, start, end):
    """Remove from the line `start` up to and including the next `end`."""
    return re.sub(rf"(?s){start}.*?{end}", "", text, count=1)


def ruff_sections(text, overlay):
    """The base [tool.ruff*] text with the overlay values applied."""
    if "target-version" in overlay:
        text = re.sub(r'(?m)^target-version = ".*"$', f'target-version = "{overlay["target-version"]}"', text)
    for code in overlay.get("remove-ignore", []):
        text = re.sub(rf'(?m)^    "{code}",.*\n', "", text)
    extra = [code for code in overlay.get("extend-ignore", []) if f'"{code}"' not in text]
    if extra:
        lines = "".join(f'    "{code}", # overlay\n' for code in extra)
        text = re.sub(
            r"(?m)^(ignore = \[\n(?:    .*\n)*?)(\]\n)",
            lambda m: m.group(1) + lines + m.group(2),
            text,
            count=1,
        )
    return text


def merge_ruff(pyproject, ruff):
    """Replace the [tool.ruff*] sections of pyproject, keep every other section."""
    sections = re.split(r"(?m)^(?=\[)", pyproject)
    kept = "".join(s for s in sections if s and not s.startswith(("[tool.ruff", *OLD_TOOLS)))
    kept = kept.rstrip("\n")
    return (kept + "\n\n" if kept else "") + ruff.rstrip("\n") + "\n"


def differing(app, files):
    return [
        name for name, text in files.items() if not (app / name).is_file() or (app / name).read_text() != text
    ]


def main(argv):
    check = "--check" in argv
    paths = [a for a in argv if a != "--check"]
    if len(paths) != 1:
        sys.exit(__doc__)
    app = Path(paths[0]).resolve()
    try:
        files = build(app)
    except env.EnvError as error:
        sys.exit(f"error: {error}")
    changed = differing(app, files)
    stale = [name for name in REMOVED if (app / name).exists()]
    for name in changed:
        print(f"{name}: {'differs' if check else 'written'}")
        if not check:
            (app / name).write_text(files[name])
    for name in stale:
        print(f"{name}: {'differs' if check else 'removed'}")
        if not check:
            (app / name).unlink()
    return 1 if check and (changed or stale) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
