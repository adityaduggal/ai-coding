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
- only prints commands, so cleanup is copy-paste (`gh poi` does this, see below);
- is a rule an agent can forget. Nothing stops an agent from starting a new
  branch while old ones are open.

Auto-opened pull requests (#72) also have no shared body: the PR template in
[[frappe-apps-governance]] §5 does not exist yet.

## Design

### Remote check

`branch-check.py` asks the remote with `git ls-remote --heads <remote> <branch>`
for each branch. If the remote cannot be reached, it does not suggest a remote
delete. It prints `git fetch --prune` once at the end, which clears stale refs.

### Delete merged branches with `gh poi`

An earlier draft of this spec had a `branch-check.py --clean` script. The
maintained extension [`gh poi`](https://github.com/seachicken/gh-poi) already
does it: it finds squash-merged branches through their pull requests, skips
the active branch, removes clean inactive worktrees, and has `--dry-run` and
`lock`. So there is no `--clean`.

`branch-check.py` keeps what `gh poi` does not do: it lists the branches that
are not finished (open pull request, no pull request, closed, commits after the
merge). An open pull request is listed but does not make it exit 1 and feeds the hard stop. For merged branches it prints `gh poi` when the extension is installed, else the commands
and the install command (#156). The user runs `gh poi`, not the agent.

`finish-commands.py` and `after-merge.py` follow the same rule. `finish-commands.py`
merges with `--squash` (plus `--auto` when the base repo allows it), and prints the remote branch delete only when GitHub
does not delete the branch at the merge, or the setting cannot be read.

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
evidence, doc-impact checkbox. the open-pr workflow uses it as the body of an
auto-opened PR and adds the `Closes #N` line and the commit list.

### Branch protection (user action)

`docs/developer/branch-protection.md` has the `gh api` command that requires a
pull request and the `lint` check on `master`. An agent cannot change it.

## Tasks

- [x] `branch-check.py`: remote check with `ls-remote`, `git fetch --prune` line, tests
- [x] Drop `--clean` again: use `gh poi`
- [x] Guard rule `old-branches-unfinished`, with tests
- [x] `.github/pull_request_template.md`, used by the open-pr workflow ([[open-pr-workflow]])
- [x] `docs/developer/branch-protection.md`
- [x] Update `rules/git-branches.md` and `docs/developer/guardrails.md`
- [x] Install command for `gh poi` in `branch-check.py` and in the session hook of every repo type (#96)

## Open Questions

- The hard stop cannot cover a worktree that the agent tool creates itself
  (Claude Code `EnterWorktree`), because that is not a Bash command.
