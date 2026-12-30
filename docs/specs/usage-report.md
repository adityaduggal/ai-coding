---
title: Token use by model and agent
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

Know what each model and agent uses, and slow down before the plan limits stop the work. Issue #112.

## Design

- `scripts/model-usage.py` adds the tokens of each message, by agent type and model.
- `scripts/statusline.py` shows `rate_limits.five_hour` and `rate_limits.seven_day` from the
  [status line input](https://code.claude.com/docs/en/statusline).
- Limit rules: `rules/token-savings.md`. They are text only, no hook.

Reuse: [ccusage](https://github.com/ryoppippi/ccusage) (MIT, 20,103 stars, v20.1.7) reports
tokens by model, but its pages show no report by agent type. `model-usage.py` already reads the
agent transcripts, so the gap is one table. `nateherkai/token-dashboard` (807 stars) is a
dashboard, with its last push on 2026-04-20.

## Tasks

- [x] Search for an existing tool
- [x] Tokens by model and agent
- [x] One-week baseline in `docs/developer/token-budget.md`
- [x] Plan limits in the status line
- [x] Limit rules
