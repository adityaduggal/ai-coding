---
title: Web lookup agent on Haiku
status: in-progress
created: 2026-12-30
updated: 2026-12-30
---

## Why

Web searches ran on the lead model, which uses far more of the Pro limits than Haiku. In the 14 days up to 2026-12-30, 21 searches on WSL ran on the main model, 19 of them on Opus. This is the first part of issue #109 (epic #107). The other agents are in [`agent-set.md`](agent-set.md).

Hook input, tested on 2026-12-30 with headless sessions:

| Caller | `model` | `agent_type` |
|---|---|---|
| Main session on Sonnet | `claude-sonnet-5-6` | absent |
| Haiku subagent of that session | `claude-haiku-5-5` | name of the agent |

So `model` is the model of the caller, and the guard needs no other field.

Existing tools for the count:

| Tool | Decision |
|---|---|
| ccusage | Rejected: its guide describes tokens and cost, not tool calls |
| cc-transcript | Rejected: counts calls for each tool, but its page shows no split by model. Noncommercial licence |
| `scripts/bash-read-audit.py` | Not extended: it measures the size of Bash reads, not calls for each model |

## Design

- `standards/agents.yml` holds the agents as data. `scripts/sync-agents.py` writes them to `~/.claude/agents/`. The model comes from the tier in `standards/models.yml`.
- `web-lookup`: tier small, effort low, only WebSearch and WebFetch, 15 turns, no `CLAUDE.md`.
- Guard rule `web-on-haiku` in `standards/guardrails.json`: deny WebSearch and WebFetch when `model` does not match `haiku`. The built-in `web-fetch` agent runs on Haiku, so it still works. Without a `model` field the call is allowed.
- The rule also blocks Sonnet and Opus subagents, such as those of a research skill that searches by itself.
- `scripts/model-usage.py` counts web searches, page fetches and agent calls for each model. Failed and denied calls are counted apart. Baseline: `docs/developer/token-budget.md`.

## Tasks

- [x] Test the hook input in the main session and in a subagent
- [x] `standards/agents.yml` and `sync-agents.py`, with tests
- [x] Guard rule and hook matcher, with tests
- [x] `scripts/model-usage.py`, with tests, and the baseline
- [ ] After the merge: `python3 scripts/sync-settings.py`, then a new session

## Open Questions

- Compare models on one job, such as reading a PDF, also with open models. Candidate: promptfoo. Its docs list Claude, Ollama and OpenRouter providers, PDF input for Claude, and a login with a Claude Code plan. Not tested, and not part of this issue.
