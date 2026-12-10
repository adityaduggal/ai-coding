#!/usr/bin/env bash
# Download the vendored rule files listed in rules/vendor/sources.tsv.
# Each line: <owner/repo> <commit sha> <path in repo> <output file name>, tab-separated.
# To update a file, change its sha in sources.tsv, run this script and read the diff.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dir="$root/rules/vendor"

while IFS=$'\t' read -r repo sha path out; do
	[ -z "$repo" ] && continue
	{
		printf '<!-- Vendored from https://github.com/%s/blob/%s/%s -->\n' "$repo" "$sha" "$path"
		printf '<!-- Do not edit. Update with scripts/vendor-rules.sh. -->\n\n'
		gh api "repos/$repo/contents/$path?ref=$sha" --jq .content | base64 -d
	} > "$dir/$out"
	echo "$out"
done < "$dir/sources.tsv"
