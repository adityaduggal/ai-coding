# Layers

A layer is a group of rules that applies to a set of repos. Skills, and later
the guardrails (#53), load by layer, so a session loads only what its repo needs.

| Layer | Applies to | Example |
|---|---|---|
| `global` | every repo | `code-style`, `technical-writing` |
| `<type>` | each repo of that type | `frappe-app`: `frappe-app-dev`, `frappe-code-review` |
| `<type>:<major>` | a type at one major version | `frappe-app:13`: the v13 overlay skill (#37) |

## How a repo gets its layers

`scripts/lib/layers.py` reads `standards/layers.json`:

1. Every repo gets `global`.
2. A repo gets a type when one of the type's `detect_any` globs matches a file.
   A Frappe app has `hooks.py` in its package folder.
3. The version comes from the type's `env` variable in `.env` (for example
   `FRAPPE_MAJOR`). If it is not set, it comes from the current branch
   (`version-13` gives `13`), then from `BASE_BRANCH`.

The version follows the branch. A worktree on `version-14` gets `frappe-app:14`
with no config change.

## Skills

`standards/skills.json` lists the skills of each layer. The skills are in one
store, `~/.agents/skills`, installed and pinned by `npx skills` in
`~/.agents/.skill-lock.json`.

```sh
python3 scripts/sync-skills.py --global          # ~/.claude/skills gets the global layer only
python3 scripts/sync-skills.py <repo or worktree> # type and version layers, as git-excluded links
python3 scripts/sync-skills.py <repo> --check     # exit 1 when a link is missing or extra
```

Run the repo sync in each new worktree too, because a worktree has its own
`.claude/skills` folder.

The script changes only symlinks into the store. A skill folder committed to
a repo stays as it is. The `frappe-v13` overlay skill is one of these: it lives in
`.agents/skills/frappe-v13/` in the `version-13` branch of each app, not in this repo.
It replaces the old `rigpl-v13` and `frappe-dev` skills.

## Add a type, a version or a skill

- New repo type: add it to `types` in `standards/layers.json`.
- New major version: add a `"<type>:<major>"` key in `standards/skills.json`.
- New skill: install it with `npx skills add <source> --skill <name>`, then
  add its name to a layer in `standards/skills.json`.
