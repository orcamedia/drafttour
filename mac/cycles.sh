#!/bin/bash
# Make Cycles, the renderer of Blender, as a small program of its own. Usage: mac/cycles.sh [folder]     (dist/cycles without one)
# DraftTour draws its room pictures and works out realistic light with it when Blender is not installed. Only for Macs with Apple silicon: Blender has
# stopped making its libraries for Intel Macs. Needs Xcode, CMake and Git LFS, 150 MB of downloads and a few minutes.
# Cycles has the Apache 2.0 licence. The rest of Blender is GPL, so the last step makes sure that no file of it was used.
# CYCLES_SOURCE and CYCLES_LIBRARIES name copies of the two repositories that are already here, to save the downloads.
# It works in a new temporary folder and deletes nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
here=$PWD/mac/cycles
out=${1:-dist/cycles}
source=https://projects.blender.org/blender/blender.git
commit=70aa7e1f8e6e0f07d4c726b0d8e85066a56b00bc
libraries=https://projects.blender.org/blender/lib-macos_arm64.git
of=3cc5e2a51c1f8d839b8fcdcd3ef3552950b37da5
if [[ "$(uname -m)" != arm64 ]]; then echo "This needs a Mac with Apple silicon."; exit 1; fi
if [[ -e "$out" ]]; then echo "$out is already there. Move it away to make it again."; exit 1; fi
mkdir -p "$out"; out=$(cd "$out" && pwd -P)
work=$(mktemp -d); work=$(cd "$work" && pwd -P)

take_only() {                                               # one version of a repository, without its history and with no files yet: folder, address, commit
  git init --quiet "$1"
  git -C "$1" remote add origin "$2"
  git -C "$1" config remote.origin.promisor true
  git -C "$1" config remote.origin.partialclonefilter blob:none
  git -C "$1" fetch --quiet --depth 1 --filter=blob:none origin "$3"
}

echo "Sources"
take_only "$work/source" "${CYCLES_SOURCE:-$source}" "$commit"
git -C "$work/source" sparse-checkout set --no-cone /CMakeLists.txt /build_files/ /intern/cycles/ /intern/sky/ /intern/mikktspace/ /release/license/ \
  /COPYING /source/blender/blenkernel/BKE_blender_version.h      # the version and the licence are asked for, not used
GIT_LFS_SKIP_SMUDGE=1 git -C "$work/source" checkout --quiet "$commit"
git -C "$work/source" apply "$here/cycles.patch"
cp "$here/sky_nishita.h" "$work/source/intern/sky/include/sky_nishita.h"
cp "$here/light.h" "$work/source/intern/cycles/app/light.h"

libs=${CYCLES_LIBRARIES:-$work/libraries}
if [[ -z "${CYCLES_LIBRARIES:-}" ]]; then
  echo "Libraries"
  export GIT_LFS_SKIP_SMUDGE=1                                # the big files one after the other: the server refuses many at once
  take_only "$libs" "$libraries" "$of"
  git -C "$libs" sparse-checkout set brotli eigen embree epoxy fmt freetype imath jpeg opencolorio openexr openimagedenoise \
    openimageio openjpeg openjph opensubdiv png pugixml sse2neon tbb thorvg webp zstd
  git -C "$libs" checkout --quiet "$of"
  unset GIT_LFS_SKIP_SMUDGE
  (cd "$libs" && grep -rlE --exclude-dir=.git '^version https://git-lfs' . | while read -r name; do      # these name a big file and are not it yet
    for try in 1 2 3 4; do
      if git lfs smudge "$name" < "$name" > "$work/file" 2>> "$work/lfs.log" &&
         [[ "sha256:$(shasum -a 256 "$work/file" | cut -d' ' -f1)" == "$(sed -n 's/^oid //p' "$name")" ]]; then cat "$work/file" > "$name"; continue 2; fi
      sleep $((try * 20))
    done
    echo "$name could not be downloaded. See $work/lfs.log"; exit 1
  done)
fi

echo "Program"
off=()
for name in CYCLES_STANDALONE_GUI CYCLES_OSL CYCLES_PATH_GUIDING CYCLES_HYDRA_RENDER_DELEGATE OPENVDB NANOVDB USD MATERIALX PYTHON ALEMBIC JOLT \
  AUDASPACE BLENDER_THUMBNAILER CODEC_FFMPEG CODEC_SNDFILE COREAUDIO DRACO FFTW3 GMP HARU INPUT_NDOF KTX LIBMV MANIFOLD MESHOPTIMIZER OPENAL \
  OPENTIMELINEIO POTRACE RUBBERBAND XR_OPENXR; do off+=("-DWITH_$name=OFF"); done
if ! cmake -G "Unix Makefiles" -C "$work/source/build_files/cmake/config/cycles_standalone.cmake" -S "$work/source" -B "$work/build" \
    -DLIBDIR="$libs" -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_INSTALL_PREFIX="$work/made" "${off[@]}" > "$work/build.log" 2>&1 ||
   ! make -C "$work/build" -j "$(sysctl -n hw.ncpu)" >> "$work/build.log" 2>&1 || ! cmake --install "$work/build" >> "$work/build.log" 2>&1; then
  tail -30 "$work/build.log"; echo "The whole log is $work/build.log"; exit 1
fi

echo "No file of Blender itself"
find "$work/build" -name '*.d' -exec cat {} + | tr ' \\' '\n\n' | grep -F "$work/source/" | sort -u > "$work/used"
if [[ $(wc -l < "$work/used") -lt 500 ]]; then echo "The list of files that were used is too short to trust: $work/used"; exit 1; fi
tr '\n' '\0' < "$work/used" | { xargs -0 grep -lE 'SPDX-License-Identifier:.*GPL' || true; } > "$work/gpl"
if [[ -s "$work/gpl" ]]; then echo "These have the GPL licence:"; cat "$work/gpl"; exit 1; fi

echo "Everything into one folder"
cp "$(find "$work/made" -name cycles -type f -perm +111)" "$out/cycles"
cp -R "$work/made/source" "$out/source"                       # what the graphics chip runs is compiled from this on the first use
take() {                                                    # the libraries a program asks for, and those that these ask for
  local name from
  otool -L "$1" | sed -n 's/^[[:space:]]*@rpath\/\([^ ]*\).*/\1/p' | while read -r name; do
    if [[ -e "$out/$name" ]]; then continue; fi
    from=$(find "$libs" -path "*/lib/$name" | head -1)
    if [[ -z "$from" ]]; then echo "$name is missing"; exit 1; fi
    cp -L "$from" "$out/$name"; chmod u+w "$out/$name"
    take "$out/$name"
  done
}
take "$out/cycles"
for name in "$libs"/openimagedenoise/lib/*.dylib; do if [[ ! -e "$out/$(basename "$name")" ]]; then cp -L "$name" "$out/"; chmod u+w "$out/$(basename "$name")"; take "$out/$(basename "$name")"; fi; done
for name in "$out/cycles" "$out"/*.dylib; do                  # they look for each other beside themselves, and nowhere else
  otool -l "$name" | sed -n '/LC_RPATH/{n;n;s/^ *path \(.*\) (offset.*/\1/p;}' | sort -u | while read -r path; do install_name_tool -delete_rpath "$path" "$name" 2>> "$work/build.log"; done
  while path=$(otool -l "$name" | sed -n '/LC_RPATH/{n;n;s/^ *path \(.*\) (offset.*/\1/p;}' | head -1) && [[ -n "$path" ]]; do install_name_tool -delete_rpath "$path" "$name" 2>> "$work/build.log"; done
  install_name_tool -add_rpath @loader_path "$name" 2>> "$work/build.log"
  codesign --force --sign - "$name" 2>> "$work/build.log"
done
{ echo "# Cycles and its libraries"; echo
  echo "This folder has Cycles, the renderer of Blender, copyright 2011-2026 Blender Foundation, with the Apache 2.0 licence. DraftTour changed it: see mac/cycles/ in its repository. Nothing here is under the GPL."
  echo "Made from $source at $commit. Of the libraries named below it has those that a picture needs."; echo
  awk '/^## /{keep = /Apache|BSD 2|BSD 3|bzip2|Freetype|libpng|libtiff|\[MIT\]|Zlib|Tomorrow|TOST|OpenSubdiv/} keep' "$work/source/release/license/license.md"; } > "$out/LICENSES.md"
if [[ "$("$out/cycles" --list-devices)" != *Apple* ]]; then echo "The program does not start."; exit 1; fi
cat "$here.sh" "$here"/* | shasum -a 256 | cut -d' ' -f1 > "$out/made-from"      # mac/build.sh sees by this whether it has to be made again
du -sh "$out"
