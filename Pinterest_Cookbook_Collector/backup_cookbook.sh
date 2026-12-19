#!/usr/bin/env bash
# Create a ZIP backup from Git Bash; Python handles ZIP creation and validation.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd -- "$script_dir"

if command -v python >/dev/null 2>&1; then
    exec python "$script_dir/backup_cookbook.py" "$@"
elif command -v py >/dev/null 2>&1; then
    exec py -3 "$script_dir/backup_cookbook.py" "$@"
else
    printf '%s\n' 'Python 3 was not found. Install Python, then run this script again.' >&2
    exit 1
fi
