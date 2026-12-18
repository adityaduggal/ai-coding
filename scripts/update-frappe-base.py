#!/usr/bin/env python3
"""Copy the frappe lint config at a pinned commit into standards/frappe/base/.

The files are copied without change. SOURCE.md records the commit, its date
and a SHA-256 for each file, so a hand edit can be found.

Usage:
    update-frappe-base.py <commit sha>    download the files and write SOURCE.md
    update-frappe-base.py --verify        check the files against SOURCE.md

--verify exits 0 when every hash matches, or 1 and names the bad files.
A pin is a 40-character commit SHA, never a branch name.
"""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "standards" / "frappe" / "base"
REPO = "frappe/frappe"
# Upstream path -> name in base/. The ruff blocks come from pyproject.toml.
COPIES = {
    ".pre-commit-config.yaml": ".pre-commit-config.yaml",
    ".editorconfig": ".editorconfig",
    ".eslintrc": ".eslintrc",
}
ROW = re.compile(r"^\| (\S+) \| ([0-9a-f]{64}) \|$", re.M)


class GitHub:
    """Reads frappe files and dates through `gh api`."""

    def get_file(self, sha, path):
        return gh_api(
            f"repos/{REPO}/contents/{path}?ref={sha}", "-H", "Accept: application/vnd.github.raw+json"
        )

    def get_date(self, sha):
        return gh_api(f"repos/{REPO}/commits/{sha}", "-q", ".commit.committer.date[:10]").strip()


def update(dest, sha, source):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        sys.exit(f"error: {sha!r} is not a 40-character commit SHA")
    dest.mkdir(parents=True, exist_ok=True)
    files = {name: source.get_file(sha, path) for path, name in COPIES.items()}
    files["ruff.toml"] = extract_ruff(source.get_file(sha, "pyproject.toml"))
    for name, text in files.items():
        (dest / name).write_text(text)
    (dest / "SOURCE.md").write_text(render_source(sha, source.get_date(sha), files))


def extract_ruff(pyproject):
    """Keep the [tool.ruff*] sections of pyproject.toml, each as it is upstream."""
    sections = re.split(r"(?m)^(?=\[)", pyproject)
    return "".join(s for s in sections if s.startswith("[tool.ruff"))


def render_source(sha, date, files):
    rows = "\n".join(f"| {name} | {digest(text)} |" for name, text in sorted(files.items()))
    return (
        "# Source of the base files\n\n"
        f"Copied without change from {REPO}, branch version-16.\n\n"
        f"commit: {sha}\ndate: {date}\n\n"
        "| File | SHA-256 |\n|---|---|\n"
        f"{rows}\n\n"
        "`ruff.toml` is the `[tool.ruff*]` sections of `pyproject.toml`.\n"
        "Update with `python3 scripts/update-frappe-base.py <commit sha>`. Do not edit these files by hand.\n"
    )


def verify(base):
    """Return one message for each file that is missing or differs from SOURCE.md."""
    rows = ROW.findall((base / "SOURCE.md").read_text())
    problems = [f"{name}: missing or edited" for name, expected in rows if not matches(base / name, expected)]
    return problems or ([] if rows else ["SOURCE.md lists no files"])


def matches(path, expected):
    return path.is_file() and digest(path.read_text()) == expected


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def gh_api(*args):
    result = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"error: gh api failed: {result.stderr.strip()}")
    return result.stdout


def main(argv):
    if argv == ["--verify"]:
        problems = verify(BASE)
        print("\n".join(problems))
        return 1 if problems else 0
    if len(argv) != 1:
        sys.exit(__doc__)
    update(BASE, argv[0], GitHub())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
