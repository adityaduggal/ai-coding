---
title: One PR for several issues
status: done
created: 2026-12-11
updated: 2026-12-15
---

## Why

A small PR for each issue costs a review, a merge and a cleanup each time. Issue #100.

## Design

- `scripts/pr-preview.py` lists the user's open draft PRs (not this branch's) and the commands to add the work to one: cherry-pick onto its branch, push, add a `closes #N` keyword to its body.
- The guard question of `gh-pr-create-ask` names the option.
- `rules/gh-workflow.md` step 5 has the rule. Only the user decides.
- No new tool: `gh pr list --draft` and plain git do it.

## Tasks

- [x] `pr-preview.py` lists draft PRs, with tests
- [x] Rule, guard message, `docs/developer/open-pr.md`
- [x] #143: with an open draft, the agent never decides; guard rule `gh-pr-create-draft-exists`, and `open-pr.yml` opens no PR

## Open Questions

- The `Closes` keywords for the added issues are written by hand until #98 (PR #99) merges.
