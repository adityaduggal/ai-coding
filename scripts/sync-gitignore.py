#!/usr/bin/env python3
"""Write the managed .gitignore block into a repo.

    sync-gitignore.py <repo>           write the block, report tracked files
    sync-gitignore.py <repo> --check   write nothing; exit 1 if the block is missing, stale or a listed file is tracked

The lists are standards/gitignore.txt and, for a home-assistant repo, standards/gitignore-home-assistant.txt. Lines outside the block stay. A second run changes nothing.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import gitignore  # noqa: E402


def main(argv):
    check = "--check" in argv
    paths = [a for a in argv if a != "--check"]
    if len(paths) != 1:
        sys.exit(__doc__)
    repo = Path(paths[0]).resolve()
    if not check:
        path = repo / ".gitignore"
        text = path.read_text() if path.is_file() else ""
        wanted = gitignore.apply(text, gitignore.kind(repo))
        if wanted != text:
            path.write_text(wanted)
            print(".gitignore: written")
    lines = gitignore.failures(repo)
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
