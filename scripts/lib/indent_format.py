"""Format Python files with ruff in one indent style for each file, never mixed.

The style comes from the `indent` key of ai-coding.json:
    tab        every file uses tabs
    space      every file uses 4 spaces
    per-file   a file keeps its own style; a file with no indented line gets tabs

Without the key, a frappe-app uses per-file and any other repo uses space.
A file that mixes tabs and spaces is reported and not changed: the right style
is the user's call. See docs/specs/indent-style.md. Python 3.8.
"""

import io
import json
import shutil
import subprocess
import sys
import tokenize
from pathlib import Path

MODES = ("tab", "space", "per-file")
DEFAULT_MODE = {"frappe-app": "per-file"}
SKIPPED = (tokenize.INDENT, tokenize.DEDENT, tokenize.NL, tokenize.COMMENT, tokenize.ENCODING)


def find_ruff():
    """The command that runs ruff, or None."""
    path = shutil.which("ruff")
    if path:
        return [path]
    probe = subprocess.run([sys.executable, "-m", "ruff", "--version"], capture_output=True, text=True)
    return [sys.executable, "-m", "ruff"] if probe.returncode == 0 else None


def load_mode(start):
    """The indent mode of the repo that holds `start`: its ai-coding.json, else space."""
    start = Path(start).resolve()
    for folder in [start, *start.parents]:
        manifest = folder / "ai-coding.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text())
            except ValueError:
                return "space"
            return data.get("indent") or DEFAULT_MODE.get(data.get("type"), "space")
    return "space"


def detect_style(text):
    """(style, lines) of the indent of the logical lines: tab, space, mixed or None.

    Only the first token of a logical line counts, so the text of a docstring and
    the alignment of a continuation line do not. `lines` is {style: first line
    number} for a mixed file, else None.
    """
    seen, at_start = {}, True
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.NEWLINE:
                at_start = True
            elif token.type == tokenize.ENDMARKER:
                break
            elif token.type in SKIPPED or not at_start:
                continue
            else:
                at_start = False
                lead = token.line[: token.start[1]]
                if "\t" in lead:
                    seen.setdefault("tab", token.start[0])
                if " " in lead:
                    seen.setdefault("space", token.start[0])
    except (tokenize.TokenError, IndentationError, SyntaxError) as error:
        # Newer Pythons raise TabError at the first line that mixes the two styles. That
        # line still counts. Any other syntax error is left to ruff.
        number = getattr(error, "lineno", None)
        lines = text.splitlines()
        if isinstance(number, int) and 0 < number <= len(lines):
            lead = lines[number - 1][: len(lines[number - 1]) - len(lines[number - 1].lstrip())]
            if "\t" in lead:
                seen.setdefault("tab", number)
            if " " in lead:
                seen.setdefault("space", number)
    if "tab" in seen and "space" in seen:
        return "mixed", seen
    return (next(iter(seen)) if seen else None), None


def check_mixed(name, text):
    """One message when the file mixes tabs and spaces, else []."""
    style, lines = detect_style(text)
    if style != "mixed":
        return []
    return [
        "%s: tabs and spaces are mixed (tab on line %d, spaces on line %d). Use one style in a file; convert it by hand or set `indent` in ai-coding.json and run the hook again"
        % (name, lines["tab"], lines["space"])
    ]


def style_for(mode, text):
    if mode in ("tab", "space"):
        return mode
    return detect_style(text)[0] or "tab"


def main(argv, cwd=None):
    """Format the files named in argv. Returns the exit code: 0, or 1 when a file needs the user."""
    cwd = Path(cwd or Path.cwd()).resolve()
    mode = load_mode(cwd)
    if mode not in MODES:
        print("ai-coding.json: indent is %r, use one of: %s" % (mode, ", ".join(MODES)))
        return 1
    ruff = find_ruff()
    if not ruff:
        print("ruff is not installed: pip install ruff, or run the hook through pre-commit")
        return 1
    failed, groups = False, {"tab": [], "space": []}
    for name in argv:
        text = (cwd / name).read_text(encoding="utf-8")
        problems = check_mixed(name, text)
        for line in problems:
            print(line)
        if problems:
            failed = True
        else:
            groups[style_for(mode, text)].append(name)
    for style, names in groups.items():
        if not names:
            continue
        command = ruff + [
            "format",
            "--force-exclude",
            "--config",
            "format.indent-style = '%s'" % style,
            *names,
        ]
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
        if result.returncode != 0:
            print((result.stdout + result.stderr).strip())
            failed = True
    return 1 if failed else 0


def console():
    """Entry point of the `indent-format` command that pre-commit installs."""
    sys.exit(main(sys.argv[1:]))
