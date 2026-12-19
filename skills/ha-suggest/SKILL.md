---
name: ha-suggest
description: Judge and rank Home Assistant automation suggestions. Use when you propose new automations from an inventory of the house, in the ha-suggest workflow, or when the user asks what to automate.
---

# Suggest Home Assistant automations

Input: the T0 inventory (entities by area and domain, existing automations, unused sensors and devices). Output: a short ranked list. The user picks. Write nothing to Home Assistant here.

## Judge each idea

Keep an idea only when all four are true:

1. **Real trigger.** A sensor, event or schedule that exists in the inventory. Do not invent an entity.
2. **Repeated need.** The user does it by hand, or it saves a regular check. One-off ideas are dropped.
3. **Not a duplicate.** No existing automation, script or blueprint covers it. If one nearly does, suggest a change to it instead.
4. **Safe to fail.** If the automation misfires, nothing is harmed. An idea that needs a critical domain (`rules/home-assistant.md`) stays only with a stated reason, and is marked T3.

## Rank

Rank by gain, then by how little can break. For each suggestion write one block:

- **Name** and one line of what it does.
- **Gain**: time saved, energy saved or risk avoided.
- **Entities**: the real entity ids it uses.
- **Writes**: the tier of each write (T1 to T3).
- **Can break**: what a wrong trigger or a missing entity does.

Give at most seven. Start with the ones that use only T1 writes.

## Gotchas

- An unused sensor is a prompt, not a trigger. Ask what it should do before you suggest a use.
- A suggestion that needs a new helper or integration says so, and counts that as a second change.
- Follow `home-assistant-best-practices` for how to build the picked ones: native triggers and conditions, `entity_id` not `device_id`.
- If the inventory is empty or partial, say what is missing and stop. Do not guess entities.
