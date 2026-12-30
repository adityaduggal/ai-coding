---
title: Suggest the next issue, with mandatory priority labels
status: in-progress
created: 2026-12-30
updated: 2026-12-30
---

## Why

After a merge, nothing tells the user which of the open issues to take next (#138).

## Design

`scripts/next-issue.py` reads the open issues with one `gh issue list` call and prints the top 3, with the command for a new session. `after-merge.py` calls it. It starts nothing and edits no issue.

Left out: epics, titles that start with `Later:`, and issues with an open `#N` in a `Depends on` or `Blocked by` line. The parser of that line is in `scripts/lib/autonomy.py`, shared with `approved-join.py`.

Order:

1. `priority:P0` to `P3`. No label counts as `P2`, and the output says so.
2. `type:bug` first.
3. `size:XS`, `S`, `M`, `L`, then no size.
4. An issue in the same epic as the closed issue. The epic names both in its checklist.
5. The lowest number.

A priority label is mandatory:

- The guard rule `gh-issue-create-no-priority` denies `gh issue create` without one.
- `check-env.py` names the open issues without one on stderr. It is a note, not a failure: the exit code and stdout do not change, and it says nothing when `gh` fails. `--no-issues` skips the call, for the edit gate and `setup-repo.py`.

## Tasks

- [ ] `scripts/next-issue.py` and tests
- [ ] `after-merge.py` prints the list
- [ ] 4 labels in `standards/labels.yml`
- [ ] Guard rule
- [ ] `check-env.py` note
- [ ] Section in `rules/gh-workflow.md`

## Open Questions

None.
