# Protect `master` on GitHub

The guard stops agents from pushing to `master`. It does not stop you, a
script, or another tool. GitHub branch protection stops everyone. Only a repo
admin can set it, so the user runs the command.

## Set it

Run this once for each repo, with your own repo name. It requires a pull
request and a passing `lint` check, and it blocks force-push and deletion:

```sh
gh api -X PUT repos/adityaduggal/ai-coding/branches/master/protection --input - <<'EOF'
{
  "required_status_checks": {"strict": false, "contexts": ["lint"]},
  "enforce_admins": false,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
EOF
```

- `required_approving_review_count: 0` means a pull request is required but
  nobody has to approve it. You work alone, so this is the right level.
- `enforce_admins: false` lets you merge in an emergency, for example when CI is
  broken. Set it to `true` to remove that exception.
- `lint` is the job in `.github/workflows/ci.yml`. The security jobs run only
  for some layers, so they are not required here.

For a Frappe app, protect `version-N-hotfix` and `version-N` the same way. Change
the branch name in the URL.

## Set it with a ruleset (one command)

`scripts/gh-ruleset.py` applies the ruleset in `standards/ruleset.json`: a pull
request, a passing `lint` check, no force-push, no deletion. The repo admin can
bypass it only through a pull request, so a direct push is rejected. Run it
again to update: it changes the ruleset with the same name.

```sh
python3 scripts/gh-ruleset.py --dry-run adityaduggal/ai-coding master   # show the JSON
python3 scripts/gh-ruleset.py adityaduggal/ai-coding master
python3 scripts/gh-ruleset.py <owner>/<app> version-13 version-13-hotfix
```

Use the ruleset or the branch protection above, not both.

## Check it

```sh
gh api repos/adityaduggal/ai-coding/branches/master/protection --jq '{pr: .required_pull_request_reviews != null, checks: .required_status_checks.contexts}'
```

## Remove it

```sh
gh api -X DELETE repos/adityaduggal/ai-coding/branches/master/protection
```

## Squash merge and branch cleanup

The repo should also allow only squash merges and delete the head branch after
a merge. Check both:

```sh
gh api repos/adityaduggal/ai-coding --jq '{squash: .allow_squash_merge, auto_delete: .delete_branch_on_merge}'
```
