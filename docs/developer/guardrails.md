# Guardrails

`scripts/guard.py` checks each agent command and file edit before it runs.
The rules turn the "never do this" lines in `AGENTS.md` into checks.

## Rules by layer

The rules are in `standards/guardrails.json`, grouped by layer. A repo gets
the rules of its layers (`docs/developer/layers.md`): every repo gets
`global`, a Frappe app also gets `frappe-app`.

| Layer | Rule | Action |
|---|---|---|
| global | force-push | deny |
| global | push to `master`, `main` or `version-N`, also a bare `git push` on one | deny |
| global | `git worktree remove --force` | deny |
| global | `git worktree remove` when `worktree-check.py` fails | deny |
| global | `rm -r` outside a temp dir | deny |
| global | `git reset --hard`, `git branch -D`, `gh pr merge` | ask |
| frappe-app | `bench migrate`, `backup`, `run-tests`, `drop-site`, `reinstall`, `restore`, `update` | deny |
| frappe-app | `bench ... --force` | deny |
| frappe-app | edit a file in `apps/frappe` or `apps/erpnext` | deny |

## How a command is checked

1. The command is split into shell segments at `&&`, `||`, `;`, `|` and
   newlines. Quoted text stays in one token, so an issue body that names
   `bench migrate` does not match. Heredoc bodies are skipped.
2. Leading `VAR=value`, `sudo`, `env`, `rtk`, `rtk bypass`, `command`, `time`
   and `nohup` are dropped. The string of `bash -c` is checked too.
3. Each rule's `match` regex is tested from the start of each segment. A
   rule can also need a branch (`when_branch`) or a named check (`check`).
4. `deny` beats `ask`. The agent sees the rule id and its message.

A guardrail is not a sandbox. A script that runs `bench migrate` inside
Python is not caught. The rules stop mistakes, not attacks.

If `guard.py` itself fails, it allows the action and prints the error. A bug
in the guard must not lock the agent out.

## Use it

Claude Code, in `~/.claude/settings.json` (Claude Code runs hooks for the
same tool in parallel, so the guard sees the command before rtk rewrites it):

```json
{"matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit",
 "hooks": [{"type": "command", "command": "python3 ~/ai-coding/scripts/guard.py"}]}
```

Other agent tools call the CLI and read the exit code (0 allow, 1 ask, 2 deny):

```sh
python3 scripts/guard.py --check "bench --site s migrate" --cwd ~/v12/apps/rigpl_erpnext
python3 scripts/guard.py --check-edit ~/v12/apps/frappe/frappe/__init__.py --cwd ~/v12/apps/rigpl_erpnext
```

## Add a rule

1. Add it to the right layer in `standards/guardrails.json`, with `tests`:
   `deny` or `ask` cases that must match, and `allow` cases that must not.
   A rule with a `check` uses `match` cases.
2. Run `python3 scripts/guard.py --test`. CI runs it through the unit tests.
