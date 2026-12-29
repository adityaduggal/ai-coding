# Layers

A layer is a group of rules that applies to a set of repos. Skills, and later
the guardrails (#53), load by layer, so a session loads only what its repo needs.

| Layer | Applies to | Example |
|---|---|---|
| `global` | every repo | `code-style`, `technical-writing` |
| `<type>` | each repo of that type | `frappe-app`: `frappe-app-dev`, `frappe-code-review` |
| `<type>:<major>` | a type at one major version | `frappe-app:13`: a skill for that major only |

## How a repo gets its layers

`scripts/lib/layers.py` reads `standards/layers.json`:

1. Every repo gets `global`.
2. A repo gets a type when one of the type's `detect_any` globs matches a file,
   or when `ai-coding.json` has that type in its `type` field (a new repo has no
   files to detect yet). The result has no duplicates.
   A Frappe app has `hooks.py` in its package folder. A Home Assistant repo
   (`home-assistant`) has `configuration.yaml` in its root. It loads no Frappe
   skills. Add its own skills to the `home-assistant` layer in
   `standards/skills.json`.
3. The version comes from the type's `env` variable in `.env` (for example
   `FRAPPE_MAJOR`). If it is not set, it comes from the current branch
   (`version-13` gives `13`), then from `BASE_BRANCH`.

The version follows the branch. A worktree on `version-14` gets `frappe-app:14`
with no config change.

## Skills

`standards/skills.json` lists the skills of each layer. Public skills are in one
store, `~/.agents/skills`, installed and pinned by `npx skills` in
`~/.agents/.skill-lock.json`. Our own skills are in `skills/` of ai-coding. Their
links go to the main checkout of ai-coding, also when a worktree runs the script.

```sh
python3 scripts/sync-skills.py --global          # ~/.claude/skills gets the global layer only
python3 scripts/sync-skills.py <repo or worktree> # type and version layers, as git-excluded links
python3 scripts/sync-skills.py <repo> --check     # exit 1 when a link is missing or extra
python3 scripts/sync-skills.py --global --install # first install each missing skill with npx skills add
```

`sources` in `standards/skills.json` names where each store skill comes from
(`frappe/skills` or `vercel-labs/skills`). `--install` runs
`npx skills add <source> --skill <name> -g -y` for each skill that the store lacks,
so a new machine gets the global skills with one command. A skill with no source is
reported, not installed.

On Windows, a link can be a junction, and `os.readlink` returns the path with a
`\\?\` prefix. The script treats both as links and strips the prefix.

Git and the hooks use the same ssh. Set it once with `git config core.sshCommand`,
and `git push`, `scripts/sync-repos.py` and the GitHub SSH check (`docs/developer/env-check.md`) all use it.

### Prune by layer at session start

Unused skills cost tokens on every message. The `SessionStart` hook runs
`sync-skills.py "$CLAUDE_PROJECT_DIR"`. Besides the links, it writes the repo's
git-ignored `.claude/settings.local.json`:

- `skillOverrides`: `off` for each store skill that no layer of the repo lists.
- `enabledPlugins`: `false` for each plugin that no layer of the repo lists.
  `skillOverrides` does not cover plugin skills, so a plugin goes on or off as a
  whole. `plugins` in `standards/skills.json` lists the plugins per layer;
  `plugins_off_by_default` lists plugins that are off unless a layer names them.

Other keys and entries in the file stay. The output says how many tokens the
overrides save (`token-report.py` counting). `--check` exits 1 when an override
is missing or extra. The hook runs `sync-skills.py --hook`: one line when something
changed, nothing otherwise, because hook output goes into the session context.
It also runs after `/clear`, `/compact` and resume, so a long-lived session
re-checks the loaded skills each time. A change that the hook writes may show
only in the next session. `engineering` and `anthropic-skills` are not installed plugins here,
so settings cannot switch them.

### Missing settings

`scripts/session-check.py --hook` also runs at every session start and after
`/clear`. It runs `sync-settings.py --check` for the global settings and for the
repo. If managed entries are missing (a new hook, a deny rule), it tells the
agent to give the user the fix commands in its first reply, before any other
command. Nothing is printed when all is in sync. Repos in `standards/repos.json`
are reported by `sync-repos.py` instead.

A worktree has its own `.claude/skills` folder. The repo sync writes a
`post-checkout` git hook, so `git worktree add` links the skills of the new
worktree. A `post-checkout` hook that is already there stays: add the call to it
by hand. With `core.hooksPath` set, no hook is written. Then run the repo sync in
each new worktree.

The script changes only symlinks into the store. A skill folder committed to
a repo stays as it is. The `frappe-app-rules` skill is a link into `skills/` of
ai-coding. It holds one reference file for each Frappe major, so a new major
needs no new skill.

## Add a type, a version or a skill

- New repo type: add it to `types` in `standards/layers.json`.
- New major version: add a `"<type>:<major>"` key in `standards/skills.json`.
- New skill: install it with `npx skills add <source> --skill <name>`, then
  add its name to a layer in `standards/skills.json`.
