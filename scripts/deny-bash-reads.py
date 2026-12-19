#!/usr/bin/env python3
"""Deny Bash calls that only read, search or list files.

Claude Code PreToolUse hook on Bash and PowerShell (JSON on stdin). The user cannot see what a
`cat` or `grep` call returns, and Bash output has no limit. The Read, Grep and
Glob tools show their calls and take limits (`offset`, `limit`, `head_limit`,
files-only), so use them (rules/token-savings.md).

A call is denied (exit 2) when every segment is one of: cat, head, tail,
`sed -n`, grep, rg, ls, find (`cd` is ignored). In the PowerShell tool also
Get-Content (gc, type), Select-String (sls) and Get-ChildItem (gci, dir), in any case. These stay allowed:

- a pipeline: `grep x f | head`, `cat f | wc -l`
- a redirect, `sed` without -n or with -i, `tail -f`, `find -exec/-delete`
- a chain with any other command: `cd x && cat a && gh issue view 1`
- `rtk bypass <command>`: the escape hatch

The hook cannot see which tools the session has. When the Grep tool is missing,
the deny message names the bounded pipe `grep ... | head -20`, which is allowed.

If the hook itself fails, it allows the call and prints the error on stderr.

Usage:
    deny-bash-reads.py        PreToolUse hook

Python 3.8, no third-party dependencies.
"""

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELL_TOOLS = {"Bash", "PowerShell"}
READERS = {
    "cat", "head", "tail", "grep", "rg", "ls", "find", "sed",
    "get-content", "gc", "type", "select-string", "sls", "get-childitem", "gci", "dir",
}  # fmt: skip
WRITING_FLAGS = {
    "find": {"-exec", "-execdir", "-delete", "-ok", "-fprint"},
    "tail": {"-f", "-F", "--follow"},
    "get-content": {"-wait"},
    "gc": {"-wait"},
}

MESSAGE = (
    "Do not read files with Bash (`%s`). Use Read (offset, limit), Grep (head_limit, "
    "output_mode files_with_matches) or Glob: their calls are visible and limited. "
    "If the Grep tool does not exist in this session, pipe a bounded search: "
    "`grep -n <pattern> <file> | head -20`. "
    "For any other Bash need, run it as `rtk bypass <command>`."
)


def load_guard():
    spec = importlib.util.spec_from_file_location("guard", HERE / "guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def is_reader(seg):
    name, args = seg[0], seg[1:]
    lower = name.lower()
    if name not in READERS and lower not in READERS:
        return False
    if name == "sed":
        return "-n" in args and not any(a.startswith("-i") or a == "--in-place" for a in args)
    if lower in ("get-content", "gc"):
        args = [a.lower() for a in args]
    return not (set(args) & WRITING_FLAGS.get(name, WRITING_FLAGS.get(lower, set())))


def should_deny(command):
    guard = load_guard()
    text = guard.strip_heredocs(command)
    tokens = guard.tokens(text)
    if "|" in tokens or any(t and set(t) <= set("<>&") and ">" in t for t in tokens):
        return False
    if any(a == "rtk" and b == "bypass" for a, b in zip(tokens, tokens[1:])):
        return False
    segs = [s for s in guard.segments(command) if s[0] != "cd"]
    return bool(segs) and all(is_reader(s) for s in segs)


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") not in SHELL_TOOLS:
            return 0
        command = data.get("tool_input", {}).get("command", "")
        if not should_deny(command):
            return 0
    except Exception as error:  # fail open
        print("deny-bash-reads: error, allowed: %s" % error, file=sys.stderr)
        return 0
    print(MESSAGE % command.strip().split("\n")[0][:80], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
