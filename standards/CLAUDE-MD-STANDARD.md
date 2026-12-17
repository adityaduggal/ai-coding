# CLAUDE.md standard

The single highest-leverage token rule, because CLAUDE.md loads into every
session on every project, whether it's needed that turn or not. See
`docs/developer/architecture.md` §1 for the full token model this sits in.

## Rule 1 — 80-line hard cap

`AGENTS.md` and `CLAUDE.md` must be **80 lines or fewer**. Enforced by `scripts/agent-docs-lint.py`
in CI (see §"Enforcement" below) — this is not a guideline, it's a build gate.

### Why 80

Every line in CLAUDE.md is paid for on every session, whether that turn needs
it or not. A project with real complexity still fits its *pointers* in 80
lines; it just can't fit its *content* there. That's the point.

### What belongs in CLAUDE.md

- Pointers to other files (`rules/`, `standards/`, `docs/`), not the rule
  content itself.
- Project-specific facts an agent can't derive by reading the code: test
  command, lint command, what's off-limits, commit style.
- Nothing that's already discoverable from the repo (file layout, language,
  framework — an agent can `ls`/`grep` for those).

### What doesn't

- Full rule bodies — link to them instead (`rules/token-savings.md`, not a
  copy of its contents).
- Anything that changes per-feature or per-branch — that belongs in a plan
  file on disk, not in the always-loaded file.
- Duplicated content that also lives in `standards/` or `docs/` — one source
  of truth, referenced, not repeated.

## Enforcement

`scripts/agent-docs-lint.py` checks a repo root. It fails when `AGENTS.md`
or `CLAUDE.md` is over the line cap, or when a `SKILL.md` in `.claude/skills`,
`.agents/skills` or `skills` breaks a hard rule (`docs/specs/skill-guidelines.md`).
A vendored skill (`SOURCE.md` next to it) only warns. It needs only Python 3.8.
In ai-coding it runs in pre-commit and CI.

Do not copy the script into another repo. Call the ai-coding copy at a pinned
commit, so every repo uses the same checker:

```yaml
# .github/workflows/ai-docs.yml in an app repo
- uses: actions/checkout@v4
- uses: actions/checkout@v4
  with:
    repository: adityaduggal/ai-coding
    ref: <pinned commit sha>
    path: .ai-coding
- run: python3 .ai-coding/scripts/agent-docs-lint.py . --max-chars 500
```

Or run it locally:

```bash
python3 scripts/agent-docs-lint.py                     # this repo
python3 scripts/agent-docs-lint.py ~/v12/apps/rohit_common
python3 scripts/agent-docs-lint.py . --max-chars 500   # also cap AGENTS.md size
```

This is the first rule from `docs/developer/architecture.md` to move from
"documented" to "enforced." The rest of the standards in that doc follow the
same pattern: write the rule in `standards/`, ship the checker in `scripts/`,
wire it into CI — never leave a rule as prose alone if a script can hold the
line instead.
