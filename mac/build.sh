#!/bin/bash
# Make the Mac app and its disk image in dist/. Usage: mac/build.sh [arm64|x86_64] [check]
# check: an app that tests/app_window.py can try, because it lets a script press its menus and answer its questions. It gets no disk image.
# Needs uv and Apple's Command Line Tools. The app is not signed with an Apple developer account.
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
export MACOSX_DEPLOYMENT_TARGET=14.0
version=$(date +%Y.%-m.%-d)
work=$(mktemp -d)
app="$work/image/Plan2tour.app"
inside="$app/Contents/Resources"
mkdir -p dist "$app/Contents/MacOS" "$inside/program" "$inside/python/bin" "$inside/python/lib/python3.13/site-packages" "$work/Plan2tour.iconset"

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
git ls-files -z build.py LICENSE plan2tour projects/_starter projects/lagoon-apartment projects/reef-house |
  rsync -a --from0 --files-from=- ./ "$inside/program/"
clang++ -arch "$arch" -O3 -std=c++17 -pthread plan2tour/render/trace.cpp -o "$inside/trace"
py="$inside/python/bin/python3.13"
"$py" -m compileall -q --invalidation-mode unchecked-hash "$lib" "$inside/program" >/dev/null || true
(cd "$inside/program" && "$py" -s -E -B build.py --help >/dev/null)

echo "App"
swiftc -O ${check:+-D CHECK} -target "$arch-apple-macos14.0" mac/Plan2tour.swift -o "$app/Contents/MacOS/Plan2tour"
sed "s/VERSION/$version/" mac/Info.plist > "$app/Contents/Info.plist"
for size in 16 32 128 256 512; do
  sips -z $size $size mac/icon.png --out "$work/Plan2tour.iconset/icon_${size}x$size.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) mac/icon.png --out "$work/Plan2tour.iconset/icon_${size}x$size@2x.png" >/dev/null
done
iconutil -c icns "$work/Plan2tour.iconset" -o "$inside/Plan2tour.icns"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
if [[ -n "$check" ]]; then echo "Try it with: .venv/bin/python tests/app_window.py $app"; exit; fi

echo "Disk image"
ln -s /Applications "$work/image/Applications"
image="dist/Plan2tour-$version-$chip.dmg"
hdiutil create -quiet -ov -volname Plan2tour -srcfolder "$work/image" -format ULFO "$image"
du -h "$image"
echo "The working files are in $work. macOS clears that folder by itself."
