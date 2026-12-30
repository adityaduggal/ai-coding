---
title: Show the cost of agents, and ask before expensive models are used
status: done
created: 2026-12-30
updated: 2026-12-30
---

## Why

Issue #217. In #215 the main session wrote all code on Opus. The rule that gives this work
to `builder` (Sonnet) was only text, and nothing showed the model of an agent.

The rule above all others: take the most cost-efficient model, effort and plan that keeps
the quality of the work.

## Facts about the hooks

Checked with test sessions on Claude Code 2.1.358.

| Event | `model`, `effort` | Tokens | A `systemMessage` shows |
|---|---|---|---|
| `PreToolUse` | of the caller, also in a subagent (with `agent_id`, `agent_type`) | no | yes |
| `SubagentStart` | no | no | no |
| `SubagentStop` | of the agent | only in `agent_transcript_path` | no |
| `PostToolUse` of `Agent` | of the caller | `totalTokens`, only for a foreground agent | yes |
| `Stop`, `UserPromptSubmit` | of the session (`Stop`) | no | yes |

`SubagentStop` with an empty `agent_type` is work of Claude Code itself.

## Design

### Show (`scripts/agent-line.py`)

- Start: `PreToolUse` of `Agent` prints `builder: sonnet-5-6, effort medium`.
- End: `SubagentStop` stores the line with the tokens. The next `PostToolUse` of `Agent`,
  `Stop` or `UserPromptSubmit` prints it.
- The status line adds the tokens to each agent.

### Enforce (`scripts/lib/costgate.py`, part of the guard)

Expensive is a model of the Opus or Fable family. The guard acts on:

- A write to a file in a repo by an expensive model: `Edit`, `Write`, `MultiEdit`,
  `NotebookEdit`, a Bash redirect, `sed -i`, `tee`, or Python code that writes a file
  (inline, or a script outside every repo).
- The start of an agent on a more expensive model than `standards/agents.yml` gives it. A
  type that the file does not have gets the mid tier, and `Plan` the large tier.

No question:

- in plan mode, and in `thinker`, `reviewer` and `Plan` (plan and review)
- up to 20 changed lines in total for one issue in one session, main session only
- after the owner said yes, for this session and issue
- an approved issue with the line `Models: opus` in its text

Else: an approved issue gets `deny` (use `builder`), every other issue gets `ask`. The yes, the
free lines and the answer of GitHub belong to one repo and issue. GitHub is asked again after
5 minutes. A plugin agent gets the mid tier too. The
guard knows that the owner said yes because the tool then runs (`PostToolUse`).

### Start on the right model

`scripts/loop-next.py` starts its session with the model of `builder`.

## Limits

- A script inside a repo, or a program that is not Python, can write files unseen.
- A Bash command that fails after the owner said yes gives no `PostToolUse`, so the guard asks again.
- A hook input without `model` (old Claude Code) gives no question.

## Tasks

- [x] Check the hook events
- [x] `agent-line.py` and the tokens in the status line
- [x] Guard rule with tests
- [x] `loop-next.py` model
- [x] Rules and docs, then measure again with `scripts/model-usage.py`

## Before the rule

`model-usage.py --days 1` on 2026-12-30: the main session made 17 agent calls on Opus, 8 on
Sonnet and 3 on Haiku. Run it again some days after the merge.

## Open Questions

None.
