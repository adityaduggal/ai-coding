# ai-coding

Central repo for the rules and conventions that govern how AI coding agents
(Claude, Codex, etc.) work across my projects — token-saving practices,
CLAUDE.md/AGENTS.md conventions, and reusable templates.

## Layout

- `CLAUDE.md` — root-level rules that apply to this repo itself.
- `rules/` — topic-specific rule files (token savings, review conventions,
  commit style, etc.), one file per topic.
- `templates/` — starter CLAUDE.md/AGENTS.md snippets meant to be copied
  into other repos as a baseline.

## Guides

- For everyone:
  - [keep your Windows computer clean](docs/user/clean-windows.md)
  - [approve an issue and stop the loop](docs/user/approve-and-stop.md)
  - [read the Telegram messages](docs/user/telegram-messages.md)
- For power users and administrators:
  - [clean a machine](docs/admin/clean-machine.md)
  - [set up a new machine](docs/admin/new-machine.md)
  - [set up Telegram](docs/admin/telegram.md)
  - [a session waits or stops, or a merge is refused](docs/admin/fix-a-stopped-session.md)
- For developers: [`docs/developer/`](docs/developer/)

## Usage

Pull a template from `templates/` into a new project's `CLAUDE.md`, then
trim it to that project's needs. Shared rules that should apply everywhere
live in `rules/` and get referenced from each project's own CLAUDE.md.
