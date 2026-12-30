# GitHub workflow

These rules apply to every repo that uses ai-coding, for humans and for all agents. There is one path for every change: issue, branch, micro-commits, push, pull request, merge, after-merge update, cleanup. Do not skip a step. A `scripts/` path in this file is relative to the ai-coding root. In another repo, run `python3 <ai-coding root>/scripts/<name>`; the session hook prints the root.

## Steps

1. **Issue.** Make a gh issue before any code change. Use the issue form (`.github/ISSUE_TEMPLATE`). The agent asks the user in chat before it runs `gh issue create`. To create, comment on or close an issue needs no worktree or branch. Before work on an existing issue, run `python3 scripts/issue-status.py <issue#>`. Exit 1 lists commits on the base branch that name the issue: the work may be done already. Read them and tell the user, and close the issue instead of building twice.
2. **Branch.** Branch from the base branch in `ai-coding.json`. Name it `<type>/<issue#>-<slug>` (`standards/GIT-STANDARDS.md`). The env check fails on any other name.
3. **Micro-commits.** One logical change in each commit, tests green, subject ends with `(#<issue>)`. Before each commit the agent runs `python3 scripts/commit-summary.py` and tells the user, in brief, which files changed, which were added or deleted, and why. The agent commits after the user agrees in chat. To run git in another folder, use `git -C <path>`, never `cd <path> && git`: the `cd` form adds a permission prompt. In an app repo, after the commit the agent runs `python3 scripts/finish-commands.py --test <branch>` and puts the output in its job report. The user runs those commands to try the branch. The cleanup commands come after the push, from the default mode (step 5).
4. **Push.** The user pushes the branch: `git push -u <remote> <branch>`, with the remote of the repo, not `origin` from memory (`rules/git-branches.md`). Nobody pushes a protected branch.
5. **Pull request.** Before the agent creates a PR, it runs `python3 scripts/pr-preview.py` and shows the user the commits, the files, the files that are not in the PR, and the linked issue with its open tasks. Then it asks one follow-up question: include anything else in this PR, or go ahead? `pr-preview.py` lists the user's open draft PRs. **If any draft PR is open, the agent never decides.** It stops and asks the user: add the work to an open draft PR, or create a new PR? It creates a new PR only after the user says so. The `open-pr` workflow does the same: it opens no PR while the pusher has another open draft. **One PR can close several issues**: prefer it to a small PR for each issue. If the user picks a draft PR, the agent moves the commits onto its branch (`git switch <branch> && git cherry-pick <base>..<work branch> && git push`), adds `closes #N` for the new issue to its body (one keyword for each issue, as GitHub needs), and deletes the empty work branch. Only the user decides; the agent never merges drafts together on its own. It creates the PR only after the answer, and the guard asks the user once more. A PR is always a draft. The `open-pr` workflow opens it after the push (`docs/developer/open-pr.md`). If the agent opens one, it uses `gh pr create --draft`. The PR title follows the commit format. Fill the linked issue, the test evidence and the doc-impact box. The agent never marks a PR ready. Once the branch is pushed and the working tree is clean, the agent leaves the worktree with `ExitWorktree` (action `keep`), which releases the session lock. It then runs `python3 scripts/finish-commands.py <branch>` and shows the user the output: the merge command, then `gh poi` (or, without that extension, the worktree remove and branch delete commands) and the pull command, for the user's second terminal. The agent never merges, never marks the PR ready and never deletes a branch. Do not use action `remove`. If the tree is not clean or the branch is not pushed, the agent tells the user why (`rules/git-branches.md`).
6. **Tests, ready, merge.** The tests come first: CI is green, and for a code change the user has run the bench tests. Only then the user marks the PR ready and merges it on GitHub: `gh pr ready N && gh pr merge N --squash` (add `--auto` only when the repo allows auto-merge). The agent never marks ready and never merges. Nobody merges locally into a protected branch.
7. **After the merge.** Once the user has merged, the agent runs `python3 <ai-coding root>/scripts/after-merge.py <pr>`. `scripts/env-prompt.py` gives the agent this command with the absolute path when the user says a PR is merged. It lists the linked issues and the epic, and does the safe cleanup of step 8. Each step that is not safe is skipped and named. For a branch that stays it prints the commands: the agent gives them to the user and never runs them. On each issue the agent comments with the PR link and what is done, ticks the finished tasks, and closes the issue when all its tasks are done. When the `AGENTS.md` of the repo asks for the user's go-ahead before an issue is closed, that rule wins: ask first. On the epic it ticks the sub-issue and comments the progress. The epic stays open until all its sub-issues are done. **Hard stop.** Then the agent stops and asks the user to run `/clear`, with the first message for the new session. It starts no new work, plan or research, also when the same message asks for it. `scripts/env-prompt.py` repeats this on every prompt, and the guard denies a new worktree or branch, a commit and an edit in a repo. The stop ends with `/clear`, or when the user says `continue without clear`. A long context costs tokens on every message, and the agent cannot clear it itself.
8. **Cleanup.** After the merge, `after-merge.py` removes the clean, unlocked worktree of the merged branch, deletes the local branch only at the merged commit, fast-forwards the base branch and runs `sync-settings.py --global` (`scripts/lib/cleanup.py`). The next session start does the worktree and branch steps for a pull request that you merged without telling an agent. The agent itself still runs no delete command. What is left, the user cleans up. Delete only a branch whose PR is merged, never a branch with work in progress: `branch-check.py` prints a draft-PR command for such a branch instead. GitHub deletes the remote branch on merge (the repo setting `delete_branch_on_merge`). The local branches go with `gh poi`, which deletes only the branches whose PR is merged, and their clean, unlocked worktrees. `after-merge.py` and `branch-check.py` print `gh poi` when the extension is installed. End the session that owns the worktree first: a Claude session locks it, and `gh poi` keeps a locked or dirty worktree. Without the extension they print the commands for each merged branch. For a worktree branch: run `scripts/worktree-check.py`, end the session that owns the worktree (a Claude session locks it, and `git worktree remove` fails on the lock; `remove -f -f` is not the fix), remove the worktree, then delete the branch (`rules/git-branches.md`). An empty branch (no PR, no commits of its own, such as the one Claude Code makes for a worktree) may go too. The user runs the delete commands in a second terminal, from the main checkout (`rules/git-branches.md`). Run `scripts/branch-check.py` before the next issue.

## Priority and the next issue

Every issue has one priority label, in ai-coding and in each repo that it controls:

| Label | Use |
|---|---|
| `priority:P0` | Blocks other work, or loses data. Do first |
| `priority:P1` | Usability and safety for the other apps |
| `priority:P2` | New feature or docs. The default |
| `priority:P3` | Later |

The agent proposes the label when it makes an issue, and the user can change it. Only P0 and P1 need a reason in the body. The guard denies `gh issue create` without the label, and `check-env.py` names the open issues that have none.

After a merge, the agent suggests the next issue and ends the job. `after-merge.py` prints the list and the command for a new session. The agent starts no work and edits no issue: the user chooses. `python3 scripts/next-issue.py` prints the same list at any time (`docs/specs/next-issue.md`).

**The label at the start of an issue.** In a repo with `"autonomous": true`, the label
`approved` is the normal way. When an issue has no label, give the owner the steps of
`docs/developer/loop.md` to add it on the GitHub website, and wait. After the label, merge,
cleanup and pull run without the owner (see below). Without the label the work goes on only
when the owner says so.

## Loop runs

The self-improving loop (`docs/specs/self-improving-loop.md`) works without the user present. The steps above stay as they are for every other session. In a loop run, the script `scripts/loop.py` does these steps, and not the agent:

| Step above | In a loop run |
|---|---|
| Ask before an issue | The owner approved the epic with the label `approved` |
| Ask before a commit | The script commits after the checks pass. The commit summary goes in the PR |
| The user runs the tests | The script runs them in a sandbox, and CI runs them again |
| The user pushes | The script pushes only the branch of the epic |
| Ask before a PR | One draft PR for each epic |
| The user marks ready and merges | No change |

An agent never uses this section to skip a question in a session with the user, except as the next section says.

## Work on an approved issue

Only in a repo whose `ai-coding.json` on the base branch has `"autonomous": true` (today only ai-coding), and only while `scripts/loop-approval.py` prints the issue. The label `approved` works on every issue that the owner wrote. An approved epic also covers the issues of its checklist.

**Before the approval**, the agent writes in the issue:

- every open decision, each with a recommendation. The approval accepts the recommendations
- the line `Owner files: <paths>` when the work changes files that wait for the owner. Exact paths only, separated by commas, on one line that starts with these words. The files of `always_wait` in `standards/autonomous.json` always wait for the owner

**After the approval:**

1. The agent works on one branch at a time. One pull request takes up to 3 approved issues and about 400 changed lines: the label is the decision, so the agent asks nothing. `python3 scripts/approved-join.py` lists what can join. After the push, while CI runs, the agent starts the next issue of that list on the same branch. If CI of the pull request fails, it fixes that first. It shows the commit summary and commits without a question. For a decision that nobody foresaw, it takes its own recommendation, writes it in the pull request and goes on.
2. It pushes and opens the pull request with `approved-pr.py open`, leaves the worktree with `ExitWorktree` (action `keep`), and merges with `approved-pr.py merge` from the main checkout (`docs/developer/loop.md`). It uses no other way: `gh pr ready` and `gh pr merge` stay blocked.
3. When the script refuses, the agent tells the user the reason and does not look for another way.
4. `approved-pr.py` comments on the issue, removes the worktree and the local branch of that pull request when that is safe, and updates the base branch. The agent deletes nothing itself. The stop before `/clear` does not apply to these merges.
5. While the approved issue is open, `approved-pr.py` starts the next session. The agent then ends its own work. With a full context and no merge, it runs `python3 ~/ai-coding/scripts/loop-next.py <issue>` and ends.
6. Before each merge, the agent comments on the issue what is done, what was decided and what is left. The last pull request has `Closes #<issue>`, and its comment also lists suggestions for the owner. The agent starts no work on a suggestion.

**More approvals.** At the start of the work, and when the list is empty, the agent asks the owner to approve more issues. It names up to 3 candidates, each with its open decisions and a recommendation for each. It does not wait for the answer.

An agent never adds the label `approved`, in any way. The guard blocks each way that it can see (`docs/developer/loop.md`). It gives the owner the steps in `docs/developer/loop.md`. It also leaves the text and title of an approved issue alone, so it ticks no box: a change cancels the approval.

## What enforces it

| Rule | Enforced by |
|---|---|
| No code change without an issue-numbered branch | `scripts/check-env.py` (the edit gate in `scripts/guard.py`) |
| No commit or local merge on a protected branch | guard rules `git-commit-on-protected-branch` and `git-merge-on-protected-branch`, and the `no-commit-to-branch` pre-commit hook |
| No push to a protected branch | guard rule `git-push-protected`, then GitHub branch protection (`docs/developer/branch-protection.md`) |
| The user knows what each commit holds | `scripts/commit-summary.py`, and the question in chat before each commit (step 3) |
| Commit and PR title format | commitlint, in pre-commit and CI |
| Draft PR after push | the `open-pr` workflow |
| The agent leaves the worktree after the push (step 5) | the `Stop` hook `scripts/worktree-exit-check.py`: it blocks the stop once while the session is in a worktree that is clean and pushed, and tells the agent to call `ExitWorktree` (`keep`). It is in the global settings layer, so it covers ai-coding, rigpl-erpnext and rohit-common. |
| A PR is always created as a draft | guard rule `gh-pr-create-not-draft` |
| The agent never marks a PR ready | guard rule `gh-pr-ready`, and the `gh pr ready` deny rule in `standards/claude-settings.json` |
| No merge by the agent, except of approved work | the `gh pr merge` ask rule in `standards/claude-settings.json`; `scripts/approved-pr.py` checks the approval, the files and CI |
| The user knows that a session waits | the `scripts/wait-alert.py` hook sends "work done" at once and reminds by Telegram while a session waits (`docs/specs/telegram-messages.md`) |
| No merge before the tests pass | GitHub refuses to merge a draft, and branch protection requires the `lint` check (`docs/developer/branch-protection.md`) |
| The user can add work to an open draft PR (one PR, several issues) | `scripts/pr-preview.py` lists the drafts; the question comes from the guard rule `gh-pr-create-ask` |
| A new PR while a draft PR is open needs the user's go-ahead | `scripts/pr-preview.py`, the guard rule `gh-pr-create-draft-exists`, and the draft check in `open-pr.yml` |
| The user is asked before a PR is created | `scripts/pr-preview.py` and the guard rule `gh-pr-create-ask` |
| Merged branches are deleted, nothing else | GitHub `delete_branch_on_merge`, `gh poi`, `scripts/branch-check.py`; the session hook suggests the setup |
| A merged PR closes every issue its commits name | `open-pr.yml` writes `Closes #N` for the branch issue and for each `(#N)` in the commit subjects |
| Every issue has a priority label | guard rule `gh-issue-create-no-priority`; `scripts/check-env.py` names the old ones |
| The next issue is suggested after a merge | `scripts/after-merge.py` calls `scripts/next-issue.py` |
| Work is not built twice | `scripts/issue-status.py` |
| Issues and epic are updated after a merge | `scripts/after-merge.py` lists what to update; the `after-merge` step in every workflow |
| No new work after a merge before `/clear`, or before the user says `continue without clear` | `scripts/lib/cleargate.py`: the prompt hook repeats it, the guard denies new work |
| No new branch while an old one is unfinished | guard rule `old-branches-unfinished` |

The workflow steps and the model tier for each are in `standards/WORKFLOWS.md`. Every workflow has the steps `issue`, `push`, `pr`, `merge`, `after-merge` and `cleanup`.
