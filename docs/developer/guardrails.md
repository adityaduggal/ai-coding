# Guardrails

`scripts/guard.py` checks each agent command and file edit before it runs.
The rules turn the "never do this" lines in `AGENTS.md` into checks.

## Rules by layer

The rules are in `standards/guardrails.json`, grouped by layer. A repo gets
the rules of its layers (`docs/developer/layers.md`): every repo gets
`global`, a Frappe app also gets `frappe-app`, and ai-coding itself gets `tooling`.

| Layer | Rule | Action |
|---|---|---|
| global | `git commit` or `git merge` on a protected branch | deny |
| global | `gh pr create` without `--draft` | deny |
| global | `gh pr ready` (the user marks PRs ready) | deny |
| global | add the label `approved` with `gh` or `curl`, or a label the guard cannot read (`owner-approves`, `docs/developer/loop.md`) | deny |
| global | `gh pr create` (shows the follow-up question) | ask |
| global | push to `master`, `main` or `version-N`, also a bare `git push` on one | deny |
| global | `git worktree remove` when `worktree-check.py` fails | deny |
| global | `rm -r` anywhere, also in a temp dir | deny |
| global | new work after a merge, before `/clear` (`scripts/lib/cleargate.py`) | deny |
| global | long command without `timeout` (`rules/time-limits.md`) | deny |
| global | PAN, Aadhaar or bank account number in a `gh` post, `gh api` call or commit message | deny |
| global | start a branch (`checkout -b`, `switch -c`, `worktree add`, `branch <name>`) while `branch-check.py` finds an old branch | deny |
| global | create a new `SKILL.md` | ask |
| global | edit a `SKILL.md`, once per session (`skill-guidelines`) | ask |
| global | `bench run-tests` without `--skip-before-tests` (it deletes data), and `bench migrate`, `backup`, `reinstall`, `restore`, `drop-site`, `update` | deny |
| global | WebSearch or WebFetch when the calling model is not Haiku (`web-on-haiku`, `docs/specs/web-lookup-agent.md`) | deny |
| global | a command or `.env` edit that sets `AI_CODING_SKIP` (only the user sets it) | deny |
| tooling | edit a file in ai-coding while `check-env.py` fails (wrong branch or manifest) | deny |
| frappe-app | edit a file in the repo while `check-env.py` fails (`.env` and `.env.example` stay editable) | deny |
| frappe-app | edit a file when no linter covers its type (`standards/linters.json`). Linter config files (`.eslintrc`, `.eslintrc.json`, `.prettierrc`, `eslint.config.*`) are exempt | deny |
| frappe-app, tooling, home-assistant | edit a file while the Claude settings of the repo are out of date (`sync-drift`). The setup files stay editable | deny |

The guard keeps only the rules that need more than a command pattern: the
current branch, a check script, a path or a scan. Plain "never run X" rules are
Claude Code permissions in `standards/claude-settings.json` (force-push,
`git worktree remove --force`, `reset --hard`, `branch -D`, `gh pr merge`, the
`bench` commands the user runs, and edits in `apps/frappe` and `apps/erpnext`).
`tests/test_settings_permissions.py` checks them. See `docs/specs/permissions-over-guard.md`.

## Sync gate and skip

The `sync-drift` rule runs `sync-settings.py --check`. The deny message holds the
sync command and the line that skips the step. Skill links are not gated: a new
worktree has none until `sync-skills.py` runs. The user can skip a step for a set
time (`docs/developer/env-check.md`).

## How a command is checked

1. The command is split into shell segments at `&&`, `||`, `;`, `|` and
   newlines. Quoted text stays in one token, so an issue body that names
   `bench migrate` does not match. Heredoc bodies are skipped.
2. Leading `VAR=value`, `sudo`, `env`, `rtk`, `rtk bypass`, `command`, `time`
   and `nohup` are dropped. The string of `bash -c` is checked too.
3. Each rule's `match` regex is tested from the start of each segment. A
   rule can also need a branch (`when_branch`) or a named check (`check`).
4. `deny` beats `ask`. The agent sees the rule id and its message.
5. A rule with `once_per_session` asks once for each hook `session_id`. The
   marker is in `<temp dir>/ai-coding-guard/`. The ask counts even when the user
   rejects it. `--check-edit` has no session, so it always reports the rule.

The guard finds the repo, its layers and its branch from the target, not from
the session folder. An edit uses the folder of the edited file. A command uses
the folder of a leading `cd` and of `git -C <dir>`. A file outside every repo
gets only the `global` layer.

A Bash command that writes a file inside a repo (`>`, `>>`, `sed -i`, `tee`)
gets the env check and the linter check of that repo, like an edit does. It
cannot catch every write (`cp`, `mv`, a script). The commit hook
is the backstop (#123).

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

## Secrets and personal IDs

gitleaks does both. `.gitleaks.toml` extends the default secret rules and adds
PAN, Aadhaar, IFSC and bank account rules (`docs/specs/gitleaks-pii.md`). Output
names the rule and the line, never the number (`--redact`).

- **Install** gitleaks once: `brew install gitleaks`, or the release binary from
  <https://github.com/gitleaks/gitleaks/releases>.
- **Guard:** it pipes `gh` posts, `gh api` calls, commit messages and
  `--body-file` files into `gitleaks stdin`. Without the binary this check does
  not fire; pre-commit and CI still catch the number.
- **pre-commit:** this repo has the gitleaks hook in `.pre-commit-config.yaml`.
  An app copies `.gitleaks.toml` and adds the same hook:

```yaml
- repo: https://github.com/gitleaks/gitleaks
  rev: v8.30.1
  hooks:
    - id: gitleaks
```

- **False positive:** add the comment `gitleaks:allow` on the line. For a finding
  in old history, add its fingerprint to `.gitleaksignore`. Use both only for
  test data. Tests build ID-like text at runtime, so no ID is committed.
- **Aadhaar:** gitleaks has no check-digit step, so a bare 12-digit number with
  no keyword and no `NNNN NNNN NNNN` grouping is not found.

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
| `gitleaks` | global | scans the git history for secrets and personal IDs, with `.gitleaks.toml` |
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
