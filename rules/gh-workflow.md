# GitHub workflow

These rules apply to every repo that uses ai-coding, for humans and for all agents. There is one path for every change: issue, branch, micro-commits, push, pull request, merge, after-merge update, cleanup. Do not skip a step.

## Steps

1. **Issue.** Make a gh issue before any code change. Use the issue form (`.github/ISSUE_TEMPLATE`). The agent asks the user before it runs `gh issue create`. Before work on an existing issue, run `python3 scripts/issue-status.py <issue#>`. Exit 1 lists commits on the base branch that name the issue: the work may be done already. Read them and tell the user, and close the issue instead of building twice.
2. **Branch.** Branch from the base branch in `ai-coding.json`. Name it `<type>/<issue#>-<slug>` (`standards/GIT-STANDARDS.md`). The env check fails on any other name.
3. **Micro-commits.** One logical change in each commit, tests green, subject ends with `(#<issue>)`. Before each commit the agent runs `python3 scripts/commit-summary.py` and tells the user, in brief, which files changed, which were added or deleted, and why. The agent commits after the user agrees.
4. **Push.** The user pushes the branch. Nobody pushes a protected branch.
5. **Pull request.** Before the agent creates a PR, it runs `python3 scripts/pr-preview.py` and shows the user the commits, the files, the files that are not in the PR, and the linked issue with its open tasks. Then it asks one follow-up question: include anything else in this PR, or go ahead? `pr-preview.py` lists the user's open draft PRs. **If any draft PR is open, the agent never decides.** It stops and asks the user: add the work to an open draft PR, or create a new PR? It creates a new PR only after the user says so. The `open-pr` workflow does the same: it opens no PR while the pusher has another open draft. **One PR can close several issues**: prefer it to a small PR for each issue. If the user picks a draft PR, the agent moves the commits onto its branch (`git switch <branch> && git cherry-pick <base>..<work branch> && git push`), adds `closes #N` for the new issue to its body (one keyword for each issue, as GitHub needs), and deletes the empty work branch. Only the user decides; the agent never merges drafts together on its own. It creates the PR only after the answer, and the guard asks the user once more. A PR is always a draft. The `open-pr` workflow opens it after the push (`docs/developer/open-pr.md`). If the agent opens one, it uses `gh pr create --draft`. The PR title follows the commit format. Fill the linked issue, the test evidence and the doc-impact box. The agent never marks a PR ready. Once the branch is pushed and the working tree is clean, the agent leaves the worktree with `ExitWorktree` (action `keep`), which releases the session lock. It then runs `python3 scripts/finish-commands.py <branch>` and shows the user the output: the merge, worktree remove, branch delete and pull commands, for the user's second terminal. The agent never merges, never marks the PR ready and never deletes a branch. Do not use action `remove`. If the tree is not clean or the branch is not pushed, the agent tells the user why (`rules/git-branches.md`).
6. **Tests, ready, merge.** The tests come first: CI is green, and for a code change the user has run the bench tests. Only then the user marks the PR ready and merges it on GitHub: `gh pr ready N && gh pr merge N --squash`. The agent never marks ready and never merges. Nobody merges locally into a protected branch.
7. **After the merge.** Once the user has merged, the agent runs `python3 scripts/after-merge.py <pr>`. It lists the linked issues and the epic, and prints the cleanup commands for the merged branch and its worktree (step 8). The agent gives those commands to the user and never runs them. On each issue the agent comments with the PR link and what is done, ticks the finished tasks, and closes the issue when all its tasks are done. On the epic it ticks the sub-issue and comments the progress. The epic stays open until all its sub-issues are done. Then the agent asks the user to run `/clear`: a new issue rarely needs this context, and a long context costs tokens on every message. The agent cannot clear the context itself.
8. **Cleanup.** After the merge, delete the merged branches, local and remote. Delete only a branch whose PR is merged, never a branch with work in progress: `branch-check.py` prints a draft-PR command for such a branch instead. GitHub deletes the remote branch on merge (the repo setting `delete_branch_on_merge`). The local branches go with `gh poi`, which deletes only the branches whose PR is merged, or with the commands that `scripts/branch-check.py` prints for each merged branch. `after-merge.py` prints these commands for the merged PR, and `gh poi` as the one-step alternative; `gh poi` removes branches, not worktrees. Worktree branches too: run `scripts/worktree-check.py`, end the session that owns the worktree (a Claude session locks it, and `git worktree remove` fails on the lock; `remove -f -f` is not the fix), remove the worktree, then delete the branch (`rules/git-branches.md`). An empty branch (no PR, no commits of its own, such as the one Claude Code makes for a worktree) may go too. The user runs the delete commands in a second terminal, from the main checkout (`rules/git-branches.md`). Run `scripts/branch-check.py` before the next issue.

## What enforces it

| Rule | Enforced by |
|---|---|
| No code change without an issue-numbered branch | `scripts/check-env.py` (the edit gate in `scripts/guard.py`) |
| No commit or local merge on a protected branch | guard rules `git-commit-on-protected-branch` and `git-merge-on-protected-branch`, and the `no-commit-to-branch` pre-commit hook |
| No push to a protected branch | guard rule `git-push-protected`, then GitHub branch protection (`docs/developer/branch-protection.md`) |
| The user knows what each commit holds | `scripts/commit-summary.py`, and the `ask` rule on `git commit` in `standards/claude-settings.json` |
| Commit and PR title format | commitlint, in pre-commit and CI |
| Draft PR after push | the `open-pr` workflow |
| A PR is always created as a draft | guard rule `gh-pr-create-not-draft` |
| The agent never marks a PR ready | the `gh pr ready` deny rule in `standards/claude-settings.json` |
| No merge by the agent | the `gh pr merge` ask rule in `standards/claude-settings.json` |
| No merge before the tests pass | GitHub refuses to merge a draft, and branch protection requires the `lint` check (`docs/developer/branch-protection.md`) |
| The user can add work to an open draft PR (one PR, several issues) | `scripts/pr-preview.py` lists the drafts; the question comes from the guard rule `gh-pr-create-ask` |
| A new PR while a draft PR is open needs the user's go-ahead | `scripts/pr-preview.py`, the guard rule `gh-pr-create-draft-exists`, and the draft check in `open-pr.yml` |
| The user is asked before a PR is created | `scripts/pr-preview.py` and the guard rule `gh-pr-create-ask` |
| Merged branches are deleted, nothing else | GitHub `delete_branch_on_merge`, `gh poi`, `scripts/branch-check.py`; the session hook suggests the setup |
| A merged PR closes every issue its commits name | `open-pr.yml` writes `Closes #N` for the branch issue and for each `(#N)` in the commit subjects |
| Work is not built twice | `scripts/issue-status.py` |
| Issues and epic are updated after a merge | `scripts/after-merge.py` lists what to update; the `after-merge` step in every workflow |
| No new branch while an old one is unfinished | guard rule `old-branches-unfinished` |

The workflow steps and the model tier for each are in `standards/WORKFLOWS.md`. Every workflow has the steps `issue`, `push`, `pr`, `merge`, `after-merge` and `cleanup`.
