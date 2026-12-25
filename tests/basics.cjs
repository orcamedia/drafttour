// node tests/basics.cjs floors.json : for each floor its furniture alone, as the tour builds it: how high the wood and all of it reach, in
// metres, and how many corners there are of every material.
const fs = require('fs'), T = require('../drafttour/vendor/three.min.js'), build = require('../drafttour/viewer/scene.js'), { ownItems } = require('../drafttour/viewer/things.js');
const NONE = Object.fromEntries(['bands', 'plan', 'columns', 'windows', 'hoods', 'doors', 'partitions', 'fittings', 'solid', 'stairs', 'voids', 'leans', 'floor', 'roof', 'dims'].map(k => [k, []]));
console.log(JSON.stringify(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).map(floor => {
  const s = build(T, { ...floor, ...NONE, slab: null, items: ownItems(floor.items) }), mats = {}, tops = {};
  const point = (mat, y) => { mats[mat] = (mats[mat] || 0) + 1; tops[mat] = Math.max(tops[mat] ?? 0, y); };
  for (const p of s.panels) for (const [a, b] of [[0, 0], [1, 0], [0, 1], [1, 1]]) point(p.mat, p.o[1] + a * p.u[1] + b * p.v[1]);
  for (const p of s.parts) { const q = p.geo.attributes.position; for (let i = 0; i < q.count; i++) point(p.mat, q.getY(i)); }
  return { mats, oak: tops.oak, top: Math.max(...Object.values(tops)) };
})));
