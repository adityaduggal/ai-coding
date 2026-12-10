# Git branches

These rules apply to every repo that uses ai-coding, for humans and for all agents.

## Keep only the long-lived branches

- The long-lived branches are `master` (or `main`) and the `version-N` branches.
- Every other branch is short-lived. Delete it when its work is merged.
- Do not keep a branch "for later". A closed, unmerged PR keeps its commits on GitHub.

## Finish a branch in this order

Do the steps in this order. Deleting a remote branch first closes its PR without a merge.

1. Squash-merge the PR on GitHub. The user does the merge.
2. Check that GitHub shows the PR as merged: `gh pr view <n> --json state` returns `MERGED`.
3. End the agent session that owns the worktree. A running session locks its worktree.
4. Remove the worktree: `git worktree remove <path>`.
5. Delete the local branch: `git branch -D <branch>`.
6. Delete the remote branch, if GitHub did not delete it: `git push origin --delete <branch>`.
7. Update the base branch: `git pull`.

An agent asks the user before it deletes a branch or a worktree.

## Repo setting

"Automatically delete head branches" is on in ai-coding, rigpl-erpnext and rohit-common. GitHub deletes the remote branch at merge time, so step 6 is only for a repo without this setting. Turn it on in each new repo.
