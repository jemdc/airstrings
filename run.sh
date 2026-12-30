#!/usr/bin/env bash
# Installs the libraries when needed, then starts Air Strings.
# The virtual environment is in the home folder, because some drives (exFAT) cannot hold one.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv="${XDG_DATA_HOME:-$HOME/.local/share}/airstrings/venv"
if ! cmp -s "$here/requirements.txt" "$venv/installed.txt"; then
  python3 -m venv "$venv"
  "$venv/bin/python" -m pip install -r "$here/requirements.txt"
  cp "$here/requirements.txt" "$venv/installed.txt"
fi
exec "$venv/bin/python" "$here/airstrings.py" "$@"
