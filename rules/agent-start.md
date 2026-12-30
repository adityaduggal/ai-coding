# When to start an agent

The column `Agent` in `standards/WORKFLOWS.md` names the agent of each step. `lead`
means the session that talks to the user. The agents are in `standards/agents.yml`.

## Start rules

1. A script can do it: run the script. Start no agent.
2. One or two known files: the lead does it. Each agent starts cold and pays to read its context again.
3. The output is large and you throw it away (search, logs, tests): `Explore` or `digest`.
4. A plan, a hard bug or a final review: `thinker` or `reviewer`.
5. Two or more tasks that share no files: run them in parallel, 2 agents at most. Not near a plan limit (`rules/token-savings.md`).

An agent returns a short summary, not raw output.

## Limits

- Only the lead asks the user questions. A step that needs the agreement of the user
  stays with the lead. The agent prepares it, for example the text of an issue or a PR.
- A review of a docs change, a backport or Home Assistant state: `reviewer` with `model: sonnet`.
- A security review: `reviewer` with `effort: high`.
- After two failures on one tier, move up one tier. Do not try a third time on the same tier.
- Start a new session for each issue. A long conversation costs more on each turn.
- No AI review of a small routine change when CI covers it.
