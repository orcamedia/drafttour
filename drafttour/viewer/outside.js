// What lies around the building, from the data that drafttour/outside.py makes: roof, ground, pools, fence and plants, as plain geometry in metres.
// Used by the tour (app.js) and by the 3D file (glb.js), so no page or renderer code in here. Returns a list of { name, mat, geo }: geo has
// position, normal and uv, the last in metres along the surface, and level is the floor on which a pool stands that is not in the garden. mats says what each mat looks like: c colour, r rough, t pattern, clear see-through, two both sides,
// under the height of the water over it, which takes colour from what lies deep, waves the surface of water,
// cut the part of a picture that must be there for a spot to be seen, tint corners with colours of their own,
// lies what lies flat under the open sky: the exposure of a tour is made for rooms, and would wash its colour out.
// wide: how far the sea goes on around the plot, in metres, for a plan over water. Without it, it ends with the plot
// lush: the plants of plants.js, for a plan that asks for realistic ones. Without it they are drawn from plain shapes
// How high the ground of the garden lies at a point, in mm: on raised or sunken ground, and on the steps up to it. O: the data of the outside
// How far the beach lies under the ground of the garden at a point, in mm, as a height: 0 up to where it begins to fall to the sea
const seaward = side => ({ right: [0, 1], left: [0, -1], down: [1, 1], up: [1, -1] })[side];
function shoreFall(q) { if (!q) return () => 0; const [k, s] = seaward(q.side); return (x, d) => -q.below * Math.min(1, Math.max(0, ((k ? d : x) - q.start) * s / q.beach)); }
// The land beyond the plot of a house by the sea, as one ring in mm: everything as far as far, without the plot, up to a strip of sand along the water
function shoreLand(O, far, round = false) {
  const q = O.shore, [k, s] = seaward(q.side), b = O.bounds, u0 = Math.min(b[k] * s, b[k + 2] * s), v0 = b[1 - k], v1 = b[3 - k], lim = Math.max(q.start * s - 10000, u0), v = (v0 + v1) / 2, uc = (b[k] + b[k + 2]) / 2 * s, at = (u, v) => k ? [v, u * s] : [u * s, v], out = [];
  if (round) { const a = Math.acos(Math.max(-1, Math.min(1, (lim - uc) / far))); for (let i = 0; i <= 96; i++) { const t = a + (2 * Math.PI - 2 * a) * i / 96; out.push(at(uc + far * Math.cos(t), v + far * Math.sin(t))); } } else out.push(at(lim, v1 + far), at(u0 - far, v1 + far), at(u0 - far, v0 - far), at(lim, v0 - far));
  return { ring: lim > u0 + 1 ? [...out, at(lim, v0), at(u0, v0), at(u0, v1), at(lim, v1)] : out, lim };
}
// The plants on the land beyond the plot, for each of its sides: trees in loose rows with shrubs before them, none on the side of the sea or on its beach
function beyondPlants(O) {
  let seed = 311; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647, b = O.bounds, wide = b[2] - b[0], deep = b[3] - b[1], [k, s] = O.shore ? seaward(O.shore.side) : [0, 0], lim = O.shore && shoreLand(O, 1e6).lim - 1500, usual = { palm: 6500, tree: 6500, pine: 8000 }[O.beyond], out = {};
  for (const [side, l, at] of [['up', wide, (t, o) => [b[0] + t, b[1] - o]], ['down', wide, (t, o) => [b[0] + t, b[3] + o]], ['left', deep, (t, o) => [b[0] - o, b[1] + t]], ['right', deep, (t, o) => [b[2] + o, b[1] + t]]]) {
    if (side === O.shore?.side) continue;
    const list = out[side] = [], set = (type, t, o, h) => { const [x, d] = at(t, o); if (!O.shore || (k ? d : x) * s < lim) list.push({ type, x: Math.round(x), d: Math.round(d), h: Math.round(h) }); };
    const gap = Math.max(5500, l / 9), over = side === 'up' || side === 'down' ? 12000 : 0; for (let row = 0; row < 3; row++) for (let t = -over + (row % 2) * gap / 2; t < l + over; t += gap) set(O.beyond, t + gap * .5 * rnd(), 4500 + row * 6000 + 3000 * rnd(), usual * (.8 + .45 * rnd()));
    const near = Math.max(2600, l / 16); for (let t = 0; t < l; t += near) set('shrub', t + near * .5 * rnd(), 1600 + 1400 * rnd(), 1300 + 900 * rnd());
  }
  return out;
}
function gardenHeight(O) {
  const on = (polys, x, d) => polys.some(([outer, ...holes]) => withinRing(outer, x, d) && !holes.some(r => withinRing(r, x, d))), steps = O.steps.filter(q => q.garden);
  const fall = shoreFall(O.shore);
  return (x, d) => { const s = steps.filter(q => on(q.polys, x, d)).map(q => q.height); return s.length ? Math.max(...s) : (O.levels || []).find(q => on(q.polys, x, d))?.level || fall(x, d); };
}
function buildOutside(T, O, lush = false, wide = 0) {
  const M = v => v / 1000, G = -M(O.drop), SEA = O.sea && G - M(O.sea.below), deep = G + M(Math.min(0, ...(O.pits || []).map(q => q.lo))), lots = new Map(), levels = new Map(), mats = {
    roof: { c: O.roof?.color || '#8f4f3c', r: O.roof?.type === 'flat' ? .95 : .8, t: O.roof?.type === 'flat' ? 'gravel' : O.roof?.cover === 'thatch' ? 'thatch' : 'rooftile' }, soffit: { c: O.roof?.under || '#f1ece2', r: .9, two: 1 },
    outerwall: { c: '#ede6d9', r: .95 }, step: O.sea ? { c: '#a67c52', r: .75, t: 'decking' } : { c: '#c9c2b4', r: .9 },
    water: { c: '#4fb6c9', r: .06, clear: .62 }, coping: { c: '#e6dfd2', r: .8, t: 'paving', lies: 1 }, trunk: { c: '#7a5f45', r: 1 }, palmtrunk: { c: '#a08a6c', r: 1 },
    leaves: { c: '#5d7f42', r: 1 }, needles: { c: '#3f6244', r: 1 }, fronds: { c: '#5f8a45', r: .9, two: 1 }, blooms0: { c: '#d9688a', r: .9 }, blooms1: { c: '#f0c04c', r: .9 }, blooms2: { c: '#f4f0e6', r: .9 }, blooms3: { c: '#8b6fc0', r: .9 }, blooms4: { c: '#d8573f', r: .9 }, pane: { c: '#5d7480', r: .08 }, sash: { c: '#3b3d3e', r: .5 } };
  const GROUND = { grass: 1, paving: .9, decking: .75, gravel: 1, concrete: .92, sand: 1, flowerbed: 1 };
  let seed = 5; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const lot = (name, mat) => { const k = name + '|' + mat; if (!lots.has(k)) lots.set(k, { name, mat, P: [], N: [], U: [] }); return lots.get(k); };
  const tri = (q, a, b, c, n, uv) => { for (const [i, p] of [a, b, c].entries()) { q.P.push(...p); q.N.push(...(n[i].length ? n[i] : n)); q.U.push(...(uv ? uv(p) : [0, 0])); } };
  const facing = (a, b, c) => { const u = [0, 1, 2].map(k => b[k] - a[k]), v = [0, 1, 2].map(k => c[k] - a[k]); return [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; };
  const face = (q, a, b, c, n, uv) => { const f = facing(a, b, c); if (f[0] * n[0] + f[1] * n[1] + f[2] * n[2] < 0) [b, c] = [c, b]; tri(q, a, b, c, n, uv); };
  // flat or sloping: plane is the height in mm at 0, 0 and its rise along x and d. y: where 0 is, in metres
  const sheet = (name, mat, polys, plane, y, up = 1) => { const [h, hx, hz] = plane || [0, 0, 0], l = Math.hypot(hx, 1, hz), n = [-hx * up / l, up / l, -hz * up / l], g = Math.hypot(hx, hz), q = lot(name, mat);
    const uv = g < 1e-6 ? p => [p[0], -p[2]] : p => [(p[0] * hz - p[2] * hx) / g, (p[0] * hx + p[2] * hz) / g * l];      // on a slope the pattern runs along it, and up it
    for (const [outer, ...holes] of polys) { const ring = r => r.map(p => new T.Vector2(M(p[0]), M(p[1]))), edge = ring(outer), cuts = holes.map(ring), all = edge.concat(...cuts);
      for (const f of T.ShapeUtils.triangulateShape(edge, cuts)) face(q, ...f.map(i => [all[i].x, y + M(h) + hx * all[i].x + hz * all[i].y, all[i].y]), n, uv); } };
  // an upright face from a to b (mm), from the heights lo to the heights hi at both ends (metres). It faces n, or both ways
  const wall = (name, mat, a, b, lo, hi, n) => { const q = lot(name, mat), l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, t = [(b[0] - a[0]) / l, (b[1] - a[1]) / l], p = (k, y) => [M(k[0]), y, M(k[1])], uv = v => [v[0] * t[0] + v[2] * t[1], v[1]], c = [p(a, lo[0]), p(b, lo[1]), p(b, hi[1]), p(a, hi[0])];
    if (hi[1] - lo[1] > 1e-4) face(q, c[0], c[1], c[2], n, uv); if (hi[0] - lo[0] > 1e-4) face(q, c[0], c[2], c[3], n, uv); };
  // the sides of a shape, from one height to another. out: they face away from it, or into it. by: they stand this far out from it, in mm. but: whether a side is left out
  const round = (name, mat, polys, lo, hi, out = 1, by = 0, but) => { const at = (h, p) => typeof h === 'function' ? h(p) : h; for (const poly of polys) for (const [k, ring] of poly.entries()) { let area = 0; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; area += p[0] * q[1] - q[0] * p[1]; });
    ring.forEach((a, i) => { const b = ring[(i + 1) % ring.length], l = Math.hypot(b[0] - a[0], b[1] - a[1]), s = (area > 0) === !k ? out : -out; n = [(b[1] - a[1]) / l * s, 0, -(b[0] - a[0]) / l * s], off = p => by ? [p[0] + n[0] * by, p[1] + n[2] * by] : p; if (l > .5 && !but?.(a, b)) wall(name, mat, off(a), off(b), [at(lo, a), at(lo, b)], [at(hi, a), at(hi, b)], n); }); } };
  const put = (name, mat, geo, m) => { const g = geo.index ? geo.toNonIndexed() : geo; if (m) g.applyMatrix4(m); const q = lot(name, mat), p = g.attributes.position.array, n = g.attributes.normal.array; for (let i = 0; i < p.length; i++) { q.P.push(p[i]); q.N.push(n[i]); } for (let i = 0; i < p.length; i += 3) q.U.push(p[i] + p[i + 2], p[i + 1]); };
  const box = (name, mat, x, y, z, w, h, l, turn = 0) => put(name, mat, new T.BoxGeometry(w, h, l), new T.Matrix4().makeRotationY(turn).setPosition(x, y, z));

  // ---------- the roof, and what closes the building between its floors and down to the ground
  const R = O.roof;
  if (R) { const y = M(R.base), t = M(R.thick), up = z => y + M(z);
    for (const { polys, tiles, plane } of R.faces) { sheet('Roof', 'roof', tiles || polys, plane, y + t, 1); sheet('Roof', 'soffit', polys, plane, y + (R.type === 'flat' ? .02 : 0), -1); }      // a flat one just over the ceiling of a balcony, which has the light
    const upright = (mat, [x0, d0, x1, d1, a, b, c, e]) => { const l = Math.hypot(x1 - x0, d1 - d0) || 1; wall(mat === 'outerwall' ? 'Outer walls' : 'Roof', mat, [x0, d0], [x1, d1], [up(a), up(b)], [up(e), up(c)], [(d1 - d0) / l, 0, -(x1 - x0) / l]); };
    for (const q of R.edges) upright(R.cover === 'thatch' ? 'roof' : 'soffit', q); for (const q of R.walls) upright('outerwall', q);
    if (R.parapet) { const top = y + t + M(R.parapet.height); sheet('Roof', 'outerwall', R.parapet.polys, null, top, 1); round('Roof', 'outerwall', R.parapet.polys, y + t, top); } }
  // on a slope: from the front of a dormer or the middle of a roof window, s along the slope, u back into it and z up from the roof there
  const slope = (q, over) => { const [x, d] = q.at, [a, b] = q.down, y = M(R.base + R.thick + q.z + over); return { a, b, p: (s, u, z) => [M(x - b * s - a * u), y + M(z), M(d + a * s - b * u)] }; };
  const facet = (name, mat, pts, n) => { const q = lot(name, mat), l = Math.hypot(...n) || 1, m = n.map(v => v / l), flat = Math.hypot(m[0], m[2]), uv = p => flat < .01 ? [p[0], -p[2]] : [(p[0] * m[2] - p[2] * m[0]) / flat, p[1] / Math.max(flat, .3)]; for (let i = 2; i < pts.length; i++) face(q, pts[0], pts[i - 1], pts[i], m, uv); };
  // open into the room below: glass to look through, in a frame that shows on both sides
  mats.clearpane = { c: '#dbe7ea', r: .06, clear: .16, two: 1 }; mats.frame = { ...mats.sash, two: 1 };
  for (const q of R?.dormers || []) { const { a, b, p } = slope(q, 0), w = q.width / 2, h = q.height, r = q.rise, out = 150, t = 90, back = z => z / q.tan, down = [a, 0, b], k = r / w;
    const gw = w - 180, g0 = 160, g1 = h - 120, rim = 60;                 // its window: a frame with two casements when it is wide
    if (q.open) { const top = s => h + r - k * Math.abs(s); for (const [s, e, z0, z1] of [[-w, -gw, -200], [gw, w, -200], [-gw, gw, -200, g0], ...(r ? [[-gw, 0, g1], [0, gw, g1]] : [[-gw, gw, g1]])]) facet('Outer walls', 'outerwall', [p(s, 0, z0), p(e, 0, z0), p(e, 0, z1 ?? top(e)), p(s, 0, z1 ?? top(s))], down);
      for (const [s, z, e, y, n] of [[-gw, g0, gw, g0, [0, 1, 0]], [-gw, g1, gw, g1, [0, -1, 0]], [-gw, g0, -gw, g1, [-b, 0, a]], [gw, g0, gw, g1, [b, 0, -a]]]) facet('Roof', 'soffit', [p(s, 0, z), p(e, 0, y), p(e, 105, y), p(s, 105, z)], n); } // the sides of the opening
    else facet('Outer walls', 'outerwall', [p(-w, 0, -200), p(w, 0, -200), p(w, 0, h), ...(r ? [p(0, 0, h + r)] : []), p(-w, 0, h)], down);
    for (const s of [-1, 1]) facet('Outer walls', 'outerwall', [p(s * w, 0, -200), p(s * w, 0, h), p(s * w, back(h), h), p(s * w, 0, 0)].slice(0, 3).concat([p(s * w, back(-200), -200)]), [-b * s, 0, a * s]);
    const e = w + out, low = h - k * out;                                 // its own roof, a little over its walls, and into the slope behind
    for (const s of r ? [-1, 1] : [0]) { const L = r ? 0 : -e, H = s ? s * e : e, zL = r ? h + r : h, zH = r ? low : h, n = r ? [-b * s * k, 1, a * s * k] : [0, 1, 0], top = [[L, -out, zL], [H, -out, zH], [H, back(zH + t) + 60, zH], [L, back(zL + t) + 60, zL]];
      facet('Roof', 'roof', top.map(([x, u, z]) => p(x, u, z + t)), n); facet('Roof', 'soffit', top.map(v => p(...v)), n.map(v => -v)); facet('Roof', 'soffit', [p(L, -out, zL), p(H, -out, zH), p(H, -out, zH + t), p(L, -out, zL + t)], down);
      for (const [x, z, g] of r ? [[H, zH, s]] : [[-e, h, -1], [e, h, 1]]) facet('Roof', 'soffit', [p(x, -out, z), p(x, back(z), z), p(x, back(z + t), z + t), p(x, -out, z + t)], [-b * g, 0, a * g]); }
    if (q.open) { const many = Math.max(1, Math.round(gw * 2 / 900)), each = (gw * 2 - rim) / many, slab = (s, e, z, y) => facet('Roof', 'frame', [p(s, 20, z), p(e, 20, z), p(e, 20, y), p(s, 20, y)], down);
      facet('Roof', 'clearpane', [p(-gw, 25, g0), p(gw, 25, g0), p(gw, 25, g1), p(-gw, 25, g1)], down); slab(-gw, gw, g0, g0 + rim); slab(-gw, gw, g1 - rim, g1); for (let i = 0; i <= many; i++) slab(-gw + i * each, -gw + i * each + rim, g0 + rim, g1 - rim); continue; }
    facet('Roof', 'sash', [p(-gw, -20, g0), p(gw, -20, g0), p(gw, -20, g1), p(-gw, -20, g1)], down); const many = Math.max(1, Math.round(gw * 2 / 900)), each = (gw * 2 - rim) / many;
    for (let i = 0; i < many; i++) { const x = -gw + rim + i * each; facet('Roof', 'pane', [p(x, -30, g0 + rim), p(x + each - rim, -30, g0 + rim), p(x + each - rim, -30, g1 - rim), p(x, -30, g1 - rim)], down); } }
  for (const q of R?.windows || []) { const { a, b, p } = slope(q, 0), w = q.width / 2, l = q.length / 2 / Math.hypot(1, q.tan), up = [a * q.tan, 1, b * q.tan], on = (s, u, z) => p(s, u, u * q.tan + z), rect = (w, l, z) => [on(-w, -l, z), on(w, -l, z), on(w, l, z), on(-w, l, z)], low = rect(w, l, 0), top = rect(w, l, 70);
    if (q.open) { const hole = rect(w - 70, l - 65 / Math.hypot(1, q.tan), 80); top.forEach((v, i) => { const j = (i + 1) % 4; facet('Roof', 'sash', [v, top[j], hole[j], hole[i]], up); }); facet('Roof', 'clearpane', hole, up); }
    else { facet('Roof', 'sash', top, up); facet('Roof', 'pane', rect(w - 70, l - 65, 80), up); } [[a, 0, b], [-b, 0, a], [-a, 0, -b], [b, 0, -a]].forEach((n, i) => facet('Roof', 'sash', [low[i], low[(i + 1) % 4], top[(i + 1) % 4], top[i]], n)); }
  for (const b of O.bands) round('Outer walls', 'outerwall', b.rings, M(b.z0), M(b.z1), 1, b.z0 > 0 ? 4 : 0); // between two floors it hides the edge of the upper one, which has the look of the rooms
  for (const s of O.steps) { const n = s.color ? 'step' + s.color : 'step'; mats[n] ||= { ...mats.step, c: s.color }; sheet('Ground', n, s.polys, null, G + M(s.height), 1); round('Ground', n, s.polys, O.sea ? G + M(s.height) - .19 : deep, G + M(s.height)); }

  // ---------- the ground
  const cover = (type, color) => { const n = 'ground_' + type + color; mats[n] ||= { c: color, r: GROUND[type], t: type, lies: 1 }; return n; };
  if (O.shore) byTheSea();
  if (O.sea) overWater(); else { const base = cover(O.ground.type, O.ground.color); sheet('Ground', base, O.ground.polys, null, G, 1); round('Ground', base, O.shore ? O.ground.polys.map(q => [q[0]]) : [[O.plot]], G - .25, G); }
  // The sea along one side of the plot. The beach falls to it, and goes on on both sides of the plot, and the bottom falls on under the water
  function byTheSea() {
    const q = O.shore, [k, s] = seaward(q.side), b = O.bounds, u0 = q.start * s, u1 = q.edge * s, by = wide * 1000, v0 = b[1 - k] - by, v1 = b[3 - k] + by, far = u1 + (by || 8000), sea = G - M(q.below), sand = cover('sand', q.sand), at = (u, v) => k ? [v, u * s] : [u * s, v], rect = (a, c, v = v0, w = v1) => [at(a, v), at(c, v), at(c, w), at(a, w)];
    const falls = (name, mat, a, c, h0, h1) => { const t = (h1 - h0) / (c - a), p = [h0 - t * a, 0, 0]; p[1 + k] = t * s; sheet(name, mat, [[rect(a, c)]], p, G, 1); }, tone = new T.Color(q.color), hex = c => '#' + c.getHexString();
    falls('Ground', sand, u0, u1, 0, -q.below);
    if (wide) { const { lim } = shoreLand(O, by); for (const [v, w] of [[v0, b[1 - k]], [b[3 - k], v1]]) { sheet('Ground', sand, [[rect(lim, u0, v, w)]], null, G - .004, 1); round('Ground', sand, [[rect(lim, u0, v, w)]], G - .3, G - .004); } }
    mats.seabed = { ...mats[sand], under: sea, c: hex(new T.Color(q.sand).lerp(tone, .3)) }; mats.watersea = { ...mats.water, waves: 1, veil: .6, far: wide > 0, c: hex(tone.clone().multiplyScalar(.6)) }; mats.foam = { c: '#ffffff', r: 1, clear: .45 };
    const run = Math.max(8000, q.depth * 9), n = 10; for (let i = 0; i < n; i++) { const a = u1 + run * i / n, c = Math.min(far, u1 + run * (i + 1) / n), h = u => -q.below - q.depth * Math.min(1, (u - u1) / run) ** .8; if (c > a) falls('Sea', 'seabed', a, c, h(a), h(c)); }      // it gets deeper more slowly
    if (far > u1 + run) sheet('Sea', 'seabed', [[rect(u1 + run, far)]], null, G - M(q.below + q.depth), 1);
    sheet('Sea', 'watersea', [[rect(u1, far)]], null, sea, 1);
    const edge = (v, a) => 260 + 170 * Math.sin(v / 2300 + a) + 110 * Math.sin(v / 870 + 2 * a), w0 = Math.max(v0, b[1 - k] - 60000), w1 = Math.min(v1, b[3 - k] + 60000), m = Math.ceil((w1 - w0) / 400), line = f => Array.from({ length: m + 1 }, (_, i) => { const v = w0 + (w1 - w0) * i / m; return at(u1 + f(v), v); });
    for (const [off, a] of [[0, 0], [1300, 2.1]]) sheet('Sea', 'foam', [[[...line(v => off + (off ? edge(v, a) - 90 : 0)), ...line(v => off + edge(v, a) + (off ? 60 : 0)).reverse()]]], null, sea + .012, 1);      // where a wave runs out, and the one behind it
  }
  // The sea with its sandy bottom, and what stands in it: the building, the decks and the pools, each on a beam all around and on posts
  function overWater() {
    const bed = SEA - M(O.sea.depth), [a, b, c, d] = O.bounds, by = wide * 1000, all = wide ? [[[a - by, b - by], [c + by, b - by], [c + by, d + by], [a - by, d + by]]] : [O.plot], tone = new T.Color(O.ground.color), hex = q => '#' + q.getHexString();
    mats.seabed = { c: hex(new T.Color('#eadfbe').lerp(tone, .75 * (1 - Math.exp(-M(O.sea.depth) / 2.5)))), r: 1, t: 'sand', under: SEA, lies: 1 }; mats.watersea = { ...mats.water, waves: 1, veil: .55, far: wide > 0, c: hex(tone.clone().multiplyScalar(.6)) };
    mats.beam = { c: '#7d5f42', r: .85 }; mats.post = { c: '#8b7760', r: .95 };
    sheet('Sea', 'seabed', [all], null, bed, 1); sheet('Sea', 'watersea', [all], null, SEA, 1);
    const stands = [...O.areas.map(q => [q.polys, G + M(q.level || 0)]), [O.sea.house, Math.min(0, G + .01)]]; for (const [polys, y] of stands) { round('Ground', 'beam', polys, y - .26, y); sheet('Ground', 'beam', polys, null, y - .26, -1); }
    for (const p of O.pools) if (p.y === undefined) { const y = G + M(p.up || 0), low = y - M(p.depth[1]) - .2, n = 'poolside' + p.side_color; mats[n] = { c: p.side_color, r: .8, t: 'planks' }; round('Pools', n, p.side, low, y - (!p.edge.length ? -.03 : p.over ? .06 : .02)); sheet('Pools', n, p.side, null, low, -1); stands.push([p.side, low + .26]); }
    const posts = [], post = (x, z, y) => { if (y - .26 < bed || posts.some(q => Math.hypot(q[0] - x, q[1] - z) < 1100)) return; posts.push([x, z]); put('Ground', 'post', new T.CylinderGeometry(.11, .11, y - .26 - bed, 10, 1, true), new T.Matrix4().makeTranslation(M(x), (y - .26 + bed) / 2, M(z))); };
    const on = (polys, x, z) => polys.some(([outer, ...holes]) => withinRing(outer, x, z) && !holes.some(r => withinRing(r, x, z)));
    for (const [polys, y] of stands.sort((p, q) => p[1] - q[1])) for (const poly of polys) { for (const ring of poly) ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length], o = ring[(i + ring.length - 1) % ring.length], l = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, u = [(q[0] - p[0]) / l, (q[1] - p[1]) / l], n = on([poly], p[0] + u[0] * l / 2 - u[1] * 20, p[1] + u[1] * l / 2 + u[0] * 20) ? [-u[1], u[0]] : [u[1], -u[0]];
          const k = Math.hypot(p[0] - o[0], p[1] - o[1]) || 1, sharp = Math.abs((p[0] - o[0]) / k * u[1] - (p[1] - o[1]) / k * u[0]) > .5, many = Math.max(1, Math.ceil(l / 3000)); for (let j = 0; j < many; j++) { const s = j ? l * j / many : sharp ? 250 : 0, at = [p[0] + u[0] * s + n[0] * 250, p[1] + u[1] * s + n[1] * 250]; if (on([poly], ...at)) post(...at, y); } });
      const xs = poly[0].map(p => p[0]), zs = poly[0].map(p => p[1]), x0 = Math.min(...xs), z0 = Math.min(...zs), nx = Math.ceil((Math.max(...xs) - x0) / 3000), nz = Math.ceil((Math.max(...zs) - z0) / 3000), dx = (Math.max(...xs) - x0) / nx, dz = (Math.max(...zs) - z0) / nz; for (let i = 1; i < nx; i++) for (let j = 1; j < nz; j++) if (on([poly], x0 + i * dx, z0 + j * dz)) post(x0 + i * dx, z0 + j * dz, y); }
  }
  O.areas.forEach(a => { const lift = { paving: .02, concrete: .02, decking: .06, flowerbed: .04 }[a.type] || .008; sheet('Ground', cover(a.type, a.color), a.polys, null, G + M(a.level || 0) + lift, 1); round('Ground', cover(a.type, a.color), a.polys, G + M(a.level || 0), G + M(a.level || 0) + lift); });
  // the walls that hold raised ground, and the low walls with a cap of lighter stone
  const stone = color => { const n = 'stone' + color; mats[n] ||= { c: color, r: .95, t: 'paving' }; return n; }, capped = color => { const n = 'cap' + color; mats[n] ||= { c: '#' + new T.Color(color).lerp(new T.Color('#ffffff'), .35).getHexString(), r: .9 }; return n; };
  if (!O.sea) for (const q of O.levels || []) if (q.level > 0) round('Ground', stone(q.color), q.polys, G, G + M(q.level));
  for (const q of O.pits || []) round('Ground', stone(q.color), q.polys, G + M(q.lo), G + M(q.hi), -1);      // they face into the sunken ground
  const clad = q => { const n = 'boards' + q.color; mats[n] ||= { c: q.color, r: .8, t: 'planks' }; return n; };
  for (const q of O.low_walls || []) { const top = G + M(q.top); round('Ground', q.finish === 'boards' ? clad(q) : stone(q.color), q.polys, O.sea ? G + M(q.foot) - .02 : deep, top - .05); round('Ground', capped(q.color), q.polys, top - .05, top); sheet('Ground', capped(q.color), q.polys, null, top, 1); }

  // ---------- pools: the basin, water in it and stone around it
  O.pools.forEach((p, i) => { const own = p.y !== undefined, G = own ? M(p.y) : M((p.up || 0) - O.drop), Pools = own ? 'Pool on floor ' + (p.level + 1) : 'Pools', inside = 'pool' + i, [h, x, d] = p.plane, floor = ([a, b]) => G + M(h + x * a + d * b), wet = 'water' + i; mats[inside] = { c: '#' + new T.Color(p.color).lerp(new T.Color('#ffffff'), .12).getHexString(), r: .35, t: 'pooltile', under: G - M(p.fall ?? 100), ...(p.lit && { lit: 1 }) }; mats[wet] = { ...mats.water, waves: 1, c: '#' + new T.Color(p.color).multiplyScalar(.62).getHexString() };
    const near = (q, a, b) => { const dx = b[0] - a[0], dz = b[1] - a[1], t = Math.max(0, Math.min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dz) / (dx * dx + dz * dz || 1))); return Math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dz) < 3; };
    const along = (polys, a, b) => [a, b, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]].every(q => polys.some(poly => poly.some(ring => ring.some((c, k) => near(q, c, ring[(k + 1) % ring.length]))))), rim = !own && !p.over ? p.edge : [], capped = (a, b) => along(rim, a, b);
    // where the stone edge has a side of its own the wall ends under it: two faces in one place would show through each other
    sheet(Pools, inside, p.water, p.plane, G, 1); round(Pools, inside, p.water, floor, G + .03, -1, 0, capped); round(Pools, inside, p.water, floor, G - .02, -1, 0, (a, b) => !capped(a, b)); if (own) { round(Pools, 'coping', p.side, M(p.stand), G + .03); levels.set(Pools, p.level); }
    sheet(Pools, wet, p.water, null, G - M(p.fall ?? 100), 1); if (p.edge.length) { sheet(Pools, 'coping', p.edge, null, G + .03, 1); if (!own) round(Pools, 'coping', p.edge, G - (p.over ? .06 : .02), G + .03); }
    if (p.over) { const [rim, channel] = p.over, dark = 'poolrim' + i; mats[dark] = { c: '#7b8285', r: .2, t: 'pooltile' }; mats.pebbles = { c: '#efece4', r: .95, t: 'gravel', lies: 1 };       // the water runs over a tiled rim into a channel with pebbles
      sheet(Pools, dark, rim, null, G - .026, 1); round(Pools, dark, rim, G - .06, G - .026); sheet(Pools, wet, rim, null, G - M(p.fall), 1); sheet(Pools, 'pebbles', channel, null, G - .045, 1); }
    // the steps, the bench and the shelf: each reaches down to the floor, and has no side where it meets that of the pool
    const step = 'poolstep' + i;
    if (p.treads) mats[step] = { ...mats[inside], c: '#' + new T.Color(p.color).lerp(new T.Color('#ffffff'), .45).getHexString() };
    for (const t of p.treads || []) { if (!t.z) { sheet(Pools, 'coping', t.polys, null, G + .03, 1); round(Pools, 'coping', t.polys, floor, G + .03, 1); continue; } sheet(Pools, step, t.polys, null, G - M(t.z), 1); round(Pools, step, t.polys, floor, G - M(t.z), 1, 0, (a, b) => along(p.water, a, b)); }
    if (p.ladder) { const { at, way: [u, v], depth } = p.ladder, P = (s, t, y) => [M(at[0] + v * s - u * t), G + M(y), M(at[1] + u * s - v * t)], foot = -Math.min(depth - 80, 1300); mats.ladder = { c: '#d3d7da', r: .22, m: 1 };      // t: into the pool
      const bar = (a, b, r) => { const A = new T.Vector3(...a), B = new T.Vector3(...b), way = B.clone().sub(A), l = way.length(); put(Pools, 'ladder', new T.CylinderGeometry(r, r, l + r, 10), new T.Matrix4().compose(A.add(B).multiplyScalar(.5), new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), way.normalize()), new T.Vector3(1, 1, 1))); };
      for (const s of [-250, 250]) { const line = [[110, foot], [110, 620], ...[1, 2, 3, 4, 5].map(k => [-70 + 180 * Math.cos(k * Math.PI / 6), 620 + 180 * Math.sin(k * Math.PI / 6)]), [-250, 620], [-250, 0]]; line.slice(1).forEach((q, k) => bar(P(s, ...line[k]), P(s, ...q), .021)); }
      for (let y = -250; y > foot + 60; y -= 250) for (const t of [90, 130]) bar(P(-250, t, y), P(250, t, y), .017); } });

  // ---------- the gates: posts, and leaves that stand open. The first two corners of a leaf lie along it
  for (const g of O.fence?.gates || []) {
    const G = M((g.up || 0) - O.drop), high = M(g.height), bars = g.leaf === 'bars', mid = (r, f, w = .5) => [0, 1].map(i => M((r[0][i] + (r[1][i] - r[0][i]) * f) * (1 - w) + (r[3][i] + (r[2][i] - r[3][i]) * f) * w));
    mats.gate = { c: '#8a6746', r: .8, t: 'planks' }; mats.gatebars = { c: '#2b2a28', r: .5 }; const mat = bars ? 'gatebars' : 'gate';
    for (const r of g.posts) { const [x, z] = mid(r, .5), l = M(Math.hypot(r[1][0] - r[0][0], r[1][1] - r[0][1])), turn = -Math.atan2(r[1][1] - r[0][1], r[1][0] - r[0][0]); box('Fence', mat, x, G + (high + .08) / 2, z, l, high + .08, l, turn); box('Fence', mat, x, G + high + .1, z, l + .04, .04, l + .04, turn); }
    for (const r of g.leaves) { const l = M(Math.hypot(r[1][0] - r[0][0], r[1][1] - r[0][1])), t = M(Math.hypot(r[3][0] - r[0][0], r[3][1] - r[0][1])), turn = -Math.atan2(r[1][1] - r[0][1], r[1][0] - r[0][0]), top = high - .04, low = .07, part = (s, y, w, h, deep, off = .5) => { const [x, z] = mid(r, s / l, off); box('Fence', mat, x, G + y, z, w, h, deep, turn); };
      if (bars) { const n = Math.max(3, Math.round(l / .12)); for (const y of [low + .02, top - .02]) part(l / 2, y, l, .04, t); for (let i = 0; i <= n; i++) part(.015 + (l - .03) * i / n, (low + top) / 2, i % n ? .016 : .03, top - low, i % n ? .016 : .03); }
      else { const n = Math.max(3, Math.round(l / .11)); for (let i = 0; i < n; i++) part(l * (i + .5) / n, (low + top) / 2, l / n - .008, top - low, t * .5, .75); for (const y of [low + .12, top - .12]) part(l / 2, y, l, .09, t * .5, .25);
        const rise = top - low - .33, long = Math.hypot(rise, l - .1), [x, z] = mid(r, .5, .25); if (rise > .1) put('Fence', mat, new T.BoxGeometry(long, .08, t * .46), new T.Matrix4().makeRotationY(turn).multiply(new T.Matrix4().makeRotationZ(Math.atan2(rise, l - .1))).setPosition(x, G + (low + top) / 2, z)); } }
  }
  // ---------- the fence
  if (O.fence) { const F = O.fence; mats.fence = { c: F.color, r: { timber: .85, bars: .5, wall: .95, hedge: 1 }[F.type], ...(F.type === 'timber' && { t: 'planks' }), ...(F.type === 'hedge' && (lush ? { t: 'hedge', lies: 1 } : { t: 'leafy' })) };
    const total = F.paths.reduce((s, p) => s + p.slice(1).reduce((a, q, i) => a + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0), 0), gap = Math.max(.12, M(total) / 2500);
    F.paths.forEach((path, k) => { const G = M((F.ups?.[k] || 0) - O.drop), h = M(F.highs?.[k] ?? F.height); path.slice(1).forEach((b, i) => { const a = path[i], l = M(Math.hypot(b[0] - a[0], b[1] - a[1])), turn = -Math.atan2(b[1] - a[1], b[0] - a[0]), at = (s, y, w, high, deep, over = 0) => box('Fence', 'fence', M(a[0]) + Math.cos(turn) * s, G + y + high / 2, M(a[1]) - Math.sin(turn) * s, w + over, high, deep, turn);
      if (l < .05) return; const t = M(F.thick);
      if (F.type === 'wall') { at(l / 2, 0, l, h, t, t); at(l / 2, h, l, .05, t + .06, t + .06); return; }
      if (F.type === 'hedge') { const n = Math.max(2, Math.ceil(l / Math.max(.35, M(total) / 400))), dx = (b[0] - a[0]) / 1000 / l, dz = (b[1] - a[1]) / 1000 / l, R = [[-1, 0], [-1.06, .45], [-.98, .86], [-.6, 1], [0, 1.03], [.6, 1], [.98, .86], [1.06, .45], [1, 0]], q = lot('Fence', 'fence');      // one bushy row, a little uneven
        const wave = (s, j) => 1 + .07 * Math.sin(s * 3.1 + j * 1.7) + .05 * Math.sin(s * 7.3 + j * 2.9), P = (s, j) => { const k = wave(s, j), o = R[j][0] * t / 2 * k, e = s < .01 ? -t / 2 : s > l - .01 ? t / 2 : 0; return [M(a[0]) + dx * (s + e) - dz * o, G + R[j][1] * h * (1 + (k - 1) * .5), M(a[1]) + dz * (s + e) + dx * o]; };
        const N = j => { const c = R[j][1] * .75, m = Math.hypot(R[j][0], c) || 1; return [-dz * R[j][0] / m, c / m, dx * R[j][0] / m]; };
        for (let k = 0; k < n; k++) for (let j = 0; j < 8; j++) { const s0 = l * k / n, s1 = l * (k + 1) / n, A = P(s0, j), B = P(s1, j), C = P(s1, j + 1), D = P(s0, j + 1), u = N(j), v = N(j + 1), uv = p => [(p[0] + p[2]), p[1]], f = facing(A, B, C), out = f[0] * u[0] + f[1] * (u[1] + v[1]) + f[2] * u[2] >= 0;
          if (out) { tri(q, A, B, C, [u, u, v], uv); tri(q, A, C, D, [u, v, v], uv); } else { tri(q, A, C, B, [u, v, u], uv); tri(q, A, D, C, [u, v, v], uv); } }
        for (const [s, e] of [[0, -1], [l, 1]]) for (let j = 1; j < 8; j++) face(q, P(s, 0), P(s, j), P(s, j + 1), [dx * e, 0, dz * e], p => [p[0] + p[2], p[1]]); return; }
      const posts = Math.max(1, Math.round(l / 2)); for (let k = 0; k <= posts; k++) at(l * k / posts, 0, t * 1.4, h + .04, t * 1.4);
      if (F.type === 'timber') { const n = Math.max(2, Math.floor((h - .06) / .14)); for (let k = 0; k < n; k++) at(l / 2, .06 + k * (h - .06) / n, l, (h - .06) / n - .018, .022); }
      else { for (const y of [.12, h - .06]) at(l / 2, y, l, .04, .03); const n = Math.floor(l / gap); for (let k = 1; k < n; k++) at(l * k / n, .12, .016, h - .12, .016); } }); }); }

  // ---------- lights: a post with a shade, or a small lamp on a spike that leans to the plant it lights
  // Posts, and the timber under a floor that reaches over the one below
  const timber = (c, r = .6) => { const n = 'timber' + c; mats[n] ||= { c, r }; return n; };
  for (const q of O.posts || []) { const r = M(q.w) / 2, z0 = M(q.z0), z1 = M(q.z1), f = z0 + M(q.foot || 0), rod = (mat, a, b, r) => b - a > .001 && put('Posts', mat, new T.CylinderGeometry(r, r, b - a, 24), new T.Matrix4().makeTranslation(M(q.x), (a + b) / 2, M(q.d)));
    if (q.foot) rod(timber(q.foot_color, .9), z0, f, r + .004); rod(timber(q.color), f, z1, r); }
  for (const q of O.frames || []) { const n = timber(q.color), y = M(q.y), lo = y - M(q.h), top = M(q.top) - .002;
    sheet('Frame', n, q.under, null, y - .004, -1);
    round('Frame', n, q.edge, lo, top); sheet('Frame', n, q.edge, null, lo, -1); sheet('Frame', n, q.edge, null, top, 1);
    round('Frame', n, q.beams, lo + .02, y - .004); sheet('Frame', n, q.beams, null, lo + .02, -1); }
  if (O.lights?.length) { mats.lightbody = { c: '#2b2a28', r: .5 }; mats.bulb = { c: '#ffe2b0', r: .6, glow: 1 };
    for (const q of O.lights) { const x = M(q.x), z = M(q.d), h = M(q.h), G = M((q.up || 0) - O.drop), at = (mat, r0, r1, l, y, m = new T.Matrix4()) => put('Lights', mat, new T.CylinderGeometry(r1, r0, l, 14), new T.Matrix4().makeTranslation(x, G + y, z).multiply(m));
      if (q.type === 'path') { at('lightbody', .024, .024, h - .05, (h - .05) / 2); at('bulb', .038, .055, .05, h - .075); at('lightbody', .11, .085, .03, h - .015); continue; }
      const p = lightAim(O, q), way = p ? new T.Vector3(M(p.x - q.x), M(p.h) * .55 + M((p.up || 0) - (q.up || 0)), M(p.d - q.d)).normalize() : new T.Vector3(0, 1, 0), lean = new T.Matrix4().makeRotationFromQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), way));
      at('lightbody', .008, .012, h * .6, h * .3); at('lightbody', .035, .05, h * .5, h * .62, lean); at('bulb', .042, .042, .012, h * .62, lean.clone().multiply(new T.Matrix4().makeTranslation(0, h * .25, 0))); } }

  // ---------- plants
  if (lush) { Object.assign(mats, plantLooks); growPlants(T, O, G, lot); }
  if (lush && wide && O.beyond) { for (const n of ['plants', 'bark']) mats['far' + n] = plantLooks[n]; for (const [side, plants] of Object.entries(beyondPlants(O))) if (plants.length) growPlants(T, { plants, flowers: [] }, G - .2, (name, mat) => lot('Beyond ' + side, 'far' + mat), 3000); }
  const fine = O.plants.length < 40 ? 2 : 1;
  const blob = (mat, x, y, z, r, flat = 1, detail = fine) => { const g = new T.IcosahedronGeometry(1, detail), p = g.attributes.position, n = g.attributes.normal, a = rnd() * 9, v = new T.Vector3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const k = 1 + .1 * Math.sin(v.x * 5 + a) * Math.cos(v.z * 4 - a) + .08 * Math.sin(v.y * 7 + a * 2); p.setXYZ(i, x + v.x * k * r, y + v.y * k * r * flat, z + v.z * k * r); v.y /= flat; v.normalize(); n.setXYZ(i, v.x, v.y, v.z); }
    put('Plants', mat, g); };
  const stem = (mat, x, y, z, h, r0, r1) => put('Plants', mat, new T.CylinderGeometry(r1, r0, h, 9), new T.Matrix4().makeTranslation(x, y + h / 2, z));
  for (const p of lush ? [] : O.plants) { const x = M(p.x), z = M(p.d), h = M(p.h), G = M((p.up || 0) - O.drop);
    if (p.type === 'climber') { const n = p.n || [0, 1], bloom = 'bloom' + p.color; mats[bloom] ||= { c: p.color, r: .9 }; for (let k = 0; k < 9; k++) { const t = k / 8, s = (k % 2 ? 1 : -1) * h * .2 * Math.min(1, .2 + t * 1.3) * (.6 + .4 * rnd()), r = h * .13, at = .1 - M(p.gap || 0), X = x - n[1] * s + n[0] * at, Z = z + n[0] * s + n[1] * at; blob('leaves', X, G + h * (.1 + .8 * t), Z, r, 1, 1); for (let j = 0; j < 3; j++) { const a = j * 2.1 + rnd(); put('Plants', bloom, new T.OctahedronGeometry(r * .3), new T.Matrix4().makeTranslation(X + n[0] * r * .95 - n[1] * Math.cos(a) * r * .5, G + h * (.1 + .8 * t) + Math.sin(a) * r * .5, Z + n[1] * r * .95 + n[0] * Math.cos(a) * r * .5)); } } continue; }
    if (p.type === 'shrub') { for (let k = 0; k < 4; k++) { const a = k * 1.9 + rnd(), r = h * (.34 + .1 * rnd()); blob('leaves', x + Math.cos(a) * h * .22, G + r * .8 + h * .1 * rnd(), z + Math.sin(a) * h * .22, r, .95); } continue; }
    if (p.type === 'tree') { stem('trunk', x, G, z, h * .5, h * .032, h * .02); const s = h * .24; blob('leaves', x, G + h * .74, z, s * 1.05, .95); for (let k = 0; k < 6; k++) { const a = k * Math.PI / 3 + rnd() * .6; blob('leaves', x + Math.cos(a) * s * .85, G + h * (.56 + .16 * rnd()), z + Math.sin(a) * s * .85, s * (.62 + .22 * rnd()), .85); } continue; }
    if (p.type === 'pine') { stem('trunk', x, G, z, h * .3, h * .025, h * .018); for (let k = 0; k < 6; k++) { const t = k / 6, r = h * .2 * (1 - t * .8); put('Plants', 'needles', new T.ConeGeometry(r, h * .27, 12, 1, true), new T.Matrix4().makeRotationY(rnd() * 3).setPosition(x, G + h * (.24 + .13 * k), z)); } continue; }
    const lean = rnd() * 6.28, bend = .1 * h, n = 7, top = t => [x + Math.cos(lean) * bend * t * t, G + h * .84 * t, z + Math.sin(lean) * bend * t * t];      // a palm: a trunk that leans a little, and fronds that hang over
    for (let k = 0; k < n; k++) { const a = top(k / n), b = top((k + 1) / n), l = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), g = new T.CylinderGeometry(h * .017, h * .021, l * 1.02, 8), way = new T.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize(); put('Plants', 'palmtrunk', g, new T.Matrix4().compose(new T.Vector3(...a.map((v, i) => (v + b[i]) / 2)), new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), way), new T.Vector3(1, 1, 1))); }
    const c = top(1), F = lot('Plants', 'fronds'); for (let k = 0; k < 15; k++) { const a = k * 2.4 + rnd() * .3, rise = k < 5 ? .62 : k < 10 ? .32 : .02, L = h * .4 * (.85 + .3 * rnd()), dir = [Math.cos(a), Math.sin(a)], side = [-dir[1], dir[0]], at = s => { const u = s * L; return [c[0] + dir[0] * u * (1 - .18 * s), c[1] + u * rise - s * s * L * .72, c[2] + dir[1] * u * (1 - .18 * s)]; };
      for (let j = 0; j < 12; j++) { const s0 = .06 + j / 12 * .94, s1 = s0 + .055, p0 = at(s0), p1 = at(Math.min(1, s1)), w = L * .24 * Math.sin(Math.PI * Math.min(.97, .18 + s0 * .8)); for (const e of [-1, 1]) { const tip = at(Math.min(1.08, s0 + .16)).map((v, i) => v + (i === 0 ? side[0] : i === 2 ? side[1] : 0) * e * w - (i === 1 ? w * .45 : 0)); const f = facing(p0, p1, tip), m = Math.hypot(...f) || 1, up = f[1] < 0 ? -1 : 1; tri(F, p0, up > 0 ? p1 : tip, up > 0 ? tip : p1, f.map(v => v / m * up)); } } } }
  for (const [x, d, h, tone, up = 0] of lush ? [] : O.flowers) { const r = M(h) * .45, G = M(up - O.drop); blob('leaves', M(x), G + r * .7, M(d), r, .8, 1); for (let k = 0; k < 4; k++) { const a = k * 1.6 + tone; put('Plants', 'blooms' + tone, new T.OctahedronGeometry(r * .3), new T.Matrix4().makeTranslation(M(x) + Math.cos(a) * r * .6, G + r * (1.25 + .2 * rnd()), M(d) + Math.sin(a) * r * .6)); } }

  const parts = [...lots.values()].filter(q => q.P.length).map(({ name, mat, P, N, U, C }) => { const geo = new T.BufferGeometry(); geo.setAttribute('position', new T.Float32BufferAttribute(P, 3)); geo.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); geo.setAttribute('uv', new T.Float32BufferAttribute(U, 2)); if (C) geo.setAttribute('color', new T.Float32BufferAttribute(C, 3)); return { name, mat, geo, level: levels.get(name) }; });
  return { parts, mats };
}
// The pattern of a ground, of roof tiles or of a fence, as light and shade on its colour. Drawn in the page, so only the tour has it
function groundPattern(T, kind, sharp) {
  const size = { grass: 2.4, paving: 1.6, decking: 1.4, gravel: 1.2, concrete: 3, sand: 2, flowerbed: 1.2, rooftile: 1.2, thatch: 1.6, pooltile: 1.2, planks: 1.2, leafy: 1 }[kind], n = 512, c = document.createElement('canvas'), g = c.getContext('2d'); c.width = c.height = n;
  let seed = 23; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647, dots = (count, r, dark, light) => { for (let i = 0; i < count; i++) { const v = rnd(); g.fillStyle = v < .5 ? `rgba(30,30,20,${rnd() * dark})` : `rgba(255,255,240,${rnd() * light})`; const s = r * (.5 + rnd()); g.fillRect(rnd() * n, rnd() * n, s, s); } };
  g.fillStyle = '#ececec'; g.fillRect(0, 0, n, n);
  if (kind === 'grass') { for (let i = 0; i < 15000; i++) { const x = rnd() * n, y = rnd() * n, l = 4 + rnd() * 9; g.strokeStyle = rnd() < .55 ? `rgba(20,45,10,${.08 + rnd() * .22})` : `rgba(240,255,190,${.05 + rnd() * .2})`; g.lineWidth = 1 + rnd(); g.beginPath(); g.moveTo(x, y); g.lineTo(x + rnd() * 6 - 3, y - l); g.stroke(); } }
  else if (kind === 'leafy') { for (let i = 0; i < 5200; i++) { const x = rnd() * n, y = rnd() * n, l = 5 + rnd() * 9; g.fillStyle = rnd() < .55 ? `rgba(12,30,8,${.1 + rnd() * .35})` : `rgba(235,255,190,${.06 + rnd() * .26})`; g.beginPath(); g.ellipse(x, y, l, l * .45, rnd() * 3.2, 0, 7); g.fill(); } }
  else if (kind === 'paving') { dots(9000, 2, .12, .15); const w = n / 4, h = n / 4; for (let j = 0; j < 4; j++) for (let i = -1; i < 4; i++) { const x = i * w + (j % 2) * w / 2, t = rnd(); g.fillStyle = `rgba(${t < .5 ? '0,0,0' : '255,255,255'},${rnd() * .1})`; g.fillRect(x, j * h, w, h); g.strokeStyle = 'rgba(70,62,50,.5)'; g.lineWidth = 3; g.strokeRect(x, j * h, w, h); } }
  else if (kind === 'decking' || kind === 'planks') { const rows = kind === 'planks' ? 8 : 10, h = n / rows; for (let j = 0; j < rows; j++) { g.fillStyle = `rgba(70,35,10,${rnd() * .22})`; g.fillRect(0, j * h, n, h); for (let i = 0; i < 16; i++) { const y = (j + rnd()) * h; g.strokeStyle = `rgba(60,30,10,${rnd() * .2})`; g.lineWidth = 1; g.beginPath(); g.moveTo(0, y); g.lineTo(n, y); g.stroke(); } if (kind === 'decking') { g.fillStyle = 'rgba(25,14,6,.8)'; g.fillRect(0, j * h, n, 4); } } }
  else if (kind === 'rooftile') { const rows = 4, cols = 5, h = n / rows, w = n / cols; for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) { const x = i * w, t = g.createLinearGradient(x, 0, x + w, 0), k = .12 * rnd(); t.addColorStop(0, `rgba(0,0,0,${.42 + k})`); t.addColorStop(.28, `rgba(0,0,0,${.1 + k})`); t.addColorStop(.6, `rgba(255,255,255,${.12 - k * .5})`); t.addColorStop(1, `rgba(0,0,0,${.26 + k})`); g.fillStyle = t; g.fillRect(x, j * h, w, h); g.fillStyle = 'rgba(20,10,5,.55)'; g.fillRect(x, j * h + h - 7, w, 7); } }
  else if (kind === 'thatch') { for (let j = 0; j < 4; j++) for (const by of [-n, 0]) { const y = by + (j + 1) * n / 4, t = g.createLinearGradient(0, y, 0, y + n / 4); t.addColorStop(0, 'rgba(35,22,8,.42)'); t.addColorStop(.3, 'rgba(35,22,8,.05)'); t.addColorStop(1, 'rgba(255,250,225,.12)'); g.fillStyle = t; g.fillRect(0, y, n, n / 4); }      // rows of reed over each other, uneven at their lower end
    for (let i = 0; i < 16000; i++) { const x = rnd() * n, y = Math.floor(rnd() * 4) * n / 4 + rnd() * n / 4, l = 16 + rnd() * 46, lean = rnd() * 6 - 3; g.strokeStyle = rnd() < .5 ? `rgba(48,30,10,${.06 + rnd() * .3})` : `rgba(255,246,210,${.05 + rnd() * .24})`; g.lineWidth = .8 + rnd() * 1.3; for (const by of [0, -n]) { g.beginPath(); g.moveTo(x, y + by); g.lineTo(x + lean, y + by + l); g.stroke(); } } }
  else if (kind === 'pooltile') { const k = 24, w = n / k; for (let i = 0; i < k; i++) for (let j = 0; j < k; j++) { const v = rnd(); g.fillStyle = v < .5 ? `rgba(0,45,75,${v * .5})` : `rgba(255,255,255,${(v - .5) * .8})`; g.fillRect(i * w, j * w, w, w); } g.strokeStyle = 'rgba(250,250,245,.75)'; g.lineWidth = 2; for (let i = 0; i < k; i++) { g.strokeRect(i * w, -4, w, n + 8); g.strokeRect(-4, i * w, n + 8, w); } }
  else dots(kind === 'gravel' ? 9000 : kind === 'flowerbed' ? 14000 : 22000, kind === 'gravel' ? 9 : kind === 'flowerbed' ? 5 : 2, kind === 'gravel' ? .4 : .22, kind === 'gravel' ? .4 : .14);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(1 / size, 1 / size); t.anisotropy = sharp; return t;
}
// The plant that a spotlight shines at: the nearest within a few metres, a tree before a shrub. None: it shines straight up
const lightAim = (O, q) => O.plants.map(p => [Math.hypot(p.x - q.x, p.d - q.d) * (p.type === 'shrub' ? 2 : 1), p]).filter(([far, p]) => far < 1500 + p.h * .4).sort((a, b) => a[0] - b[0])[0]?.[1];
// The light that the lamps of the garden throw at night, as two pictures of the plot seen from above: on the ground, and on the plants. They are laid
// over everything out there as a light map, so any number of lamps costs the same, on a phone too. shell: the outline of the building, which casts a
// shadow. dim: how bright it is without lamps, for materials that take no light of their own. Nothing for a garden without lamps
// The shadow of a piece on the ground around a lamp: its triangles, as the lamp throws them. H: how high the lamp shines from, over the ground at y, in mm. Only what
// is lower than the lamp has a shadow that ends. Gives outlines on the plan, all the same way around, so that they fill as one shape
function lampShadow(T, { geo, at }, x, d, y, H, r) {
  if (!geo.boundingSphere) geo.computeBoundingSphere(); const s = geo.boundingSphere.clone().applyMatrix4(at); if (Math.hypot(s.center.x * 1000 - x, s.center.z * 1000 - d) > r + s.radius * 1000) return [];
  const P = geo.attributes.position, I = geo.index, n = I ? I.count : P.count, v = new T.Vector3(), W = Array.from({ length: P.count }, (_, i) => { v.fromBufferAttribute(P, i).applyMatrix4(at); return [v.x * 1000, v.z * 1000, Math.max(0, v.y * 1000 - y)]; }), top = H * .95, out = [];
  for (let i = 0; i < n; i += 3) { const t = [0, 1, 2].map(k => W[I ? I.getX(i + k) : i + k]); if (t.every(q => q[2] >= top)) continue; const ring = [];
    t.forEach((q, k) => { const e = t[(k + 1) % 3]; if (q[2] <= top) ring.push(q); if (q[2] > top !== e[2] > top) { const f = (top - q[2]) / (e[2] - q[2]); ring.push([q[0] + (e[0] - q[0]) * f, q[1] + (e[1] - q[1]) * f, top]); } });
    const flat = ring.map(([a, b, h]) => { const f = H / (H - h); return [x + (a - x) * f, d + (b - d) * f]; }), area = flat.reduce((sum, q, k) => { const e = flat[(k + 1) % flat.length]; return sum + q[0] * e[1] - e[0] * q[1]; }, 0);
    if (Math.abs(area) > 20) out.push(area > 0 ? flat : flat.reverse()); }
  return out;
}
// Outlines filled into a square of n × n dots: 255 where there is one. A browser takes seconds to fill thousands of outlines that lie over each other. to: from the plan to the dots
function fillRings(rings, n, to) {
  const dots = new Uint8ClampedArray(n * n);
  for (const ring of rings) { const q = ring.map(to), ys = q.map(p => p[1]), last = Math.min(n - 1, Math.floor(Math.max(...ys) - .5));
    for (let y = Math.max(0, Math.ceil(Math.min(...ys) - .5)); y <= last; y++) { let a = 1e9, b = -1e9; for (let i = 0, j = q.length - 1; i < q.length; j = i++) { const [x0, y0] = q[j], [x1, y1] = q[i]; if (y0 > y + .5 === y1 > y + .5) continue; const x = x0 + (x1 - x0) * (y + .5 - y0) / (y1 - y0); a = Math.min(a, x); b = Math.max(b, x); }
      const from = Math.max(0, Math.ceil(a - .5)), end = Math.min(n, Math.ceil(b - .5)); if (end > from) dots.fill(255, y * n + from, y * n + end); } }
  return dots;
}
// pieces: the furniture in the garden, { geo, at }
function gardenGlow(T, O, shell, dim = 0, pieces = []) {
  if (!O.lights?.length && !O.pools.some(p => p.lit && p.y === undefined)) return null;
  const [a, b, c, d] = O.bounds, wide = Math.max(c - a, d - b), n = wide > 40000 ? 2048 : 1024, k = n / wide, canvas = () => { const e = document.createElement('canvas'); e.width = e.height = n; const g = e.getContext('2d'); g.fillStyle = '#' + new T.Color(dim, dim, dim * 1.2).getHexString(); g.fillRect(0, 0, n, n); g.globalCompositeOperation = 'lighter'; return g; };
  const low = canvas(), high = canvas(), one = document.createElement('canvas'), g = one.getContext('2d');
  const shine = (to, x, y, r, tint, force, shade, cast) => { const s = one.width = one.height = Math.max(8, Math.ceil(r * 2 * k)), q = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2); for (let i = 0; i <= 12; i++) { const t = i / 12, v = force * (1 - t * t) ** 2 / (1 + 5 * t * t); q.addColorStop(t, `rgba(${tint},${v ** (1 / 1.6)})`); }
    g.fillStyle = q; g.fillRect(0, 0, s, s); if (shade && shell) { g.globalCompositeOperation = 'destination-out'; g.fillStyle = '#000'; const at = p => [(p[0] - x + r) * k, (p[1] - y + r) * k], out = p => at([x + (p[0] - x) * 60, y + (p[1] - y) * 60]);
      shell.forEach((p, i) => { const e = shell[(i + 1) % shell.length]; g.beginPath(); [at(p), at(e), out(e), out(p)].forEach((v, j) => g[j ? 'lineTo' : 'moveTo'](...v)); g.fill(); });
      if (cast?.length) { const m = s * 2, dots = fillRings(cast, m, p => at(p).map(v => v * 2)), e = document.createElement('canvas'), w = e.getContext('2d'); e.width = e.height = m; const own = w.createImageData(m, m); for (let i = 0; i < dots.length; i++) own.data[i * 4 + 3] = dots[i] * .8; w.putImageData(own, 0, 0); g.filter = `blur(${25 * k}px)`; g.drawImage(e, 0, 0, s, s); g.filter = 'none'; }
      g.globalCompositeOperation = 'source-over'; }
    to.drawImage(one, (x - r - a) * k, (y - r - b) * k); };
  const WARM = '255,196,120';
  for (const q of O.lights || []) { const p = q.type === 'spot' && lightAim(O, q);
    if (q.type === 'path') { const r = 1200 + q.h * 3; shine(low, q.x, q.d, r, WARM, .85, true, pieces.flatMap(p => lampShadow(T, p, q.x, q.d, (q.up || 0) - (O.drop || 0), q.h * .93, r))); shine(high, q.x, q.d, 900 + q.h * 1.5, WARM, .3, true); }
    else { shine(low, q.x, q.d, 1100, WARM, .35, true); if (p) shine(high, p.x, p.d, p.h * (p.type === 'shrub' ? 1.1 : p.type === 'palm' ? .75 : .6), WARM, .9); } }
  for (const p of O.pools) if (p.lit && p.y === undefined) for (const [ring] of p.water) { for (const g of [low, high]) { g.save(); g.filter = `blur(${900 * k}px)`; g.fillStyle = 'rgba(70,170,190,.5)'; g.beginPath(); ring.forEach((q, i) => g[i ? 'lineTo' : 'moveTo']((q[0] - a) * k, (q[1] - b) * k)); g.fill(); g.restore(); } low.fillStyle = 'rgba(150,235,245,.62)'; low.beginPath(); ring.forEach((q, i) => low[i ? 'lineTo' : 'moveTo']((q[0] - a) * k, (q[1] - b) * k)); low.fill(); }
  const map = g => { const t = new T.CanvasTexture(g.canvas); t.colorSpace = T.SRGBColorSpace; t.flipY = false; t.channel = 1; return t; }, maps = [map(low), map(high)];
  // the light on the ground at a place, red, green and blue, from a small copy of the picture
  let small = null; const at = (x, y) => { const m = 128; if (!small) { const e = document.createElement('canvas'), w = e.getContext('2d', { willReadFrequently: true }); e.width = e.height = m; w.imageSmoothingQuality = 'high'; w.drawImage(low.canvas, 0, 0, m, m); small = w.getImageData(0, 0, m, m).data; }
    const cell = v => Math.max(0, Math.min(m - 1, v / wide * m | 0)), i = 4 * (cell(y - b) * m + cell(x - a)); return new T.Color().setRGB(small[i] / 255, small[i + 1] / 255, small[i + 2] / 255, T.SRGBColorSpace).toArray(); };
  return { at, drop: () => maps.forEach(t => t.dispose()), of: (name, mat) => /^(ground_|coping|step|stone|cap|fence|pool)/.test(mat) && !/^Pool on/.test(name) ? maps[0] : name === 'Plants' ? maps[1] : null,
    lay: geo => { const p = geo.attributes.position, uv = new Float32Array(p.count * 2); for (let i = 0; i < p.count; i++) { uv[i * 2] = (p.getX(i) * 1000 - a) / wide; uv[i * 2 + 1] = (p.getZ(i) * 1000 - b) / wide; } geo.setAttribute('uv1', new T.BufferAttribute(uv, 2)); } };
}
// The windows and doors in the outer walls: the middle, the way along the wall, the way out, and half of the length and of the thickness, in mm. posed: from the
// lines of a wall at an angle to the plan. An opening between two rooms has the house on both sides
function outerOpenings(P, posed) {
  const within = ([x, d]) => withinRing(P.outline, x, d);
  return [...P.windows.map(w => [w.at, w]), ...P.doors.map(q => [q.hole, q])].flatMap(([r, q]) => { if (!r) return []; const m = [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2], c = posed(q.pose, m), way = (a, b) => { const e = posed(q.pose, [m[0] + a, m[1] + b]); return [e[0] - c[0], e[1] - c[1]]; };
    const long = way(q.v ? 0 : 1, q.v ? 1 : 0), out = way(q.v ? 1 : 0, q.v ? 0 : 1), half = Math.abs(q.v ? r[3] - r[1] : r[2] - r[0]) / 2, deep = Math.abs(q.v ? r[2] - r[0] : r[3] - r[1]) / 2;
    const [a, b] = [1, -1].map(s => within([c[0] + out[0] * s * (deep + 60), c[1] + out[1] * s * (deep + 60)])); return a === b ? [] : [{ c, long, out: a ? out.map(v => -v) : out, half, deep }]; });
}
// Where a point is in an opening, or null: how far it is to the outer face of the wall. spare: how far it may stick out
const inOpening = (q, x, d, spare = 40) => { const u = x - q.c[0], v = d - q.c[1], b = u * q.out[0] + v * q.out[1]; return Math.abs(u * q.long[0] + v * q.long[1]) <= q.half + 60 && Math.abs(b) <= q.deep + spare ? q.deep - b : null; };
// The same light on what stands up in the garden: the furniture, and the outer walls. It faces every way, so each corner gets its own light, by how far the
// lamps are and whether it faces them. map: how warm (across) and how much from the water (down), which the corners point into. Nothing for a garden without lamps
function sideGlow(T, O, shell, openings = []) {
  const ground = -(O.drop || 0), lamps = (O.lights || []).map(q => ({ x: q.x, d: q.d, y: ground + (q.up || 0) + (q.h || 150), r: q.type === 'path' ? 1600 + q.h * 3 : 1100, force: q.type === 'path' ? 1 : .3 }));
  const pools = O.pools.filter(p => p.lit && p.y === undefined).flatMap(p => p.water.map(([ring]) => ({ ring, y: ground + (p.up || 0) }))); if (!lamps.length && !pools.length) return null;
  const w = 256, h = 16, data = new Uint8Array(w * h * 4), srgb = v => Math.round(255 * (v <= .0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - .055));
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const a = i / (w - 1), b = j / (h - 1); [[1, .07], [.55, .4], [.19, .5]].forEach(([warm, water], k) => { data[(j * w + i) * 4 + k] = srgb(Math.min(1, a * warm + b * water)); }); data[(j * w + i) * 4 + 3] = 255; }
  const map = new T.DataTexture(data, w, h, T.RGBAFormat); map.colorSpace = T.SRGBColorSpace; map.minFilter = map.magFilter = T.LinearFilter; map.channel = 1; map.needsUpdate = true;
  const fall = t => t >= 1 ? 0 : (1 - t * t) ** 2 / (1 + 5 * t * t), side = (a, b, x, d) => (b[0] - a[0]) * (d - a[1]) - (b[1] - a[1]) * (x - a[0]);
  const hidden = (q, x, d) => shell?.some((a, i) => { const b = shell[(i + 1) % shell.length], p = [q.x, q.d], e = [x, d]; return side(a, b, ...p) > 0 !== side(a, b, ...e) > 0 && side(p, e, ...a) > 0 !== side(p, e, ...b) > 0; });      // the house is in between
  // what is in an opening of the outer wall gets the light that comes to the opening, but not on the side of the room
  const dark = (q, x, d, n) => { for (const o of openings) { const left = inOpening(o, x, d); if (left === null) continue; return n.x * o.out[0] + n.z * o.out[1] < -.3 || hidden(q, x + o.out[0] * (left + 30), d + o.out[1] * (left + 30)); } return hidden(q, x + n.x * 30, d + n.z * 30); };
  const shore = (ring, x, d) => { let near = 1e9; for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [a, b] = ring[j], u = ring[i][0] - a, v = ring[i][1] - b, t = Math.max(0, Math.min(1, ((x - a) * u + (d - b) * v) / (u * u + v * v || 1))); near = Math.min(near, Math.hypot(a + u * t - x, b + v * t - d)); } return near; };
  // geo: gets where its corners point to. at: where the piece stands. A geometry that several pieces share must be a copy of its own
  // finer: the same geometry with more corners close to a lamp. A wall has too few of its own to show where the light ends
  const finer = (geo, at) => { const flat = geo.index ? geo.toNonIndexed() : geo, names = Object.keys(flat.attributes), A = names.map(k => flat.attributes[k]), P = flat.attributes.position, out = names.map(() => []), v = () => new T.Vector3(), t = new T.Triangle(), n = v(), c = v(), m = v(), near = v(); let more = false;
    const put = (tri, deep) => { const w = tri.map(q => q.at), long = [0, 1, 2].map(i => w[i].distanceTo(w[(i + 1) % 3])), i = long.indexOf(Math.max(...long)); t.set(...w); t.getNormal(n); t.getMidpoint(c); let want = 1e9;
      for (const q of lamps) { m.set(q.x, q.y, q.d); if (n.dot(near.copy(m).sub(c)) <= 0) continue; const l = t.closestPointToPoint(m, near).distanceTo(m); if (l < q.r) want = Math.min(want, Math.max(150, l * .5)); }
      for (const q of pools) if (shore(q.ring, c.x, c.z) - long[i] < 2200) want = Math.min(want, 500);
      if (deep > 14 || long[i] <= want) { for (const q of tri) q.of.forEach((a, k) => out[k].push(...a)); return; }
      more = true; const a = tri[i], b = tri[(i + 1) % 3], e = tri[(i + 2) % 3], half = { at: v().lerpVectors(a.at, b.at, .5), of: a.of.map((q, k) => q.map((x, j) => (x + b.of[k][j]) / 2)) }; put([a, half, e], deep + 1); put([half, b, e], deep + 1); };
    for (let i = 0; i < P.count; i += 3) put([0, 1, 2].map(k => ({ at: v().fromBufferAttribute(P, i + k).applyMatrix4(at).multiplyScalar(1000), of: A.map(q => Array.from({ length: q.itemSize }, (_, j) => q.getComponent(i + k, j))) })), 0);
    if (!more) return geo; const g = new T.BufferGeometry(); names.forEach((k, j) => g.setAttribute(k, new T.BufferAttribute(new Float32Array(out[j]), A[j].itemSize))); return g; };
  // the lamps and the pools that reach a piece, or null. at: where it stands
  const reach = (geo, at) => { if (!geo.boundingSphere) geo.computeBoundingSphere(); const s = geo.boundingSphere.clone().applyMatrix4(at), { x, y, z } = s.center.multiplyScalar(1000), r = s.radius * 1000;
    const L = lamps.filter(q => Math.hypot(q.x - x, q.y - y, q.d - z) < q.r + r), W = pools.filter(q => withinRing(q.ring, x, z) || shore(q.ring, x, z) < 2200 + r); return L.length || W.length ? [L, W] : null; };
  return { map, finer, reach, lay: (geo, at, [lamps, pools] = reach(geo, at) || [[], []]) => { const P = geo.attributes.position, N = geo.attributes.normal, uv = new Float32Array(P.count * 2), p = new T.Vector3(), n = new T.Vector3(), turn = new T.Matrix3().getNormalMatrix(at);
    for (let i = 0; i < P.count; i++) { p.fromBufferAttribute(P, i).applyMatrix4(at).multiplyScalar(1000); if (N) n.fromBufferAttribute(N, i).applyMatrix3(turn).normalize(); else n.set(0, 1, 0); let warm = 0, water = 0;
      for (const q of lamps) { const x = q.x - p.x, y = q.y - p.y, d = q.d - p.z, l = Math.hypot(x, y, d) || 1; if (l >= q.r || dark(q, p.x, p.z, n)) continue; const faces = Math.max(0, (n.x * x + n.y * y + n.z * d) / l), over = Math.max(.25, Math.min(1, 1 + y / l)); warm += q.force * fall(l / q.r) * over * (.22 + .78 * faces); }      // little goes up past the cap of a lamp
      for (const q of pools) { const l = shore(q.ring, p.x, p.z), up = Math.max(0, p.y - q.y); water += .55 * fall(Math.hypot(l, up) / 2200) * (.6 - .4 * n.y); }      // from below
      uv[i * 2] = .5 / w + Math.min(1, warm) * (1 - 1 / w); uv[i * 2 + 1] = .5 / h + Math.min(1, water) * (1 - 1 / h); }
    const was = geo.attributes.uv1; if (was?.userData?.glow) { was.array.set(uv); was.needsUpdate = true; } else { const a = new T.BufferAttribute(uv, 2); a.userData = { glow: true }; geo.setAttribute('uv1', a); } } };      // a door that moves gets new values in the same place
}
// What a mat is drawn with: the options of a material. photos: the textures of the ground by kind, { size, gain, map, bumps }. A plan gives the ground its colour,
// and a texture only says how much lighter or darker each spot is. Without its photo a ground has the drawn pattern. plain: for a material that takes no light
function outsideLook(T, d, { photos = {}, sharp = 1, done = () => {}, plain = false, kept = {} }) {
  const photo = photos[d.t], laid = (src, colour, size) => kept[src] ||= (() => { const t = new T.TextureLoader().load(src, done); if (colour) t.colorSpace = T.SRGBColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(1 / size, 1 / size); t.anisotropy = sharp; return t; })();
  const o = { color: new T.Color(d.c).multiplyScalar((photo ? photo.gain : 1) * (plain || !d.lies ? 1 : .68)), map: photo ? laid(photo.map, true, photo.size) : d.t ? kept[d.t] ||= groundPattern(T, d.t, sharp) : null, side: d.two ? T.DoubleSide : T.FrontSide,
    ...(d.clear && { transparent: true, opacity: d.veil || (d.waves ? .3 : d.clear), depthWrite: false }), ...(d.cut && { alphaTest: d.cut }), ...((d.tint || d.under !== undefined) && { vertexColors: true }) };
  if (plain) return o;
  return { ...o, roughness: d.waves ? 1 : d.r, ...(photo?.bumps && { normalMap: laid(photo.bumps, false, photo.size) }), ...(d.under !== undefined && { emissive: '#ffffff', emissiveIntensity: .3, emissiveMap: kept.shimmer ||= waterPicture(T, 'shimmer', sharp) }) };
}
// The mirror of the water: only what it reflects, laid over it, so that it is clear from above and a mirror from the side
const waterShine = (T, kept, sharp = 1, rend = null) => kept.shine ||= laidLight(T, new T.MeshPhysicalMaterial({ color: 0, ior: 1.85, roughness: .04, envMapIntensity: .8, normalMap: kept.ripples ||= waterPicture(T, 'ripples', sharp), normalScale: new T.Vector2(.3, .3), transparent: true, blending: T.AdditiveBlending, depthWrite: false, userData: { water: true } }), rend);
// The same over the sea around a plot, which ends far off: it fades out before the haze begins, or its light would come on top of that. O: the data of the outside
function seaShine(T, kept, O, sharp, rend) {
  const [a, b, c, d] = O.bounds, x = (a + c) / 2000, z = (b + d) / 2000, near = Math.hypot(c - a, d - b) / 2000 + 15, geo = new T.RingGeometry(.01, near + 110, 48, O.shore ? 48 : 24).rotateX(-Math.PI / 2).translate(x, -(O.drop + (O.sea || O.shore).below) / 1000, z), p = geo.attributes.position, uv = geo.attributes.uv, tone = new Float32Array(p.count * 4).fill(1);
  for (let i = 0; i < p.count; i++) { uv.setXY(i, p.getX(i), -p.getZ(i)); const t = Math.min(1, Math.max(0, (Math.hypot(p.getX(i) - x, p.getZ(i) - z) - near) / 100)); tone[i * 4 + 3] = (1 - t) ** 2; }
  if (O.shore) { const [k, s] = seaward(O.shore.side), out = i => ((k ? p.getZ(i) : p.getX(i)) * 1000 - O.shore.edge) * s > 0, all = [...geo.index.array], left = []; for (let i = 0; i < all.length; i += 3) if (all.slice(i, i + 3).some(out)) left.push(...all.slice(i, i + 3)); geo.setIndex(left); }      // none under the land
  geo.setAttribute('color', new T.BufferAttribute(tone, 4)); const m = kept.seashine = laidLight(T, waterShine(T, kept, sharp, rend).clone(), rend); m.vertexColors = true; m.fog = false; return new T.Mesh(geo, m);
}
// The sea along a plot, for a tour on WebGL. Waves come in from far out, slow down and crowd together where it gets shallow, break, run up the beach as a thin
// sheet and drain back. Every stretch of the beach has a time and a strength of its own. They leave torn foam, and sand that is wet for a while. Written for
// DraftTour, with ideas from Cozywater by Ohad Barzilay (MIT, github.com/LeanEntropy/cozywater). It takes the place of the parts watersea and foam, which a
// rendered picture and a model of the house keep. sky: the picture of skyPicture. Returns the mesh, with tell({ night, haze, bright }) and flow(seconds)
function seaWater(T, kept, O, sharp, sky, sun) {
  const q = O.shore, [k, s] = seaward(q.side), M = v => v / 1000, mid = M(O.bounds[1 - k] + O.bounds[3 - k]) / 2, y = -M(O.drop + q.below), P = [], I = [];
  const steps = list => list.slice(1).flatMap(([to, by], i) => { const from = list[i][0], n = Math.round((to - from) / by); return Array.from({ length: n }, (_, j) => from + (to - from) * (j + 1) / n); }), half = steps([[0], [50, 2], [110, 6], [400, 58]]);
  const us = [-6, ...steps([[-6], [0, .5], [14, .35], [40, 1], [90, 2.5], [160, 14]]), 210, 280, 380, 520, 720, 1000, 1500, 2400, 4000, 7000], vs = [...half.map(v => -v).reverse(), 0, ...half], wide = vs.length, flip = k ? s < 0 : s > 0;
  us.forEach((u, i) => vs.forEach((v, j) => { const w = v * (1 + Math.max(0, u - 160) / 415); P.push(...(k ? [mid + w, y, M(q.edge) + u * s] : [M(q.edge) + u * s, y, mid + w])); if (i && j) { const d = i * wide + j, b = d - wide; I.push(...(flip ? [b - 1, d, d - 1, b - 1, b, d] : [b - 1, d - 1, d, b - 1, d, b])); } }));
  const geo = new T.BufferGeometry(); geo.setAttribute('position', new T.Float32BufferAttribute(P, 3)); geo.setIndex(I); const own = new T.Color(q.color), hsl = own.getHSL({}), light = T.UniformsUtils.clone(T.UniformsLib.fog), run = Math.max(8, M(q.depth) * 9), deepest = M(q.depth), pace = Math.sqrt(9.8 * deepest / run ** .8);
  const uniforms = { ...light, ripples: { value: kept.ripples ||= waterPicture(T, 'ripples', sharp) }, lace: { value: kept.shimmer ||= waterPicture(T, 'shimmer', sharp) }, foamy: { value: foamPicture(T, sharp) }, sky: { value: sky }, time: { value: 0 }, bright: { value: 1 }, night: { value: 0 }, tint: { value: new T.Color(1, 1, 1) }, sun: { value: new T.Vector3(...sun).normalize() }, fast: { value: 0 },
    way: { value: new T.Vector3(k ? 0 : s, k ? s : 0, M(q.edge) * s) }, bed: { value: new T.Vector3(q.below / q.beach, run, deepest) }, pace: { value: new T.Vector2(1 / (.6 * pace), 1 / Math.sqrt(9.8 * deepest)) }, sand: { value: new T.Color(q.sand) },
    near: { value: new T.Color().setHSL(hsl.h - .02, Math.min(1, hsl.s * 1.25), Math.min(.6, hsl.l * 1.25)) }, own: { value: own }, deep: { value: new T.Color().setHSL(hsl.h + .055, Math.min(1, hsl.s * 1.35), hsl.l * .42) } };
  // u: how far out from the edge of the plot, v: along the beach, in metres. PERIOD: seconds from wave to wave, REACH: how far the strongest runs up the sand
  const waves = `uniform float time;uniform vec3 way,bed;uniform vec2 pace;
const float PERIOD=7.,REACH=3.4;
float dots(float n,float x){float i=floor(x),f=x-i;f=f*f*(3.-2.*f);vec2 q=fract(sin(vec2(i,i+1.)*127.1+mod(n,97.)*311.7)*43758.5453);return mix(q.x,q.y,f);}
float strong(float n,float v){return .38+.42*dots(n,v*.055)+.2*dots(n+31.,v*.19);}
float cycle(float u,float v){float x=max(u,0.),t=pow(min(x,bed.y),.6)*pace.x+max(0.,x-bed.y)*pace.y;return (time+t-1.7*sin(v*.037+.8)-1.1*sin(v*.083+2.1)-.4*sin(v*.21))/PERIOD+40.;}
float lift(float u,float v){if(u<0.||u>95.)return 0.;float c=cycle(u,v),n=floor(c),f=c-n,shoal=smoothstep(26.,3.,u);
float size=mix(.10,.34,shoal)*smoothstep(0.,4.5,u)*smoothstep(95.,45.,u);
return size*(mix(strong(n,v),strong(n+1.,v),smoothstep(.8,1.,f))*(exp(-f*mix(4.,6.5,shoal))+exp(-(1.-f)*mix(5.,24.,shoal)))-.22);}
float ran(float f){float x=clamp(f*PERIOD/5.8,0.,1.);return sin(3.14159*pow(x,.58));}
`;
  const m = new T.ShaderMaterial({ uniforms, transparent: true, depthWrite: false, fog: true, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4, vertexShader: `${waves}varying vec3 vAt;
void main(){vAt=(modelMatrix*vec4(position,1.)).xyz;float u=dot(vAt.xz,way.xy)-way.z,v=dot(vAt.xz,vec2(-way.y,way.x));vAt.y+=u<0.?-u*bed.x+.015:lift(u,v)+.015;
gl_Position=projectionMatrix*viewMatrix*vec4(vAt,1.);gl_Position.z=min(gl_Position.z,gl_Position.w*.9999);}`, fragmentShader: `${waves}uniform sampler2D ripples,lace,foamy,sky;uniform float bright,night,fast;uniform vec3 tint,sun,near,own,deep,sand,fogColor;varying vec3 vAt;
vec2 lean(vec2 p){return texture2D(ripples,p).xy*2.-1.;}
// foam torn to a net: a little of it is thin lines, much of it is nearly closed
float torn(vec2 p,float much){vec2 w=lean(p/5.3)*.22+lean(p.yx/1.9)*.05;float net=.62*texture2D(foamy,p/2.6+w).r+.38*texture2D(foamy,p.yx/1.07-w*1.7).r+.16*lean(p/6.7).x;return smoothstep(1.-much*.95,1.13-much*.9,net)*smoothstep(0.,.1,much);}
void main(){
vec2 p=vAt.xz;float u=dot(p,way.xy)-way.z,v=dot(p,vec2(-way.y,way.x));vec3 look=cameraPosition-vAt;float far=length(look);look/=far;
float c=cycle(u,v),n=floor(c),f=c-n,age=f*PERIOD,power=strong(n,v),lobes=lean(vec2(v/7.3,n*.37)).x*.55+lean(vec2(v/2.1,n*.61)).y*.2;
// the sheet that runs up the beach, how far it came, and what is still wet of this wave and of the two before it
float reach=REACH*power*(1.+.3*lobes),edge=reach*ran(f),wet=0.;
for(int i=0;i<3;i++){float b=float(i),r=i==0?(f*PERIOD<2.05?edge:reach):REACH*strong(n-b,v)*(1.+.3*(lean(vec2(v/7.3,(n-b)*.37)).x*.55+lean(vec2(v/2.1,(n-b)*.61)).y*.2));wet=max(wet,smoothstep(-.03,.28,u+r)*(1.-(max(0.,age-2.)+b*PERIOD)/(PERIOD*2.6)));}
if(u<0.&&u<-edge&&wet<.01)discard;
float high=lift(u,v),depth=u<0.?(u+edge)*.035:bed.z*pow(min(1.,u/bed.y),.8)+high+.035*edge*exp(-u*.8);
float fine=1./(1.+far*.035),broad=1./(1.+far*.006),shallow=smoothstep(0.,.5,depth);
vec2 g=lean(p/2.7+vec2(time*.035,time*.024))*.11*fine+lean(p.yx/7.3-vec2(time*.021,-time*.027))*.13*broad;
if(fast<.5)g+=lean(p/31.+vec2(-time*.008,time*.011))*.15+lean(p.yx/117.+time*.003)*.09+lean(p/.9-time*.05)*.05*fine;
g*=mix(.25,1.,shallow);float rise=(lift(u+.15,v)-lift(u-.15,v))/.3;g-=way.xy*rise*1.5;
vec3 up=normalize(vec3(g.x,1.,g.y));
float face=max(dot(up,look),0.),mirror=.02+.98*pow(1.-face,5.);mirror=min(mirror,mix(.42,.27,smoothstep(6.,110.,far)));
vec3 to=reflect(-look,up);to.y=abs(to.y)+mix(.12,.34,smoothstep(5.,120.,far));to=normalize(to);
vec3 above=texture2D(sky,vec2(atan(to.z,-to.x)/6.2831853,pow(asin(min(1.,to.y))/1.5707963,.6667))).rgb*tint;
float patchy=fast<.5?lean(p/83.+.3).x+lean(p.yx/210.).y:0.,deepness=max(0.,depth)*(1.+.35*patchy)+max(0.,u-bed.y*.6)*.035;
vec3 body=mix(mix(near,own,1.-exp(-deepness*1.1)),deep,1.-exp(-deepness*.2));
body*=1.+.45*(g.x+g.y);body+=near*clamp(dot(way.xy,look.xz)<0.?-rise*2.2:rise*1.2,0.,.5)*smoothstep(1.,4.,u);      // light through a wave that stands up
float veil=1.-exp(-max(0.,depth)*1.25*smoothstep(-.5,3.,u)-max(0.,u-7.)*.13);
// the net of light on the sand under it, which bends with the waves
float net=0.;if(fast<.5&&depth>0.){vec2 w=g*1.6*min(depth,1.);net=min(1.,1.5*sqrt(texture2D(lace,p/2.3+w+time*vec2(.021,.013)).r*texture2D(lace,p.yx/1.9-w-time*vec2(.017,-.019)).r));net*=smoothstep(.08,.5,depth)*exp(-depth*.85)*(1.-night)*smoothstep(45.,8.,far);}
// foam: where a wave breaks and behind it, what is left of it, and on the sheet that runs up the sand. It moves with the water
float carried=edge*exp(-max(0.,u)*.55);vec2 q=vec2(v,u+carried*.85)+g*.35;
float breaks=smoothstep(10.5,5.5,u)*smoothstep(.36,.62,power+.12*lobes)*smoothstep(-.2,.8,u),front=smoothstep(.955,.985,f);
float much=breaks*max(front*.98,.93*exp(-age/2.1));much=max(much,smoothstep(9.,1.,u)*step(0.,u)*.56*exp(-age/6.));
float behind=u+edge,sheet=step(0.,behind)*smoothstep(3.,0.,u);
much=max(much,sheet*(.96*exp(-behind/.22)*mix(1.,.55,smoothstep(1.8,5.,age))+.66*exp(-behind/2.1)*exp(-max(0.,age-1.6)/2.6)));
float foam=torn(q,clamp(much,0.,1.))*mix(1.,.9,night)*(1.-.4*smoothstep(50.,140.,far));
foam=max(foam,sheet*smoothstep(.10,.03,abs(behind-.05))*.75*smoothstep(6.,3.,age));      // the bright rim of the sheet
float glint=pow(max(0.,dot(to,normalize(sun+vec3(0.,mix(.12,.34,smoothstep(5.,120.,far)),0.)))),mix(420.,110.,smoothstep(5.,90.,far)))*9.*(1.-night)*(.35+.65*broad);
vec3 colour;float a;
if(behind>0.){float solid=max(veil,foam);solid=1.-(1.-solid)*(1.-net*.8);float clear=1.-mirror*(1.-foam);
colour=mix(mix(body*bright,mix(near,vec3(1.),.65)*bright*1.25,net*.8),vec3(.97)*bright*mix(.8,.97,foam),foam);
a=1.-(1.-solid)*clear;colour=(colour*solid*clear+(above*.92+tint*glint)*mirror*(1.-foam))/max(a,.001);
float under=clamp(wet,0.,1.)*.4*(1.-smoothstep(0.,.12,depth));colour=mix(colour,sand*bright*.45,under*(1.-a));a=max(a,under);}
else{float shine=(.06+.7*pow(1.-max(look.y,0.),5.))*smoothstep(.35,1.,wet);float line=smoothstep(.10,.0,abs(u+reach-.04))*step(2.,age)*exp(-(age-2.)/3.);
colour=mix(sand*sand*bright*.5,above,shine);a=clamp(wet,0.,1.)*.62;float left=torn(vec2(v,u*1.6),.45)*line;colour=mix(colour,vec3(.95)*bright,left);a=max(a,left*.8);}
gl_FragColor=vec4(colour,a);
#include <tonemapping_fragment>
#include <colorspace_fragment>
gl_FragColor.rgb=mix(gl_FragColor.rgb,fogColor,.35*smoothstep(80.,1200.,far)+.4*smoothstep(1000.,6500.,far));
}` });
  const mesh = new T.Mesh(geo, m); mesh.frustumCulled = false; mesh.renderOrder = 3; mesh.raycast = () => {};
  return Object.assign(mesh, { tell: ({ night, haze, bright }) => { uniforms.night.value = night ? 1 : 0; uniforms.tint.value.copy(haze); uniforms.bright.value = bright; }, flow: t => { uniforms.time.value = t; }, simple: on => { uniforms.fast.value = on ? 1 : 0; } });
}
// Water takes the red out of what lies deep, and less of the green and blue. geo: gets its colours. level: the height of the water
function underWater(T, geo, level) {
  const p = geo.attributes.position, c = new Float32Array(p.count * 3);
  for (let i = 0; i < p.count; i++) { const d = Math.max(0, level - p.getY(i)); [.62, .2, .1].forEach((k, j) => { c[i * 3 + j] = Math.exp(-k * d); }); }
  geo.setAttribute('color', new T.BufferAttribute(c, 3));
}
// ripples: which way the surface of the water leans. shimmer: the net of light that small waves throw on the floor of a pool. Both repeat without a seam
function waterPicture(T, what, sharp) {
  const n = 256, size = what === 'ripples' ? 3 : 1.7, c = document.createElement('canvas'), g = c.getContext('2d'), q = g.createImageData(n, n); c.width = c.height = n;
  let seed = 31; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  if (what === 'ripples') {
    const waves = Array.from({ length: 26 }, () => { const k = 2 + rnd() * 9, a = rnd() * 7; return [Math.round(Math.cos(a) * k), Math.round(Math.sin(a) * k), rnd() * 7, .16 / Math.sqrt(k)]; });
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { let u = 0, v = 0; for (const [a, b, s, h] of waves) { const w = Math.cos((a * x + b * y) / n * 2 * Math.PI + s) * h, l = Math.hypot(a, b) || 1; u += w * a / l; v += w * b / l; }
      const l = Math.hypot(u, v, 1), i = (y * n + x) * 4; q.data[i] = 127.5 - u / l * 127.5; q.data[i + 1] = 127.5 + v / l * 127.5; q.data[i + 2] = 127.5 + 127.5 / l; q.data[i + 3] = 255; }
  } else {
    const spots = Array.from({ length: 26 }, () => [rnd() * n, rnd() * n]), gap = v => Math.min(Math.abs(v), n - Math.abs(v)), turn = 2 * Math.PI / n;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const X = x + 6 * Math.sin(y * turn * 3), Y = y + 6 * Math.sin(x * turn * 2 + 1); let a = 1e9, b = 1e9; for (const [u, v] of spots) { const l = Math.hypot(gap((X - u) % n), gap((Y - v) % n)); if (l < a) { b = a; a = l; } else if (l < b) b = l; }
      const i = (y * n + x) * 4, e = 255 * Math.exp(-(b - a) / 5); q.data[i] = q.data[i + 1] = q.data[i + 2] = e; q.data[i + 3] = 255; }
  }
  g.putImageData(q, 0, 0); const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(1 / size, 1 / size); t.anisotropy = sharp; if (what !== 'ripples') t.colorSpace = T.SRGBColorSpace; return t;
}
// Foam on water, as a pattern that repeats: how soon each spot is white when foam gets thicker. Thin foam is what lies between round holes, large and small, and
// a part m of the picture is over 1 - m, so that the amount of foam can be told exactly
function foamPicture(T, sharp) {
  const n = 256, c = document.createElement('canvas'), g = c.getContext('2d'), q = g.createImageData(n, n), all = new Float32Array(n * n); c.width = c.height = n; let seed = 47; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (const [cells, share] of [[5, .5], [11, .32], [23, .18]]) { const w = n / cells, dots = Array.from({ length: cells * cells }, () => [rnd(), rnd(), .75 + .5 * rnd()]);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const X = x / w, Y = y / w, i = Math.floor(X), j = Math.floor(Y); let a = 9; for (let k = -1; k < 2; k++) for (let m = -1; m < 2; m++) { const [u, v, r] = dots[(j + m + cells) % cells * cells + (i + k + cells) % cells]; a = Math.min(a, Math.hypot(X - i - k - u, Y - j - m - v) / r); } all[y * n + x] += share * a; } }
  const order = Array.from(all.keys()).sort((a, b) => all[a] - all[b]); order.forEach((i, rank) => { q.data[i * 4] = q.data[i * 4 + 1] = q.data[i * 4 + 2] = 255 * rank / (n * n); q.data[i * 4 + 3] = 255; });
  g.putImageData(q, 0, 0); const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = sharp; return t;
}
const withinRing = (r, x, y) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [a, b] = r[i], [e, f] = r[j]; if (b > y !== f > y && x < (e - a) * (y - b) / (f - b) + a) c = !c; } return c; };
// The outer faces of the walls of a floor get the finish of the outside: those that look out over the edge of the floor, or on a terrace. floor: as in the plan data
function outerWalls(panels, floor, O, level) {
  for (const p of panels) if (p.mat === 'wall') { const n = [p.u[1] * p.v[2] - p.u[2] * p.v[1], p.u[0] * p.v[1] - p.u[1] * p.v[0]], l = Math.hypot(...n), flat = Math.abs(p.u[2] * p.v[0] - p.u[0] * p.v[2]); if (l < 1e-9 || flat > l) continue;
    const x = (p.o[0] + (p.u[0] + p.v[0]) / 2) * 1000 + n[0] / l * 60, d = (p.o[2] + (p.u[2] + p.v[2]) / 2) * 1000 + n[1] / l * 60;
    if (!withinRing(floor.outline, x, d) || O.open[level]?.some(([outer]) => withinRing(outer, x, d))) p.mat = 'facade'; }
}
// The furniture that stands in the garden: only there when the garden is. floor: the ground floor
const gardenItems = floor => floor.items.filter(i => i.type !== 'wall_light' && !withinRing(floor.outline, i.x, i.d));
function inGarden(floor, SC, things) {
  const out = gardenItems(floor).map(i => [i.x / 1000, i.d / 1000, Math.hypot(i.w, i.l) / 2000 + .1]), there = (x, z) => out.some(([a, b, r]) => Math.hypot(x - a, z - b) <= r); if (!out.length) return;
  for (const p of [...SC.panels, ...SC.lamps]) if (there(p.o[0] + (p.u[0] + p.v[0]) / 2, p.o[2] + (p.u[2] + p.v[2]) / 2) && !p.leaf) p.g = 'site';
  for (const p of [...SC.parts, ...SC.glass]) if (!p.leaf) { p.geo.computeBoundingBox(); const { min, max } = p.geo.boundingBox; if (there((min.x + max.x) / 2, (min.z + max.z) / 2)) p.g = 'site'; }
  for (const t of things) if (there(t.matrix.elements[12], t.matrix.elements[14])) t.g = 'site';
}
if (typeof module !== 'undefined') Object.assign(globalThis, require('./plants.js'));      // in a page the scripts stand beside each other
if (typeof module !== 'undefined') module.exports = { seaward, seaWater, shoreLand, beyondPlants, buildOutside, gardenHeight, gardenGlow, lampShadow, fillRings, sideGlow, outerOpenings, inOpening, outerWalls, gardenItems };
