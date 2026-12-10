#!/usr/bin/env bash
# Add or update the labels in standards/labels.yml in each repo. Never deletes a label.
# Usage: scripts/gh-labels-sync.sh [--dry-run] <owner/repo>...
# Env:   LABELS_FILE  label list, default standards/labels.yml next to this script.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
labels_file="${LABELS_FILE:-$root/standards/labels.yml}"
dry_run=0

if [[ "${1:-}" == "--dry-run" ]]; then
	dry_run=1
	shift
fi
if [[ $# -eq 0 ]]; then
	echo "usage: gh-labels-sync.sh [--dry-run] <owner/repo>..." >&2
	exit 2
fi

# One line per label: name, color and description, split by the unit separator.
read_labels() {
	awk '
		function value(line) { sub(/^[^"]*"/, "", line); sub(/"$/, "", line); return line }
		/^- name:/ { name = value($0) }
		/^  color:/ { color = value($0) }
		/^  description:/ { printf "%s\037%s\037%s\n", name, color, value($0) }
	' "$labels_file"
}

for repo in "$@"; do
	while IFS=$'\037' read -r name color description; do
		echo "$repo: $name"
		if [[ $dry_run -eq 0 ]]; then
			gh label create "$name" --repo "$repo" --color "$color" --description "$description" --force < /dev/null
		fi
	done < <(read_labels)
done
