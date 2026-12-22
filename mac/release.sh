#!/bin/bash
# Add the two Mac apps to the draft release that GitHub's Release workflow made. Usage: mac/release.sh [version]
# Without a version it takes the newest draft. It makes both apps from the commit the draft was made from, in a copy of
# the project of its own, so what is in this folder does not matter. Each app is signed, checked by Apple and tried from
# a new project to a checked tour. Only when both pass are they put into the draft, and into dist/ here.
# Needs a Mac with Apple silicon and Rosetta, what mac/build.sh needs to sign and to have Apple check, GitHub CLI signed
# in, and a Python with Playwright and Chromium: PYTHON, or .venv/bin/python. NOTARY_PROFILE names the sign-in for
# Apple; without it, it is drafttour. macOS does not give that sign-in out while the screen is locked, so the Mac has to
# stay unlocked until Apple has checked both apps.
set -euo pipefail
cd "$(dirname "$0")/.."
here=$PWD
python=${PYTHON:-$here/.venv/bin/python}
export NOTARY_PROFILE=${NOTARY_PROFILE:-drafttour}

tag=${1:+v${1#v}}
if [[ -z "$tag" ]]; then tag=$(gh release list --json tagName,isDraft --jq '[.[] | select(.isDraft)][0].tagName // empty'); fi
if [[ -z "$tag" ]]; then echo "There is no draft release. Start the Release workflow on GitHub first."; exit 1; fi
read -r draft commit < <(gh release view "$tag" --json isDraft,targetCommitish --jq '[.isDraft, .targetCommitish] | @tsv')
if [[ "$draft" != true ]]; then echo "$tag is published already."; exit 1; fi
export VERSION=${tag#v}
"$python" -c 'import playwright' 2>/dev/null || { echo "$python has no Playwright. Name another with PYTHON=..."; exit 1; }
locked() { ioreg -n Root -d1 -a | grep -A1 CGSSessionScreenIsLocked | grep -q '<true/>'; }
if ! xcrun notarytool history --keychain-profile "$NOTARY_PROFILE" >/dev/null 2>&1; then
  if locked; then echo "This Mac's screen is locked, and macOS does not give out the sign-in for Apple then. Unlock it and start this again."
  else echo "The sign-in for Apple is missing or no longer works. Make it again: xcrun notarytool store-credentials $NOTARY_PROFILE"; fi
  exit 1
fi

work=$(mktemp -d)
source=$work/source
git fetch --quiet origin "$commit"
commit=$(git rev-parse FETCH_HEAD)
git worktree add --quiet --detach "$source" "$commit"
trap 'git worktree remove --force "$source"' EXIT

echo "DraftTour $VERSION, from commit ${commit:0:7}. Making both apps and having Apple check them takes about 5 minutes."
echo "Keep this Mac unlocked until then."
for arch in arm64 x86_64; do "$source/mac/build.sh" $arch > "$work/$arch.log" 2>&1 & done
failed=
for job in $(jobs -p); do wait "$job" || failed=yes; done
for arch in arm64 x86_64; do grep -v 'replacing existing signature' "$work/$arch.log" | sed "s/^/$arch: /" | tail -n 4; done
if [[ -n "$failed" ]]; then
  echo "An app could not be made. All that was said is in $work"
  if locked; then echo "This Mac's screen is locked now. If that happened before Apple was done, unlock it and start this again."; fi
  exit 1
fi

echo "Trying both apps from a new project to a checked tour."
for arch in arm64 x86_64; do
  app=$(sed -n 's/^The working files are in \(.*\)\. macOS .*/\1/p' "$work/$arch.log")/image/DraftTour.app
  "$python" "$source/tests/packaged.py" "$app/Contents/Resources" > "$work/$arch-trial.log" 2>&1 &
done
for job in $(jobs -p); do wait "$job" || failed=yes; done
for arch in arm64 x86_64; do sed "s/^/$arch: /" "$work/$arch-trial.log" | tail -n 2; done
if [[ -n "$failed" ]]; then echo "An app did not pass. All that was said is in $work"; exit 1; fi

mkdir -p "$here/dist"
cp "$source/dist/DraftTour-$VERSION-apple-silicon.dmg" "$source/dist/DraftTour-$VERSION-intel.dmg" "$here/dist/"
gh release upload "$tag" "$here/dist/DraftTour-$VERSION-apple-silicon.dmg" "$here/dist/DraftTour-$VERSION-intel.dmg" --clobber
echo "Both Mac apps are in the draft: $(gh release view "$tag" --json url --jq .url)"
