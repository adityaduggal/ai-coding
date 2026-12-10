# Token budget

Always-on tokens load into every session before any work starts. The budget
is **5,000 tokens**, measured with `scripts/token-report.py`.

```sh
python3 scripts/token-report.py <repo root>               # full: repo + user setup
python3 scripts/token-report.py . --repo-only --max 5000  # CI gate
```

The report counts agent files, skill descriptions and enabled plugins. It
does not count MCP tool lists, the system prompt or SessionStart hook output.
Use `/context` in a session to see those.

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
and pytest are not in the top 10 (#47).

## History

Add one row for each change that moves the numbers.

| Date | Change | ai-coding | rigpl_erpnext | rohit_common |
|---|---|---|---|---|
| 2026-12-10 | Baseline | 5,064 | 5,555 | 6,205 |
| 2026-12-10 | SEO plugin off globally (#46) | 2,623 | 3,114 | 3,764 |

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
