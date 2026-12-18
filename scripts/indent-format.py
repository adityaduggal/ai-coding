#!/usr/bin/env python3
"""Format Python files in one indent style for each file: tab, space or per-file.

Usage:
    indent-format.py <file>...

The style is the `indent` key of ai-coding.json (docs/specs/indent-style.md).
This is the pre-commit hook `indent-format`. Exit 1 when a file mixes tabs and
spaces, or ruff fails. Python 3.8.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import indent_format  # noqa: E402

if __name__ == "__main__":
    sys.exit(indent_format.main(sys.argv[1:]))
