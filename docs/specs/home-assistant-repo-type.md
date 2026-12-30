---
title: Repo type home-assistant
status: draft
created: 2026-12-19
updated: 2026-12-19
---

## Why

`standards/layers.json` lists the type `home-assistant`, but the env check, the
prompt hook and the setup scripts do not know it. `env-prompt.py` skips the
repo, so nothing is enforced for haos-control. Issues #174, #175 and #176 close
the gap. The access rules are in `docs/specs/home-assistant-governance.md`.

## Design

### Type detection (#174)

- `layers.resolve()` reads `type` from `ai-coding.json` too. A new repo has no
  `configuration.yaml` yet, so file detection alone fails. The layers are the
  union of both sources, without duplicates.
- `check-env.py` accepts the type `home-assistant`. The manifest needs
  `base_branch` and `protected_branches`. It does not need `requirements`.
- A `home-assistant` repo gets the common checks (branch, pre-commit, commitlint,
  linters, gitignore) and the env checks below. It gets no bench checks.
- `env-prompt.py` enforces the type like `frappe-app` and `tooling`.
- `env-sync.py --init --type home-assistant` writes `.env.example` and
  `ai-coding.json`. The default base branch is `main`.
- `setup-repo.py --type home-assistant` runs: init, `.env`, gitignore block,
  pre-commit hook, Claude settings and skills, then `check-env.py`.

### Env variables (#175)

| Variable | Meaning | Checked |
|---|---|---|
| `HA_URL` | Server address | LAN host (see below) |
| `HA_TOKEN_READ` | Token of a non-admin user, for T0 and T1 | `GET <HA_URL>/api/` answers 200 |
| `HA_TOKEN_ADMIN` | Token of an admin user, for T2 and T3 | may be empty |
| `HA_BACKUP_KEY` | Key that encrypts backups | may be empty |
| `GDRIVE_*` | Google Drive backup settings | may be empty |
| `GH_REPO`, `GIT_REMOTE`, `BASE_BRANCH` | As in `standards/env.md` | As in `standards/env.md` |

- Required and non-empty: `HA_URL`, `HA_TOKEN_READ`, `GH_REPO`, `GIT_REMOTE`,
  `BASE_BRANCH`. The others must be named in `.env.example`; their value may be
  empty (the agent starts with the lowest token).
- A LAN host is an IP literal that is private, loopback or link-local, or a
  name that resolves only to such addresses. The check also resolves the name
  with a trailing dot (no DNS search domain). That result must hold all the
  addresses of the name. This applies to `.local` names too. Any other host
  fails with one line: `HA_URL: <host> is not a LAN address`. For a name that
  only the hosts file knows, put the IP address in `HA_URL`.
- The check connects only to the addresses that passed this rule. It does not
  follow redirects. Thus no other host gets the token.
- The `/api/` probe has a 5 second timeout. A 401 fails with
  `HA_TOKEN_READ: Home Assistant refused the token`. An unreachable server fails
  with `HA_URL: cannot reach <host>`.
- No check prints a token, not in a failure line and not in an exception text.

### Secrets (#176)

- `.gitleaks.toml` gets rules for the Home Assistant long-lived token (a JWT with
  the Home Assistant issuer claim shape), the Google OAuth client secret and the
  Google refresh token.
- `standards/gitignore-home-assistant.txt` holds the lines for the type:
  `secrets.yaml`, `*.tar`, `.storage/`, Google credential JSON files
  (`client_secret*.json`, `credentials.json`, `token.json`,
  `service-account*.json`), `ha/inventory/`.
- `sync-gitignore.py` and `check-env.py` add them to the managed block only when
  `ai-coding.json` says `home-assistant`. A tracked file that the lines name is a failure.
- Each rule has a test that fails when the rule is removed.

## Tasks

- [x] #174: `layers.py` reads the manifest type; `check-env.py`, `env-prompt.py`,
      `env-sync.py`, `setup-repo.py` support the type; docs and `standards/env.md`
- [x] #175: `.env.example` names, LAN check, `/api/` probe, no token in output
- [x] #176: gitleaks rules, gitignore block, `sync-gitignore.py`, tests

## Open Questions

- None. Remote access to Home Assistant is out of scope (governance spec, section 5).
