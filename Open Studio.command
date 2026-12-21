#!/bin/bash
# Finder opens the editor in a browser. Keep the terminal open while editing.
# The first start, and the first one after an update, installs what is missing. All of it stays in this folder.
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

if [[ -n "${DRAFTTOUR_PYTHON:=${PLAN2TOUR_PYTHON:-}}" ]]; then                  # your own Python: nothing is installed
  exec "$DRAFTTOUR_PYTHON" build.py --studio "$@"
fi
python=.venv/bin/python

stop() {
  echo
  echo "$1"
  echo "Nothing is lost: open Studio again to continue."
  exit 1
}

works() { "$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; }

complete() {                                               # every package of requirements.txt, in exactly that version
  "$python" - <<'PY' 2>/dev/null
import sys
from importlib.metadata import version
for line in open('requirements.txt'):
    if line.strip():
        name, wanted = line.strip().split('==')
        if version(name) != wanted:
            sys.exit(1)
PY
}

get_uv() {                                                 # uv installs Python and the packages. Yours is used if you have it
  uv=$(command -v uv || true)
  if [[ -n "$uv" ]]; then return; fi
  uv="$PWD/.setup/uv"
  export UV_PYTHON_INSTALL_DIR="$PWD/.setup/python" UV_NO_CACHE=1 UV_PYTHON_INSTALL_BIN=0
  if [[ -x "$uv" ]]; then return; fi
  local release=0.11.23 file sum
  case "$(uname -s) $(uname -m)" in
    "Darwin arm64") file=uv-aarch64-apple-darwin sum=71ef9de85db820749b3b12b7585624ee279e9c5afcbc6f8236bc3d628c4305b0 ;;
    "Darwin x86_64") file=uv-x86_64-apple-darwin sum=7a88155033cc469bba5bd5a24212e355eb92e3e2a276320b669ec576296c1e25 ;;
    *) stop "Install uv from https://docs.astral.sh/uv/ first." ;;
  esac
  rm -rf .setup/download
  mkdir -p .setup/download
  curl -fL --progress-bar --retry 2 -o .setup/download/uv.tar.gz "https://github.com/astral-sh/uv/releases/download/$release/$file.tar.gz" ||
    stop "The download did not work. Check the internet connection."
  echo "$sum  .setup/download/uv.tar.gz" | shasum -a 256 -c - >/dev/null 2>&1 ||
    stop "The download is not the expected file, so it was not used."
  tar -xzf .setup/download/uv.tar.gz -C .setup/download
  mv ".setup/download/$file/uv" "$uv"                      # last, so that a half finished download is never taken for uv
  rm -rf .setup/download
}

if ! works || ! complete; then
  [[ -w . ]] || stop "Studio cannot write to $PWD. Move the DraftTour folder somewhere else, such as your home folder."
  if works; then
    echo "Updating the parts Studio needs. This needs the internet."
  else
    echo "Setting up Studio. This needs the internet and takes a few minutes the first time."
  fi
  get_uv
  if ! works; then                                         # none yet, or it broke when Python or this folder was moved
    rm -rf .venv
    "$uv" venv --quiet --python 3.13 .venv || stop "Python could not be set up."
  fi
  "$uv" pip install --python "$python" -r requirements.txt || stop "The parts could not be installed. Check the internet connection."
  if ! complete; then                                      # damaged: uv takes a part for installed that is not whole
    "$uv" pip install --reinstall --python "$python" -r requirements.txt && complete || stop "Some parts are still missing."
  fi
  echo "Ready."
fi
exec "$python" build.py --studio "$@"
