# Git standards

These rules apply to ai-coding, rigpl-erpnext and rohit-common. They apply to humans and to all agents.

## Commit format

```
<type>(<optional scope>): <subject> (#<issue>)

<body: why the change is needed>
```

- Write the subject in the imperative, in lower case, without a final period.
- Put the issue number at the end of the subject.
- The body says why, not what. The diff shows what.
- commitlint checks every commit and every PR title. The config is `commitlint.config.js`. It follows the frappe config.

## Commit types

- `build`
- `chore`
- `ci`
- `docs`
- `feat`
- `fix`
- `perf`
- `refactor`
- `revert`
- `style`
- `test`

## Atomic commits

- One commit makes one logical change.
- Each commit leaves the tests green.
- Do not mix a refactor, a fix and a feature in one commit. Do not mix code and unrelated docs.
- Squash-merge the PR. The PR title is the commit subject on the base branch, so it follows the same format.

## Unformatted files

If a change touches a file that is not formatted, make a `style:` commit first. That commit only formats the file. The change commit comes after it, so its diff shows only the change.

## Branches

- Name a branch `<type>/<issue#>-<slug>`, for example `feat/8-git-standards`. The type is one of the commit types.
- Branch from `version-13`. When `version-13-hotfix` becomes the default branch, branch from that instead (`rules/git-branches.md`).
- Do not commit to `version-13`. The `no-commit-to-branch` pre-commit hook blocks it. In ai-coding it blocks `master`.
- `version-12` is frozen. Do not change it.
- Delete a branch after its PR is merged. The cleanup order is in `rules/git-branches.md`.

## Labels and templates

- `standards/labels.yml` is the label list. `scripts/gh-labels-sync.sh` adds or updates the labels in each repo. It never deletes a label.
- Every repo uses the same issue forms and PR template. The PR template asks for a linked issue, test evidence and doc impact.
