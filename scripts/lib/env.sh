# Load <repo>/.env into the shell. Source it, do not run it.
#
# Usage: . scripts/lib/env.sh <repo> NAME [NAME...]
#
# Exports the named values. The process environment wins over the file.
# Prints one line and returns 1 when a name is missing or empty.

_env_repo=$1
shift
_env_missing=
for _env_name in "$@"; do
	_env_value=${!_env_name-}
	if [ -z "$_env_value" ] && [ -f "$_env_repo/.env" ]; then
		_env_value=$(sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?${_env_name}[[:space:]]*=[[:space:]]*//p" "$_env_repo/.env" | tail -n 1 | sed -E "s/[[:space:]]+\$//; s/^[\"']//; s/[\"']\$//")
	fi
	if [ -z "$_env_value" ]; then
		_env_missing="${_env_missing:+$_env_missing, }$_env_name"
	else
		export "$_env_name=$_env_value"
	fi
done
unset _env_repo _env_name _env_value
if [ -n "$_env_missing" ]; then
	echo "missing or empty in .env: $_env_missing" >&2
	unset _env_missing
	return 1 2>/dev/null || exit 1
fi
unset _env_missing
