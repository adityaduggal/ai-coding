---
title: Claude Code permissions instead of guard rules
status: in-progress
created: 2026-12-10
updated: 2026-12-10
---

## Why

`standards/guardrails.json` and `standards/claude-settings.json` both hold
deny rules. Some rules exist twice, for example force-push and `bench migrate`.
Claude Code already enforces `permissions.deny` and `permissions.ask`, and
`sync-settings.py` already writes them. Two places to edit means rules drift.

Claude Code matches a rule as a glob on the command text. `*` may sit at the
start, middle or end. A deny or ask rule fires when any subcommand of a
compound command matches, also inside a subshell
(<https://code.claude.com/docs/en/permissions>). So a plain "never run X"
rule needs no script.

## Design

Move these rules from `guardrails.json` to `permissions` in
`claude-settings.json`:

| Rule | Layer | Action |
|---|---|---|
| force-push (`--force`, `--force-with-lease`, `-f`) | global | deny |
| `git worktree remove --force` / `-f` | global | deny |
| `git reset --hard`, `git branch -D`, `gh pr merge` | global | ask |
| `bench` commands the user runs, and `bench --force` | frappe-app | deny |
| edit in `apps/frappe` or `apps/erpnext` | frappe-app | deny (`Edit(...)`) |

Keep these in `guard.py`, because a glob cannot express them:

- push to a protected branch, and a bare `git push` while on one (needs the branch)
- `git worktree remove` when `worktree-check.py` fails (needs a check)
- `rm -r` outside a temp dir (needs the path)
- personal ID numbers in a post (needs a scan)
- a new branch while old ones are unfinished (needs `branch-check.py`)

### Tests

Each moved rule had inline tests in `guardrails.json`. They move to
`tests/test_settings_permissions.py`, which turns every `permissions` rule into
a regex with the documented glob rules and checks the same commands. A rule
that stops matching its case fails the test.

### Limits

- A deny rule matches the command as written. A script that runs
  `bench migrate` inside Python is not caught, and the same was true of the guard.
- `guard.py --check` stays for agent tools that are not Claude Code. For those
  tools the moved rules are no longer enforced by this repo. Add them to that
  tool's own permission file when it is used.
- `sync-settings.py` only adds missing list items. The narrower old rules stay
  in `~/.claude/settings.json` next to the new ones. They do no harm.

## Tasks

- [x] Add the rules to `standards/claude-settings.json`
- [x] Remove them from `standards/guardrails.json` and their guard tests
- [x] `tests/test_settings_permissions.py`
- [x] Update `docs/developer/guardrails.md` and `docs/developer/settings.md`
- [ ] Run `sync-settings.py --global` and `sync-settings.py <app>` (user, writes `~/.claude`)

## Open Questions

- Non-Claude agent tools lose the moved rules (see Limits). Decide if that
  matters when a second tool is used.
