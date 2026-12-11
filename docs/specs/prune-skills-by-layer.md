---
title: Prune unused skills and plugins at session start by layer
status: done
created: 2026-12-11
updated: 2026-12-11
---

## Why

Each skill description sits in the prompt of every message. A Frappe app
session does not need the skills of other repo types. Issue #94.

## Existing tools

`scripts/find-existing.py` found `egebese/skill-manager` (39 stars) and a few
smaller ones. They guess relevance per project. We already know the layers of a
repo (`standards/layers.json`), so config beats guessing. No tool fits; we
extend `sync-skills.py`.

## Design

- `standards/skills.json` gets a `plugins` map: layer name to the plugin ids
  that stay on in that layer. A plugin that is in the map but in none of the
  repo's layers is off in that repo.
- `skillOverrides` does not cover plugin skills, so a plugin is switched as a
  whole with `enabledPlugins` (`false`).
- Store skills that are in `layers` but not in the repo's layers get
  `skillOverrides: "off"`.
- `sync-skills.py <repo>` writes both keys to the repo's git-ignored
  `.claude/settings.local.json`. It changes only these two keys, and only the
  entries it manages. Other keys and entries stay.
- `sync-skills.py <repo> --check` also exits 1 when an override is missing or
  extra.
- A `SessionStart` hook (global layer, `standards/claude-settings.json`) runs
  `sync-skills.py "$CLAUDE_PROJECT_DIR"` for every session.
- The script prints the tokens saved, counted with `token-report.py`.
- `engineering` and `anthropic-skills` are not installed plugins on this
  machine, so settings cannot control them. They are not in the map.

## Tasks

- [x] Search for an existing tool first
- [x] `plugins` map in `standards/skills.json`
- [x] `sync-skills.py` writes and checks `skillOverrides` and `enabledPlugins`
- [x] Token saving in the output
- [x] `SessionStart` hook in `standards/claude-settings.json`
- [x] Tests, docs (`docs/developer/layers.md`)

## Open Questions

- Does Claude Code apply a settings change that a `SessionStart` hook writes
  in the same session? If not, the change shows in the next session.
