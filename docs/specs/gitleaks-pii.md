---
title: Secrets and personal IDs with gitleaks
status: in-progress
created: 2026-12-10
updated: 2026-12-10
---

## Why

Issue #57: Aadhaar, PAN, IFSC and bank account numbers must never reach a
commit, issue or comment, and the repos are public. Secrets (keys, tokens) have
the same rule.

Today two tools cover this: gitleaks in CI (secrets) and our own
`scripts/pii-scan.py` (110 lines, tests, `standards/pii.json`) for personal
IDs. gitleaks already reads custom regex rules from a TOML file, scans staged
changes, history and `stdin`, has an official pre-commit hook and a GitHub
Action, and has an inline `gitleaks:allow` comment. One tool and one config
replace both.

## Design

`.gitleaks.toml` at the repo root extends the default gitleaks rules and adds:

| Rule | Matches |
|---|---|
| `india-pan` | a PAN: five letters, four digits, one letter |
| `india-aadhaar` | 12 digits after a word such as `aadhaar` or `uid` |
| `india-aadhaar-grouped` | 12 digits written as `NNNN NNNN NNNN` |
| `india-ifsc` | an IFSC code after the word `ifsc` |
| `india-bank-account` | 9 to 18 digits after `account`, `a/c`, `acct` or `bank` |

Use of the tool:

- **Commit:** the gitleaks pre-commit hook (`.pre-commit-config.yaml`) scans the staged diff.
- **CI:** the existing `gitleaks` job scans the history with the same file.
  The `pii-scan` job is removed.
- **Posts:** the guard check `no-pii` pipes the text of a `gh` post, `gh api`
  call, commit message or `--body-file` into `gitleaks stdin`.
- **False positive:** add the comment `gitleaks:allow` on the line.

Other repos copy `.gitleaks.toml` and use the gitleaks hook:

```yaml
- repo: https://github.com/gitleaks/gitleaks
  rev: v8.30.1
  hooks:
    - id: gitleaks
```

### What we lose

The old scan checked the Aadhaar check digit (Verhoeff), so a random 12-digit
number did not match. gitleaks has no checksum step. The new rules need a
keyword, or the grouped `NNNN NNNN NNNN` shape, instead. A bare 12-digit
Aadhaar with no keyword is no longer found.

If the `gitleaks` binary is not installed, the guard check does not fire: the
pre-commit hook and CI still catch the number. Install it with
`docs/developer/guardrails.md`.

### History

The old `standards/pii.json` held a fake test string that matches the grouped
Aadhaar rule. It stays in history, so `.gitleaksignore` lists its fingerprint.

### Removed

`scripts/pii-scan.py`, `standards/pii.json`, `tests/test_pii_scan.py`,
`.pre-commit-hooks.yaml` (it only held `pii-scan`) and the `pii-scan` CI job.

## Tasks

- [x] `.gitleaks.toml` with the five rules, and `tests/test_gitleaks_config.py`
- [x] Guard check `no-pii` uses `gitleaks stdin`
- [x] `.pre-commit-config.yaml` with the gitleaks hook
- [x] Remove `pii-scan.py`, `pii.json`, its test, `.pre-commit-hooks.yaml` and the CI job
- [x] CI installs gitleaks for the config test
- [x] Update `docs/developer/guardrails.md`

## Open Questions

- Should the guard fail closed when `gitleaks` is missing? It would block every
  `git commit` on a machine without it, so the answer here is no.
