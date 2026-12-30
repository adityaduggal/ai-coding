# Claude Code settings

Claude Code reads settings from three files. A later file wins:

1. `~/.claude/settings.json`: user settings, for every repo
2. `<repo>/.claude/settings.json`: project settings, committed
3. `<repo>/.claude/settings.local.json`: local settings, gitignored

`standards/claude-settings.json` holds the common settings, by layer
(`docs/developer/layers.md`). `scripts/sync-settings.py` writes them.

## What goes where

| Level | File | Keys |
|---|---|---|
| Personal | user settings, not managed | theme, effortLevel, editorMode, notifications, plugins, marketplaces, autoMemoryEnabled, defaultMode, skillOverrides |
| Common, global layer | user settings, managed | `model` `opusplan` (Opus in plan mode, Sonnet after approval; read at session start, so run `/model opusplan` in an open session), session-start repo sync and agents (`scripts/sync-agents.py` writes `standards/agents.yml` to `~/.claude/agents/`), `verbose` off (it prints every tool and agent result, so a drift between Windows and WSL costs tokens), guard and rtk hooks (matchers cover the `Bash` and `PowerShell` tools), the `Stop` hook `scripts/worktree-exit-check.py`, the `UserPromptSubmit` hook `scripts/session-check.py --prompt` (asks for `ExitWorktree` after `/clear` only in a worktree), the `Stop`, `PermissionRequest` and `UserPromptSubmit` hook `scripts/wait-alert.py` ([`loop.md`](loop.md#telegram-alerts)), status line, auto-compact threshold, deny rules for force-push and force worktree removal and `gh pr ready`, ask rules for `reset --hard`, `branch -D` and `gh pr merge`, each deny and ask rule also as `PowerShell(...)` (a `Bash(` rule does not match that tool, the main shell on Windows), `worktree.baseRef` |
| Common, type layer | project settings, managed | permissions for the repo type, see below; the env check hook for a frappe-app, a home-assistant and a tooling (ai-coding) repo (`docs/developer/env-check.md`) |
| Machine | local settings | absolute paths such as `Read(//home/u/v12/**)`, and approvals for one task. Prune them often. |

Do not put a site name, a user name or an absolute path in a managed layer.
Commands use `$HOME`, which the shell expands.

## frappe-app permissions

| List | Commands | Why |
|---|---|---|
| allow | read-only git and gh commands, `git add`, `git commit` (also `git -C <path> commit`), `gh issue create`, `gh issue comment`, `bench version`, `bench --site * list-apps` | No prompt. The agent asks in chat before a commit or a new issue, and the guard still checks the protected branch and personal data. |
| ask | `git push`, `gh pr create`, `bench --site * console`, `mariadb`, `execute` | They publish code or can write to the database. |
| deny | `bench` `migrate`, `run-tests`, `backup`, `reinstall`, `restore`, `partial-restore`, `drop-site`, `update`, `setup requirements`, and `--force`; edits in `apps/frappe` and `apps/erpnext` | The user runs them. Core code is never edited. |

Claude Code fires a deny or ask rule when any subcommand of a compound
command matches, so `cd x && bench migrate` is denied too. A pattern matches
the command as written: a script that runs `bench migrate` inside Python is
not caught. `tests/test_settings_permissions.py` checks the patterns against
sample commands. The guard (`docs/developer/guardrails.md`) keeps only the
rules that a pattern cannot express.

## Sync

```sh
python3 scripts/sync-settings.py --global --check   # show what would change
python3 scripts/sync-settings.py --global           # write ~/.claude/settings.json
python3 scripts/sync-settings.py <repo>             # write <repo>/.claude/settings.json
```

The session hook (`scripts/sync-repos.py`) runs this sync by itself. The
`retired` block in `claude-settings.json` lists, per layer, the items that the
sync removes from a target. Add a rule there when you delete or move it.

The script changes only the managed keys and keeps the rest. It writes a
`.bak` copy before the first change, unless git tracks the file. A hook entry with the same commands
is replaced, and the managed hooks run first, so the guard sees each
command before rtk.

The hooks and the status line run from `~/ai-coding` on `master`. After a
merge, pull `~/ai-coding` to update them.

## Agent lines and the cost rule

`scripts/agent-line.py` prints the model and effort of each agent at its start, and the
tokens at its end. The guard asks before an expensive model writes into a repo or starts a
dearer agent ([`agent-cost.md`](../specs/agent-cost.md)).

## Status line

`scripts/statusline.py` shows the repo, the branch, the model, the effort,
the context use, the use of the plan limits
(`5h 23% week 86%`, [`token-savings.md`](../../rules/token-savings.md)), and the agents of the last 10 minutes with their tokens ([`agents.md`](agents.md)):

```
ai-coding (master) | Opus 5.5 | effort:medium | ctx 42% 85k/200k
```

The context part is green, then yellow from 15 points before the
auto-compact threshold, then red from the threshold. From yellow on, it says
what to do. It reads the git state of the session's directory:

| Git state | Advice | Why |
|---|---|---|
| Clean, every commit on a remote | `-> /clear (work saved)` | The task is at a boundary. A fresh context costs less than a summary. |
| Uncommitted or unpushed work | `-> /compact (work open)` | The task is still open. Keep a summary, or commit and push, then `/clear`. |
| Not a git repo | `-> /compact (work open)` | No state to check. |

```
rigpl_erpnext (fix/12-x) | Opus 5.5 | effort:medium | ctx 52% 104k/200k -> /compact (work open)
```

It uses only Python, so it does not need `jq`.

## Auto-compact

The global layer sets `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` to 60. Claude Code
then compacts at 60% of the context window, not at the default of about 83%.

- The override can only lower the threshold. A value above about 83% is ignored.
- 60% is a safety net. The main habit is manual: run `/compact` when a
  task is done, and `/clear` before an unrelated task.
- A low value such as 35% is not recommended. Each compaction is lossy
  (exact code, errors and decisions become a summary). It also costs a
  summary call over the whole context and drops the prompt cache. At 35%
  of 200k, a long task compacts every few steps.
- Known bugs (anthropics/claude-code #63186, #70477): the value in the
  settings `env` block can be ignored, and remote or background sessions
  can ignore it. To be sure, also export it in `~/.bashrc`:
  `export CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=60`.
