# Open a pull request on push

`.github/workflows/open-pr.yml` opens a draft pull request when a branch is
pushed and has none. It never merges. Spec: `docs/specs/open-pr-workflow.md`.

## What it does

On a push to any branch except `master`, `main` and `version-*`, unless a bot pushed it
(the loop opens its own pull request, `docs/specs/self-improving-loop.md`):

1. It skips the branch if a pull request exists in any state.
1a. It skips the branch if the pusher has another open draft PR, and prints a notice. The user then adds the work to that draft, or opens a PR by hand. The agent never decides between the two (`rules/gh-workflow.md` step 5).
2. The title is the subject of the first commit on the branch.
3. The body is `.github/pull_request_template.md`, with `Closes #N` filled in
   when the branch is named `<type>/<issue#>-<slug>` and for each `(#N)` in the commit
   subjects (one `Closes` keyword for each issue, as GitHub needs), then the commit list.
4. It opens a draft pull request against the default branch.

## One PR for several issues

Before a new PR, `scripts/pr-preview.py` lists your open draft PRs. A draft that
holds a related issue can take the new work, so one PR closes several issues
(`rules/gh-workflow.md` step 5). Steps, with N the draft PR and B its branch:

1. `git switch B && git cherry-pick <base>..<work branch> && git push`
2. `gh pr edit N --body "<old body>, closes #<new issue>"`
3. Delete the work branch: `git branch -D <work branch>`

## Turn it on (once for each repo)

The repo must allow Actions to create pull requests:

```sh
gh api -X PUT repos/adityaduggal/ai-coding/actions/permissions/workflow \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
gh api repos/adityaduggal/ai-coding/actions/permissions/workflow
```

Without it the job fails with "GitHub Actions is not permitted to create or
approve pull requests". Nothing else is harmed.

## Merge

When the checks pass and you have read the diff:

```sh
gh pr ready <number> && gh pr merge <number> --squash   # add --auto only when the repo allows auto-merge
```

The repo then deletes the branch. After GitHub shows the PR merged, end the session that owns the worktree, then run `gh poi` to delete the local branch and its worktree.

## Limits

- A pull request opened with `GITHUB_TOKEN` does not start `pull_request`
  workflows. `ci.yml` also runs on `push`, so the `lint` check still exists for
  the same commit.
- A branch whose pull request is merged gets no new one. Start a new branch.
