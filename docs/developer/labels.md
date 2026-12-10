# Labels

`standards/labels.yml` is the label list for ai-coding, rigpl-erpnext and rohit-common. The groups are `type:`, `area:`, `app:`, `frappe:` and `size:`, plus the GitHub defaults.

## Sync the labels

```sh
scripts/gh-labels-sync.sh adityaduggal/ai-coding adityaduggal/rigpl-erpnext adityaduggal/rohit-common
```

- The script runs `gh label create --force` for each label. A label that exists gets the new color and description.
- The script never deletes a label. To remove a label, run `gh label delete` yourself.
- Add `--dry-run` as the first argument to list the labels without changing anything.
- Run the script again after you edit `labels.yml`. A second run changes nothing.

## Edit the list

Keep the format of `labels.yml`: three lines for each label, and no double quotes inside a value. The script reads the file with `awk`, not a YAML parser.
