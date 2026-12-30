# No ExitWorktree error at the start of a session (#219)

## Intent

The rule "call `ExitWorktree` first after `/clear`" causes an error when the session is in no worktree. The agent must call it only when it is needed.

## Test result (task 1)

Tested with Claude Code 2.1.358.

| Hook | Transcript of the new session after `/clear` |
|---|---|
| `SessionStart` | The file does not exist yet |
| `UserPromptSubmit`, first prompt | The file has the `/clear` row. It has a `worktree-state` row if the session is still in a worktree |

`ExitWorktree` writes a `worktree-state` row with no session. So the last `worktree-state` row is the state. Claude Code does not document this row.

## Approaches

| Approach | Trade-off |
|---|---|
| **A, in the prompt hook (chosen)** | Needs one new hook entry and one `sync-settings.py --global` on each machine |
| A, in the session-start hook | Not possible: no transcript yet. The hook folder misses a session whose worktree was removed |
| B: `EnterWorktree` first, exit on failure | Each good exit shows an error. Worse than today |

The owner approved A on the issue. The move to the prompt hook follows from the test.

## Design

1. `scripts/lib/worktreestate.py`: read a transcript. Tell if the last `worktree-state` row has a session. A missing file, a bad line or no row means no.
2. `scripts/session-check.py --prompt`: a `UserPromptSubmit` hook. It prints "call `ExitWorktree` (action `keep`) first" only when all are true: the transcript has a `/clear` command, it has no assistant row, and the session is in a worktree. It always exits 0.
3. `standards/claude-settings.json`, global layer: add that hook.
4. `scripts/worktree-exit-check.py`: block the stop only when the session is in a worktree by the same test. So a worktree that the session did not enter with `EnterWorktree` gets no request.
5. `AGENTS.md` and `rules/git-branches.md`: exit only when the hook says so, or when `EnterWorktree` fails with "Already in a worktree session". Then run `scripts/sync-agent-files.py`.
6. Tests for each case.

## Not in scope

A `SessionStart` change. A change to `scripts/env-prompt.py`.
