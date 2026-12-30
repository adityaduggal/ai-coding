# Git branches

These rules apply to every repo that uses ai-coding, for humans and for all agents.

## Name the remote

The remote is not always `origin`: rigpl-erpnext has only `upstream`. Before you
give a push, delete or finish command, read the remote with
`git config branch.<name>.remote` (for a new branch, the remote of the base
branch) or `git remote`. Never write `origin` from memory. A push command names
the remote, the branch and `-u`.

When a command fails on a remote that you do not expect, ask the user if the remote is
needed before you change it or its URL. `check-env.py` names each remote other than
`GIT_REMOTE` that is not in `allowed_remotes` (`standards/env.md`).

## Keep only the long-lived branches

- The long-lived branches are `master` (or `main`), the `version-N` branches
  and the `version-N-hotfix` branches.
- Every other branch is short-lived. Delete it when its work is merged.
- Do not keep a branch "for later". A closed, unmerged PR keeps its commits on GitHub.

## Frappe apps: the hotfix model

Frappe and ERPNext use this model. The apps use it too.

| Branch | Use | Gets changes from |
|---|---|---|
| `version-N-hotfix` | Default branch. Every PR targets it. | Squash-merged PRs from short-lived branches |
| `version-N` | Released code. Each release gets a tag `vN.x.y`. | A release PR from `version-N-hotfix` |
| older `version-N` | Frozen. | Nothing |

- Branch short-lived work off `version-N-hotfix`: `<type>/<issue#>-<slug>`.
- No backports. Work on the current version only. When the apps move to a
  new version, the old version branches are frozen.
- Nobody pushes to `version-N` or `version-N-hotfix` directly. The guard blocks it.

## Push and PR on commit

After a push, the `open-pr` workflow opens a draft pull request for the branch
(`docs/developer/open-pr.md`). Give the user the merge command:
`gh pr ready N && gh pr merge N --squash` (add
`--auto` only when the repo allows auto-merge). The agent never merges.

## Leave the worktree when the branch is pushed

A branch that a worktree has checked out cannot be deleted, and a linked worktree
cannot check out `master` while the main checkout holds it. A running session
locks its worktree (`.git/worktrees/<name>/locked`, with the session pid), and
`git worktree remove` then fails with "cannot remove a locked working tree".
`ExitWorktree` with action `keep` removes that lock (checked on 2026-12-11), so
the lock is not a reason to end the session.

Once the branch is pushed and the working tree is clean, the agent:

1. Calls `ExitWorktree` (action `keep`). It returns the session to the main
   checkout. Never use action `remove`: it deletes the local branch, and it does
   nothing for a worktree that was entered by path.
2. Runs `python3 scripts/finish-commands.py <branch>` and shows its output. The
   script only prints the commands for the user's second terminal, in order: merge
   (`--squash`, plus `--auto` only when the base repo allows auto-merge), `gh poi`, and `git fetch --prune && git pull`. The commands
   after the merge wait until GitHub shows the PR merged (`--auto` may wait for
   checks) and the session that owns the worktree has ended. Without the `gh poi`
   extension, or when `gh` fails, it prints `git worktree remove` and
   `git branch -D` instead of `gh poi`. It prints `git push <remote> --delete`
   only if the remote branch is still there and GitHub does not delete it at the
   merge, or the setting cannot be read. When a lock remains, it prints the pid
   and `git worktree unlock <path>`.

The agent never merges, never marks the PR ready and never deletes a branch. If the
tree is not clean or the branch is not pushed, the agent tells the user why and does
not give the commands. To continue the work: `git worktree add <path> <branch>`.

## Finish a branch in this order

Do the steps in this order. Deleting a remote branch first closes its PR without a merge.

1. Squash-merge the PR on GitHub. The user does the merge. Wait until GitHub shows it merged.

With `gh poi` installed, the user then ends the session that owns the worktree,
runs `gh poi` and `git pull`. `gh poi` removes the local branch and its clean,
unlocked worktree. Without it, do these steps:

2. Run the worktree check: `python3 scripts/worktree-check.py <worktree path>`.
   If it does not print "safe to remove", stop. Do not remove the worktree.
3. Make sure no session holds the worktree: the agent leaves it with `ExitWorktree` (action `keep`). If a session still holds the lock, end it. `remove -f -f` is not the fix. If the process is dead, run `git worktree unlock <path>`.
4. Remove the worktree: `git worktree remove <path>`.
5. Delete the local branch: `git branch -D <branch>`.
6. Delete the remote branch, if GitHub did not delete it: `git push <remote> --delete <branch>`.
7. Update the base branch: `git pull`.

An agent asks the user before it deletes a branch or a worktree.

## Finish old branches before the next issue

Before an agent starts the next issue, every old branch must be merged by pull
request on GitHub and cleaned up. Run the check from the main checkout, on the
base branch:

```sh
python3 scripts/branch-check.py
```

- It prints, for each old branch, what is left to do and the exact commands.
  It never runs them.
- It also lists remote branches with no local branch and a merged PR, with
  `git push <remote> --delete <branch>`.
- The agent gives these commands to the user. The user merges and deletes
  (`gh pr merge` and `git branch -D` are the user's actions).
- To delete all merged branches and their clean, unlocked worktrees in one step
  the user runs `gh poi`
  (`gh extension install seachicken/gh-poi`; try `gh poi --dry-run` first). It
  finds squash-merged branches through their pull requests and skips the active
  branch. The agent does not run it: deleting branches is the user's action.
  With the extension, `branch-check.py` prints no `git worktree remove` or
  `git branch -D` for a merged branch. Without it, it prints those commands and
  the install command.
- Exit 0 means no old branch is left, or only branches with an open PR or
  parked branches remain: start the next issue. Exit 1 means stop and hand the
  commands to the user. An open PR never blocks.
- **Hard stop.** While the check exits 1, the guard denies
  `git checkout -b`, `git switch -c`, `git worktree add` and `git branch <name>`.
  Do not look for another way to start a branch. Give the user the commands.
- Never start the next issue from an old branch. Branch from the updated base
  branch (`git pull` first).
- A branch whose pull request was closed without a merge, or that has commits
  after the merge, needs the user's decision. Do not delete it.
- For a branch with commits that the base branch lacks, the check lists them and
  prints `gh pr create --draft --head <branch>`. A squash merge leaves the merged
  commits out of the base branch, so the check lists only the commits after the
  merged PR head.
- An empty branch (no PR and no commits of its own) is listed with delete
  commands. The branch you work on is not listed while it is empty.
- A branch that must stay unmerged on purpose goes in `parked_branches` in
  `ai-coding.json`, with a reason (`standards/env.md`). The check prints it as
  `<branch>: parked (<reason>)`, with no commands, and it does not block.
  Only the user adds a branch to the list. Do not merge a parked branch or
  mark its PR ready. When a parked branch is gone, the check prints a
  warning: remove it from the list.

## Clean up from a second terminal

The agent cannot remove the worktree it runs in, and it cannot run `git branch -D`.
End the session, then the user runs this in a terminal in the main checkout.
Delete only a branch whose PR is merged (or an empty branch). GitHub deletes the
remote branch on merge, so the delete of the remote branch is needed only if it
is still there. With `gh poi`, one command replaces the worktree and branch lines:

```sh
cd <main checkout>
gh poi                                    # merged branches and their clean, unlocked worktrees
git fetch --prune && git pull
```

Without `gh poi`:

```sh
cd <main checkout>
git worktree remove <worktree path>     # if the branch has a worktree
git branch -D <branch>
git push <remote> --delete <branch>       # only if the remote branch is still there
git fetch --prune && git pull
```

To start the next issue, make its worktree here, then tell the agent. The guard
denies `git worktree add` for the agent while the check fails:

```sh
git worktree add .claude/worktrees/<name> -b <type>/<issue#>-<slug> <remote>/<base branch>
```


## After `/clear`, leave the old worktree first

`/clear` does not end the worktree session. The old worktree stays the session's
working directory, and the user may have removed it already. Then every Bash call
fails ("resolved to the shared checkout") and `EnterWorktree` fails ("Already in a
worktree session"). A call to `ExitWorktree` in a session without a worktree is an
error, so call it only when one of these is true:

- At the first prompt after `/clear`, the hook says so
  (`scripts/session-check.py --prompt`). Call it before any other tool.
- `EnterWorktree` fails with "Already in a worktree session".

Then:

1. Call `ExitWorktree` with action `keep`. It deletes nothing.
2. Work from the main checkout until the new task needs edits.
3. Call `EnterWorktree` with a new name (letters, digits, `.`, `_`, `-`: no `/` or `+`).

Never use action `remove` for this: the old worktree may hold work.

## Never remove a worktree without the check

Run `scripts/worktree-check.py` before every `git worktree remove`, also when the user gives the command. Never use `git worktree remove --force` to skip a failed check.

The check fails when one of these is true:

- The path is the main checkout.
- The worktree has uncommitted or untracked changes.
- The branch has no merged PR. A closed, unmerged PR fails too.
- The worktree has commits after the PR head.
- The worktree is locked. A running Claude session holds the lock: the check names its pid. End that session, or run `git worktree unlock <path>` when the pid is dead. Never use `git worktree remove -f -f`.

A squash merge makes new commits, so `git branch --merged` cannot tell if a branch is merged. The script asks GitHub instead.

## Repo setting

"Automatically delete head branches" is on in ai-coding, rigpl-erpnext and rohit-common. GitHub deletes the remote branch at merge time, so step 6 is only for a repo without this setting. Turn it on in each new repo.

`gh pr merge --auto` needs "Allow auto-merge" in the repo settings.
`finish-commands.py` reads this setting and `delete_branch_on_merge` from the base
repo (where the PR is), not from a fork. When auto-merge is off or cannot be read,
it prints plain `--squash`: run it after the checks pass.
