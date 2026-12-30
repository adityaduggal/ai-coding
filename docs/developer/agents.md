# Agents

This repo defines Claude Code subagents in [`standards/agents.yml`](../../standards/agents.yml). [`scripts/sync-agents.py`](../../scripts/sync-agents.py) writes one file for each agent to `~/.claude/agents/`. Do not edit those files. Run all commands below from the repo root.

## Which agent does which work

| Agent | Work | Tier | Effort |
|---|---|---|---|
| `web-lookup` | Search the web and read pages | small | low |
| `Explore` | Find code and files, read-only | small | low |
| `digest` | Answer questions about one large source | small | low |
| `chores` | Run named scripts, draft commit, issue and PR text | small | low |
| `patcher` | Apply an edit that is already decided | small | low |
| `writer` | Update docs from a diff or from facts | small | medium |
| `builder` | Code, tests, new doc pages, bug search and fixes | mid | medium |
| `thinker` | Specs, plans, a bug that `builder` failed to fix twice | large | high |
| `reviewer` | Review a diff or a spec, read-only | large | medium |

[`standards/models.yml`](../../standards/models.yml) gives the model of each tier, under the `claude` provider. `agents.yml` holds the tools, turn limit and prompt of each agent.

For `reviewer`, pass `model: sonnet` to check docs, a backport or a Home Assistant change. Pass effort `high` for a security review. The [spec](../specs/agent-set.md) maps each workflow step to an agent.

## Add or change an agent

1. Edit `standards/agents.yml`. The comment at the top of the file explains each field. An agent needs `description`, `tier`, `effort`, `tools`, `max_turns`, `omit_claude_md` and `prompt`.
2. Keep the rules that [`tests/test_agents_data.py`](../../tests/test_agents_data.py) checks:
   - Only `web-lookup` has `WebSearch` or `WebFetch`.
   - No agent has `Agent` or `Task`.
   - A small agent has `omit_claude_md: true` and no `Skill`.
   - An agent in the `READ_ONLY` set has no `Edit`, `Write` or `NotebookEdit`. Each other agent has at least one.
3. For a new agent or a new tier, update the tier sets in `test_agents_of_each_tier`.
4. For a new agent, add its name to `HINT` in `scripts/sync-agents.py`.
5. For a new agent, add its name to `HEADER` in [`scripts/render-workflows.py`](../../scripts/render-workflows.py). Then run `python3 scripts/render-workflows.py`.
6. Run the tests and write the agent files, then start a new session:

   ```bash
   python3 -m unittest discover -s tests -p 'test_*agents*.py'
   python3 scripts/sync-agents.py
   ```

Some tests in [`tests/test_sync_agents.py`](../../tests/test_sync_agents.py) expect fixed values for `web-lookup`, `builder`, `thinker` and `chores`. If you change one of these agents or its model, update the test.

A `SessionStart` hook runs `sync-agents.py --hook` from `~/ai-coding`. If you sync from a worktree, the next session overwrites your files with the data of `~/ai-coding`.

## Remove an agent

1. Delete its entry from `standards/agents.yml`.
2. Remove its name from the tests, `HINT` and `HEADER`.
3. Run `python3 scripts/render-workflows.py`.
4. Run the tests, then `python3 scripts/sync-agents.py`.

The script deletes a file that it wrote before and that is no longer in the data. It does not touch your other files. If you remove `web-lookup`, also change the `web-on-haiku` rule in [`standards/guardrails.json`](../../standards/guardrails.json).

## Check the model and effort

While the agent works, or up to 10 minutes after, read the [status line](../../scripts/statusline.py). It shows up to three agents:

```text
agents: digest haiku-5-5/low, builder sonnet-5-6/medium (done)
```

When you open an agent, Claude Code itself shows the model of the main session. This is a [known bug](https://github.com/anthropics/claude-code/issues/97473). Trust the `agents:` part and `model-usage.py`.

For past runs, use [`scripts/model-usage.py`](../../scripts/model-usage.py):

```bash
python3 scripts/model-usage.py --days 1
```

The first table shows the tokens of the main session and of each agent, by model. The last table shows the model, effort, run count and largest prompt of each agent. Days are UTC. Compare the values with `agents.yml` and `models.yml`. A call with its own `model` or effort differs on purpose.

## If the model or effort is wrong

1. Run `python3 scripts/sync-agents.py --check` to compare the installed files with the data.
2. If the output says that `CLAUDE_CODE_EFFORT_LEVEL` is set, unset it. It overrides the effort of every agent. This warning does not change the exit code.
3. If a file is missing, differs or must go, run `python3 scripts/sync-agents.py`. Then start a new session.
4. Make sure the call did not pass its own `model` or effort.
5. Make sure `~/ai-coding` holds the data that you expect, because the hook syncs from there.

A small agent with a prompt above 100,000 tokens costs 5 times more on Haiku. To correct this, give the agent a narrower task.
