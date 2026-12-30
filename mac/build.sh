#!/bin/bash
# Make the Mac app and its disk image in dist/. Usage: mac/build.sh [arm64|x86_64] [check]
# check: an app that tests/app_window.py can try, because it lets a script press its menus and answer its questions. It gets no disk image.
# Needs uv and Apple's Command Line Tools.
# With a "Developer ID Application" certificate in the keychain the app is signed with it. Without one it still builds, for your own use.
# SIGN_AS="Developer ID Application: ..." picks a certificate, and SIGN_AS=- leaves it out.
# NOTARY_PROFILE=drafttour also sends the disk image to Apple to be checked, so that a downloaded copy opens without a warning.
# Make that profile once: xcrun notarytool store-credentials drafttour
# VERSION=2026.12.25 names the version. Without it, it is today's date.
# On Apple silicon the app gets Cycles as well, which draws the room pictures. mac/cycles.sh makes it the first time, in dist/cycles.
# It works in a new temporary folder and deletes nothing: only what the app needs is copied into it.
set -euo pipefail
cd "$(dirname "$0")/.."
arch=${1:-$(uname -m)}
case "$arch" in
  arm64) python=cpython-3.13-macos-aarch64 chip=apple-silicon ;;
  x86_64) python=cpython-3.13-macos-x86_64 chip=intel ;;   # on Apple silicon this needs Rosetta
  *) echo "Choose arm64 or x86_64"; exit 1 ;;
esac
check=${2:-}
if [[ -n "$check" && "$check" != check ]]; then echo "The second word can only be: check"; exit 1; fi
sign_as=${SIGN_AS:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)"/\1/p' | head -1)}
sign_as=${sign_as:--}
if [[ -n "${NOTARY_PROFILE:-}" && "$sign_as" == - ]]; then echo "Apple only checks signed apps, and there is no Developer ID Application certificate here."; exit 1; fi
export MACOSX_DEPLOYMENT_TARGET=14.0
version=${VERSION:-$(date +%Y.%-m.%-d)}
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then echo "VERSION must be three numbers, such as 2026.12.25"; exit 1; fi
if [[ "$arch" == arm64 ]]; then
  if [[ ! -e dist/cycles ]]; then mac/cycles.sh; fi
  if [[ "$(cat dist/cycles/made-from 2>/dev/null)" != "$(cat mac/cycles.sh mac/cycles/* | shasum -a 256 | cut -d' ' -f1)" ]]; then
    echo "dist/cycles was made by another version of mac/cycles.sh. Move it away, and it is made again."; exit 1
  fi
fi
work=$(mktemp -d)
app="$work/image/DraftTour.app"
inside="$app/Contents/Resources"
mkdir -p dist "$app/Contents/MacOS" "$inside/program" "$inside/python/bin" "$inside/python/lib/python3.13/site-packages" "$work/DraftTour.iconset" "$work/DraftTourProject.iconset"

echo "Python and packages"
uv python install --quiet --no-bin --install-dir "$work/pythons" "$python"
from=$(cd "$work"/pythons/cpython-3.13.*/ && pwd -P)
uv pip install --quiet --link-mode copy --python "$from/bin/python3.13" --target "$work/packages" -r requirements.txt
cp "$from/bin/python3.13" "$inside/python/bin/"
cp "$from"/lib/libpython3.13.dylib "$inside/python/lib/"
lib="$inside/python/lib/python3.13"
rsync -a --exclude=/test --exclude=/idlelib --exclude=/tkinter --exclude=/turtledemo --exclude=/ensurepip --exclude='/config-*' \
  --exclude=/site-packages --exclude=__pycache__ --exclude='_tkinter*' "$from/lib/python3.13/" "$lib/"
rsync -a --exclude=/bin --exclude=tests --exclude=__pycache__ "$work/packages/" "$lib/site-packages/"
ln -s python/lib/python3.13/site-packages/playwright/driver/node "$inside/node"

echo "Program"                                             # only files in git, so nobody's own projects can get in
git ls-files -z build.py LICENSE drafttour projects/_starter projects/lagoon-apartment projects/reef-house |
  rsync -a --from0 --files-from=- ./ "$inside/program/"
clang++ -arch "$arch" -O3 -std=c++17 -pthread drafttour/render/trace.cpp -o "$inside/trace"
if [[ "$arch" == arm64 ]]; then cp -R dist/cycles "$inside/cycles"; fi
py="$inside/python/bin/python3.13"
"$py" -m compileall -q --invalidation-mode unchecked-hash "$lib" "$inside/program" >/dev/null || true
# The models of the collections are not in git. The app gets them inside it, so it never has to download one.
(cd "$inside/program" && "$py" -s -E -B -m drafttour.packs --into drafttour/library && "$py" -s -E -B build.py --help >/dev/null)

echo "App"
swiftc -O ${check:+-D CHECK} -target "$arch-apple-macos14.0" mac/DraftTour.swift -o "$app/Contents/MacOS/DraftTour"
sed "s/VERSION/$version/" mac/Info.plist > "$app/Contents/Info.plist"
# up to 32 pixels an icon is the drawing with wider lines, which would close otherwise
for pair in DraftTour:icon DraftTourProject:project; do      # of the app, and of a project file
  set="$work/${pair%:*}.iconset" from="mac/${pair#*:}"
  for size in 16 32 128 256 512; do
    small=; double=
    [ $size -le 32 ] && small=-small
    [ $((size * 2)) -le 32 ] && double=-small
    sips -z $size $size "$from$small.png" --out "$set/icon_${size}x$size.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) "$from$double.png" --out "$set/icon_${size}x$size@2x.png" >/dev/null
  done
  iconutil -c icns "$set" -o "$inside/${pair%:*}.icns"
done

echo "Signature: $sign_as"
sign=(codesign --force --sign "$sign_as")
if [[ "$sign_as" != - ]]; then sign+=(--timestamp --options runtime); fi    # Apple's check asks for both
node="$lib/site-packages/playwright/driver/node"
find "$inside" -type f -print0 | LC_ALL=C xargs -0 file --no-pad | LC_ALL=C grep -v "(for architecture" | LC_ALL=C sed -n 's/: Mach-O.*//p' > "$work/programs"
grep -vxF "$node" "$work/programs" | tr '\n' '\0' | xargs -0 -n 25 -P 4 "${sign[@]}" 2> "$work/signing.log" || { cat "$work/signing.log"; exit 1; }
"${sign[@]}" --entitlements mac/node.entitlements "$node"    # it compiles as it runs. Its own signature allows debugging, which Apple refuses
"${sign[@]}" "$app"                                          # last, because it seals everything inside
codesign --verify --strict --deep "$app"
if [[ -n "$check" ]]; then echo "Try it with: .venv/bin/python tests/app_window.py $app"; exit; fi

echo "Disk image"
ln -s /Applications "$work/image/Applications"
image="dist/DraftTour-$version-$chip.dmg"
for try in 1 2 3; do                                       # hdiutil is known to fail for a moment ("Resource busy"), mostly on GitHub's Macs
  if said=$(hdiutil create -ov -volname DraftTour -srcfolder "$work/image" -format ULFO "$image" 2>&1); then break; fi
  echo "The disk image was not made, try $try of 3: ${said:-hdiutil gave no reason}"
  if [[ $try == 3 ]]; then exit 1; fi
  sleep $((try * 10))
done
if [[ "$sign_as" != - ]]; then codesign --sign "$sign_as" --timestamp "$image"; fi
if [[ -n "${NOTARY_PROFILE:-}" ]]; then
  echo "Apple's check, usually a few minutes"
  xcrun notarytool submit "$image" --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple "$image"                              # stops here if Apple refused it. xcrun notarytool log says why
  spctl --assess --type open --context context:primary-signature --verbose "$image"
fi
du -h "$image"
echo "The working files are in $work. macOS clears that folder by itself."
