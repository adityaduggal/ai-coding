# Token savings

Rules aimed at keeping AI-coding sessions cheap without losing correctness.

## Reading

- Read only the file ranges you need; avoid re-reading files you just wrote
  or edited (the tool result already confirms the change).
- Do not read files with Bash (`cat`, `head`, `tail`, `sed -n`, `grep`, `rg`, `ls`, `find`). Use Read (`offset`, `limit`), Grep (`head_limit`, files-only) or Glob. The hook `scripts/deny-bash-reads.py` denies such calls, and the PowerShell equivalents (`Get-Content`, `Select-String`, `Get-ChildItem`) in the PowerShell tool; `rtk bypass <command>` is the escape hatch. Without the Grep tool, use the bounded pipe `grep -n <pattern> <file> | head -20`: it is allowed. Measure with `scripts/bash-read-audit.py`.
- Prefer targeted `Grep`/search over dumping whole directories into context.
- Don't re-read a file just to "confirm" an Edit/Write succeeded — a
  successful tool call already guarantees the change happened.
- For large or unfamiliar codebases, search/grep for the specific symbol or
  string first, then read only the surrounding lines — not the whole file.

## Delegation

- Delegate large, throwaway exploration (broad searches, multi-file surveys,
  research that produces a lot of raw output you won't need again) to an
  agent so the raw output doesn't sit in the main context: `Explore` to find code,
  `digest` to read one large source. All agents: `docs/developer/agents.md`.
- Run every web search and page fetch in the `web-lookup` agent, which runs on Haiku.
  The guard blocks WebSearch and WebFetch on other models. Measure with
  `scripts/model-usage.py`.
- Bring back a synthesized answer from delegated work, not the raw transcript.
- Make one subagent call for each plan task. Never give one call a whole plan or
  several issues.
- Give the subagent the issue number, the task text, the file paths and the spec
  section. Do not give it the conversation history.

## Model cost

The rule above all others: take the most cost-efficient model, effort and plan that keeps
the quality of the work.

- Opus is for plan and review. Code, tests and docs go to Sonnet or Haiku.
- The guard asks before Opus or Fable writes into a repo, and before an agent starts on a
  dearer model than `standards/agents.yml` gives it. In an approved issue it denies instead
  (`docs/specs/agent-cost.md`).
- Small edits, up to 20 changed lines, stay in the main session when a new agent would cost more.

## Plan limits

The status line shows the use: `5h 23% week 86%`.

| Use | Rule |
|---|---|
| Above 70% of the 5-hour limit | No parallel agents |
| Above 85% of the 5-hour or weekly limit | Ask the user before an Opus agent |
| Limit reached | Stop. Usage credits stay off unless the user turns them on |

## Commits of subagent work

These rules override `superpowers:subagent-driven-development`.

1. The implementer subagent does not commit.
2. The main agent shows the summary of the changes (`scripts/commit-summary.py`)
   and asks the user for permission.
3. After the user agrees, the main agent commits.
4. The task review then runs on that commit.

The main agent asks for each task. It does not continue to the next task first.

## Context size

Each message sends the whole context again, so a long session costs more for the same work.

- Run `/clear` after each merged pull request, and before a new issue.
- The status line says when: from 45% it shows `-> /clear (work saved)` or `-> /compact (work open)`.
- At 60% Claude Code compacts by itself. That is the safety net, not the plan.
- Before `/clear`, the state must be in files: commits, the spec with its ticked tasks, and a comment on the issue.

## Working memory

- Summarize findings before acting on them instead of carrying full tool
  output forward turn after turn.
- Don't restate context that's already in the conversation (recent file
  contents, prior command output) — refer to it instead of re-fetching it.
- Avoid speculative re-verification of things the harness already guarantees.

## Output

- Keep responses proportional to the task: a one-line question gets a
  one-line answer, not a report.
- Don't narrate every intermediate step; state results and decisions, not
  a running commentary.
- Avoid restating the user's request back to them before answering it.

## Tool calls

- Batch independent tool calls in parallel rather than issuing them one at a
  time across multiple turns.
- Use the narrowest tool for the job (e.g. `Grep` for a symbol lookup, not a
  full-file `Read`, not a subagent).
