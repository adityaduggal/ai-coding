# Time limits

No command runs for a long time without a limit, and without the user knowing. The global layer enforces this in every repo on a machine that uses ai-coding, also rigpl-erpnext, rohit-common and haos-control.

| Work | Limit | Enforced by |
|---|---|---|
| Tests (`pytest`, `unittest`) | `timeout 180` | `scripts/guard.py` denies the command without it |
| Other long work: `bench build`, `npm ci`, `pre-commit --all-files`, `claude -p` | `timeout 600` | the guard |
| Any command that starts in the background | `timeout 600` or less | the guard. Claude Code itself sets no limit there |
| A command that runs for 60 seconds | It moves to the background, and the chat stays free | `CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS` in the global settings |
| A CI job | `timeout-minutes: 10` | `tests/test_timelimit.py`, for the workflows of ai-coding |

- A time limit gives no new rights. Only the user runs `bench migrate`, `backup`, `restore`, `reinstall`, `update` and `run-tests`, and nobody but the user runs `rm -rf`. The guard denies them with and without `timeout`.
- The user sees a line such as `Running, at most 3 min: Run all tests` before a command with a limit of a minute or more. So write a clear `description`.
- Tell the user the expected time before work that takes more than 30 seconds, also before you start an agent.
- Work that needs more than 10 minutes: ask the user first, and give them the command to run in their own terminal.
- When a limit is reached, do not run the same command again with the same limit. Find out why it is slow.
- Tests of ai-coding: `python3 scripts/run-tests.py`. It runs them in parallel in about 40 seconds and has its own limit.
