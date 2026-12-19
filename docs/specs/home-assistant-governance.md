---
title: Home Assistant governance (haos-control)
status: draft
created: 2026-12-19
updated: 2026-12-19
---

## Why

An agent that can call Home Assistant can unlock a door, disarm an alarm or
restart the server. Home Assistant has no per-action permission model for a
token: a long-lived access token acts as its user, and an admin user can do
everything. Without written rules, each session decides for itself what is safe.

This spec sets one rule set for what an agent may do on a Home Assistant server.
The rules the agent reads are in `rules/home-assistant.md`. This spec holds the
reasons and the rollout. The work is tracked in the haos-control repo
(`app:haos-control`); this spec does not change that repo.

## Design

### 1. Access tiers

Each action belongs to one tier. A higher tier needs more from the user. An
action that fits no tier is T3.

| Tier | Name | What the agent may do | Example | Needs |
|---|---|---|---|---|
| T0 | Read | Read states, history, logbook, logs and config. Run config check and template render. | Read `sensor.living_room_temperature`; list automations that use it. | Nothing. |
| T1 | Control | Call services of non-critical domains. | `light.turn_on` for the living room; `media_player.pause`. | Nothing the first time for a named entity. Confirm for a group, an area or "all". |
| T2 | Configure | Change config that can be reverted from git: automations, scripts, scenes, helpers, dashboards. Reload it. | Add an automation that turns the porch light on at sunset. | Confirm with the diff before each write. |
| T3 | Admin and critical | Critical-domain services, restart or stop, add-ons, backups and restore, users, tokens, integrations, network. | `lock.unlock` on the front door; `homeassistant.restart`. | Confirm each action in the same session, naming the entity and the effect. |

### 2. Critical domains

A service call in these domains is T3, even when it looks small:

- `lock`, `alarm_control_panel`, `siren`: access and safety.
- `cover` for a garage door or gate, `valve` for water or gas.
- `camera` and `media_player` `play_media` to a speaker that faces outside: privacy.
- `climate` or `water_heater` set to a value outside the range the user set.
- `homeassistant`, `hassio`, `backup`, `person`, `auth`: the system itself.
- `shell_command`, `python_script`, `pyscript`: they run code on the host.

The list is a file in haos-control, so a repo can add a domain. It never removes
one here.

### 3. Confirm before write

- T2 and T3 write nothing until the user says yes to that action in the same
  session. A yes for one action does not cover the next.
- A T2 write shows the diff of the file or the object. A T3 call states the
  entity, the service and the effect in one line.
- After a T2 write the agent runs the config check, then reloads. It reports
  the check result.
- Config lives in git. A T2 change is a commit the user can revert. The agent
  does not edit config that is not in git.
- The agent never works around a refusal: not with a script, a template or a
  second service that does the same thing.

### 4. Token handling

- The token is a long-lived access token in `HA_TOKEN`, with the server in
  `HA_URL`, both in the git-ignored `.env`. `.env.example` has the names only.
- The agent never prints, logs, commits or sends the token, and never puts it in
  a URL, a command line or an issue.
- One token for each tier. The T0 and T1 token belongs to a non-admin user.
  Only the T2 and T3 token belongs to an admin. The agent starts with the lowest
  token and asks for a higher one when the task needs it.
- Revoke a token after the task or on a leak. Rotate the rest every 90 days.

### 5. LAN only to start

- `HA_URL` is a LAN address. No cloud link, no port forward, no reverse proxy
  for the agent in the first phases.
- The agent refuses a `HA_URL` that is a public address.
- Remote access is a later phase and needs its own spec.

### 6. Rollout

| Phase | Adds | Gate to the next phase |
|---|---|---|
| 1 | T0 on the LAN. | A week of use with no token in any log or commit. |
| 2 | T1 for the entities the user lists. | The user has reviewed the logbook of the agent calls. |
| 3 | T2 on a git-backed config. | A reverted change restores the old behaviour. |
| 4 | T3, each action confirmed. | The user decides. This tier may stay off. |

## Tasks

- [ ] `rules/home-assistant.md`: the rules the agent reads.
- [ ] Link the rules from `AGENTS.md`; run `scripts/sync-agent-files.py`.
- [ ] haos-control: the critical-domain list as a file, the tier check in code.
- [ ] haos-control: `.env.example` with `HA_URL` and one token name per tier.

## Open Questions

- Does the T1 first-use rule need a stored allow-list of entities, or is the
  user's message enough?
- Should T3 stay off in phase 4 for `lock` and `alarm_control_panel`, so the
  agent can only read them?
