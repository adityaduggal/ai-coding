# Home Assistant rules

What an agent may do on a Home Assistant server. The reasons and the rollout are
in `docs/specs/home-assistant-governance.md`. These rules apply to every call to
a Home Assistant server, whatever the repo.

## Tiers

Find the tier of the action first. An action that fits no tier is T3. Start with
the lowest token (`HA_TOKEN` for each tier, see Token).

| Tier | Allowed | Example | Needs |
|---|---|---|---|
| T0 Read | Read states, history, logbook, logs, config. Config check, template render. | Read `sensor.living_room_temperature`. | Nothing. |
| T1 Control | Services of non-critical domains. | `light.turn_on` for the living room. | Confirm for a group, an area or "all". |
| T2 Configure | Reversible config in git: automations, scripts, scenes, helpers, dashboards. Reload. | Add an automation for the porch light at sunset. | Confirm with the diff, each write. |
| T3 Admin and critical | Critical domains, restart, add-ons, backups, users, tokens, integrations, network. | `lock.unlock` on the front door. | Confirm each action, naming entity and effect. |

## Critical domains

A service in one of these is T3, however small:

- `lock`, `alarm_control_panel`, `siren`.
- `cover` for a garage door or gate, `valve`.
- `camera`, and `play_media` to an outside speaker.
- `climate` or `water_heater` outside the range the user set.
- `homeassistant`, `hassio`, `backup`, `person`, `auth`.
- `shell_command`, `python_script`, `pyscript`.

## What enforces the tiers

In a `home-assistant` repo the guard sorts each call (`docs/specs/home-assistant-tier-check.md`):

- One entity of a plain domain runs: `light.turn_on` for one light.
- A group, an area, a floor, a label, "all" or several entities asks.
- A critical domain asks and names the call and the entity.
- Config tools (T2) and admin tools (T3) ask.
- A repo adds critical domains in `policy/critical-domains.yaml` (`domains:` list) and never removes one.

Outside a `home-assistant` repo, every write, service and system tool is denied.

## Confirm before write

- At T2 and T3, write nothing until the user says yes to that action in this
  session. A yes does not carry to the next action.
- T2: show the diff. T3: say the entity, the service and the effect in one line.
- After a T2 write: run the config check, then reload, and report the result.
- Edit only config that is in git, so the user can revert it.
- When the user says no, stop. Do not do the same thing with a script, a
  template or another service.

## Token

- `HA_URL` and the token of each tier are in the git-ignored `.env`. Never print,
  log, commit or send a token, or put one in a URL, a command line or an issue.
- Use the T0 and T1 token (a non-admin user) first. Ask for the admin token only
  when the task is T2 or T3.
- On a leak, tell the user at once so they revoke it.

## LAN only

- `HA_URL` must be a LAN address. Refuse a public address, a cloud link or a
  tunnel until a spec allows it.
