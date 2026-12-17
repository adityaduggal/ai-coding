# Branches

The steps are in ai-coding `rules/gh-workflow.md` and `rules/git-branches.md`. This file adds the app facts.

- The base branch is `base_branch` in `ai-coding.json`, for example `version-13`.
- The remote is `GIT_REMOTE` in `.env`. It is often `upstream`, not `origin`.
- Pass the base to `gh pr create`: `--base version-13`. The GitHub default branch of an app can be `master`, and `gh` then targets it.
