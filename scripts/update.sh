#!/usr/bin/env bash
# Test the installed SolidCraft and its scx on every design, redraw the pictures that changed, and check the site builds.
# Then commit and push: GitHub rebuilds the site. Stopped half way, it carries on where it was.
# Usage: scripts/update.sh [options of collect.py, such as --redo, --cli PROGRAM or --scx VERSION]
#        scripts/update.sh --fresh [options]   first removes all results and pictures, to start again from nothing
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "This needs uv (https://docs.astral.sh/uv/)" >&2; exit 1; }
[[ -x .venv/bin/python ]] || uv venv -q .venv
uv pip install -q --python .venv/bin/python -r requirements.txt -r scripts/requirements.txt
if [[ "${1:-}" == --fresh ]]; then
  shift
  rm -rf data/results data/pictures.json docs/img/designs
  mkdir -p data/results docs/img/designs
fi
.venv/bin/python scripts/collect.py "$@"
cli=()
for ((i = 1; i < $#; i++)); do [[ "${!i}" != --cli ]] || { j=$((i + 1)); cli=(--cli "${!j}"); }; done
.venv/bin/python scripts/pictures.py "${cli[@]}" || echo "Some pictures could not be drawn: see above. The site works without them."
.venv/bin/python scripts/issues.py || echo "The links to scx issues were not refreshed. GitHub does it when it builds the site."
.venv/bin/mkdocs build -q -d site
echo
echo "Done. Look at it:  scripts/preview.sh"
echo "Publish it:        git add -A && git commit -m 'Results for a new scx version' && git push"
