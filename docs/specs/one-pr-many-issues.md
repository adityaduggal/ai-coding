---
title: One PR for several issues
status: done
created: 2026-12-11
updated: 2026-12-30
---

## Why

A small PR for each issue costs a review, a merge and a cleanup each time. Issue #100.

## Design

- `scripts/pr-preview.py` lists the user's open draft PRs (not this branch's) and the commands to add the work to one: cherry-pick onto its branch, push, add a `closes #N` keyword to its body.
- The guard question of `gh-pr-create-ask` names the option.
- `rules/gh-workflow.md` step 5 has the rule. Only the user decides.
- No new tool: `gh pr list --draft` and plain git do it.

## Approved issues (#222)

- Each issue of the pull request needs an approved issue that covers it. The `Owner files:` lines count together. The files of `always_wait` still wait for the owner.
- At most 3 issues and about 400 changed lines, so that a review stays good.
- `scripts/approved-join.py` lists what can join: same repo, no open `Depends on:` or `Blocked by:` issue, highest priority first, then the lowest number.
- Steps: `rules/gh-workflow.md`, "Work on an approved issue".

## Tasks

- [x] `pr-preview.py` lists draft PRs, with tests
- [x] #222: several approved issues in one PR, `approved-join.py`, rules and docs
- [x] Rule, guard message, `docs/developer/open-pr.md`
- [x] #143: with an open draft, the agent never decides; guard rule `gh-pr-create-draft-exists`, and `open-pr.yml` opens no PR

## Open Questions

- The `Closes` keywords for the added issues are written by hand until #98 (PR #99) merges.
