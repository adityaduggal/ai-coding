# AGENTS.md

AI rules for this Home Assistant repo. The shared rules are in the ai-coding repo.

## Rules

- Before the first code change, run the env check: `ai-coding/rules/env-check.md`.
- Any call to the Home Assistant server: `ai-coding/rules/home-assistant.md` (tiers, confirm before write).
- Every change: gh issue, branch, micro-commits, PR, user merges, cleanup (`ai-coding/rules/gh-workflow.md`).
- Commits, branch names, labels: `ai-coding/standards/GIT-STANDARDS.md`.
- Never commit `.env`, `secrets.yaml`, tokens or backups (`.gitignore`, gitleaks).
- `AGENTS.md` is the only agent rules file. After you edit it, run
  `python3 <ai-coding>/scripts/sync-agent-files.py <repo root>`.

## Workflow

- Spec-driven: write the spec in `docs/specs/` before the change (`docs/specs/README.md`).
