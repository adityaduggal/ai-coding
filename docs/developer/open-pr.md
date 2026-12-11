# Open a pull request on push

`.github/workflows/open-pr.yml` opens a draft pull request when a branch is
pushed and has none. It never merges. Spec: `docs/specs/open-pr-workflow.md`.

## What it does

On a push to any branch except `master`, `main` and `version-*`:

1. It skips the branch if a pull request exists in any state.
2. The title is the subject of the first commit on the branch.
3. The body is `.github/pull_request_template.md`, with `Closes #N` filled in
   when the branch is named `<type>/<issue#>-<slug>` and for each `(#N)` in the commit
   subjects (one `Closes` keyword for each issue, as GitHub needs), then the commit list.
4. It opens a draft pull request against the default branch.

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
gh pr ready <number> && gh pr merge <number> --squash
```

The repo then deletes the branch. Run `gh poi` to delete the local branch.

## Limits

- A pull request opened with `GITHUB_TOKEN` does not start `pull_request`
  workflows. `ci.yml` also runs on `push`, so the `lint` check still exists for
  the same commit.
- A branch whose pull request is merged gets no new one. Start a new branch.
