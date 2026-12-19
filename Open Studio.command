#!/bin/bash
# Finder opens the editor in a browser. Keep the terminal open while editing.
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python=${PLAN2TOUR_PYTHON:-.venv/bin/python}
if [[ ! -x "$python" ]]; then
  echo "Set up the project's .venv as described in README.md, then open Studio again."
  exit 1
fi
exec "$python" build.py _starter --studio "$@"
