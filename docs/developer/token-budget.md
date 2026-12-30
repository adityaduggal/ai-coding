# Token budget

Always-on tokens load into every session before any work starts. The budget
is **5,000 tokens**, measured with `scripts/token-report.py`.

```sh
python3 scripts/token-report.py <repo root>               # full: repo + user setup
python3 scripts/token-report.py . --repo-only --max 5000  # CI gate
```

The report counts agent files, skill descriptions, the agents in `~/.claude/agents/` and enabled plugins. It
does not count MCP tool lists, the system prompt or SessionStart hook output.
Use `/context` in a session to see those.

A skill description counts in every session. To write a skill, see
"Write a skill" in [`rules/reuse-first.md`](../../rules/reuse-first.md). The
report flags a description over 1024 characters.

## Baseline (2026-12-10)

| Component | ai-coding | rigpl_erpnext | rohit_common |
|---|---|---|---|
| plugin seo-aeo-geo-ultimate | 2,441 | 2,441 | 2,441 |
| plugin caveman | 1,230 | 1,230 | 1,230 |
| plugin superpowers | 664 | 664 | 664 |
| user + project skills | 535 | 604 | 583 |
| agent files | 194 | 616 | 1,287 |
| **Total** | **5,064** | **5,555** | **6,205** |

All three repos are over the budget. The SEO plugin is 2,441 tokens in every
session, but only rigpl website work uses it (#46).

## rtk (Bash output filter)

`rtk gain` on 2026-12-10: 5,626 commands, 444.5K tokens saved (21.9%).
Most savings come from `read` (571.8K) and `grep` (322.0K). `bench`, `git log`
and pytest are not in the top 10.

Findings for #47 (2026-12-10):

- No new rtk filter is needed now. Piped `bench --site <site> mariadb` and
  `mysql -e` output is already tab-separated, with no table borders, when the
  output is not a terminal.
- The hook rewrites every tested form: `git status`, `git -C <path> status`,
  `cd <path> && git status`, `git status | head`, `grep -n`, `cat -n`, `gh issue`.
- `rtk discover` reports "missed" commands, but a session transcript keeps the
  command before the hook rewrites it. Use `rtk gain` as the measure of real
  savings, and `rtk discover` only to find commands that rtk does not support.

Measure again each month:

```sh
rtk gain | head -10
rtk discover --all --since 30 | sed -n '/UNHANDLED/,$p'
```

Add a filter in `~/.config/rtk/filters.toml` only for an unhandled command with
noisy output, and give it inline tests.

## History

Add one row for each change that moves the numbers.

| Date | Change | ai-coding | rigpl_erpnext | rohit_common |
|---|---|---|---|---|
| 2026-12-10 | Baseline | 5,064 | 5,555 | 6,205 |
| 2026-12-10 | SEO plugin off globally (#46) | 2,623 | 3,114 | 3,764 |
| 2026-12-10 | Frappe skills load by layer, not globally (#44) | 2,357 | 3,114 | 3,764 |

## Plugins that load on demand

A plugin that only one workflow uses is off in `~/.claude/settings.json`.
Turn it on only in the worktree that does that work. A session that starts in
a worktree reads that worktree's `.claude/settings.local.json`.

| Plugin | Used by | Turn on in |
|---|---|---|
| `seo-aeo-geo-ultimate` | rigpl website and SEO work (rigpl-erpnext#93) | the website worktree |

To turn it on, add this to `<worktree>/.claude/settings.local.json`, then start a new session there:

```json
{ "enabledPlugins": { "seo-aeo-geo-ultimate@anthropic-plugin-directory": true } }
```

## Bash reads and reply size (#105)

`scripts/deny-bash-reads.py` (a PreToolUse hook, before `rtk hook claude`) denies
Bash calls that only read, search or list files. Use Read, Grep and Glob instead.
`rtk bypass <command>` is the escape hatch. Measure with:

```sh
python3 scripts/bash-read-audit.py
```

| Date | Sessions | Pure Bash read calls | Tokens | Other Bash calls | Tokens | Read tool | Reply text tokens |
|---|---|---|---|---|---|---|---|
| 2026-12-11 (before the hook) | 184 | 355 | 451,506 | 4,868 | 2,957,515 | 367 / 442,611 | 423,959 |

The audit counts a call as a read only when every segment is a reader, so it is
stricter than the first estimate in #105 (1.2M tokens). Pipes and mixed chains
count as "other".

Open (#105):

- Rerun the audit two weeks after the hook is live and add a row.
- Caveman: all recorded sessions ran with it on, so there is no baseline. Record
  sessions with it off, compare reply tokens per session with its 1,230 always-on
  tokens, and add the result here.

## Web searches and agent calls for each model (#109, #112)

Web search belongs on Haiku: the guard blocks it on other models. The script
also shows the effort, the first prompt and the largest prompt of each agent. Measure with:

```sh
python3 scripts/model-usage.py --days 14
```

To add the sessions of the Windows host, name both folders: `~/.claude/projects` and
`/mnt/c/Users/<name>/.claude/projects`.

Baseline, 2026-12-17 to 2026-12-30, before the guard rule. Web searches on the main model:

| Where | Opus | Sonnet | Total |
|---|---|---|---|
| WSL: ai-coding | 6 | 1 | 7 |
| WSL: rigpl-erpnext | 13 | 0 | 13 |
| WSL: rohit-common | 0 | 1 | 1 |
| **WSL total** | **19** | **2** | **21** |
| Windows: ai-coding | 2 | 0 | 2 |
| Windows: haos-control | 0 | 0 | 0 |
| **Both machines** | **21** | **2** | **23** |

In the same days Haiku subagents on WSL made 18 web searches and 53 page fetches.
