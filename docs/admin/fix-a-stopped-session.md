# Fix a session that waits or stops, or a refused merge

**For:** the administrator.

## A session waits

1. Find it with `claude agents`.
2. Open it with `claude attach <id>`.
3. Answer the question, or allow or deny the request.

To end it, run `claude stop <id>`.

## The next session does not start

The message says `no next session for #N` and gives the reason.

| Reason | Fix |
|---|---|
| `the file ~/.config/aic-loop/stop exists` | Remove the file, if you want the loop to go on |
| `the Claude limits` | Wait. Check with `python3 ~/ai-coding/scripts/loop-usage.py` |
| `session <id> still runs or waits for you` | Answer it, or stop it |
| `5 sessions ran for this approval` or `the last 2 sessions ended without a merge` | Find why. Then remove the label `approved` and add it again |
| `clean up first` | Run `python3 ~/ai-coding/scripts/branch-check.py` and follow its commands |
| The issue is not approved | Run `python3 ~/ai-coding/scripts/loop-approval.py` to see why |
| `does not have "autonomous": true` | The loop is off on `master` |

## A script says the Claude login ends

```sh
claude auth status --json
claude auth login
```

## A merge is refused

Ask what stops it. This command changes nothing:

```sh
python3 ~/ai-coding/scripts/approved-pr.py merge <pr> --check
```

| Reason | Fix |
|---|---|
| `no approved issue for #N` | Approve the issue, or merge on GitHub yourself |
| `these files wait for the owner` | Read the changes and merge on GitHub yourself |
| `the check ... still runs` | Wait, then try again |
| `the check ... is FAILURE` | Fix the failure in the session, then push again |
| `GitHub says CONFLICTING` or `UNKNOWN` | Update the branch, or try again in a minute |
| `it is not open` | Nothing to merge |

After your own merge, a session cleans up with `python3 ~/ai-coding/scripts/after-merge.py <pr>`. The next session start also does it.

## The guard denies a command or an edit

Read the message. It names the rule and the fix. The rules are in [guardrails.md](../developer/guardrails.md).

If the environment check fails, run `python3 ~/ai-coding/scripts/check-env.py <repo>`. Fix each line. See [env-check.md](../developer/env-check.md).

GitHub rules for `master` are in [branch-protection.md](../developer/branch-protection.md).
