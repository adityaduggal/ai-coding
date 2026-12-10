---
title: Branch hygiene
status: in-progress
created: 2026-12-10
updated: 2026-12-10
---

## Why

Old branches pile up. `branch-check.py` (#74) lists them, but it:

- reads the remote branches from stale local refs, so it tells the user to
  delete branches that GitHub already deleted;
- only prints commands, so cleanup is copy-paste;
- is a rule an agent can forget. Nothing stops an agent from starting a new
  branch while old ones are open.

Auto-opened pull requests (#72) also have no shared body: the PR template in
[[frappe-apps-governance]] §5 does not exist yet.

## Design

### Remote check

`branch-check.py` asks the remote with `git ls-remote --heads <remote> <branch>`
for each branch. If the remote cannot be reached, it does not suggest a remote
delete. It prints `git fetch --prune` once at the end, which clears stale refs.

### `--clean`

`branch-check.py --clean` runs the printed commands for branches that are
safe: the pull request is merged and the branch has no later commits.

- Before it removes a worktree it runs `worktree-check.py`. If that fails,
  the worktree and its branch stay.
- A branch with an open pull request, a closed one, no pull request, or
  commits after the merge is never touched.
- It lists what it will do and asks `y/N`. `--yes` skips the question.
- The user runs it. The agent never does (guard rule `branch-clean-user-only`).

### Hard stop

A guard rule (`old-branches-unfinished`, global layer) denies starting a new
branch while `branch-check.py` exits 1. It matches `git checkout -b`,
`git switch -c`, `git worktree add` and `git branch <name>`. The message tells
the agent to run `branch-check.py` and give the user the commands.

If `branch-check.py` fails (no network, no `gh`), the rule does not fire. A
broken check must not lock the agent out (same as `guard.py`).

The stop covers starting branches. Editing an existing branch is not blocked,
because finishing an old branch is the point.

### PR template

`.github/pull_request_template.md` has: linked issue, what changed, test
evidence, doc-impact checkbox. `ship-branch.py` uses it as the body of an
auto-opened PR and adds the `Closes #N` line and the commit list.

### Branch protection (user action)

`docs/developer/branch-protection.md` has the `gh api` command that requires a
pull request and the `lint` check on `master`. An agent cannot change it.

## Tasks

- [x] `branch-check.py`: remote check with `ls-remote`, `git fetch --prune` line, tests
- [x] `branch-check.py --clean` and `--yes`, tests
- [x] Guard rules `old-branches-unfinished` and `branch-clean-user-only`, with tests
- [x] `.github/pull_request_template.md`, used by `ship-branch.py`, test
- [x] `docs/developer/branch-protection.md`
- [x] Update `rules/git-branches.md` and `docs/developer/guardrails.md`

## Open Questions

- The hard stop cannot cover a worktree that the agent tool creates itself
  (Claude Code `EnterWorktree`), because that is not a Bash command.
