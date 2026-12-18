"""The managed .gitignore block: files that no app under ai-coding may commit.

The list is standards/gitignore.txt. Python 3.8, no third-party dependencies.
"""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LIST = ROOT / "standards" / "gitignore.txt"
BEGIN = "# BEGIN ai-coding managed: do not edit, run scripts/sync-gitignore.py"
END = "# END ai-coding managed"


def block():
    return BEGIN + "\n" + LIST.read_text().rstrip("\n") + "\n" + END + "\n"


def apply(text):
    """Return text with the managed block in place. Lines outside the block stay."""
    start = text.find(BEGIN)
    stop = text.find(END, start) if start >= 0 else -1
    if stop >= 0:
        return text[:start] + block() + text[stop + len(END) :].lstrip("\n")
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block()


def tracked(repo):
    """Files in the git index that the list says to ignore."""
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-ci", "--exclude-from=" + str(LIST)],
        capture_output=True,
        text=True,
    )
    return result.stdout.split("\n")[:-1] if result.returncode == 0 else []


def failures(repo):
    """One line for each problem: the block is missing or stale, or a listed file is tracked."""
    path = Path(repo) / ".gitignore"
    text = path.read_text() if path.is_file() else ""
    lines = []
    if apply(text) != text:
        lines.append(
            "gitignore: managed block missing or stale: run python3 %s/scripts/sync-gitignore.py %s"
            % (ROOT, repo)
        )
    for name in tracked(repo):
        lines.append(
            "gitignore: %s is tracked, and must never be committed: run git rm --cached %s" % (name, name)
        )
    return lines
