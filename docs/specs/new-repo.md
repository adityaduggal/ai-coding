---
title: new-repo.py, a new repo in one command
status: in-progress
created: 2026-12-19
updated: 2026-12-19
---

## Why

A new repo needs many manual steps: the GitHub repo, `git init`, the agent
files, the labels, the ruleset, the repo setting `delete_branch_on_merge`, the
entry in `standards/repos.json`, then `setup-repo.py` and `check-env.py`. A step
that is forgotten shows up later as a failed check. Issue #177 puts the steps in
one script. The first user is haos-control, a plain folder today (epic #182).

Reuse first (`rules/reuse-first.md`): the steps are already scripts in this repo
(`setup-repo.py`, `env-sync.py`, `sync-gitignore.py`, `gh-labels-sync.sh`,
`gh-ruleset.py`, `sync-agent-files.py`). `setup-repo.py` already runs
`sync-settings.py`, `sync-skills.py` and the lint config of the type, so
new-repo.py calls it and does not call them again. `gh repo create` makes the
repo. A template tool such as cookiecutter or copier adds a dependency for a
copy of a few files that never overwrites, so the script copies the files
itself.

## Design

```sh
python3 scripts/new-repo.py <name> --type <type> [--path <folder>] [--owner <login>] [--adopt] [--apply]
```

- Without `--apply` the script is a dry run. It prints each step and changes no
  file, no repo and no setting. Read-only `gh` calls are allowed.
- `--path` defaults to `<CODE_ROOT>/<name>` (`scripts/lib/repos.py`), else the
  folder next to ai-coding. `--owner` defaults to the `gh` login.
- A folder that has files but no `ai-coding.json` needs `--adopt`. With
  `--adopt` no existing file is overwritten. After the first run the folder has
  `ai-coding.json`, so a second run needs no flag.
- Every step checks first and does nothing when it is done. A second run
  changes nothing.
- The base branch comes from the type: `home-assistant` `main`, `frappe-app`
  `version-13`, `tooling` `master` (the defaults of `env-sync.py`).

### Steps

1. **folder**: create the folder.
2. **git**: `git init` on branch `<base>` when the folder has no `.git`.
3. **github**: `gh repo create <owner>/<name> --private` when `gh repo view`
   fails, and the remote `origin` when the repo has no `origin`. It comes before
   the manifest, so `env-sync.py` finds `GH_REPO` in the remote.
4. **templates**: copy the files of `templates/<type>/` (no type folder: skip).
   A file that exists is kept. `home-assistant` has `AGENTS.md`, `.mcp.json`
   and `docs/specs/README.md`.
5. **agent files**: `sync-agent-files.py <repo>` (CLAUDE.md, GEMINI.md and
   `.continue/rules/` from `AGENTS.md`). It overwrites its targets, so it runs
   only when the repo has none of them.
6. **manifest**: `env-sync.py <repo> --init --type <type>` when `ai-coding.json`
   is missing.
7. **gitignore**: `sync-gitignore.py <repo>`, before the first commit, so that
   no secret of an adopted folder can be added.
8. **first commit**: when the repo has no commit, commit the files of steps 4 to
   7 only (`chore: add the ai-coding setup files`), on the base branch. Files of
   an adopted folder stay untracked: they go in through a PR, with gitleaks and
   the other hooks on. The hooks are not installed yet, so the commit does not
   meet `no-commit-to-branch`.
9. **push**: `git push -u origin <base>` when the remote has no base branch.
   This comes before the ruleset, which blocks a direct push.
10. **labels**: `bash gh-labels-sync.sh <owner>/<name>`.
11. **ruleset**: `gh-ruleset.py <owner>/<name> <base>`.
12. **delete branch on merge**: `gh api -X PATCH repos/<owner>/<name> -F delete_branch_on_merge=true`
    when it is off.
13. **repos.json**: add `{"name", "path", "base", "dependent": true}` when the
    name is not in `standards/repos.json`.
14. **setup**: `setup-repo.py <repo> --type <type>`. It installs the hooks and
    runs `check-env.py`.

The script then prints the first `gh issue create` command. On the base branch
check-env reports `branch <base> is protected`: that line is expected, because
work starts with an issue. When it is the only line, the script prints
`new-repo: check-env.py is clean` (with the branch note) and exits 0. Any other
line from a step or from check-env makes the exit code 1.

## Tasks

- [x] Spec
- [x] Tests: a dry run changes nothing; a second run changes nothing; `--adopt`
      keeps the existing files; a folder with files needs `--adopt`
- [x] `scripts/new-repo.py`
- [x] `templates/home-assistant/`
- [ ] Run `new-repo.py haos-control --type home-assistant --adopt --apply` (the user)

## Open Questions

- `.mcp.json` starts `ha-mcp` with `uvx` and reads `HA_URL` and `HA_TOKEN_READ`
  from the environment, not from `.env`. Pin a version of `ha-mcp` when the
  first release is tested in haos-control.
- A ruleset on a private repo needs a paid GitHub plan. On a free plan
  `gh-ruleset.py` fails; the script prints the line and goes on.
