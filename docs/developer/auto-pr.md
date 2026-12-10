# Push and open a pull request on commit

`scripts/ship-branch.py` runs after each commit, from `.githooks/post-commit`.
It pushes the branch and opens a draft pull request. It never merges.

## Turn it on

```sh
git config core.hooksPath .githooks
```

Run it once in each clone. Worktrees share the setting. To skip one commit, run
`SHIP_BRANCH=0 git commit ...`.

## What it does

1. Pushes the branch: `git push -u origin <branch>`.
2. Opens a draft pull request against the default branch, if the branch has none (the body is `.github/pull_request_template.md` plus the commit list).
   The title is the subject of the first commit. The body lists the commits and
   has `Closes #N` when the branch is named `<type>/<issue#>-<slug>`.
3. Prints the merge commands, for example:

```sh
gh pr ready 71 && gh pr merge 71 --squash
```

The user runs them (`rules/git-branches.md`). After the merge, run
`python3 scripts/branch-check.py` for the cleanup commands.

It does nothing on `master`, `main`, `version-N` or `version-N-hotfix`, on a
detached HEAD, or during a rebase, cherry-pick or merge. A failed push or `gh`
call prints one line and the commit stays. The next commit tries again.

Each push publishes the commit. Commit messages and staged files are already
scanned for personal ID numbers (`docs/developer/guardrails.md`).
