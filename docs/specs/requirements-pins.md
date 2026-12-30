---
title: Requirements pin-clash check
status: done
created: 2026-12-30
updated: 2026-12-30
---

# Requirements pin-clash check

## Why

An app requirement must not clash with a frappe or erpnext v13 pin (#28,
`frappe-apps-governance.md` section 4).

Reuse: `scripts/find-existing.py requirements pin conflict check` found nothing
for this job. `pip` and `uv pip compile` can resolve all three files together, but
they resolve every dependency of frappe and erpnext: slow, and they fail for
reasons that are not the app's. We compare only the pins.

## Design

`scripts/check-requirements.py [app requirements] [--upstream FILE ...]`

- Default app file: `requirements.txt`. Default upstream files: `requirements.txt`
  of frappe and erpnext on `version-13`, from GitHub.
- A clash: an exact pin (`==`) on one side does not match the specifier of the
  same package on the other side. Two ranges are not compared.
- Comments, pip options, URL lines and lines with a false environment marker are
  skipped. The marker is read with the Python that runs the script.
- Exit codes: 0 no clash, 1 clash, 2 error.
- Needs the `packaging` library. Python 3.8.

## Tasks

- [x] `scripts/check-requirements.py` and tests

## Open Questions

- Running it in the CI of the apps is a follow-up issue.
