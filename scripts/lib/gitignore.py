"""The managed .gitignore block: files that no app under ai-coding may commit.

The base list is standards/gitignore.txt. A home-assistant repo adds
standards/gitignore-home-assistant.txt (issue #176). The type comes from
ai-coding.json. Python 3.8, no third-party dependencies.
"""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LIST = ROOT / "standards" / "gitignore.txt"
TYPE_LISTS = {"home-assistant": ROOT / "standards" / "gitignore-home-assistant.txt"}
BEGIN = "# BEGIN ai-coding managed: do not edit, run scripts/sync-gitignore.py"
END = "# END ai-coding managed"


def kind(repo):
    """The `type` in <repo>/ai-coding.json, or None."""
    try:
        return json.loads((Path(repo) / "ai-coding.json").read_text()).get("type")
    except (OSError, ValueError, AttributeError):
        return None


def lists(repo_kind=None):
    return [LIST] + ([TYPE_LISTS[repo_kind]] if repo_kind in TYPE_LISTS else [])


def block(repo_kind=None):
    body = "".join(path.read_text().rstrip("\n") + "\n" for path in lists(repo_kind))
    return BEGIN + "\n" + body + END + "\n"


def apply(text, repo_kind=None):
    """Return text with the managed block in place. Lines outside the block stay."""
    start = text.find(BEGIN)
    stop = text.find(END, start) if start >= 0 else -1
    if stop >= 0:
        return text[:start] + block(repo_kind) + text[stop + len(END) :].lstrip("\n")
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block(repo_kind)


def tracked(repo):
    """Files in the git index that the lists say to ignore."""
    excludes = ["--exclude-from=" + str(path) for path in lists(kind(repo))]
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-ci", *excludes],
        capture_output=True,
        text=True,
    )
    return result.stdout.split("\n")[:-1] if result.returncode == 0 else []


def failures(repo):
    """One line for each problem: the block is missing or stale, or a listed file is tracked."""
    path = Path(repo) / ".gitignore"
    text = path.read_text() if path.is_file() else ""
    lines = []
    if apply(text, kind(repo)) != text:
        lines.append(
            "gitignore: managed block missing or stale: run python3 %s/scripts/sync-gitignore.py %s"
            % (ROOT, repo)
        )
    for name in tracked(repo):
        lines.append(
            "gitignore: %s is tracked, and must never be committed: run git rm --cached %s" % (name, name)
        )
    return lines
