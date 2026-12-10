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
| Personal | user settings, not managed | theme, model, effortLevel, editorMode, notifications, plugins, marketplaces, autoMemoryEnabled, defaultMode, skillOverrides |
| Common, global layer | user settings, managed | guard and rtk hooks, status line, deny rules for force-push and force worktree removal, `worktree.baseRef` |
| Common, type layer | project settings, managed | permissions for the repo type, see below |
| Machine | local settings | absolute paths such as `Read(//home/u/v12/**)`, and approvals for one task. Prune them often. |

Do not put a site name, a user name or an absolute path in a managed layer.
Commands use `$HOME`, which the shell expands.

## frappe-app permissions

| List | Commands | Why |
|---|---|---|
| allow | read-only git and gh commands, `git add`, `bench version`, `bench --site * list-apps` | They change nothing that is shared. |
| ask | `git commit`, `git push`, `gh issue create`, `gh issue comment`, `gh pr create`, `bench --site * console`, `mariadb`, `execute` | The apps' rules say ask before each commit. The rest publish text or can write to the database. |
| deny | `migrate`, `run-tests`, `backup`, `reinstall`, `restore`, `drop-site`, `update` | The user runs them. |

Every deny rule is also a guard rule (`standards/guardrails.json`). A test
fails if the two lists drift apart. The guard is the main check: it also
sees `cd x && bench migrate`, which a permission pattern does not match.

## Sync

```sh
python3 scripts/sync-settings.py --global --check   # show what would change
python3 scripts/sync-settings.py --global           # write ~/.claude/settings.json
python3 scripts/sync-settings.py <repo>             # write <repo>/.claude/settings.json
```

The script changes only the managed keys and keeps the rest. It writes a
`.bak` copy before the first change. A hook entry with the same commands
is replaced, and the managed hooks run first, so the guard sees each
command before rtk.

The hooks and the status line run from `~/ai-coding` on `master`. After a
merge, pull `~/ai-coding` to update them.

## Status line

`scripts/statusline.py` shows the repo, the branch, the model, the effort
and the context use:

```
ai-coding (master) | Opus 5.5 | effort:medium | ctx 42% 85k/200k
```

The context part is green below 50% and yellow below 80%. From 80% it is
red and says `/compact`. It uses only Python, so it does not need `jq`.
