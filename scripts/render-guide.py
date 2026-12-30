#!/usr/bin/env python3
"""Render a markdown guide with collapsed `##` sections, for a repo without Frappe.

Usage: render-guide.py <src.md> <out.md>

Only the text between the two markers of <out.md> changes. A new file gets both markers.
Exits 1 and changes nothing when an existing file does not have them. See
docs/specs/collapse-guide.md.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from collapse_guide import collapse  # noqa: E402

BEGIN = "<!-- ai-coding:begin -->"
END = "<!-- ai-coding:end -->"


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    source, target = Path(argv[1]), Path(argv[2])
    block = "%s\n%s%s" % (BEGIN, collapse(source.read_text(encoding="utf-8")), END)
    if target.exists():
        text = target.read_text(encoding="utf-8")
        before, begin, rest = text.partition(BEGIN)
        _, end, after = rest.partition(END)
        if not begin or not end:
            print("render-guide: %s has no %s ... %s block" % (target, BEGIN, END), file=sys.stderr)
            return 1
        new = before + block + after
    else:
        new = block + "\n"
    target.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
