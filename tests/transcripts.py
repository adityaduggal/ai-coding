"""Transcript rows as Claude Code writes them, for the worktree state tests."""

import json

IN_WORKTREE = {"type": "worktree-state", "worktreeSession": {"worktreePath": "/x"}}
LEFT = {"type": "worktree-state"}
CLEAR = {"type": "user", "message": {"content": "<command-name>/clear</command-name>"}}
ASSISTANT = {"type": "assistant", "message": {"content": "ok"}}


def write(path, *rows):
    """Write the rows as JSONL. A string row is written as it is (a bad line)."""
    path.write_text("".join((row if isinstance(row, str) else json.dumps(row)) + "\n" for row in rows))
    return path
