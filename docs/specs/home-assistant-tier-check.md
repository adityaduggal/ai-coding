---
title: Tier check in the guard for Home Assistant
status: draft
created: 2026-12-19
updated: 2026-12-19
---

## Why

Every `mcp__ha-mcp__*` write tool is in the global deny list of
`standards/claude-settings.json`. Even `light.turn_on` is blocked, so in a
Home Assistant repo the agent cannot control the house. A permission rule matches
a tool name, but the tier of `ha_call_service` depends on its domain and target.
`docs/specs/permissions-over-guard.md` prefers permissions with a small guard:
permissions keep the tool lists, and the guard handles only what a name cannot
say. Issue #179. Tiers: `docs/specs/home-assistant-governance.md`.

## Design

### Layers

- Outside a `home-assistant` repo, the guard rule `ha-mcp-read-only` (global
  layer) still denies every write, service and system tool. It has
  `"unless_layer": "home-assistant"`, so it does not fire in a Home Assistant repo.
- The tool lists move from the `global` layer of `standards/claude-settings.json`
  to a new `home-assistant` layer. `sync-settings.py <repo>` writes them to the
  repo. A `retired` block under `global` removes the old entries from
  `~/.claude/settings.json`.
- In the `home-assistant` layer:
  - `allow`: the read tools, and the service tools `ha_call_service`,
    `ha_call_event` and `ha_bulk_control`. The guard decides these.
  - `ask`: every T2 and T3 tool, and the file and camera tools. A permission
    prompt is the second barrier: a guard failure still asks.
  - `deny`: empty. A tool that fits no tier is not listed, so Claude Code asks (T3).

### Guard rules (layer `home-assistant`)

| Rule | Fires for | Action |
|---|---|---|
| `ha-mcp-critical-domain` | `ha_call_service`, `ha_call_event`, `ha_bulk_control` that name a critical domain, or an entity of one | ask (T3) |
| `ha-mcp-group-control` | the same tools with an `area_id`, `floor_id`, `label_id`, the entity `all`, or two or more entities | ask (T1 for a group) |
| `ha-mcp-t2-config` | `ha_config_set_*`, `ha_config_remove_*`, `ha_config_delete_*`, `ha_write_file`, `ha_delete_file`, `ha_reload_*` | ask (T2: show the diff) |
| `ha-mcp-t3-admin` | `ha_restart`, `ha_manage_*`, `ha_dev_manage_*`, `ha_set_integration`, `ha_set_device`, `ha_remove_device`, `ha_remove_helpers_integrations`, `ha_report_issue` | ask (T3) |

A call that no rule fires for is T1 on one entity: it runs. `light.turn_on` for one
entity runs. `lock.unlock` asks and the message names `lock.unlock` and the
entity. `homeassistant.restart` asks.

- The ask message of a service call holds the call: `<domain>.<service>` and the
  entity ids found in the input, so the user sees the entity and the effect.
- The critical domains are the list in the rule (`rules/home-assistant.md`). A repo
  adds domains in `policy/critical-domains.yaml` under `domains:`. The guard
  takes the union, so a repo never removes one.

```yaml
domains:
  - garage_door
```

## Tasks

- [x] `claude-settings.json`: `home-assistant` layer, `retired` for global, tests
- [x] `guardrails.json`: `home-assistant` rules and `unless_layer` on the global rule
- [x] `guard.py`: `unless_layer`, call detail in the message, the repo policy file, the group check
- [x] Tests for each tier (`tests/test_guard_ha_mcp.py`)
- [x] `rules/home-assistant.md` names the tier check

## Open Questions

- The guard fails open on an error (`guard.py` `main`). The `ask` permissions keep T2
  and T3 tools safe. A critical service call is then not asked. Should the guard
  fail closed for `mcp__*__ha_*` tools?
