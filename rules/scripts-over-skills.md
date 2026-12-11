# Scripts over skills

These rules apply to every repo that uses ai-coding, for humans and for all agents.

## Rule

If the same input always gives the same output, write a script. Do not write a skill.

A script runs the same way every time, costs no tokens, and has tests. A skill
loads text into context and the model may follow it in a different way each time.

## Use a script when

- The steps never change: rename, sync, format, scan, count, check a version or a path.
- A pass or a fail can be decided by code, with an exit code.
- A wrong result is costly and must not depend on the model.

## Use a skill when

- The task needs judgment: design, review, choosing between options, writing prose.
- The input is free text that code cannot parse.

## How to apply

1. Put the script in `scripts/` and its test in `tests/`.
2. A skill, rule or `AGENTS.md` line only says when to run the script and how
   to read its exit code. It does not repeat the steps.
3. If a skill holds a list of steps with no judgment in it, move the steps
   into a script and shorten the skill.
4. A task that mixes both is split: the script does the deterministic part and
   the skill does the rest.

Before you write either one, search for an existing tool first (`rules/reuse-first.md`).
