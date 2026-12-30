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
| 2026-12-30 (since 2026-12-12) | 206 | 131 | 15,426 | 3,825 | 2,232,859 | 818 / 1,143,612 | 304,869 |

The audit counts a call as a read only when every segment is a reader, so it is
stricter than the first estimate in #105 (1.2M tokens). Pipes and mixed chains
count as "other".

The second row is `bash-read-audit.py --since 2026-12-12`. Pure Bash reads fell from
451,506 to 15,426 tokens. Read tool results rose, so this is not all saved: the rows also cover
different work.

### Caveman, measured 2026-12-30 (#105)

4 developer questions, 2 runs each with and without the caveman text, on Sonnet, one turn,
no tools. Mean for one reply:

| Arm | Input tokens | Output tokens | Reply characters |
|---|---|---|---|
| Without | 38,121 | 813 | 2,034 |
| With | 39,860 | 775 | 1,536 |

The visible reply is 24% shorter, and the output tokens are 5% lower. The text adds about
1,740 input tokens, which each request reads again. A session here has about 1,500 reply
tokens on average, so the saving is a few hundred tokens for each session. **It probably does not
pay its cost.** The sample is small, and it has no tool work.

Headless runs (`claude -p`) do not load the caveman voice from the plugin, so the text was
added with `--append-system-prompt`.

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

## Tokens by model and agent (#112)

`model-usage.py` prints them in its first table. Baseline for #110, 2026-12-24 to 2026-12-30
(UTC), WSL and Windows, all repos, in million tokens:

| Where | Model | Cache write | Cache read | Output | Total |
|---|---|---|---|---|---|
| main session | Sonnet 5.6 | 3.60 | 116.82 | 0.73 | 121.15 |
| main session | Opus 5.6 | 2.01 | 65.42 | 0.57 | 68.01 |
| main session | Haiku 5.5 | 0.57 | 1.52 | 0.01 | 2.09 |
| `builder` | Sonnet 5.6 | 0.30 | 3.28 | 0.06 | 3.64 |
| `reviewer` | Opus 5.6 | 0.50 | 1.63 | 0.06 | 2.20 |
| three removed tier agents | Haiku, Opus 5.5, Sonnet | 0.76 | 4.54 | 0.10 | 5.42 |
| `web-lookup` | Haiku 5.5 | 0.24 | 0.74 | 0.04 | 1.01 |
| all other agents | Haiku, Sonnet, Opus | 0.49 | 0.64 | 0.05 | 1.18 |

The main session is 93% of 204.7 million tokens. New input without cache is under 0.01 million.
Tokens are not the same as limit use: a token of a dearer model and an output token count more.
The last day of the window was not complete.

## Where work waits for the owner (#215)

Tokens are one cost, the time of the owner is the other. Measure with:

```sh
python3 scripts/wait-report.py              # by step. Also: --by repo, --by week
```

**Total = wait + work.** Wait is the time from the last answer to the next message of the
owner, or the time that a dialog was open. Work is the rest, without the dialogs.

Baseline, WSL, all repos, 2026-12-17 to 2026-12-30, before the changes of #215:

| Step at the end of the work | Waits | Wait | Work | Total | Wait share |
|---|---|---|---|---|---|
| Nothing asked, the owner wrote the next message | 91 | 10.3 h | 1.3 h | 11.6 h | 89% |
| Run a command for the agent | 73 | 9.0 h | 1.2 h | 10.2 h | 89% |
| Allow a commit or a push | 43 | 7.0 h | 3.0 h | 9.9 h | 70% |
| Merge a PR and clean up | 84 | 4.3 h | 2.4 h | 6.7 h | 64% |
| Approve a spec or a plan | 34 | 2.4 h | 1.5 h | 3.9 h | 61% |
| Question in the text | 42 | 2.5 h | 0.9 h | 3.4 h | 74% |
| Question dialog | 31 | 7.2 h | in the rows above | 7.2 h | |
| Plan dialog | 45 | 2.6 h | in the rows above | 2.6 h | |
| **Sum** | **443** | **45.4 h** | **10.2 h** | **55.6 h** | **82%** |

The baseline was measured in the morning of 2026-12-30, so a run over the same days now shows
a few more waits. Waits and work times of 4 hours or more are left out. The step comes from a
text search in the last answer, so the split is an estimate. Sessions that ran side by side
count twice, and a wait also holds the time in which the owner read, tested or did other work.

## One real task for each agent (#109)

Each agent ran one real task on 2026-12-30 (UTC). All runs were in one session on WSL.
Measure with:

```sh
python3 scripts/model-usage.py <folder of the session> --days 1 --until 2026-12-30
```

The folder of a session is `~/.claude/projects/<project>/<session id>`.

The model and the effort of each run match [`standards/agents.yml`](../../standards/agents.yml)
and [`standards/models.yml`](../../standards/models.yml). The agents are described in
[`agents.md`](agents.md).

| Agent | Task | Model | Effort | First prompt | Largest prompt |
|---|---|---|---|---|---|
| web-lookup | Three facts from the Claude docs and GitHub | claude-haiku-5-5 | low | 5,675 | 26,945 |
| Explore | Git calls that need a git newer than 2.25 (#214) | claude-haiku-5-5 | low | 6,720 | 22,960 |
| digest | Tests, warnings and versions in a CI log | claude-haiku-5-5 | low | 7,040 | 35,208 |
| chores | Draft of the commit and PR text | claude-haiku-5-5 | low | 7,280 | 16,431 |
| patcher | Tick task 7 in the spec | claude-haiku-5-5 | low | 7,712 | 18,844 |
| writer | This section | claude-haiku-5-5 | medium | 8,178 | 24,337 |
| builder | Cause of 3 failing tests (#214) | claude-sonnet-5-6 | medium | 20,613 | 32,782 |
| thinker | Cause and fix of the `is_lan()` bug (#214) | claude-opus-5-6 | high | 20,719 | 44,386 |
| reviewer | Review of this section | claude-opus-5-6 | medium | 20,047 | 61,881 |

The target for small agents comes from [task 7 in the agent set spec](../specs/agent-set.md#tasks).
Small agents start under 10,000 tokens and stay under 100,000 tokens. All six small
agents met both limits. One run each is a small sample.

`builder`, `thinker` and `reviewer` start higher. They load `CLAUDE.md` and have the Skill
tool. See [the agents table in the spec](../specs/agent-set.md#the-agents).
