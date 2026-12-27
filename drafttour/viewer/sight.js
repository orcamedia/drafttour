// What walls hide. Inside a house most of the furniture is behind a wall, and the graphics card would draw all of it for nothing. So before each picture
// of someone who walks, the pieces that stand wholly behind walls are left out.
// Only walls that go from the floor to the ceiling count, without the places where they have a door, a window or an opening. When the eye and
// all of a piece are lower than the top of such a wall and above its foot, so is every line between them: the wall is then really in the way.
// That is all it needs to know, so it holds for any plan. When in doubt a piece is drawn.
// eye, box: metres. walls: rings in mm, as the plan has them.
// Shares the triangles of a large mesh out over meshes of about `most` triangles, each with what lies together, so that those out of sight can be left out.
// They use the same points, so it takes no more memory than a list of numbers. least: metres, no piece is cut smaller than this. Gives the meshes, which stand where it stood
function inPieces(T, mesh, most, least = 1.5) {
  const { geometry: geo, parent } = mesh, p = geo.attributes.position, ix = geo.index?.array, n = (ix ? ix.length : p.count) / 3; if (n <= most * 1.5) return [mesh];
  const at = (i, k) => ix ? ix[i * 3 + k] : i * 3 + k, X = new Float32Array(n), Z = new Float32Array(n), out = [];
  for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) { const v = at(i, k); X[i] += p.getX(v) / 3; Z[i] += p.getZ(v) / 3; }
  const cut = list => {
    if (list.length > most) { let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity; for (const i of list) { a = Math.min(a, X[i]); b = Math.max(b, X[i]); c = Math.min(c, Z[i]); d = Math.max(d, Z[i]); }
      if (Math.max(b - a, d - c) > least) { const V = b - a > d - c ? X : Z; list.sort((i, j) => V[i] - V[j]); const half = list.length >> 1; cut(list.subarray(0, half)); cut(list.subarray(half)); return; } }
    list.sort(); const I = new Uint32Array(list.length * 3), box = new T.Box3(), v = new T.Vector3(); let o = 0; for (const i of list) for (let k = 0; k < 3; k++) { I[o++] = at(i, k); box.expandByPoint(v.fromBufferAttribute(p, at(i, k))); }
    const g = new T.BufferGeometry(); for (const name in geo.attributes) g.setAttribute(name, geo.attributes[name]); g.setIndex(new T.BufferAttribute(I, 1)); g.boundingBox = box; g.boundingSphere = box.getBoundingSphere(new T.Sphere()); // of its own triangles, not of all the points
    const m = new T.Mesh(g, mesh.material); for (const k of ['name', 'castShadow', 'receiveShadow', 'renderOrder', 'matrixAutoUpdate', 'visible']) m[k] = mesh[k]; m.matrix.copy(mesh.matrix); m.position.copy(mesh.position); out.push(m); };
  cut(Uint32Array.from({ length: n }, (_, i) => i)); parent.remove(mesh); for (const m of out) parent.add(m); return out;
}
function setupSight({ T, doors, garden, M, posed }) {
  const NEAR = .03, SLIT = .02, FAR = 1e4, FOOT = .3, cross = (ax, ay, bx, by) => ax * by - ay * bx;
  // the edges of the solid walls of a floor, or nothing for a floor whose walls end at different heights under a roof
  const edgesOf = f => f.solidEdges ||= f.P.wallTops ? [] : (f.P.fullWalls || f.P.plan).flatMap(p => p.flatMap(q => q.map((a, i) => { const b = q[(i + 1) % q.length]; return [M(a[0]), M(a[1]), M(b[0]), M(b[1])]; }))).filter(([a, b, c, d]) => a !== c || b !== d);
  // A door that is shut and that nobody can look through: its far side, so that the leaf itself and its frame stay in sight. Only plain doors on hinges fill
  // their opening. The hair of a gap at both ends of the leaf stays open: SLIT. One that slides, folds or has a curved top leaves more, and right beside a door the eye can be past its leaf
  const shut = (f, x, z) => doors().filter(q => q.f === f && q.t === 0 && q.to === 0 && q.d.hole && !q.d.slide && !q.d.fold && !q.d.arch && !q.d.leaves.some(l => l.glass) && !beside(q.d, x, z)).map(({ d }) => { const [a, b, c, e] = d.hole, sides = (d.v ? [[[a, b], [a, e]], [[c, b], [c, e]]] : [[[a, b], [c, b]], [[a, e], [c, e]]]).map(s => s.map(p => posed(d.pose, p).map(M)));
    const far = ([p, q]) => Math.abs(cross(q[0] - p[0], q[1] - p[1], x - p[0], z - p[1])); const [p, q] = far(sides[0]) > far(sides[1]) ? sides[0] : sides[1], l = Math.hypot(q[0] - p[0], q[1] - p[1]), k = Math.min(.5, SLIT / l), on = t => p.map((v, i) => v + (q[i] - v) * t); return [...on(k), ...on(1 - k)]; });
  const beside = ({ pose, hole: [a, b, c, e] }, x, z) => { const [p, q] = [[a, b], [c, e]].map(k => posed(pose, k).map(M)), u = [M(c - a) / 2, M(e - b) / 2], at = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; return Math.hypot(x - at[0], z - at[1]) < Math.hypot(...u) + .3; };
  const inWall = (edges, x, z) => { let odd = false; for (const [a, b, c, d] of edges) if (b > z !== d > z && x < (c - a) * (z - b) / (d - b) + a) odd = !odd; return odd; };
  // All that can be seen from x, z, as triangles [from, to, x, z, x, z] with the eye in their corner. Between two corners of walls the nearest wall is always the same one
  const fans = (edges, x, z) => {
    const turns = [], E = edges.map(([a, b, c, d]) => { const p = a - x, q = b - z, r = c - x, s = d - z; turns.push(Math.atan2(q, p), Math.atan2(s, r)); return [p, q, r - p, s - q]; });
    for (let i = 0; i < 8; i++) turns.push(-Math.PI + i * Math.PI / 4); turns.sort((a, b) => a - b); turns.push(turns[0] + 2 * Math.PI);
    const out = [];
    for (let i = 1; i < turns.length; i++) { const from = turns[i - 1], to = turns[i]; if (to - from < 1e-7) continue;
      const mid = (from + to) / 2, u = Math.cos(mid), v = Math.sin(mid); let best = FAR, hit = null;
      for (const e of E) { const k = cross(u, v, e[2], e[3]); if (Math.abs(k) < 1e-12) continue; const t = cross(e[0], e[1], e[2], e[3]) / k, s = cross(e[0], e[1], u, v) / k; if (t > 1e-6 && t < best && s >= -1e-9 && s <= 1 + 1e-9) { best = t; hit = e; } }
      const at = a => { const c = Math.cos(a), s = Math.sin(a), k = hit && cross(c, s, hit[2], hit[3]), t = k ? cross(hit[0], hit[1], hit[2], hit[3]) / k : FAR; return [c * t, s * t]; };
      out.push([from, to, ...at(from), ...at(to)]); }
    return out; };
  const apart = (q, a, b, c, d) => { // whether a line parts the triangle 0, q, q from the box a, b, c, d
    const [, , px, pz, rx, rz] = q; if (Math.min(0, px, rx) > c || Math.max(0, px, rx) < a || Math.min(0, pz, rz) > d || Math.max(0, pz, rz) < b) return true;
    for (const [ox, oz, ux, uz, tx, tz] of [[0, 0, px, pz, rx, rz], [px, pz, rx - px, rz - pz, 0, 0], [0, 0, rx, rz, px, pz]]) { const side = Math.sign(cross(ux, uz, tx - ox, tz - oz)); if (side && [[a, b], [c, b], [a, d], [c, d]].every(([s, t]) => cross(ux, uz, s - ox, t - oz) * side < 0)) return true; }
    return false; };
  const boxes = new WeakMap(), boxOf = m => { let b = boxes.get(m); if (!b) { m.updateWorldMatrix(true, false); if (m.isInstancedMesh) { m.computeBoundingBox(); b = m.boundingBox.clone(); } else { if (!m.geometry.boundingBox) m.geometry.computeBoundingBox(); b = m.geometry.boundingBox.clone(); } b.applyMatrix4(m.matrixWorld); boxes.set(m, b); } return b; };
  const piecesOf = f => f.pieces ||= [...['base', 'style', 'ceil', 'site'].map(n => f.g[n]), ...(garden && !f.i ? [garden] : [])].map(g => { const all = []; g.traverse(m => { if (m.isMesh) all.push(m); }); return all; }).flat();
  let was = '', hidden = []; // for the place where the eye was last
  // The pieces that nobody can see from here
  const behind = (f, eye, inside) => {
    const { x, y, z } = eye, key = [f.i, x, y, z, inside, doors().map(q => q.t === 0 && q.to === 0 ? 1 : 0).join('')].join(); if (key === was) return hidden; was = key; hidden = [];
    const top = f.y + M(f.P.ceil), edges = edgesOf(f); if (!edges.length || y > top || y < f.y || inWall(edges, x, z)) return hidden;
    // Seen from inside, what stands higher than the walls is behind the ceiling or behind a wall, and what lies lower is under the floor. Unless either is open
    const closed = inside && !f.P.voids?.length && !f.P.stairs.length, over = closed && !f.P.skyholes ? Infinity : top + .001, foot = closed ? -Infinity : f.y - FOOT, all = fans([...edges, ...shut(f, x, z)], x, z);
    for (const m of piecesOf(f)) { const b = boxOf(m); if (b.max.y > over || b.min.y < foot) continue; const a = b.min.x - x - NEAR, c = b.max.x - x + NEAR, e = b.min.z - z - NEAR, d = b.max.z - z + NEAR; if (a < 0 && c > 0 && e < 0 && d > 0) continue; if (all.every(q => apart(q, a, e, c, d))) hidden.push(m); }
    return hidden; };
  // Draws without them. They are only away while it draws: shadows, mirrors and the pictures of a room still have them
  const without = (list, show) => { const off = list.filter(m => m.visible); for (const m of off) m.visible = false; try { show(); } finally { for (const m of off) m.visible = true; } };
  return { behind, without };
}
