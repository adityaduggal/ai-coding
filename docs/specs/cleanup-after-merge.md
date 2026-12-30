# Clean up after the owner merges (#228)

## Behaviour

- `scripts/after-merge.py <pr>` removes the worktree of the merged branch, deletes the local branch,
  fast-forwards the base branch and runs `sync-settings.py --global`.
- A step that is not safe is skipped and named. Safe means:
  - worktree: `worktree-check.py` passes (clean, unlocked, merged), it holds no ignored file that a
    tool cannot write again, and the command does not run in it
  - branch: not a long-lived branch, and at the merged commit
  - base branch: checked out in the main checkout, fast-forward only
- While the branch is still there, `after-merge.py` prints the commands for the user, as before.
- Session start (`sync-repos.py`): the same worktree and branch steps for each local branch whose tip
  is the head of a merged pull request.
- A pull request that waits for the owner sends one Telegram message with its link:
  `approved-pr.py merge` when a file waits for the owner, `finish-commands.py <branch>` when the
  branch has an open pull request. The same text is sent at most once in 24 hours.
- The steps are in `scripts/lib/cleanup.py`, shared with `approved-pr.py`. It always waits for the owner.

## Not changed

A pull request with an `always_wait` file is merged by the owner.
