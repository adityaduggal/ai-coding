# Guardrails

`scripts/guard.py` checks each agent command and file edit before it runs.
The rules turn the "never do this" lines in `AGENTS.md` into checks.

## Rules by layer

The rules are in `standards/guardrails.json`, grouped by layer. A repo gets
the rules of its layers (`docs/developer/layers.md`): every repo gets
`global`, a Frappe app also gets `frappe-app`.

| Layer | Rule | Action |
|---|---|---|
| global | push to `master`, `main` or `version-N`, also a bare `git push` on one | deny |
| global | `git worktree remove` when `worktree-check.py` fails | deny |
| global | `rm -r` outside a temp dir | deny |
| global | PAN, Aadhaar or bank account number in a `gh` post, `gh api` call or commit message | deny |
| global | start a branch (`checkout -b`, `switch -c`, `worktree add`, `branch <name>`) while `branch-check.py` finds an old branch | deny |

The guard keeps only the rules that need more than a command pattern: the
current branch, a check script, a path or a scan. Plain "never run X" rules are
Claude Code permissions in `standards/claude-settings.json` (force-push,
`git worktree remove --force`, `reset --hard`, `branch -D`, `gh pr merge`, the
`bench` commands the user runs, and edits in `apps/frappe` and `apps/erpnext`).
`tests/test_settings_permissions.py` checks them. See `docs/specs/permissions-over-guard.md`.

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

## Personal ID scan

`scripts/pii-scan.py` finds PAN, Aadhaar (with its checksum) and bank account
numbers (only next to a word such as "account"). The patterns are in
`standards/pii.json`. The output names the pattern and the line, never the number.

- The guard runs it on `gh` posts, `gh api` calls, commit messages and `--body-file` files.
- pre-commit runs it on staged files. Add this to an app's `.pre-commit-config.yaml`:

```yaml
- repo: https://github.com/adityaduggal/ai-coding
  rev: <pinned commit sha>
  hooks:
    - id: pii-scan
```

A line with `pii-scan: ignore` is skipped. Use it only for test data. Test
data never holds a real-looking ID: the tests build them at runtime.

Secrets (keys, tokens, passwords) are found by gitleaks, which goes into the
pre-commit base with #15.

## Add a rule

1. Add it to the right layer in `standards/guardrails.json`, with `tests`:
   `deny` or `ask` cases that must match, and `allow` cases that must not.
   A rule with a `check` uses `match` cases.
2. Run `python3 scripts/guard.py --test`. CI runs it through the unit tests.

## Security CI

`.github/workflows/security.yml` runs the security jobs that the repo's
layers turn on. The map is in `standards/security-ci.json`.

| Job | Layer | What it does |
|---|---|---|
| `pii-scan` | global | scans the changed files for personal ID numbers |
| `gitleaks` | global | scans the git history for secrets |
| `pip-audit` | global | audits the pinned (`==`) lines of `requirements.txt` |
| `semgrep-frappe` | frappe-app | `frappe/semgrep-rules`, as in frappe version-16 CI, on pull requests |

A first `plan` job runs `python3 scripts/lib/layers.py . --jobs` and the
other jobs read its output. CI checks out a detached HEAD, so the version
layer also comes from `GITHUB_BASE_REF` or `GITHUB_REF_NAME`.

An app calls the workflow at a pinned commit:

```yaml
jobs:
  security:
    uses: adityaduggal/ai-coding/.github/workflows/security.yml@<commit sha>
    with:
      ai_coding_ref: <the same commit sha>
```

To add a job, add it to `standards/security-ci.json` and `security.yml`.
