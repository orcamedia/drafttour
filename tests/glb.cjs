// node tests/glb.cjs scene.json : the GLB file of a plan beside the scene that the tour builds, level by level. Prints for each level the
// surface of all triangles in the file and in the tour, in square metres, and how many triangles of the file face away from their corners.
const fs = require('fs'), T = require('../drafttour/vendor/three.min.js'), build = require('../drafttour/viewer/scene.js');
const { ownItems, buildThings } = require('../drafttour/viewer/things.js'), tourGlb = require('../drafttour/viewer/glb.js');
const plan = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const area = (a, b, c) => { const e = b.map((v, k) => v - a[k]), f = c.map((v, k) => v - a[k]); return Math.hypot(e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]) / 2; };
const bytes = tourGlb(T, plan, { build, ownItems, buildThings }).pack(), size = new DataView(bytes.buffer).getUint32(12, true);
const doc = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + size))), bin = bytes.subarray(28 + size);
const read = i => { const a = doc.accessors[i], v = doc.bufferViews[a.bufferView], Kind = { 5126: Float32Array, 5123: Uint16Array, 5125: Uint32Array }[a.componentType]; return new Kind(bin.slice(v.byteOffset, v.byteOffset + v.byteLength).buffer); };
const inFile = (i, above, sum) => { const q = doc.nodes[i], own = new T.Matrix4(); if (q.matrix) own.fromArray(q.matrix); if (q.translation) own.setPosition(...q.translation); const m = above.clone().multiply(own);
  if ('mesh' in q) for (const p of doc.meshes[q.mesh].primitives) { const P = read(p.attributes.POSITION), N = read(p.attributes.NORMAL), I = 'indices' in p ? read(p.indices) : Uint32Array.from({ length: P.length / 3 }, (_, k) => k), at = k => [P[3 * k], P[3 * k + 1], P[3 * k + 2]];
    for (let k = 0; k < I.length; k += 3) { const [a, b, c] = [I[k], I[k + 1], I[k + 2]].map(at), e = b.map((v, j) => v - a[j]), f = c.map((v, j) => v - a[j]), x = [e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]];
      const n = [0, 1, 2].map(j => N[3 * I[k] + j] + N[3 * I[k + 1] + j] + N[3 * I[k + 2] + j]); if (x[0] * n[0] + x[1] * n[1] + x[2] * n[2] < -1e-9) sum.away++;
      sum.area += area(...[a, b, c].map(p => new T.Vector3(...p).applyMatrix4(m).toArray())); sum.triangles++; } }
  for (const c of q.children || []) inFile(c, m, sum); return sum; };
const flat = ring => Math.abs(T.ShapeUtils.area(ring.map(([x, z]) => new T.Vector2(x / 1000, z / 1000))));
console.log(JSON.stringify(doc.nodes[0].children.map((home, level) => { const floor = plan.floors[level], file = inFile(home, new T.Matrix4().setPosition(0, -floor.y / 1000, 0), { area: 0, away: 0, triangles: 0 });
  const s = build(T, { ...floor, items: ownItems(floor.items, floor.doors, floor.doorH, floor.palette) }); let tour = 0;
  for (const p of [...s.panels, ...s.lamps]) { const c = p.cut || [[0, 0], [1, 0], [1, 1], [0, 1]], at = ([a, b]) => p.o.map((x, i) => x + a * p.u[i] + b * p.v[i]); for (let k = 2; k < c.length; k++) tour += area(at(c[0]), at(c[k - 1]), at(c[k])); }
  const solid = (geo, m) => { const P = geo.attributes.position, ix = geo.index?.array, at = k => { const v = new T.Vector3().fromBufferAttribute(P, ix ? ix[k] : k); return (m ? v.applyMatrix4(m) : v).toArray(); }; for (let k = 0; k < (ix ? ix.length : P.count); k += 3) tour += area(at(k), at(k + 1), at(k + 2)); };
  for (const p of [...s.parts, ...s.glass]) solid(p.geo); for (const t of buildThings(T, floor, plan.models)) solid(t.geo, t.matrix);
  const sheet = ([outer, ...holes], plane) => { tour += (Array.isArray(plane) ? Math.hypot(plane[1], 1, plane[2]) : 1) * (flat(outer) - holes.reduce((a, h) => a + flat(h), 0)); };
  for (const part of [...floor.floor, ...floor.roof, ...floor.slab?.polys || [], ...floor.slab?.over || []]) sheet(part);
  for (const { polys, plane } of [...floor.tops || [], ...floor.caps || []]) for (const part of polys) sheet(part, plane);
  if (!floor.finishes?.floor) for (const r of floor.rooms.filter(r => r.tile)) for (const ring of r.poly ? [r.poly] : r.rects.map(([a, b, c, e]) => [[a, b], [c, b], [c, e], [a, e]])) sheet([ring]);
  return { name: doc.nodes[home].name, file: file.area, tour, away: file.away, triangles: file.triangles }; })));
