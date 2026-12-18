"""Load the values of <repo>/.env. Every ai-coding script reads them here.

Python 3.8, no third-party dependencies. The process environment wins over
the file, so a shell can override one value for one run.
"""

import os
import re
import subprocess
from pathlib import Path

LINE = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$")


class EnvError(Exception):
    """A required value is missing. The message is one line."""


def env_file(repo):
    """The .env of the repo, or of its main checkout when repo is a linked worktree.

    .env is git-ignored, so a new worktree has none. Returns None if there is no file.
    """
    own = Path(repo) / ".env"
    if own.is_file():
        return own
    try:
        common = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    main = (Path(repo) / common).resolve().parent / ".env"
    return main if main.is_file() else None


def load(repo):
    """All values from the repo .env, then the process environment on top."""
    values = {}
    path = env_file(repo)
    if path:
        for line in path.read_text().splitlines():
            match = LINE.match(line)
            if match:
                values[match.group(1)] = match.group(2).strip("\"'")
    return {**values, **os.environ}


def require(repo, names):
    """Return {name: value} for names. Raise EnvError when one is missing or empty."""
    values = load(repo)
    missing = [name for name in names if not values.get(name)]
    if missing:
        hint = "" if env_file(repo) else "; .env not found, copy .env.example"
        raise EnvError("missing or empty in .env: " + ", ".join(missing) + hint)
    return {name: values[name] for name in names}
