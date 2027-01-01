// Furniture shown with a model (drafttour/models.py). Used by the web tour, the editor and the light bake, like scene.js.
// MODELS holds each model once. A plan can place it many times, and every copy shares the same numbers.
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
// Opens deflated bytes (RFC 1951). Browsers can do this too, but only later, and the first picture should not wait.
function inflate(src, size) {
  const out = new Uint8Array(size); let at = 0, pos = 0, hold = 0, have = 0, last = 0;
  const need = n => { while (have < n) { hold |= src[pos++] << have; have += 8; } }, bits = n => { need(n); const v = hold & (1 << n) - 1; hold >>>= n; have -= n; return v; };
  const table = lens => { // the next bits of the input give: symbol * 16 + how many bits it used
    const top = Math.max(1, ...lens), t = new Uint16Array(1 << top); let code = 0;
    for (let l = 1; l <= top; l++, code <<= 1) for (let s = 0; s < lens.length; s++) if (lens[s] === l) { let r = 0; for (let b = 0; b < l; b++) r |= (code >> b & 1) << l - 1 - b; code++; for (; r < t.length; r += 1 << l) t[r] = s << 4 | l; }
    return { t, top }; };
  const next = ({ t, top }) => { need(top); const e = t[hold & (1 << top) - 1]; hold >>>= e & 15; have -= e & 15; return e >> 4; };
  const long = i => i < 8 ? [i + 3, 0] : i === 28 ? [258, 0] : [(4 + (i & 3) << (i >> 2) - 1) + 3, (i >> 2) - 1], far = i => i < 4 ? [i + 1, 0] : [(2 + (i & 1) << (i >> 1) - 1) + 1, (i >> 1) - 1];
  while (!last) {
    last = bits(1); const kind = bits(2); let codes, dists;
    if (kind === 0) { pos -= have >> 3; hold = have = 0; const n = src[pos] | src[pos + 1] << 8; pos += 4; out.set(src.subarray(pos, pos += n), at); at += n; continue; }
    if (kind === 1) { codes = table(Array.from({ length: 288 }, (_, i) => i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8)); dists = table(Array(30).fill(5)); }
    else {
      const a = bits(5) + 257, b = bits(5) + 1, c = bits(4) + 4, first = Array(19).fill(0), lens = []; for (let i = 0; i < c; i++) first[[16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15][i]] = bits(3);
      const t = table(first); while (lens.length < a + b) { const s = next(t), n = s < 16 ? 1 : s === 16 ? bits(2) + 3 : s === 17 ? bits(3) + 3 : bits(7) + 11, v = s < 16 ? s : s === 16 ? lens[lens.length - 1] : 0; for (let i = 0; i < n; i++) lens.push(v); }
      codes = table(lens.slice(0, a)); dists = table(lens.slice(a));
    }
    for (let s; (s = next(codes)) !== 256;) if (s < 256) out[at++] = s; else { const [l, x] = long(s - 257), n = l + bits(x), [f, y] = far(next(dists)), back = f + bits(y); for (let i = 0; i < n; i++, at++) out[at] = out[at - back]; }
  }
  return out;
}
// the numbers of one column after another, as models.py packs them
function unpack(text, Kind, n, w) {
  const size = Kind.BYTES_PER_ELEMENT, raw = inflate(bytes(text), n * w * size), out = new Kind(n * w);
  for (let k = 0; k < w; k++) for (let i = 0, v = 0; i < n; i++) { let d = 0; for (let b = 0; b < size; b++) d |= raw[(k * size + b) * n + i] << 8 * b; v += d >>> 1 ^ -(d & 1); out[i * w + k] = v; }
  return out;
}
const opened = new WeakMap(); // the editor draws the same piece many times and opens it once
function shape(p) {
  let q = opened.get(p); if (q) return q; const Index = p.n < 65536 ? Uint16Array : Uint32Array, get = (text, Kind, n, w) => p.t ? unpack(text, Kind, n, w) : new Kind(bytes(text).buffer); // t: packed
  q = { pos: get(p.pos.d, Uint16Array, p.n, 3), nor: get(p.nor, Int8Array, p.n, 3), uv: p.uv && get(p.uv.d, Uint16Array, p.n, 2), idx: get(p.idx, Index, p.t, 3) };
  opened.set(p, q); return q;
}
const rails = (doors, top, mat) => doors.filter(d => d.rail).map(({ rail: [a, b, c, e], pose }) => { const x = (a + c) / 2, y = (b + e) / 2, t = (pose ? pose[2] : 0) * Math.PI / 180; // the rail a sliding door hangs from
  return { type: 'box', material: mat, turn: 0, angle: pose ? pose[2] : 0, x: pose ? pose[0] + x * Math.cos(t) - y * Math.sin(t) : x, d: pose ? pose[1] + x * Math.sin(t) + y * Math.cos(t) : y, w: c - a, l: e - b, height: 50, above_floor: top - 45 }; });
const ownItems = (items, doors = [], top = 0, palette) => [...items.filter(i => i.lampWatts || (!i.model && !i.units)).map(i => i.type === 'table' && i.seats === 0 ? { ...i, seats: -1 } : i), ...rails(doors, top, palette && palette.frame ? 'frame' : 'black')]; // what scene.js builds. It reads 0 seats as "choose yourself". A rail takes the colour the palette gives frames
function modelParts(T, m) { // the pieces of one model as three.js geometry, in metres, standing on the floor around its middle
  const open = (q, a, w) => { const out = new Float32Array(a.length); for (let i = 0; i < a.length; i++) out[i] = q.lo[i % w] + a[i] * q.k[i % w]; return new T.BufferAttribute(out, w); };
  return m.prims.map(p => { const q = shape(p), g = new T.BufferGeometry(); g.setAttribute('position', open(p.pos, q.pos, 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(q.nor, v => v / 127), 3)); if (p.uv) g.setAttribute('uv', open(p.uv, q.uv, 2));
    g.setIndex(new T.BufferAttribute(q.idx.slice(), 1)); return { geo: g, p }; });
}
// Bedding and cushions of the library have a picture of cotton that hardly shows. The tour gives them that of linen, with its relief (web.py: plain_cloth)
const plainCloth = p => (p.dye === 'linen' || p.dye === 'white') && !!p.map && !p.bump && !p.shade && !p.diffuser;
// Calculated light is known at the corners of a model only. On cloth large faces are cut up, so that the shadow of a pillow stays where the pillow lies.
// An edge is cut in the middle when it is longer than most, whichever triangle it belongs to, so that no gaps open
const isCloth = p => (!!p.bump || /^(linen|white|fabric|leather)$/.test(p.dye || '')) && !p.diffuser && !p.holes;
function finerCloth(T, { geo, p }, most = .12) {
  if (!isCloth(p)) return { geo, p };
  const names = Object.keys(geo.attributes), A = Object.fromEntries(names.map(n => [n, Array.from(geo.attributes[n].array)])), P = A.position; let ix = Array.from(geo.index.array);
  for (let pass = 0; pass < 6 && P.length < 60000; pass++) {
    const mids = new Map(), next = [], mid = (a, b) => { if (Math.hypot(P[a * 3] - P[b * 3], P[a * 3 + 1] - P[b * 3 + 1], P[a * 3 + 2] - P[b * 3 + 2]) <= most) return -1; const key = a < b ? a + '|' + b : b + '|' + a; let m = mids.get(key);
      if (m === undefined) { m = P.length / 3; mids.set(key, m); for (const n of names) { const w = geo.attributes[n].itemSize, v = Array.from({ length: w }, (_, j) => (A[n][a * w + j] + A[n][b * w + j]) / 2), l = n === 'normal' ? Math.hypot(...v) || 1 : 1; A[n].push(...v.map(q => q / l)); } } return m; };
    for (let i = 0; i < ix.length; i += 3) { let [a, b, c] = [ix[i], ix[i + 1], ix[i + 2]], [x, y, z] = [mid(a, b), mid(b, c), mid(c, a)]; const cuts = (x >= 0) + (y >= 0) + (z >= 0);
      if (!cuts) next.push(a, b, c); else if (cuts === 3) next.push(a, x, z, x, b, y, z, y, c, x, y, z);
      else { while (cuts === 1 ? x < 0 : z >= 0) [a, b, c, x, y, z] = [b, c, a, y, z, x]; if (cuts === 1) next.push(a, x, c, x, b, c); else next.push(x, b, y, a, x, y, a, y, c); } }
    ix = next; if (!mids.size) break;
  }
  const g = new T.BufferGeometry(), n = P.length / 3; for (const k of names) g.setAttribute(k, new T.BufferAttribute(Float32Array.from(A[k]), geo.attributes[k].itemSize)); g.setIndex(new T.BufferAttribute(n < 65536 ? Uint16Array.from(ix) : Uint32Array.from(ix), 1)); return { geo: g, p: { ...p, n } };
}
// The mirror image of a model. The shape itself is turned around, so that light, pictures and other programs need to know nothing of it
function flippedParts(T, parts) {
  return parts.map(({ geo, p }) => { const g = geo.clone(); for (const n of ['position', 'normal']) { const a = g.attributes[n].array; for (let i = 0; i < a.length; i += 3) a[i] = -a[i]; }
    const q = g.index.array; for (let i = 0; i < q.length; i += 3) [q[i + 1], q[i + 2]] = [q[i + 2], q[i + 1]]; return { geo: g, p }; });
}
/*cabinets*/
// Cabinets drawn to size, for the units of a run that have settings (cabinets.py). mm: width w, height h, depth l, back at -l/2,
// front at +l/2. fronts: how many doors or drawers. They look like the library units, which make.py draws 600 wide.
const DRAWN = { base_unit: 600, drawer_unit: 600, tall_unit: 600, wall_unit: 350, cupboard: 600, filler: 600, side_panel: 600, wall_filler: 350 }, HIGH = 2220;
const isDrawn = u => !!u[2] && !!(DRAWN[u[0]] || u[0] === 'fridge' && u[2].with), FRIDGE = [900, 1800, 699];
function hobBoxes(kind, w, l) { // on a worktop at 900, in its middle: plate, burners, iron grates and knobs, or glass with rings
  const X = Math.min(w - 40, w >= 800 ? 780 : 580) / 2, Z = l * 250 / 600, five = X > 350, out = [['gloss', -X, X, 900, 906, -Z, Z]], disc = (mat, x, z, r, c, d) => out.push([mat, x - r, x + r, c, d, z - r, z + r, 'round']);
  const spots = five ? [[-.66, -.42, 42], [-.66, .3, 32], [0, -.06, 58], [.66, -.42, 32], [.66, .3, 42]] : [[-.5, -.42, 42], [-.5, .3, 32], [.5, -.42, 32], [.5, .3, 50]];
  if (kind === 'induction_hob') { for (const [a, b, r] of spots) out.push(['mark', a * X - r * 2, a * X + r * 2, 906.6, 907.2, b * Z - r * 2, b * Z + r * 2, 'ring']); return out; }
  for (const [a, b, r] of spots) { disc('steel', a * X, b * Z, r + 12, 906, 912); disc('black', a * X, b * Z, r, 912, 926); }
  const n = five ? 3 : 2, back = -Z + 18, front = Z * .7, bar = (a, b, e, f) => out.push(['black', a, b, 936, 946, e, f]);
  for (let k = 0; k < n; k++) { const a = -X + 14 + (2 * X - 28) * k / n + 3, b = -X + 14 + (2 * X - 28) * (k + 1) / n - 3, m = (a + b) / 2;
    bar(a, b, back, back + 10); bar(a, b, front - 10, front); bar(a, a + 10, back + 10, front - 10); bar(b - 10, b, back + 10, front - 10); bar(m - 5, m + 5, back + 10, front - 10);
    for (const [u, v] of spots) if (u * X > a && u * X < b) { bar(a + 10, m - 5, v * Z - 5, v * Z + 5); bar(m + 5, b - 10, v * Z - 5, v * Z + 5); }
    for (const x of [a, b - 10]) for (const z of [back, front - 10]) out.push(['black', x, x + 10, 906, 936, z, z + 10]); }
  for (let k = 0; k < spots.length; k++) disc('steel', (k - (spots.length - 1) / 2) * 58, Z * .86, 16, 906, 928);
  return out;
}
// How a whole run is finished: { bare: fronts without a bar, plinth: its height, lights: strips of light under the wall units, top: a board this high above the wall and tall cabinets }
const runLook = i => i.handles === 'channel' || i.plinth || i.under_lights || i.top_panel || i.fronts?.plinth/*wood*/ || i.wood || i.handles === 'brass'/*endWood*/ ? { bare: i.handles === 'channel', plinth: i.plinth || 100, lights: !!i.under_lights, top: i.top_panel || 0/*wood*/, brass: i.handles === 'brass'/*endWood*/ } : null;
const GAP = 24; // between a front without a bar and what is above it, so that fingers fit in
function cabinetBoxes(cabinet) {
  const { name, w, h, l, fronts, with: extra, bare, plinth: kick = 100, lights, cap, niche, drawers } = cabinet;
  if (cap) return [...cabinetBoxes({ ...cabinet, cap: 0 }), ['char', -w / 2, w / 2, h, h + cap, -l / 2, l / 2 - 2]];
  if (niche) { // open below the doors, with a back and a floor
    const x = w / 2, z = l / 2, t = 18, up = cabinetBoxes({ ...cabinet, h: h - niche, niche: 0, lights: false }).map(([mat, a, b, c, d, ...more]) => [mat, a, b, c + niche, d + niche, ...more]);
    return [...up, ['char', -x, x, 0, t, -z, z - 2], ['char', -x, -x + t, t, niche, -z, z - 2], ['char', x - t, x, t, niche, -z, z - 2], ['char', -x + t, x - t, t, niche, -z, -z + 8], ...(lights ? [['glow', -x + 10, x - 10, -8, 0, z - 60, z - 45]] : [])]; }
  const out = [], x = w / 2, z = l / 2, put = (mat, a, b, c, d, e, f) => out.push([mat, a, b, c, d, e, f]);
  const n = name === 'drawer_unit' ? fronts || 3 : fronts || (w > 500 ? 2 : 1);
  const door = (a, b, c, d, pull) => { if (bare) { if (pull === 'top') d -= GAP; pull = ''; } put('char', a + 1.5, b - 1.5, c + 1.5, d - 1.5, z - 21, z - 2);
/*wood*/    if (cabinet.brass && pull) { const m = (a + b) / 2, e = Math.min(80, (b - a) * .3), u = b > x - 1 && n > 1 ? a + 32 : b - 32, y = pull === 'top' ? d - 42 : c + 36, q = Math.min(300, (d - c) * .4), v = c < 600 ? d - 60 - q : c + 60; // short bars on two feet
      if (pull === 'side') { put('brass', u - 6, u + 6, v, v + q, z + 14, z + 26); for (const k of [v + 25, v + q - 37]) put('brass', u - 5, u + 5, k, k + 12, z - 2, z + 14); }
      else { put('brass', m - e, m + e, y, y + 12, z + 14, z + 26); for (const k of [m - e + 15, m + e - 27]) put('brass', k, k + 12, y + 1, y + 11, z - 2, z + 14); } return; }
/*endWood*/    if (pull === 'top') put('black', a + 20, b - 20, d - 12, d - .5, z - 20, z); if (pull === 'bottom') put('black', a + 20, b - 20, c + .5, c + 12, z - 20, z);
    if (pull === 'side') { const u = pull && b > x - 1 && n > 1 ? a + 12 : b - 12; put('black', u - 6, u + 6, c + 20, d - 20, z - 20, z); } };
  const doors = (c, d, pull) => { for (let i = 0; i < n; i++) door(-x + w * i / n, -x + w * (i + 1) / n, c, d, pull); };
  if (name === 'wall_filler' || name === 'side_panel') { put('char', -x, x, 0, h, -z, z - 2); return out; }
  if (name === 'cupboard') { // on top of a fridge or an oven tower. Less than 200 is closed with a plain board
    put('char', -x, x, 0, h, -z, z - 22); if (h < 200) door(-x, x, 0, h); else doors(0, h, 'bottom'); return out; }
  if (name === 'fridge' && extra === 'black_bottom_freezer') { // one wide door, and a freezer below it. The gap between them is the grip
    put('black', -x + 8, x - 8, 20, h - 8, -z, z - 62); put('satin', -x + 1, x - 1, 45, 700, z - 60, z - 2); put('satin', -x + 1, x - 1, 716, h, z - 60, z - 2); put('steel', -x + 1, x - 1, 703, 706, z - 60, z - 14);
    return out; }
  if (name === 'fridge') { // two tall black doors
    put('black', -x + 8, x - 8, 20, h - 8, -z, z - 62); for (const s of [-1, 1]) { put('satin', Math.min(s * 2, s * (x - 1)), Math.max(s * 2, s * (x - 1)), 45, h, z - 60, z - 12); put('steel', s > 0 ? 14 : -26, s > 0 ? 26 : -14, 560, 1500, z - 8, z); for (const y of [580, 1468]) put('steel', s > 0 ? 14 : -26, s > 0 ? 26 : -14, y, y + 12, z - 12, z - 8); }
    return out; }
  if (lights && name === 'wall_unit') put('glow', -x + 10, x - 10, -8, 0, z - 60, z - 45);
  if (extra === 'glass_doors' || extra === 'framed_glass' || extra === 'open_shelves') { // a case that you can look into
    const glass = extra !== 'open_shelves', frame = extra === 'framed_glass' ? 'char' : 'black', f = glass ? z - 22 : z, t = 18, k = Math.max(1, Math.round(h / 340)); put('char', -x, x, 0, t, -z, f); put('char', -x, x, h - t, h, -z, f); put('char', -x, -x + t, t, h - t, -z, f); put('char', x - t, x, t, h - t, -z, f); put('char', -x + t, x - t, t, h - t, -z, -z + 8);
    for (let i = 1; i < k; i++) put('char', -x + t, x - t, h * i / k - t / 2, h * i / k + t / 2, -z + 8, f - 12);
    put('glow', -x + 30, x - 30, h - t - 6, h - t - .5, f - 34, f - 20);
    if (glass) for (let i = 0; i < n; i++) { const a = -x + w * i / n + 1.5, b = -x + w * (i + 1) / n - 1.5, e = frame === 'char' ? Math.min(65, (b - a) * .25) : 22; put(frame, a, a + e, 1.5, h - 1.5, z - 21, z - 2); put(frame, b - e, b, 1.5, h - 1.5, z - 21, z - 2); put(frame, a + e, b - e, 1.5, 1.5 + e, z - 21, z - 2); put(frame, a + e, b - e, h - 1.5 - e, h - 1.5, z - 21, z - 2); put('pane', a + e, b - e, 1.5 + e, h - 1.5 - e, z - 14, z - 9); }
    return out; }
  if (extra === 'hood') { // a slim hood under a closed cabinet. Its visor stands out a little
    put('char', -x, x, 42, h, -z, z - 22); doors(42, h, 'bottom'); put('steel', -x + 1, x - 1, 0, 40, -z, z + 24); put('black', -x + 40, x - 40, -3, 0, -z + 40, z - 70); put('glow', -x + 60, x - 60, -3, 0, z - 40, z - 22);
    put('black', -45, 45, 14, 26, z + 24, z + 25); return out; }
  if (name === 'wall_unit') { put('char', -x, x, 0, h, -z, z - 22); doors(0, h, 'bottom'); if (!lights) put('light', -x + 30, x - 30, -4, 2, z - 90, z - 75); return out; }
/*inside*/  if (INSIDE[extra]) { // a wardrobe that shows what is in it. fronts: glass doors in slim black frames
    const q = insideOf(extra, h, kick), t = 18, f = z - 24, b = -z + 8, L = -x + t, R = x - t, rnd = (s => () => (s = (s * 16807) % 2147483647) / 2147483647)(Math.round(w * 31 + h * 7) + INSIDE[extra] * 977);
    put('plinth', -x, x, 0, kick, -z + 20, z - 70); put('char', -x, -x + t, kick, h, -z, f); put('char', x - t, x, kick, h, -z, f); put('char', L, R, kick, h, -z, b); put('char', L, R, kick, kick + t, b, f); put('char', L, R, h - t, h, b, f);
    for (const y of q.shelves) put('char', L, R, y, y + t, b, f - 8);
    const over = q.shelves[0]; if (lights) put('glow', L + 10, R - 10, over - 8, over, f - 45, f - 30);
    const cloth = () => 'cloth' + Math.floor(rnd() * 5), stack = (y, room) => { for (let a = L + 35; a + 210 < R; a += 300) { const wide = Math.min(265, R - a - 30), n = Math.min(Math.floor((room - 60) / 32), 2 + Math.floor(rnd() * 4)); if (rnd() < .15) continue; for (let i = 0; i < n; i++) { const d = rnd() * 8; put(cloth(), a + d, a + wide - rnd() * 8, y + i * 32, y + i * 32 + 29, f - 370 + rnd() * 10, f - 40 - rnd() * 12); } } };
    q.rails.forEach((y, i) => { // a flat rail, and clothes on hangers of about 45 mm each
      put('steel', L, R, y, y + 25, -8, 8); const floor = i ? q.floor : q.under, longest = extra === 'hanging' ? 1350 : 1000, mid = (b + f) / 2;
      for (let a = L + 25 + rnd() * 20; a + 60 < R;) { if (rnd() < .12) { a += 60 + rnd() * 60; continue; } const thick = 28 + rnd() * 22, c = cloth(), long = Math.min(y - 60 - floor, longest * (.62 + rnd() * .38)), half = 205 + rnd() * 25, top = y - 45, m = a + thick / 2;
        put('steel', m - 2, m + 2, top, y + 27, -2, 2); out.push([c, a, a + thick, top - 75, top, mid - half, mid + half, 'shoulder']); put(c, a, a + thick, top - long, top - 75, mid - half, mid + half); a += thick + 8 + rnd() * 22; } });
    for (const [c, d] of q.drawers) { put('black', L, R, c, d, b, f - 48); put('char', L + 2, R - 2, c + 2, d - 22, f - 48, f - 28); } // the gap above a drawer is its grip
    if (extra === 'shelves') { const up = [kick + t, ...q.shelves.slice(q.top).map(y => y + t)].sort((a, b) => a - b); up.forEach((y, i) => stack(y, (up[i + 1] ?? over) - y)); }
    for (let i = 0; i < q.top; i++) { const y = q.shelves[i] + t, high = Math.min(230, (q.shelves[i + 1 < q.top ? i + 1 : -1] ?? h - t) - y - 40); for (let a = L + 20; a + 230 < R; a += 390) { const wide = Math.min(360, R - a - 20); put('basket', a, a + wide, y, y + high, f - 420, f - 30); put('black', a + wide / 2 - 40, a + wide / 2 + 40, y + high * .62, y + high * .62 + 22, f - 30, f - 29); } } // boxes on the shelf above
    for (let i = 0; i < (fronts || 0); i++) { const a = -x + w * i / fronts + 1.5, e = -x + w * (i + 1) / fronts - 1.5, c = kick + 6.5, d = h - 4.5, s = 22; put('black', a, a + s, c, d, z - 21, z - 2); put('black', e - s, e, c, d, z - 21, z - 2); put('black', a + s, e - s, c, c + s, z - 21, z - 2); put('black', a + s, e - s, d - s, d, z - 21, z - 2); put('pane', a + s, e - s, c + s, d - s, z - 14, z - 9);
      if (!bare) { const u = fronts > 1 && i === fronts - 1 ? a + 11 : e - 11, grip = cabinet.brass ? 'brass' : 'black'; put(grip, u - 5, u + 5, 950, 1250, z + 10, z + 20); for (const y of [960, 1230]) put(grip, u - 4, u + 4, y, y + 10, z - 2, z + 10); } }
    return out; }
/*endInside*/  const top = name === 'tall_unit' || name === 'tall_oven' ? h : 870;
  if (name === 'filler') { put('plinth', -x, x, 0, kick, -z + 20, z - 70); put('char', -x, x, kick, 870, -z, z - 2); put('stone', -x, x, 870, 900, -z, z); return out; }
  const low = kick + 5; put('plinth', -x, x, 0, kick, -z + 20, z - 70); if (name !== 'sink_unit') put('char', -x, x, kick, top, -z, z - 22);
  if (name === 'tall_unit') { const cuts = [low, 1235, ...(h - HIGH >= 200 ? [HIGH] : []), h - 3]; for (let i = 1; i < cuts.length; i++) doors(cuts[i - 1], cuts[i], i === 3 ? 'bottom' : 'side'); return out; }
  if (SHELLS[name]) { // around the appliance or the sink of a library unit
    for (const [c, d, pull] of SHELLS[name]) { if (name === 'sink_unit') doors(low, d, pull); else door(-x, x, Math.max(low, c), d, pull); }
    if (name === 'sink_unit') { put('char', -x, x, kick, 660, -z, z - 22); for (const s of [-1, 1]) put('char', Math.min(s * x, s * (x - 18)), Math.max(s * x, s * (x - 18)), 660, 870, -z, z - 22); put('char', -x + 18, x - 18, 660, 870, z - 40, z - 22); }
    return out; }
  put('stone', -x, x, 870, 900, -z, z); if (extra) out.push(...hobBoxes(extra, w, l));
  if (name === 'base_unit') { doors(low, drawers ? 695 : 865, 'top'); for (let i = 0; i < (drawers || 0); i++) door(-x + w * i / drawers, -x + w * (i + 1) / drawers, 695, 865, 'top'); }
  else { const all = 865 - low, small = n > 1 ? Math.min(170, all / n) : all, each = (all - small) / Math.max(1, n - 1); for (let i = 0; i < n; i++) door(-x, x, i < n - 1 ? low + i * each : 865 - small, i < n - 1 ? low + (i + 1) * each : 865, 'top'); }
  return out;
}
/*inside*/function sloped(g) { const p = g.attributes.position; for (let i = 0; i < p.count; i++) if (p.getY(i) > 0) p.setXYZ(i, p.getX(i) * .5, p.getY(i), p.getZ(i) * .3); g.computeVertexNormals(); return g; } // a block that is narrow at its top
// The heights in a wardrobe that shows what is in it, as inside() in cabinets.py. top: how many of its shelves are above the clothes, floor and under: what the clothes hang over
const INSIDE = { hanging: 1, double_hanging: 2, shelves: 3, hanging_drawers: 4 };
function insideOf(kind, h, kick = 100) {
  const low = kick + 18, high = h - 18, over = Math.min(high - 300, 2100), middle = low + (over - low) / 2, top = Math.max(1, Math.floor((high - over) / 400 + .5));
  const shelves = Array.from({ length: top }, (_, i) => over + (high - over) * i / top), rails = [over - 60], drawers = []; let under = low;
  if (kind === 'double_hanging') { shelves.push(middle); rails.push(middle - 60); under = middle + 18; }
  if (kind === 'hanging_drawers') { for (let i = 0; i < 3; i++) drawers.push([low + 190 * i, low + 190 * (i + 1)]); shelves.push(low + 570); under = low + 588; }
  if (kind === 'shelves') { const n = Math.max(1, Math.floor((over - low) / 350 + .5)); rails.length = 0; for (let i = 1; i < n; i++) shelves.push(low + (over - low) * i / n); }
  return { shelves, rails, drawers, top, floor: low, under };
}
/*endInside*/// Library units with a cabinet of their own. When a run is finished in its own way their cabinet is drawn here, and the model gives only the
// appliance. SHELLS: its fronts, from, to and pull. The numbers are those of make.py. KEEP: which of the
// model's black parts belong to the appliance, as [lowest, highest, furthest to the front], in metres.
const SHELLS = { sink_unit: [[105, 865, 'top']], oven_unit: [[105, 270, 'top']], dishwasher: [], tall_oven: [[105, 400, 'top'], [400, 695, 'top'], [1685, 2217, 'bottom']] };
const KEEP = { sink_unit: [.5, 2, .25], oven_unit: [.77, .85, 1], tall_oven: [1.2, 1.28, 1], dishwasher: [9, 9, 0] };
const BLACK_OVEN = { '#b9bbbd': '#26282a', '#565452': '#121314', '#0d0e10': '#141517' }; // steel, window and glass front of an oven, in black. As dull as the satin of a black fridge
const blackened = parts => parts.map(q => BLACK_OVEN[q.p.c] ? { ...q, p: { ...q.p, c: BLACK_OVEN[q.p.c], mean: BLACK_OVEN[q.p.c], r: .6, m: 0, rough: undefined } } : q);
function appliance(T, parts, name) { // the model without its cabinet
  const [low, high, front] = KEEP[name];
  return parts.map(q => { if (q.p.dye === 'char') return null; if (q.p.c !== '#1b1b1c') return q;
    const a = q.geo.attributes, x = q.geo.index.array, stay = [], at = new Map(); for (let k = 0; k < x.length; k += 3) if ([0, 1, 2].every(j => { const y = a.position.getY(x[k + j]); return y > low && y < high && a.position.getZ(x[k + j]) < front; })) for (let j = 0; j < 3; j++) { if (!at.has(x[k + j])) at.set(x[k + j], at.size); stay.push(at.get(x[k + j])); }
    if (!stay.length) return null; const g = new T.BufferGeometry(); for (const [key, v] of Object.entries(a)) g.setAttribute(key, new T.BufferAttribute(Float32Array.from([...at.keys()].flatMap(i => Array.from({ length: v.itemSize }, (_, j) => v.array[i * v.itemSize + j]))), v.itemSize));
    g.setIndex(new T.BufferAttribute(Uint16Array.from(stay), 1)); return { geo: g, p: { ...q.p, n: at.size } }; }).filter(Boolean);
}
const CABINET_LOOK = { /*inside*/cloth0: { c: '#e4ddd0', r: .9 }, cloth1: { c: '#8b8f94', r: .9 }, cloth2: { c: '#2f3a4a', r: .9 }, cloth3: { c: '#b08d6b', r: .9 }, cloth4: { c: '#6d7462', r: .9 }, basket: { c: '#c9b697', r: .85 }, /*endInside*//*wood*/brass: { c: '#c3a063', r: .28, m: .7 }, /*endWood*/plinth: { c: '#1b1b1c', r: .45, dye: 'plinth', tone: 1 }, char: { c: '#3b3a38', r: .5, dye: 'char', tone: 1 }, stone: { c: '#d3cabd', r: .3, dye: 'stone', tone: 1 }, black: { c: '#1b1b1c', r: .45 }, light: { c: '#dfe9ee', r: .3 },
  steel: { c: '#b9bbbd', r: .32, m: .85 }, gloss: { c: '#0f1012', r: .12 }, satin: { c: '#141517', r: .6 }, // satin: large black doors. Shinier ones reflect the dark floor as a black half
  mark: { c: '#8f9296', r: .4 }, glow: { c: '#fff1d9', r: .75, diffuser: 1 }, pane: { c: '#dfeef0', r: .05, clear: .22 } }; // clear: how much of a pane you see
function cabinetParts(T, cabinet) { // one piece for each material, with the fields that a piece of a model has
  const look = CABINET_LOOK, sorted = {};
  if (cabinet.slab) { const geo = slabPart(T, cabinet.slab); return [{ geo, p: { n: geo.attributes.position.count, m: 0, mean: look.stone.c, ...look.stone } }]; }
  const solid = (kind, x, y, z) => /*inside*/kind === 'shoulder' ? sloped(new T.BoxGeometry(x, y, z)) : /*endInside*/kind === 'round' ? new T.CylinderGeometry(x / 2, x / 2, y, 20) : kind === 'ring' ? new T.RingGeometry(x / 2 - .0025, x / 2, 32).rotateX(-Math.PI / 2) : new T.BoxGeometry(x, y, z, ...[x, y, z].map(v => v > .7 ? Math.ceil(v / .4) : 1)); // light is kept at the points of a shape, so a large one has some along the way
  for (const [mat, a, b, c, d, e, f, kind] of cabinet.boxes || cabinetBoxes(cabinet)) (sorted[mat] ||= []).push(solid(kind, (b - a) / 1000, (d - c) / 1000, (f - e) / 1000).translate((a + b) / 2000, (c + d) / 2000, (e + f) / 2000));
  return Object.entries(sorted).map(([mat, list]) => { const g = new T.BufferGeometry(), first = []; let n = 0; for (const q of list) { first.push(n); n += q.attributes.position.count; }
    for (const [key, w] of [['position', 3], ['normal', 3], ['uv', 2]]) { const a = new Float32Array(n * w); list.forEach((q, i) => a.set(q.attributes[key].array, first[i] * w)); g.setAttribute(key, new T.BufferAttribute(a, w)); }
    g.setIndex(new T.BufferAttribute(Uint16Array.from(list.flatMap((q, i) => Array.from(q.index.array, v => v + first[i]))), 1));
/*wood*/    if (mat === 'char') { const { position: P, normal: N, uv: U } = g.attributes; list.forEach((q, i) => { for (let k = first[i]; k < first[i] + q.attributes.position.count; k++) { const up = Math.abs(N.getY(k)) > .5; U.setXY(k, P.getX(k) + (up || Math.abs(N.getX(k)) < .5 ? 0 : P.getZ(k)) + i * .37, (up ? P.getZ(k) : P.getY(k)) + i * .61); } }); } // in metres, each board from another place of the wood
/*endWood*/    return { geo: g, p: { n, m: 0, mean: look[mat].c, ...look[mat] } }; });
}
// Runs joined around a corner, and what is one piece along a whole run: the worktop, the splashback and the back of a free side.
// The runs of an item, each with its place from the item's middle and its quarter turn. Mirrors legs() in cabinets.py.
const FILLER = 50;
const ENDS = { panel: 20, waterfall: 30 }, HOOD_LOW = 1650, UPSTAND = 40; // where a hood above an island starts, and how thick the panel under a raised bar is
function islandParts({ l, island: q }) { // how thick its ends are, the worktop past its back, how deep its cabinets are, and how far from the back the worktop begins when there is a raised bar. Mirrors island() and raised() in cabinets.py
  const over = q.overhang ?? (q.units ? 0 : 20), back = q.units ? q.depth ?? (l - over) / 2 : 0; return { end: ENDS[q.ends] || 0, over, back, deep: l - over - back, step: q.bar ? over - (back ? 0 : 20) : 0 }; }
const hobUnit = u => u[0] === 'oven_unit' || !!u[2]?.with?.endsWith('_hob');
function islandHood(i) { // [x, z, width, depth] of the hood above its first hob, from the middle of the island. Mirrors island_hood() in cabinets.py
  if (i.island.hood) for (const q of cabinetLegs(i)) { let x = -q.w / 2; for (const u of q.units) { if (hobUnit(u)) { const w = Math.min(i.island.hood, i.w), l = Math.min(600, i.l), [a, b] = legPoint(q, x + u[1] / 2, 0), within = (v, most) => Math.max(-most, Math.min(most, v)); return [within(a, (i.w - w) / 2), within(b, (i.l - l) / 2), w, l]; } x += u[1]; } }
  return null; }
function cabinetLegs({ w, l, units, above, left, right, island, depth, tall_depth, corner }) {
  if (island) { const { end, over, back, deep } = islandParts({ l, island }), long = w - 2 * end, out = [{ side: 'main', units, w: long, l: deep, tall: deep, x: 0, z: (l - deep) / 2, turn: 0 }];
    if (back) out.push({ side: 'back', units: island.units, w: long, l: back, tall: back, x: 0, z: over + (back - l) / 2, turn: 2 });
    return Object.assign(out, { D: deep, C: 0, x0: -long / 2, x1: long / 2, z0: -l / 2 }); }
  const D = left || right ? depth || 600 : l, deep = q => q?.depth || D, Cx = q => corner || deep(q) + FILLER, C = corner || D + FILLER, tall = l => left || right ? tall_depth || l : l, x0 = -w / 2 + (left?.overhang || 0), x1 = w / 2 - (right?.overhang || 0), z = -l / 2, a = x0 + (left ? Cx(left) : 0), b = x1 - (right ? Cx(right) : 0); // Cx, C: how far a corner reaches along the main run, and along a side
  const out = [{ side: 'main', units, above, w: b - a, l: D, tall: tall(D), x: (a + b) / 2, z: z + D / 2, turn: 0 }];
  for (const [side, q, x, turn] of [['left', left, x0 + deep(left) / 2, 1], ['right', right, x1 - deep(right) / 2, -1]]) if (q) { const wide = q.units.reduce((s, u) => s + u[1], 0); out.push({ side, units: q.units, above: q.above, w: wide, l: deep(q), tall: tall(deep(q)), Cx: Cx(q), x, z: z + C + wide / 2, turn }); }
  return Object.assign(out, { D, C, x0, x1, z0: z });
}
const legPoint = (q, x, z) => { const c = [1, 0, -1, 0][(q.turn + 4) % 4], s = [0, 1, 0, -1][(q.turn + 4) % 4]; return [q.x + x * c + z * s, q.z - x * s + z * c]; };
function cabinetFront(q) { // the front of a run, from left to right. Mirrors front() in cabinets.py
  const k = q.w / (reach(q.units) || 1), out = []; let x = -q.w / 2;
  for (const [name, wide] of q.units) { const z = -q.l / 2 + (TALL_UNITS.includes(name) ? q.tall : q.l); out.push([x, z], [x += wide * k, z]); }
  return out.map(p => legPoint(q, ...p));
}
function cabinetRing(i) { // the outline around the worktop, [x, z] from the middle. Mirrors ring() in cabinets.py
  if (i.island) return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [a * i.w / 2, b * i.l / 2]);
  const legs = cabinetLegs(i), z = legs.z0 + legs.D, x = i.w / 2, out = [[-x, legs.z0], [x, legs.z0]], [right, left] = ['right', 'left'].map(s => legs.find(q => q.side === s)), end = q => q.z + q.w / 2;
  const around = q => cabinetFront(q).reverse(), inner = (q, s) => [s * (x - (i[q.side].overhang || 0) - q.l), z];
  if (right) out.push([x, end(right)], ...around(right), inner(right, 1)); out.push(...around(legs[0])); if (left) out.push(inner(left, -1), ...around(left), [-x, end(left)]);
  const some = out.filter((p, k) => !k || Math.hypot(p[0] - out[k - 1][0], p[1] - out[k - 1][1]) > .1), n = some.length; // without the points on a straight line
  return some.filter((b, k) => { const a = some[(k + n - 1) % n], c = some[(k + 1) % n]; return Math.abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) >= .1 * Math.hypot(c[0] - a[0], c[1] - a[1]); });
}
const TALL_UNITS = ['tall_unit', 'side_panel', 'tall_oven', 'fridge'], reach = units => units.reduce((s, u) => s + u[1], 0);
function islandJoinery(i) { // one worktop over all of it, a panel where it has no cabinets, and its closed ends
  const { end, over, back, step } = islandParts(i), x = i.w / 2, z = i.l / 2, edge = over - z, holes = [], panels = [], stone = [], bar = i.island.bar, low = step - z, hood = islandHood(i), air = [];
  for (const q of cabinetLegs(i)) { let a = -q.w / 2; for (const [name, wide] of q.units) { if (name === 'sink_unit') { const at = [[a + wide * .1, -q.l * .17 / .6], [a + wide * .9, q.l / 3]].map(p => legPoint(q, ...p)), X = at.map(p => p[0]), Z = at.map(p => p[1]); holes.push([Math.min(...X), Math.max(...X), Math.min(...Z), Math.max(...Z)]); } a += wide; } }
  if (!back) panels.push(['char', end - x, x - end, 0, 870, edge - 20, edge]);
  for (const s of end ? [-1, 1] : []) (i.island.ends === 'panel' ? panels : stone).push([i.island.ends === 'panel' ? 'char' : 'stone', Math.min(s * x, s * (x - end)), Math.max(s * x, s * (x - end)), 0, 870, i.island.ends === 'panel' ? edge - (back ? 0 : 20) : low, z]);
  if (bar) { panels.push(['char', -x, x, 900, bar - 30, low, low + UPSTAND]); if (stone.length) for (const s of [-1, 1]) stone.push(['stone', Math.min(s * x, s * (x - end)), Math.max(s * x, s * (x - end)), 0, bar - 30, -z, low]); } // a panel on the worktop carries the bar
  if (hood) { const [a, b, w, l] = hood, y = HOOD_LOW, top = i.island.top ?? 2600; // a flat steel hood with its lights, and the duct up to the ceiling
    air.push(['steel', a - w / 2, a + w / 2, y, y + 60, b - l / 2, b + l / 2], ['steel', a - 150, a + 150, y + 60, top, b - 150, b + 150], ['black', a - w / 2 + 60, a + w / 2 - 60, y - 3, y, b - l / 2 + 110, b + l / 2 - 110], ...[-1, 1].map(s => ['glow', a - w / 2 + 80, a + w / 2 - 80, y - 3, y, b + s * (l / 2 - 65) - 10, b + s * (l / 2 - 65) + 10])); }
  return [...(panels.length ? [{ front: 'base', cabinet: { boxes: panels } }] : []), { front: 'worktop', cabinet: { slab: { tops: [[-x, x, low, z]], holes, low: 870, high: 900 } } }, ...(bar ? [{ front: 'worktop', cabinet: { slab: { tops: [[-x, x, -z, low + UPSTAND]], holes: [], low: bar - 30, high: bar } } }] : []),
    ...(stone.length ? [{ front: 'worktop', cabinet: { boxes: stone } }] : []), ...(air.length ? [{ front: 'base', cabinet: { boxes: air } }] : [])];
}
function cabinetJoinery(i) { // [{ front, boxes or slab }] in mm from the item's middle, the height from its floor
  if (i.island) return islandJoinery(i);
  const legs = cabinetLegs(i), { D, C, x0, x1, z0 } = legs, out = [], joined = i.left || i.right, look = runLook(i), kick = look?.plinth || 100;
  const spans = q => { const list = []; let x = -q.w / 2; for (const [name, wide] of q.units) { if (!TALL_UNITS.includes(name)) { const last = list.at(-1); if (last && Math.abs(last[1] - x) < .1) last[1] = x + wide; else list.push([x, x + wide]); } x += wide; } return list; };
  const place = (q, [a, b, e, f]) => { const at = [a, b].flatMap(x => [e, f].map(z => legPoint(q, x, z))), X = at.map(p => p[0]), Z = at.map(p => p[1]); return [Math.min(...X), Math.max(...X), Math.min(...Z), Math.max(...Z)]; };
  const over = q => i[q.side]?.overhang || 0, high = i.splashback, splash = [];
  if (high) for (const q of legs) if (!over(q)) for (const [a, b] of spans(q)) splash.push(['stone', ...place(q, [a, b, -q.l / 2, -q.l / 2 + 10])]);
  if (joined) {
    const tops = [], holes = [], corners = [], walls = [], seen = u => u && (u[0] === 'wall_unit' || u[0] === 'wall_filler') && u[2]?.with !== 'open_shelves' && (u[2]?.height || (u[2] ? 720 : 724));
    for (const q of legs) {
      for (const [a, b] of spans(q)) tops.push(place(q, [a, b, -q.l / 2 - over(q), q.l / 2]));
      let x = -q.w / 2; for (const [name, wide] of q.units) { if (name === 'sink_unit') holes.push(place(q, [x + wide * .1, x + wide * .9, -q.l * .17 / .6, q.l / 3])); x += wide; }
    }
    const leaf = (a, b, c, d, at, pull) => [['char', a + 1.5, b - 1.5, c + 1.5, d - 1.5 - (look?.bare && pull === 'top' ? GAP : 0), at - 21, at - 2], ...(pull && !look?.bare ? [['black', a + 20, b - 20, ...(pull === 'top' ? [d - 12, d - .5] : [c + .5, c + 12]), at - 20, at]] : [])];
    const row = (a, b, c, d, at, pull) => { const n = b - a > 500 ? 2 : 1; return Array.from({ length: n }, (_, k) => leaf(a + (b - a) * k / n, a + (b - a) * (k + 1) / n, c, d, at, pull)).flat(); };
    for (const side of ['left', 'right']) if (i[side]) {
      const s = side === 'left' ? 1 : -1, edge = s > 0 ? x0 : x1, q = legs.find(q => q.side === side), o = over(q), main = legs[0], S = q.l, Cx = q.Cx; // the side is S deep
      const put = ([mat, a, b, c, d, e, f], swap) => { const [p, r, t, u] = swap ? [e, f, a, b] : [a, b, e, f]; return [mat, Math.min(edge + s * p, edge + s * r), Math.max(edge + s * p, edge + s * r), c, d, z0 + t, z0 + u]; }; // a from the side, e from the back
      const low = kick + 5, span = b => [b[1], b[2], b[5], b[6]];
      corners.push(...[['plinth', 0, Cx, 0, kick, 0, D - 70], ['char', 0, Cx, kick, 870, 0, D - 22], ...leaf(S, Cx, low, 865, D, Cx - S >= 200 && 'top')].map(b => put(b)),
        ...[['plinth', D - 70, C, 0, kick, 0, S - 70], ['char', D - 22, C, kick, 870, 0, S - 22], ...leaf(D, C, low, 865, S, C - D >= 200 && 'top')].map(b => put(b, true)));
      const t = put(['', 0, Cx, 0, 0, 0, D]), u = put(['', D, C, 0, 0, 0, S], true); tops.push([t[1] - (s > 0 ? o : 0), t[2] + (s < 0 ? o : 0), t[5], t[6]], [u[1] - (s > 0 ? o : 0), u[2] + (s < 0 ? o : 0), u[5], u[6]]);
      if (high) { splash.push(['stone', ...span(put(['', 0, Cx, 0, 0, 0, 10]))]); if (!o) splash.push(['stone', ...span(put(['', 10, C, 0, 0, 0, 10], true))]); }
      if (o) corners.push(put(['char', -20, 0, 0, 870, 0, C + q.w])); // the back of a side that stands free
      // wall units that reach the corner are carried on into it
      const touch = (units, last, w) => units && (last ? reach(units) > w - 1 && units.at(-1) : units[0]), m = seen(touch(main.above, s < 0, main.w)), n = seen(touch(q.above, s > 0, q.w)), W = 350 * D / 600, /*start*/a = m ? hangsAt(touch(main.above, s < 0, main.w)[2]) - 1500 : 0, b = n ? hangsAt(touch(q.above, s > 0, q.w)[2]) - 1500 : 0, up = m && n ? Math.max(a, b) : a + b, /*endStart*/y = 1500/*start*/ + up/*endStart*/, h = m && n ? Math.min(m/*start*/ + a/*endStart*/, n/*start*/ + b/*endStart*/)/*start*/ - up/*endStart*/ : m || n;
      if (m && n) walls.push(put(['char', 0, Cx, y, y + h, 0, W - 22]), put(['char', W - 22, C, y, y + h, 0, W - 22], true), ...row(W, Cx, y, y + h, W, 'bottom').map(b => put(b)), ...row(W, C, y, y + h, W, 'bottom').map(b => put(b, true)));
      else if (h) walls.push(...[['char', 0, m ? Cx : C, y, y + h, 0, W - 22], ...row(0, m ? Cx : C, y, y + h, W, 'bottom')].map(b => put(b, !m)));
      if (h && look?.top) walls.push(...(m ? [put(['char', 0, Cx, y + h, y + h + look.top, 0, W - 2])] : []), ...(n ? [put(['char', m ? W - 2 : 0, C, y + h, y + h + look.top, 0, W - 2], true)] : [])); // the board above
      if (h && look?.lights) walls.push(...(m ? [put(['glow', n ? W - 60 : 10, Cx, y - 8, y, W - 60, W - 45])] : []), ...(n ? [put(['glow', m ? W - 60 : 10, C, y - 8, y, W - 60, W - 45], true)] : []));
    }
    out.push({ front: 'base', cabinet: { boxes: corners } }, { front: 'worktop', cabinet: { slab: { tops, holes, low: 870, high: 900 } } });
    if (walls.length) out.push({ front: 'wall', cabinet: { boxes: walls } });
  }
  if (splash.length) out.push({ front: 'splashback', cabinet: { slab: { tops: splash.map(b => b.slice(1)), holes: [], low: 900, high: 900 + high } } });
  return out;
}
function slabPart(T, { tops, holes, low, high }) { // rectangles [x0, x1, z0, z1] as one piece without seams. It has points along the way, because the light is kept in them
  const near = list => list.sort((a, b) => a - b).filter((v, k, all) => !k || v - all[k - 1] > .2), cuts = k => { const at = near([...tops, ...holes].flatMap(r => [r[k], r[k + 1]])); return at.flatMap((v, j) => { const n = j ? Math.ceil((v - at[j - 1]) / 400) : 1; return Array.from({ length: n }, (_, m) => j ? at[j - 1] + (v - at[j - 1]) * (m + 1) / n : v); }); };
  const X = cuts(0), Z = cuts(2), inside = (list, x, z) => list.some(r => x > r[0] && x < r[1] && z > r[2] && z < r[3]), full = (a, b) => a >= 0 && b >= 0 && a < X.length - 1 && b < Z.length - 1 && (x => (z => inside(tops, x, z) && !inside(holes, x, z))((Z[b] + Z[b + 1]) / 2))((X[a] + X[a + 1]) / 2);
  const pos = [], nor = [], uv = [], idx = [], quad = (n, ...p) => { const at = pos.length / 3; for (const [x, y, z] of p) { pos.push(x / 1000, y / 1000, z / 1000); nor.push(...n); uv.push(n[0] ? z / 1000 : x / 1000, n[1] ? z / 1000 : y / 1000); } idx.push(at, at + 1, at + 2, at, at + 2, at + 3); };
  for (let a = 0; a < X.length - 1; a++) for (let b = 0; b < Z.length - 1; b++) if (full(a, b)) { const [x, X1, z, Z1] = [X[a], X[a + 1], Z[b], Z[b + 1]];
    quad([0, 1, 0], [x, high, z], [x, high, Z1], [X1, high, Z1], [X1, high, z]); quad([0, -1, 0], [x, low, z], [X1, low, z], [X1, low, Z1], [x, low, Z1]);
    if (!full(a - 1, b)) quad([-1, 0, 0], [x, low, z], [x, low, Z1], [x, high, Z1], [x, high, z]); if (!full(a + 1, b)) quad([1, 0, 0], [X1, low, z], [X1, high, z], [X1, high, Z1], [X1, low, Z1]);
    if (!full(a, b - 1)) quad([0, 0, -1], [x, low, z], [x, high, z], [X1, high, z], [X1, low, z]); if (!full(a, b + 1)) quad([0, 0, 1], [x, low, Z1], [X1, low, Z1], [X1, high, Z1], [x, high, Z1]); }
  const g = new T.BufferGeometry(); for (const [k, v, w] of [['position', pos, 3], ['normal', nor, 3], ['uv', uv, 2]]) g.setAttribute(k, new T.BufferAttribute(Float32Array.from(v), w)); g.setIndex(new T.BufferAttribute(Uint16Array.from(idx), 1));
  return g;
}
// The strips of light under the wall units, as the lamps of scene.js in metres. Only the bake and photo renders use them.
function cabinetLights(T, items, MODELS) {
  return items.filter(i => i.units && i.under_lights).flatMap(i => { const a = i.turn * Math.PI / 2 - (i.angle || 0) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
    return placed(i, MODELS).filter(p => p.cabinet?.name === 'wall_unit'/*inside*/ || INSIDE[p.cabinet?.with]/*endInside*/).map(p => { const r = p.r || 0, z = (p.cabinet.l / 2 - 52) / 1000 * p.s[2], u = p.x + z * Math.sin(r), v = p.z + z * Math.cos(r), w = (p.cabinet.w - 20) / 1000;
      return { g: i.added ? 'style' : 'base', p: [i.x / 1000 + u * c + v * n, ((i.above_floor || 0) + (i.lift || 0)) / 1000 + p.y/*inside*/ + (INSIDE[p.cabinet.with] ? insideOf(p.cabinet.with, p.cabinet.h, p.cabinet.plinth).shelves[0] / 1000 : 0)/*endInside*/ - .011, i.d / 1000 - u * n + v * c], w, l: .015, e: UNDER * w, dir: [0, -1, 0], ax: [Math.cos(a + r), 0, -Math.sin(a + r)], c: [1, .85, .68] }; }); });
}
const UNDER = 4; // watts for each metre
/*endCabinets*/
const hangsAt = made => made?.start ?? 1500; // where an upper unit starts above the floor of its run, in mm
const modelNames = i => i.model ? [i.model] : [i, i.left, i.right, i.island].filter(Boolean).flatMap(q => [...(q.units || []), ...(q.above || [])]).filter(u => u[0] && !isDrawn(u)).map(u => u[0]);
// where every model of an item stands: x and z from the item's middle and the height above its floor, in metres, then its size
function placed(i, MODELS) {
  if (i.model) { const [w, h, l] = MODELS[i.model].size, [side, foot] = i.past || [0, 0], sx = i.w / (w - 2 * side), sz = i.l / (l - foot); return [{ name: i.model, x: 0, y: 0, z: foot * sz / 2000, s: [sx, i.height ? i.height / h : Math.sqrt(sx * sz), sz] }]; } // past: the covers of a bed hang past its place, at each side and at its foot
  const joined = i.left || i.right || i.island, extra = joined || i.splashback ? cabinetJoinery(i).map(q => ({ name: JSON.stringify(q.cabinet), x: 0, y: 0, z: 0, s: [1, 1, 1], ...q })) : [];
  const legs = joined && cabinetLegs(i);
  if (joined) return [...legs.flatMap(q => { const c = [1, 0, -1, 0][(q.turn + 4) % 4], n = [0, 1, 0, -1][(q.turn + 4) % 4]; // the worktop is one piece, so the units come without theirs
    return rowPlaced({ ...q, wall: legs.D }, MODELS, 600, runLook(i)).map(p => ({ ...p, bare: true, r: q.turn * Math.PI / 2, x: q.x / 1000 + p.x * c + p.z * n, z: q.z / 1000 - p.x * n + p.z * c })); }), ...extra];
  return [...rowPlaced(i, MODELS, Infinity, runLook(i)), ...extra];
}
function rowPlaced(i, MODELS, most = Infinity, look = null) { // units side by side. most: what is deeper is pressed to this, so that a joined run keeps one line
  const own = (name, made) => Math.min(most, made && (DRAWN[name] || made.height && 600 || name === 'fridge' && made.with && FRIDGE[2]) || MODELS[name].size[2]), // a fridge that is built in is as deep as the cabinets
     deep = most < Infinity ? most : Math.max(...i.units.map(u => u[0] ? own(u[0], u[2]) : 0)), ownK = i.l / deep, tallK = (i.tall || i.l) / deep, wallK = (i.wall || i.l) / deep; // the deepest unit fills the place, and all stand against the back
  const row = (units, above) => { let x = -i.w / 2; return units.flatMap(([name, wide, made]) => { const x0 = x, y = above ? hangsAt(made) / 1000 : 0; x += wide; if (!name) return []; if (look && DRAWN[name]) made ||= {}; // all cabinets of such a run are drawn
      const k = TALL_UNITS.includes(name) ? tallK : above ? wallK : ownK;
    const at = (name, l, y, more) => ({ name, x: (x0 + wide / 2) / 1000, y, z: (l * k - i.l) / 2000, front: above && !more?.over ? 'wall' : TALL_UNITS.includes(name) || more?.over ? 'tall' : 'base', ...more });
    const closed = over => over || ['wall_unit', 'wall_filler', 'tall_unit', 'side_panel'].includes(name) || name === 'tall_oven' && !(made?.height > HIGH + 1); // reaches the board above the cabinets
    const drawn = (name, h, y, over) => { const c = { name, w: wide, h, l: DRAWN[name] || own(name, made), fronts: made?.fronts, with: over ? undefined : made?.with, ...look, ...(look?.top && closed(over) && { cap: look.top }), ...(!over && made?.niche && { niche: made.niche }), ...(!over && made?.drawers && { drawers: made.drawers }) }; return at(name, c.l, y, { over, name: `${name} ${wide} ${h} ${c.fronts || ''} ${c.with || ''}${DRAWN[name] ? '' : ` ${c.l}`}${look ? ` ${look.bare} ${look.plinth} ${look.lights} ${c.cap || 0}${look.brass ? ' brass' : ''}` : ''} ${c.niche || ''} ${c.drawers || ''}`, cabinet: c, s: [1, 1, k] }); };
    if (made?.with && name === 'fridge') return [drawn(name, FRIDGE[1], y), ...(made.height > FRIDGE[1] + 1 ? [drawn('cupboard', made.height - FRIDGE[1], FRIDGE[1] / 1000, true)] : [])];
    if (made && DRAWN[name]) return [drawn(name, made.height || (name === 'wall_unit' || name === 'wall_filler' ? 720 : HIGH), y)];
    const [w, h, deepest] = MODELS[name].size, l = own(name, made), shell = look && SHELLS[name], piece = at(name, l, y, { s: [wide / w, 1, k * l / deepest], ...((shell || made?.with) && { name: name + (shell ? ' appliance' : '') + (made?.with ? ' black' : ''), only: name, bareModel: !!shell, black: !!made?.with }) });
    return [...(shell ? [drawn(name, h, y)] : []), ...made?.height > h + 1 ? [piece, drawn('cupboard', made.height - h, h / 1000, true)] : [piece]]; }); };
  return [...row(i.units), ...row(i.above || [], true)];
}
const dyed = (p, palette) => { const c = p.dye && palette?.[p.dye]; if (!c) return p; // a piece in one of the plan's colours
  return { ...p, c, mean: '#' + [1, 3, 5].map(a => Math.round(parseInt(c.slice(a, a + 2), 16) * p.tone).toString(16).padStart(2, '0')).join('') }; };
// a part in a colour that this piece has for itself: by the material that it is dyed with, or part1, part2 ... by its place in the model. A picture
// keeps its pattern: gain (red, green and blue as light) shifts it until its average is that colour
const lightOf = c => [1, 3, 5].map(a => { const v = parseInt(c.slice(a, a + 2), 16) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
const ownColour = (p, k, colors) => { const c = colors && (colors['part' + (k + 1)] || p.dye && colors[p.dye]); if (!c || p.diffuser) return null;
  if (!p.map) return { ...p, c, mean: c };
  const was = lightOf(p.c), mean = lightOf(p.mean), gain = lightOf(c).map((v, i) => Math.min(6, v * Math.max(was[i], .003) / Math.max(mean[i], .003)));
  return { ...p, mean: c, gain, c: '#' + gain.map(v => Math.round(255 * (v >= 1 ? 1 : v <= .0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - .055)).toString(16).padStart(2, '0')).join('') }; };
// Cloth of a piece's own (photofinish.py), such as bouclé on this sofa or walnut on that table. i.cloth says for each material, or for part1, part2 ..., the finish that covers it.
// It takes the place of the pictures that the model has, and is laid on at its real size: see layCloth
const ownCloth = (p, k, i) => { const s = i.cloth && (i.cloth['part' + (k + 1)] || p.dye && i.cloth[p.dye]); if (!s || p.diffuser || p.clear || p.shade) return null;
  const { map, bump, rough, gain, grain, holes, ...rest } = p, c = i.colors?.['part' + (k + 1)] || s.color; return { ...rest, c, mean: c, m: 0, cloth: { ...s, color: c } }; };
// Cloth, wood and stone cover a shape from its six sides, by the metre. Each triangle takes the side that it faces most: 0 and 1 are x, 2 and 3 y, 4 and 5 z
const sideOf = (x, y, z) => { const a = Math.abs(x), b = Math.abs(y), c = Math.abs(z); return b >= a && b >= c ? (y < 0 ? 3 : 2) : a > c ? (x < 0 ? 1 : 0) : z < 0 ? 5 : 4; };
const across = (side, [x, y, z]) => [[-z, y], [z, y], [x, -z], [x, z], [x, y], [-x, y]][side]; // where a point lies on it, seen from that side: to the right and up
// The boards, legs and cushions of a shape: triangles that share a corner. For each one how far it is turned on the plan, from its largest upright
// face, and which way it is longest, 0 to 2, and how high, seen from there. P and N have three numbers for each corner. Returns the piece of a triangle
function solidPieces(P, N, tris) {
  const spots = new Map(), up = [], root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, all = new Map();
  const spot = i => { const key = [0, 1, 2].map(k => Math.round(P[i * 3 + k] * 1e4)).join(); let at = spots.get(key); if (at === undefined) { spots.set(key, at = up.length); up.push(at); } return at; };
  const at = tris.map(t => { const [a, b, c] = t.map(spot); up[root(b)] = root(a); up[root(c)] = root(a); return a; });
  tris.forEach(([a, b, c], k) => { const id = root(at[k]); let q = all.get(id); if (!q) all.set(id, q = { most: 0, turn: 0, tris: [] }); q.tris.push(k);
    const e = [0, 1, 2].map(j => P[b * 3 + j] - P[a * 3 + j]), f = [0, 1, 2].map(j => P[c * 3 + j] - P[a * 3 + j]), size = Math.hypot(e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]), x = N[a * 3], z = N[a * 3 + 2];
    if (size > q.most * 1.01 && Math.hypot(x, z) > .95) { q.most = size; const quarter = Math.PI / 2, turn = Math.atan2(x, z); q.turn = turn - Math.round(turn / quarter) * quarter; if (Math.abs(q.turn) < 1e-3) q.turn = 0; } });
  for (const q of all.values()) { const c = Math.cos(q.turn), s = Math.sin(q.turn), lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]; q.seen = (x, y, z) => [x * c - z * s, y, x * s + z * c];
    for (const k of q.tris) for (const i of tris[k]) q.seen(P[i * 3], P[i * 3 + 1], P[i * 3 + 2]).forEach((v, j) => { lo[j] = Math.min(lo[j], v); hi[j] = Math.max(hi[j], v); });
    const size = hi.map((v, j) => v - lo[j]); q.long = size[1] > Math.max(size[0], size[2]) * .6 ? 1 : size[2] > size[0] * 1.02 ? 2 : 0; /* a door or the side of a bookcase stands, though it can be a little wider than high */ q.high = size[1]; delete q.tris; }
  return k => all.get(root(at[k]));
}
// The shape with its place on the finish, in metres. s: how much the piece is stretched. grain: it runs along every board and leg, as the timber does.
// at: where the piece stands in a longer run, which the finish goes along with. way: which way the grain of a board runs, 0 to 2, when not along its longest side.
// Where two sides meet a corner is there twice, but the triangles keep their order. A shape without an index keeps its corners too
function layCloth(T, geo, s = [1, 1, 1], grain = 0, at = [0, 0, 0], way = q => q.long) {
  if (geo.attributes.along) { geo.setAttribute('uv', geo.attributes.along); return geo; } // a round shell knows its place on the finish (scene.js)
  const p = geo.attributes.position.array, n = geo.attributes.normal.array, ix = geo.index?.array, count = ix ? ix.length : p.length / 3, seen = new Map(), P = [], N = [], U = [], I = [], tris = [];
  for (let k = 0; k < count; k += 3) tris.push([0, 1, 2].map(j => ix ? ix[k + j] : k + j));
  const big = Float32Array.from(p, (v, k) => v * s[k % 3] + at[k % 3]), of = grain || !ix ? solidPieces(big, n, tris) : null; // what the scene draws stands where it is, so it can be turned
  tris.forEach((t, k) => { const q = of?.(k), sum = j => t.reduce((v, i) => v + n[i * 3 + j], 0) / s[j], out = [sum(0), sum(1), sum(2)], side = sideOf(...(q ? q.seen(...out) : out)), turned = grain && way(q, t.reduce((v, i) => v + big[i * 3 + 2], 0) / 3) === (side === 2 || side === 3 ? 2 : 1);
    for (const i of t) { const key = i * 12 + side * 2 + (turned ? 1 : 0); let to = ix ? seen.get(key) : undefined;
      if (to === undefined) { to = U.length / 2; seen.set(key, to); const x = [big[i * 3], big[i * 3 + 1], big[i * 3 + 2]], [a, b] = across(side, q ? q.seen(...x) : x);
        U.push(...(turned ? [b, -a] : [a, b])); if (ix) { P.push(p[i * 3], p[i * 3 + 1], p[i * 3 + 2]); N.push(n[i * 3], n[i * 3 + 1], n[i * 3 + 2]); } }
      I.push(to); } });
  const uv = new T.BufferAttribute(Float32Array.from(U), 2); if (!ix) { geo.setAttribute('uv', uv); return geo; }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(Float32Array.from(P), 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(N), 3)); g.setAttribute('uv', uv);
  g.setIndex(new T.BufferAttribute(U.length / 2 < 65536 ? Uint16Array.from(I) : Uint32Array.from(I), 1)); return g;
}
// flat panels of the scene as one shape, so that the faces of a board are found together
function panelShape(T, panels) {
  const P = [], N = [], whole = [[0, 0], [1, 0], [1, 1], [0, 1]];
  for (const { o, u, v, cut = whole } of panels) { const n = new T.Vector3(...u).cross(new T.Vector3(...v)).normalize().toArray(); for (let k = 2; k < cut.length; k++) for (const [a, b] of [cut[0], cut[k - 1], cut[k]]) { P.push(...o.map((x, i) => x + a * u[i] + b * v[i])); N.push(...n); } }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(Float32Array.from(P), 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(N), 3)); return g;
}
// the floors that rooms have for themselves, laid on that of the level: a finish of the room's own, or tiles where the level has no finish.
// up: later rooms lie a hair higher, so that a room drawn inside another one shows. laid: by the height it lies at, without the openings of stairs
const roomFloors = f => (f.rooms || []).flatMap((r, i) => { const mat = r.finish ? 'rf' + i : r.tile && !f.finishes?.floor ? 'tile' : null;
  return mat ? (r.laid || [{ h: 0, polys: r.poly ? [[r.poly]] : r.rects.map(([a, b, c, e]) => [[[a, b], [c, b], [c, e], [a, e]]]) }]).map(({ h, polys }) => ({ mat, finish: r.finish, up: (r.finish ? i * 2e-4 : 0) + h / 1000, polys })) : []; });
// how high the floor lies at a place, in mm over that of the storey (floorlevels.py)
const floorHeight = (P, x, d) => { if (!P.floorLevels) return 0; const on = polys => polys.some(([outer, ...holes]) => inRing(outer, x, d) && !holes.some(r => inRing(r, x, d))), s = P.treads.filter(q => on(q.polys)).map(q => q.h), h = P.floorLevels.find(q => on(q.polys))?.h || 0; return s.length ? Math.max(h, ...s) : h; };
const inRing = (r, x, d) => { let odd = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > d) !== (r[j][1] > d) && x < (r[j][0] - r[i][0]) * (d - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) odd = !odd; return odd; };
// one entry for every piece of every placed model: g group, name and k which piece, matrix where it stands
// A run of cabinets is made of units and boards, and what it is made of goes on from one to the next: at says where each has its place in the run. The grain
// stands upright on fronts and sides, as joiners cut it, and runs along a worktop: along the side of an L or a U too, from the corner on
function runCloth(i, front, cabinet, dye, { x, y, z, r = 0 }) {
  const c = Math.cos(r), n = Math.sin(r), at = [x * c - z * n, y, x * n + z * c].map(v => +v.toFixed(4)), legs = cabinet?.slab && (i.left || i.right) && cabinetLegs(i), edge = legs && (legs.z0 + legs.D) / 1000;
  return { at, way: dye === 'char' ? q => q.high > .06 ? 1 : q.long : dye !== 'stone' ? undefined : cabinet?.boxes ? () => 1 : (q, z) => legs && z > edge ? 2 : 0 };
}
// fine: with cloth cut up for calculated light, which the light of older tours does not know
function buildThings(T, PLAN, MODELS, ready = {}, fine = false) {
  const made = m => fine ? modelParts(T, m).map(q => finerCloth(T, q)) : modelParts(T, m);
  return PLAN.items.filter(i => i.model || i.units).flatMap(i => placed(i, MODELS).flatMap(({ name, x, y, z, s, front, cabinet, only, bareModel, black, r = 0, bare }) => {
    const a = i.turn * Math.PI / 2 - (i.angle || 0) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
    const matrix = new T.Matrix4().makeRotationY(a + r).multiply(new T.Matrix4().makeScale(...s)).setPosition(i.x / 1000 + x * c + z * n, ((i.above_floor || 0) + (i.lift || 0)) / 1000 + y, i.d / 1000 - x * n + z * c);
    const covers = i.units && !i.model && i.cloth ? { cloth: { char: i.cloth[front], stone: front === 'splashback' ? i.cloth.splashback : i.cloth.worktop, plinth: i.cloth.plinth } } : i;
    const dress = t => { const p = ownCloth(t.p, t.k, covers); if (!p) return t; const { at, way } = covers === i ? {} : runCloth(i, front, cabinet, t.p.dye, { x, y, z, r }), id = `${t.name} cloth ${s}${at ? ' at ' + at : ''}`, geo = ready[`${id} ${t.k} ${p.cloth.grain || ''}`] ||= layCloth(T, t.geo, s, p.cloth.grain, at, way); return { ...t, name: id, geo, p: { ...p, n: geo.attributes.position.count } }; };
    const mine = (i.colors ? ' ' + Object.entries(i.colors).flat().join(' ') : '') + (i.cloth ? ' ' + Object.entries(i.cloth).map(([part, q]) => `${part} ${q.kind} ${q.color}`).join(' ') : ''), hue = front && i.fronts, top = hue && (front === 'splashback' && hue.splashback || hue.worktop), own = hue ? { ...PLAN.palette, ...(hue[front] && { char: hue[front] }), ...(top && { stone: top }), ...(hue.plinth && { plinth: hue.plinth }) } : PLAN.palette, look = /*wood*/(i.wood ? 'wood ' : '') + /*endWood*/(hue ? `${name} ${hue[front] || ''} ${top || ''}${hue.plinth ? ' ' + hue.plinth : ''}` : name + mine); // a run can have colours of its own, and so can one piece
    if (i.flipped && i.model) return (ready[name + ' flipped'] ||= flippedParts(T, ready[name] ||= made(MODELS[name]))).map(({ geo, p }, k) => ({ g: i.added ? 'style' : 'base', name: name + ' flipped' + mine, k, p: ownColour(p, k, i.colors) || dyed(p, own), geo, matrix })).map(dress);
    return (ready[name] ||= cabinet ? cabinetParts(T, cabinet) : only ? (q => black ? blackened(q) : q)(bareModel ? appliance(T, modelParts(T, MODELS[only]), only) : modelParts(T, MODELS[only])) : made(MODELS[name])).map(({ geo, p }, k) => bare && p.dye === 'stone' ? null : ({ g: i.added ? 'style' : 'base', name: look, k, p: /*wood*/i.wood && cabinet && p.dye === 'char' ? { ...dyed(p, own), grain: 1 } : /*endWood*/ownColour(p, k, i.colors) || dyed(p, own), geo, matrix })).filter(Boolean).map(dress); }).map(t => i.type === 'plant' ? { ...t, plant: 1 } : t));
}
// The parts of one piece that have only a colour, and shine alike, are one thing to draw: their corners carry the colours. A palm has eight of them.
// runs: which corners each part has among those of all things, and where they are in the new shape, for the light at the corners
const PICTURED = ['map', 'bump', 'rough', 'grain', 'gain', 'cloth', 'holes', 'dye', 'diffuser', 'shade', 'clear'];
function joinPlain(T, things, ready = {}) {
  const groups = new Map(), out = []; let first = 0;
  for (const t of things) { const at = first; first += t.p.n; const look = !t.geo.index || PICTURED.some(k => t.p[k]) ? null : [t.p.r, t.p.m, t.p.two || 0].join(' ');
    if (look === null) { out.push([{ t, at }]); continue; }
    let of = groups.get(t.matrix); if (!of) groups.set(t.matrix, of = new Map()); if (of.has(look)) of.get(look).push({ t, at }); else { const list = [{ t, at }]; of.set(look, list); out.push(list); } }
  return out.map(list => { const { t, at } = list[0]; if (list.length < 2) return { ...t, runs: [[at, 0, t.p.n]] };
    let n = 0; const runs = list.map(({ t, at }) => { const run = [at, n, t.p.n]; n += t.p.n; return run; }), { r, m, two } = t.p;
    const geo = ready[`joined ${t.name} ${list.map(({ t }) => t.k + t.p.c).join(' ')}`] ||= (() => { const g = new T.BufferGeometry(), P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 3), I = [];
      list.forEach(({ t }, k) => { const to = runs[k][1], { position, normal } = t.geo.attributes, c = lightOf(t.p.c); P.set(position.array, to * 3); N.set(normal.array, to * 3); for (let i = 0; i < t.p.n; i++) C.set(c, (to + i) * 3); for (const i of t.geo.index.array) I.push(to + i); });
      for (const [key, a] of [['position', P], ['normal', N], ['color', C]]) g.setAttribute(key, new T.BufferAttribute(a, 3)); g.setIndex(new T.BufferAttribute(n < 65536 ? Uint16Array.from(I) : Uint32Array.from(I), 1)); return g; })();
    return { ...t, name: 'plain', k: [r, m, two || 0].join(' '), geo, p: { n, c: '#ffffff', mean: '#ffffff', r, m, two, tinted: 1 }, runs }; });
}
// A plant as it can be drawn from far away: one leaf in `step`, each as much wider, so that the crown covers as much of the sky. A leaf is a small piece of its
// own, of at most LEAF triangles. What is not a leaf stays. Nothing for a shape that is not mostly leaves, or too small to be worth it
const LEAF = 16, LEAFY = 1500;
function fewerLeaves(T, geo, step) {
  const ix = geo.index?.array, p = geo.attributes.position, n = p.count; if (!ix || ix.length / 3 < LEAFY) return null;
  const up = Int32Array.from({ length: n }, (_, i) => i), root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  for (let i = 0; i < ix.length; i += 3) { const a = root(ix[i]); up[root(ix[i + 1])] = a; up[root(ix[i + 2])] = a; }
  const size = new Int32Array(n), rank = new Int32Array(n).fill(-1); for (let i = 0; i < ix.length; i += 3) size[root(ix[i])]++;
  let leaves = 0, count = 0; for (let i = 0; i < ix.length; i += 3) { const r = root(ix[i]); if (size[r] > LEAF) continue; count++; if (rank[r] < 0) rank[r] = leaves++; }
  if (count < ix.length / 3 * .6) return null;
  const kept = i => { const r = root(i); return rank[r] < 0 || rank[r] % step === 0; }, to = new Int32Array(n).fill(-1), from = [], I = [], own = new Map();
  for (let i = 0; i < ix.length; i++) { const v = ix[i]; if (!kept(v)) continue; if (to[v] < 0) { to[v] = from.length; from.push(v); const r = root(v); if (rank[r] >= 0) { if (own.has(r)) own.get(r).push(v); else own.set(r, [v]); } } I.push(to[v]); }
  const out = new T.BufferGeometry(), at = i => [p.getX(i), p.getY(i), p.getZ(i)], off = (a, b) => a.map((v, k) => v - b[k]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  for (const name in geo.attributes) { const a = geo.attributes[name], s = a.itemSize, A = new a.array.constructor(from.length * s); from.forEach((v, i) => { for (let k = 0; k < s; k++) A[i * s + k] = a.array[v * s + k]; }); out.setAttribute(name, new T.BufferAttribute(A, s, a.normalized)); }
  const P = out.attributes.position; for (const leaf of own.values()) { // wider across its length, which is the line between the two corners that are farthest apart
    const c = leaf.map(at); let most = 0, way = null, base = c[0]; for (let i = 0; i < c.length; i++) for (let k = 0; k < i; k++) { const d = off(c[i], c[k]), l = dot(d, d); if (l > most) { most = l; way = d; base = c[k]; } } if (!way) continue;
    const mid = base.map((v, k) => v + way[k] * c.reduce((s, q) => s + dot(off(q, base), way) / most, 0) / c.length); // on that line
    c.forEach((q, i) => { const d = off(q, mid), t = dot(d, way) / most; P.setXYZ(to[leaf[i]], ...q.map((_, k) => mid[k] + way[k] * t + (d[k] - way[k] * t) * step)); }); }
  out.setIndex(new T.BufferAttribute(from.length < 65536 ? Uint16Array.from(I) : Uint32Array.from(I), 1)); return out;
}
// Draws plants that are far from the eye with fewer leaves. meshes: what may be one. look: to call before each picture with the place of the eye, or without one to show all of them whole. A plant
// gets such a shape when it is first that far away, one in each picture, as that takes a moment; it returns true while some wait. Copies of one shape share it.
// next: makes one of them ahead of time, and returns whether there was one to make
const AWAY = [[35, 4], [16, 2]], SLACK = 2; // from how many metres one leaf in how many, and how much nearer it must come to change back
function farPlants(T, meshes) {
  const list = meshes.filter(m => m.geometry.index?.count / 3 >= LEAFY && !m.material.transparent).map(m => ({ m, near: m.geometry, step: 1, at: null })), made = new Map(), none = new Set();
  const lit = q => q.near.attributes.light?.version || 0; // light at the corners changes between day and night
  const make = (q, step) => { const all = made.get(q.near) || new Map(), old = all.get(step), light = lit(q); if (old?.light === light) return null; old?.geo.dispose(); const geo = fewerLeaves(T, q.near, step); if (!geo) { none.add(q.near); return null; } made.set(q.near, all.set(step, { geo, light })); return geo; };
  const next = () => { for (const q of list) if (!none.has(q.near)) for (const [, step] of AWAY) if (make(q, step)) return true; return false; };
  const look = eye => { let waits = false, busy = false; if (!eye) { for (const q of list) { q.m.geometry = q.near; q.step = 1; } return false; }
    for (const q of list) {
      if (none.has(q.near)) continue; if (!q.at) { if (!q.near.boundingSphere) q.near.computeBoundingSphere(); q.m.updateWorldMatrix(true, false); q.at = q.near.boundingSphere.center.clone().applyMatrix4(q.m.matrixWorld); q.r = q.near.boundingSphere.radius * q.m.matrixWorld.getMaxScaleOnAxis(); }
      const d = eye.distanceTo(q.at) - q.r, step = AWAY.find(([from, n]) => d > from - (q.step >= n ? SLACK : 0))?.[1] || 1; if (step === 1) { q.m.geometry = q.near; q.step = 1; continue; }
      let has = made.get(q.near)?.get(step); if (has?.light !== lit(q)) { if (busy) { waits = true; continue; } busy = true; if (!make(q, step)) continue; has = made.get(q.near).get(step); }
      q.m.geometry = has.geo; q.step = step;
    } return waits; };
  return { look, next, count: () => list.filter(q => q.m.geometry !== q.near).length };
}
if (typeof module !== 'undefined') module.exports = { joinPlain, fewerLeaves, farPlants, insideOf, islandHood, cabinetBoxes, cabinetLegs, cabinetRing, cabinetJoinery, cabinetLights, slabPart, placed, inflate, unpack, shape, modelNames, ownItems, modelParts, plainCloth, isCloth, finerCloth, buildThings, roomFloors, floorHeight, ownColour, layCloth, panelShape };
