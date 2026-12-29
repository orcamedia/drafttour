#!/usr/bin/env bash
# Everything that work on the code needs, for a person or an AI agent, on a Mac or Linux: Python's packages in .venv, the
# browser of the tests and the starter models. What is there already is not taken again.
# With --cloud it does nothing on a person's own computer: .claude/settings.json starts it so in Claude's web sessions.
set -u
cd "$(dirname "$0")/.." || exit 1
if [ "${1:-}" = --cloud ] && [ "${CLAUDE_CODE_REMOTE:-}" != true ]; then exit 0; fi
python=.venv/bin/python mark=.venv/drafttour-setup
want=$(cksum < requirements.txt)
if [ "$(cat "$mark" 2>/dev/null)" = "$want" ] && "$python" -c 'import ezdxf, shapely, playwright' 2>/dev/null; then echo "DraftTour is set up."; exit 0; fi
stop() { echo "DraftTour is not set up: $1" >&2; exit 1; }

if command -v uv > /dev/null; then
  [ -x "$python" ] || uv venv --quiet --python '>=3.12' .venv || stop "uv could not make .venv."
  uv pip install --quiet --python "$python" -r requirements.txt || stop "the packages could not be installed. Is pypi.org allowed here?"
else
  if [ ! -x "$python" ]; then
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || stop "it needs uv, or Python 3.12 or newer."
    python3 -m venv .venv || stop "Python could not make .venv."
  fi
  "$python" -m pip install --quiet --disable-pip-version-check -r requirements.txt || stop "the packages could not be installed. Is pypi.org allowed here?"
fi

lost=0                                                     # the rest is only for some of the tests, so work can start without it
deps=; [ "$(uname)" = Linux ] && [ "$(id -u)" = 0 ] && deps=--with-deps
"$python" -m playwright install $deps chromium > /dev/null 2>&1 &
browser=$!
"$python" -m drafttour.packs > /dev/null 2>&1 &
models=$!
wait $browser || { lost=1; echo "The browser of the tests could not be installed, so editor_browser.py does not run. Allow cdn.playwright.dev and run tools/setup.sh again."; }
wait $models || { lost=1; echo "The starter models could not be taken. Plain boxes stand in for them. Allow raw.githubusercontent.com and run tools/setup.sh again."; }
[ $lost = 1 ] || echo "$want" > "$mark"
echo "DraftTour is set up. Python is .venv/bin/python."
