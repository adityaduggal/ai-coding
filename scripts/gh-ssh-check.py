#!/usr/bin/env python3
"""Check that SSH to GitHub works for a repo.

Usage:
    gh-ssh-check.py [repo] [--guide]

Prints one line and exits 1 when SSH is needed and does not work. Prints nothing
and exits 0 when it works, or when the repo has no SSH GitHub remote.
--guide also prints the first-time setup steps (docs/developer/env-check.md).
Python 3.8, no third-party dependencies.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import ghssh  # noqa: E402


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    found = ghssh.diagnose(args[0] if args else ".")
    if not found:
        return 0
    kind, message = found
    print(message)
    if "--guide" in argv:
        print(ghssh.guide(kind, ghssh.key_of(message)))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
