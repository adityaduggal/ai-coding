---
title: Documentation standard for the apps
status: in-progress
created: 2026-08-31
updated: 2026-12-30
---

# Documentation standard for the apps

## Why

A pull request can change an app and leave its docs wrong (#41). Nobody has
written who the docs are for, or what a page holds (#69). The writing work
(#66, #67, #68) needs both answers first.

The owner asked for a ready skill instead of our own text (#41). Candidates
checked on 2026-12-30:

| Candidate | What it gives | Choice |
|---|---|---|
| `documentation-writer` (github/awesome-copilot) | Page types: tutorial, how-to, reference, explanation | Chosen: MIT licence, in the `frappe-app` layer |
| `doc-coauthoring` (anthropics/skills) | A workflow to write one document with a user | Rejected: no page structure |

No candidate covers screenshots, so the asset rules below are our own.

## Design

### Audiences

| Audience | Who | What they do with the docs | Folder |
|---|---|---|---|
| Developer | Changes the app code | Set up a bench, find the code, test, release | `docs/developer/` |
| Manager | Runs the app for the company | Install, update, back up, set up, fix a failed job | `docs/sysadmin/` |
| User | Does daily work in Desk | Follow a task from start to end | `docs/user/` |

The manager docs stay in `docs/sysadmin/`. Both apps and `scripts/docs-index.py`
already use that folder name. `docs/ai/` is for agents and `docs/designs/` holds
specs. `docs-index.md` defines all the folders.

Install, update, backup and restore pages are manager pages. A developer page
links to them and does not copy them. The local bench setup is a developer page,
because only developers use it.

### Pages of each app

| Folder | One page for each | Pages |
|---|---|---|
| `docs/developer/` | Task or app part | Bench setup, module overviews, hooks and patches, tests, release |
| `docs/sysadmin/` | Task | Install, update, backup and restore, settings, scheduled jobs, upgrade notes |
| `docs/user/` | Module | One page with a section for each task of the module |

### Page templates

Each app has `docs/_templates/` with one file for each row. The sections are
`##` headings, in this order.

| Template | Sections |
|---|---|
| `developer.md` | Purpose, Before you start, Steps, Check the result |
| `module-overview.md` | Purpose, DocTypes and reports, Hooks and jobs, Where the code is |
| `sysadmin.md` | Purpose, Before you start, Steps, Check the result, If it fails |
| `user.md` | Purpose, Who can do this, then one section for each task |

A user task section holds numbered steps, one screenshot for each step that
changes the screen, one GIF of the main flow and a shot list. The maintainer
records the GIFs from the shot list.

### Screenshots and GIFs

- Files are in `docs/assets/<audience>/`, named `<module>-<step>.png`.
- Images are PNG or WebP, at most 2 MB.
- GIFs are at most 5 MB, 15 seconds and 1280 px wide.
- Every image has alt text.
- No screenshot shows customer data. Take screenshots on the dev site.

`docs/assets/README.md` in each app repeats these rules.

### Doc impact

Each pull request says if the docs changed. The pull request template has the
checkbox. A pull request that changes app code also changes docs or a README, or
has the label `no-docs-needed`.

### CI checks

One reusable workflow in ai-coding runs in each app, on every push and pull
request:

| Check | Fails when |
|---|---|
| `markdownlint-cli2` | A lint rule fails. MD045 is on: every image needs alt text |
| `lychee` | A link or an image link does not resolve |
| Asset size | A file in `docs/assets/` is over its limit |
| Docs required (pull requests only) | App code changed, no docs or README changed and there is no `no-docs-needed` label |

## Tasks

- [x] This standard: audiences, pages, templates, assets and doc impact
- [x] Doc-impact checkbox in the pull request template
- [x] `no-docs-needed` label in `standards/labels.yml`
- [x] `documentation-writer` in the `frappe-app` layer of `standards/skills.json` (MIT, read at ea86873)
- [x] Reusable workflow `docs-check-reusable.yml` with `scripts/docs-check.py` and tests
- [ ] Each app: `docs/_templates/`, `docs/assets/README.md` and a call to the workflow

## Open Questions

None.
