---
title: Time limits for commands
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

A long command shows nothing, so the user cannot see if it works or hangs. Issue #147.

Measured on 4,688 foreground commands in 3 weeks: the median is 1 second, 237 took more than 30 seconds, and 14 more than 5 minutes. Some long times include the wait for a permission answer. 100 of the 237 were `unittest` runs. Claude Code moves a slow command to the background, and in a local session a background command has no time limit.

## Design

Rules and limits: `rules/time-limits.md`.

- `scripts/lib/timelimit.py` decides from the parsed command. The guard calls it for the Bash tool in every folder.
- The guard denies and gives the fix. It does not rewrite the command, because the `rtk` hook already rewrites it.
- `scripts/lib/wrappers.py` takes `timeout`, `sudo -u x`, `env`, `nice` and shell words such as `do` off a command before any guard rule looks at it. Before this, `timeout 60 git push origin master` passed the guard.
- The line for the user is the `systemMessage` of the hook.
- `scripts/run-tests.py` runs the tests in parallel and stops them with their child processes.

Rejected: settings alone, because they cannot stop a background command. A watchdog program, because it is one more thing to maintain.

## Tasks

- [x] Check in the guard, with tests
- [x] Setting that keeps the chat free
- [x] `run-tests.py`
- [x] `timeout-minutes` in each CI job of ai-coding
- [ ] `timeout-minutes` in `ai-docs.yml` and `linters.yml` of rigpl-erpnext, in a pull request there

## Open Questions

- A loop in the shell (`while ...; do sleep 5; done`) is not found. It moves to the background after 60 seconds.
- The PowerShell tool is not checked.
- `xargs pytest` is not found.
