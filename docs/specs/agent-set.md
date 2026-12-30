---
title: The agent set after web-lookup (#109)
status: done
created: 2026-12-30
updated: 2026-12-30
---

Issue #109, epic #107. First part, done: [`web-lookup-agent.md`](web-lookup-agent.md).

Items marked **(call)** are the designer's choice.

## Why

The small model does almost no work today. Measured on WSL, 2026-12-17 to 2026-12-30:

| Finding | Number |
|---|---|
| Calls of `ai-large`, `ai-mid`, `ai-small` | 10, 21, 4 |
| `ai-small` calls that were not web research | 0. Each `small` workflow step ran on the lead model |
| Largest prompt of the shortest `ai-mid` runs (3 turns) | about 37,000 tokens |
| Largest prompt of `web-lookup`, 2 runs | 5,600 and 6,500 tokens |
| Tool results in the lead sessions | about 2.1 million tokens. Python files 18%, Markdown files 8% |

A tier subagent gets every tool, the MCP and skill lists and `CLAUDE.md`. `web-lookup` gets two tools and no `CLAUDE.md`. So a short tool list matters as much as the model.

Token numbers of tool results are characters / 4. Images and PDFs count too high that way, so they are left out.

### Goals

- Each kind of work has one agent with a model, an effort, a tool list and a turn limit.
- Haiku takes the work that has a clear answer: find, read, extract, run a script, apply an exact edit.
- The lead keeps short summaries, not raw output.

### Non-goals

- The `agent` field in `workflows.yml` and the start rules: #111. The map below is the input for it.
- Parallel agents: #113. Other AI tools: #115.

## Approaches

| Approach | Trade-off | Result |
|---|---|---|
| The seven agents of the epic, unchanged | `researcher` on Sonnet cannot work: the guard rule `web-on-haiku` denies its searches. `chores` mixes reading and writing. No small agent edits files | Rejected |
| One agent for each workflow step | Clear names. About 20 descriptions load in every session, and most agents differ only in the prompt | Rejected |
| **One agent for each kind of tool access** | Nine agents. The task prompt gives the rest | **Recommended** |

## Design

### The agents

| Agent | Work | Tier | Effort | Tools | Turns | `CLAUDE.md` |
|---|---|---|---|---|---|---|
| `web-lookup` (done) | Web facts, versions, doc pages | small | low | WebSearch, WebFetch | 15 | no |
| `Explore` | Find code and files, return `path:line` | small | low | Read, Grep, Glob, Bash | 20 | no |
| `digest` (new) | Read one large source and answer questions about it | small | low | Read, Grep, Glob, Bash | 12 | no |
| `chores` | Run named scripts, draft commit, issue and PR text | small | low | Read, Grep, Glob, Bash | 15 | no |
| `patcher` (new) | Apply an edit that the prompt describes exactly | small | low | Read, Edit, Write, Grep, Glob, Bash | 25 | no |
| `writer` (new) | Update docs from a diff or from facts | small | medium | Read, Edit, Write, Grep, Glob, Bash | 25 | no |
| `builder` | Code, tests, new doc pages, bug search and fixes | mid | medium | Read, Edit, Write, Grep, Glob, Bash, Skill | 60 | yes |
| `thinker` | Specs, plans, upgrades, a bug that `builder` failed to fix twice | large | high | Read, Edit, Write, Grep, Glob, Bash, Skill | 60 | yes |
| `reviewer` | Review of a diff or a spec | large | medium | Read, Grep, Glob, Bash, Skill | 40 | yes |

- The turn limits **(call)** come from past runs: `ai-mid` used 3 to 81 turns, `ai-large` 7 to 85. At the limit Claude Code marks the answer as partial, and the lead can resume the agent.
- `Explore` replaces the built-in agent of that name, which follows the session model.
- `thinker` edits files because it writes the spec.
- No agent starts other agents.

### Scope of the small agents

| Work | Agent | Not covered in #109 before |
|---|---|---|
| Where is X defined, who calls Y, which files belong to a feature | `Explore` | |
| Failures in test output or a CI log | `digest` | CI log |
| What a long file, issue thread, PDF or JSON says about a question | `digest` | yes |
| List, count or compare: commits to backport, open issues, similar issues | `digest` | yes |
| Home Assistant state, inventory and backup list, tier T0 only | `digest`, with `rules/home-assistant.md` in the prompt | yes |
| Env check, commit summary, PR preview, after-merge script | `chores` | |
| Draft of commit, issue and PR text, and of the after-merge comments | `chores` | issue text |
| Rename, move of a text block, front matter, ticked tasks, links, version numbers | `patcher` | yes |
| The same small change in many files, from one example | `patcher` | yes |
| Outdated doc text after a change, a new section, a short page from given facts | `writer` | yes |

Limits of the small agents:

- They do not decide, design or judge quality. If the task needs that, they stop and say so.
- `patcher` changes no logic. A change that needs a new test goes to `builder`.
- `digest` and `chores` give the exact line or number for each statement, so the lead can check it.
- A short script with short output needs no agent. The lead runs it.

### Docs on the small tier

Trial on 2026-12-30: Haiku and Sonnet, both on effort medium, did the same two jobs for this branch, one run each. Every claim was checked against the code. Two jobs are a small sample.

| Job | Haiku | Sonnet |
|---|---|---|
| New page `agents.md` from 7 sources | No wrong command. Three needed steps missing, one wrong label | Complete. Used for the page |
| Find the text that the branch made wrong, 9 items | 6 of 9, nothing false, 2 weak extra items | 9 of 9 |
| API price | $0.01 and $0.03, up to $0.16 because one prompt reached 111,000 tokens | $0.34 each |

So Haiku writes true text but misses effects in other files. `writer` updates docs and gets the diff or the facts. `builder` writes a new page that explains several parts of the code. `reviewer` with `model: sonnet` checks a docs PR.

### Work that no agent covered

| Work | Tier | Now |
|---|---|---|
| Mechanical edits | small | `patcher` |
| Large files and logs | small | `digest` |
| Compare several web sources (`researcher`) | mid | Dropped. The lead sends exact questions to `web-lookup` and compares the answers |
| Investigate a bug | mid | `builder`, in a call of its own, before the fix |
| Resolve a cherry-pick conflict | mid | `builder` |
| Check docs against the code, a backport, or Home Assistant after a change | mid | `reviewer`, called with `model: sonnet` |
| Security review | large | `reviewer`, called with `effort: high` |
| Check a spec before the owner reads it | large | `reviewer` |
| Home Assistant change, suggestions, restore plan | large | `thinker` |
| Find the cause after two failed fixes | large | `thinker` finds the cause, `builder` makes the fix |
| Questions to the user, brainstorming, approvals | lead | No agent. A subagent cannot talk to the user. The lead asks, then gives the decisions to `thinker` |

The Agent tool accepts `model` and `effort` for one call, so the mid reviews and the security review need no agents of their own.

### Installed agents that look the same

| Agent | Model | Decision |
|---|---|---|
| `cavecrew-investigator` | Haiku, every tool | `Explore` does this with fewer tools. Do not use both |
| `cavecrew-reviewer` | Haiku, every tool | Not for the final review. `reviewer` does it |
| `cavecrew-builder` | None set, so it follows the session model | `patcher` does this on Haiku |
| superpowers | No agent files. Its skills start agents and choose the type | #111 names our agents |

The plugin files stay: an update writes them again. To hide the three from Claude, add `Agent(caveman:cavecrew-builder)` and the other two to `permissions.deny`. That is a separate decision of the owner.

### What the tool list cannot stop

`Explore`, `digest`, `chores` and `reviewer` have no edit tools, but Bash can still write files. The docs warn about this. They do not say that `tools` accepts a limit such as `Bash(git *)`, so we do not use one. The prompt says read-only, and the guard rules apply to subagents too. `Explore` needs Bash because some sessions have no Grep tool.

### Haiku and 100,000 tokens

Above 100,000 tokens in one prompt the Haiku price is 5 times higher. The turn limit does not guarantee this, because one Read can return 25,000 tokens. So:

- the prompts of `Explore`, `digest` and `writer` say to search first and to read at most 500 lines at a time
- `model-usage.py` shows the largest prompt of each agent, so we see when it happens

### Data

The entries and prompts are in [`standards/agents.yml`](../../standards/agents.yml). The model comes from `models.yml`.

### Changes in the scripts

- `sync-agents.py`: remove the tier template. Delete a file in the agents directory when it holds the line `Written by scripts/sync-agents.py` and is no longer in the data. This removes `ai-large.md`, `ai-mid.md` and `ai-small.md`. Never touch another file. `--check` also reports files to remove.
- The hint of `--hook` names the new agents by tier. Until #111 is done, this is the map: small `chores`, `digest`, `Explore` or `patcher`; mid `builder`; large `thinker` or `reviewer`.
- `guardrails.json` (message of `web-on-haiku`), `render-workflows.py` and `docs/developer/settings.md` name the old agents. Change them in the same PR, so that no text points to an agent that is gone.
- `model-usage.py`: for each agent, also the effort and the largest prompt. The transcripts hold both.
- `token-report.py`: count the descriptions in `~/.claude/agents/`. The total was 2,918 tokens on 2026-12-30, without them. The budget is 5,000.
- `sync-agents.py`: a warning in every mode when `CLAUDE_CODE_EFFORT_LEVEL` is set, because it wins over the effort of every agent. Not in `check-env.py`: a failed env check blocks every edit in every repo.
- `statusline.py`: name, model and effort of the agents of the last 10 minutes, at most 3. When you open an agent, Claude Code shows the model of the main session. This is a known bug ([#97473](https://github.com/anthropics/claude-code/issues/97473), open on 2026-12-30), and the setting `subagentStatusLine` was removed. The agents do run on their own model and effort: the transcripts show it.

### Map for #111

| Workflow step | Agent |
|---|---|
| `check-env`, `commit`, `after-merge` | Lead runs the script. `chores` when there is text to draft |
| `issue`, `pr` | `chores` drafts. The lead asks the user |
| `gather`, `select`, `read-state`, `inventory`, `backup-state`, `run-tests` | `Explore` for code, else `digest` |
| `implement`, `investigate`, `failing-test`, `fix`, `cherry-pick`, `write` | `builder`. `patcher` for a mechanical task, `writer` when `write` only updates a page |
| `docs`, `report` | `writer` |
| `change` (`ha-suggest`) | Lead, because the user approves each diff |
| `plan`, `propose`, `suggest` | Lead asks the questions, `thinker` writes |
| `review` in `feature`, `bugfix`, `upgrade` | `reviewer` |
| `review` in `docs` and `backport`, `verify` | `reviewer` with `model: sonnet` |

## Tasks

One PR. The owner merges it: `standards/*` and `scripts/sync-*` are in `standards/autonomous.json`. Write the failing test first in each task.

- [x] 1. `sync-agents.py` deletes its own files that are no longer in the data. Tests: an old generated file goes, `mine.md` stays, `--check` reports the old file and changes nothing
- [x] 2. `Explore`, `digest`, `chores` and `patcher` in `agents.yml`. Tests for every agent: known tier and effort, `max_turns` above 0, no web tool outside `web-lookup`, no Agent tool. Small agents: `omit_claude_md` true and no Skill tool. `Explore`, `digest`, `chores` and `reviewer`: no Edit or Write
- [x] 3. `builder`, `thinker` and `reviewer` in `agents.yml`. Remove the tier template, and change the hint, the guard message, `render-workflows.py`, `WORKFLOWS.md` and `settings.md`. Test: no file outside `docs/specs/` and `tests/` names `ai-large`, `ai-mid` or `ai-small`
- [x] 4. `model-usage.py` shows effort and largest prompt for each agent
- [x] 5. `token-report.py` counts `~/.claude/agents/`. Total under 5,000
- [x] 6. `sync-agents.py` reports `CLAUDE_CODE_EFFORT_LEVEL`
- [x] 8. `statusline.py` shows model and effort of the agents. Asked by the owner on 2026-12-30
- [x] 9. Docs on the small tier: trial, `writer`, `docs/developer/agents.md`. Asked by the owner on 2026-12-30
- [x] 7. After the merge, in a new session: one real task for each agent. Write in `docs/developer/token-budget.md` the model, the effort and the largest prompt. Targets **(call)**: small agents start under 10,000 tokens and stay under 100,000. Result: [`token-budget.md`](../developer/token-budget.md#one-real-task-for-each-agent-109)

## Open Questions

None. On 2026-12-30 the owner approved the set, without `researcher` and without the three `ai-*` agents.
