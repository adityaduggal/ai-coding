---
title: Docs folders and links in the apps
status: in-progress
created: 2026-12-30
updated: 2026-12-30
---

# Docs folders and links in the apps

## Why

The two apps keep docs in different folders, and nothing links the pages (#40).

`scripts/find-existing.py` found no tool for an index of a docs folder. A site
generator such as MkDocs builds a site. These docs are read on GitHub and in the
editor.

## Design

Folders in each app (decided by the owner on #40):

| Folder | Content |
|---|---|
| `docs/user/` | Users |
| `docs/sysadmin/` | System administrators: install, update, backup, setup |
| `docs/developer/` | Developers |
| `docs/designs/` | Specs and design notes |
| `docs/ai/` | Agent reference |

`docs/superpowers/` stays, because the skills write there.

`scripts/docs-index.py [repo] [--check]` writes `docs/index.md`, one section for
each folder, with the first heading of each page as the link text. It adds a line
back to the index at the top of each page. It keeps the text of `index.md`
outside its block. The guides in `<app>/docs/user/` stay: Desk shows them. The
index lists them under Users and adds no line to them. `--check` writes nothing and exits 1 when a file is stale.

## Tasks

- [x] `scripts/docs-index.py` with tests
- [ ] Move the folders in rigpl-erpnext and add `CONTRIBUTING.md`
- [ ] Move the folders in rohit-common and add `CONTRIBUTING.md`

## Open Questions

- Page templates and asset rules come with #69.
