# Session names

A Claude Code session name starts with the prefix of the repo it works in. The
user chooses the rest of the name.

| Repo | Prefix | Example |
|---|---|---|
| ai-coding | `aic-` | `aic-session-names` |
| rigpl-erpnext | `rig-` | `rig-sales-invoice-fix` |
| rohit-common | `rc-` | `rc-env-check` |

- Use lowercase letters, digits and `-`.
- `scripts/loop-next.py` names its sessions `aic-<issue>-next-<number>`. Do not ask for these.
- When a session starts without a name, or the name has no prefix, ask the user
  for the name and add the prefix. Do not choose the rest of the name yourself.
