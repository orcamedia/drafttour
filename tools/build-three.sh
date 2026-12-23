#!/bin/sh
# Rebuild the offline browser + CommonJS bundle with esbuild 0.28.2.
# Usage: npm install --prefix /tmp/drafttour-three three@0.180.0 esbuild@0.28.2
# PATH=/tmp/drafttour-three/node_modules/.bin:$PATH sh tools/build-three.sh /tmp/drafttour-three/node_modules/three
set -eu
vendor=$(cd "$(dirname "$0")/../drafttour/vendor" && pwd)
cd "$1"
test "$(node -p "require('./package.json').version")" = 0.180.0
test "$(esbuild --version)" = 0.28.2
esbuild --bundle --minify --format=iife --global-name=THREE --target=es2020 --supported:template-literal=false \
  --legal-comments=none --banner:js='/*! Three.js r180 | MIT | Copyright 2010-2025 three.js authors */' \
  --footer:js='if(typeof module==="object" && module.exports) module.exports=THREE;' \
  --outfile="$vendor/three.min.js" <<'JS'
export * from './build/three.module.js';
export { WebGPURenderer, ClippingGroup, PMREMGenerator as WebGPUPMREMGenerator } from './build/three.webgpu.js';
JS
cp LICENSE "$vendor/LICENSE"
