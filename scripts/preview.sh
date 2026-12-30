#!/usr/bin/env bash
# Show the site on this computer, at http://127.0.0.1:8000/. Stop it with Ctrl+C.
# Usage: scripts/preview.sh [options of mkdocs serve, such as -a 127.0.0.1:8001 for another port]
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "This needs uv (https://docs.astral.sh/uv/)" >&2; exit 1; }
[[ -x .venv/bin/python ]] || uv venv -q .venv
uv pip install -q --python .venv/bin/python -r requirements.txt
exec .venv/bin/mkdocs serve "$@"
