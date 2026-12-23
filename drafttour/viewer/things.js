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
const rails = (doors, top) => doors.filter(d => d.rail).map(({ rail: [a, b, c, e], pose }) => { const x = (a + c) / 2, y = (b + e) / 2, t = (pose ? pose[2] : 0) * Math.PI / 180; // the rail a sliding door hangs from
  return { type: 'box', material: 'black', turn: 0, angle: pose ? pose[2] : 0, x: pose ? pose[0] + x * Math.cos(t) - y * Math.sin(t) : x, d: pose ? pose[1] + x * Math.sin(t) + y * Math.cos(t) : y, w: c - a, l: e - b, height: 50, above_floor: top - 45 }; });
const ownItems = (items, doors = [], top = 0) => [...items.filter(i => i.lampWatts || (!i.model && !i.units)).map(i => i.type === 'table' && i.seats === 0 ? { ...i, seats: -1 } : i), ...rails(doors, top)]; // what scene.js builds. It reads 0 seats as "choose yourself"
function modelParts(T, m) { // the pieces of one model as three.js geometry, in metres, standing on the floor around its middle
  const open = (q, a, w) => { const out = new Float32Array(a.length); for (let i = 0; i < a.length; i++) out[i] = q.lo[i % w] + a[i] * q.k[i % w]; return new T.BufferAttribute(out, w); };
  return m.prims.map(p => { const q = shape(p), g = new T.BufferGeometry(); g.setAttribute('position', open(p.pos, q.pos, 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(q.nor, v => v / 127), 3)); if (p.uv) g.setAttribute('uv', open(p.uv, q.uv, 2));
    g.setIndex(new T.BufferAttribute(q.idx.slice(), 1)); return { geo: g, p }; });
}
/*cabinets*/
// Cabinets drawn to size, for the units of a run that have settings (cabinets.py). mm: width w, height h, depth l, back at -l/2,
// front at +l/2. fronts: how many doors or drawers. They look like the library units, which make.py draws 600 wide.
const DRAWN = { base_unit: 600, drawer_unit: 600, tall_unit: 600, wall_unit: 350, cupboard: 600 }, HIGH = 2220;
function cabinetBoxes({ name, w, h, l, fronts }) {
  const out = [], x = w / 2, z = l / 2, put = (mat, a, b, c, d, e, f) => out.push([mat, a, b, c, d, e, f]);
  const n = name === 'drawer_unit' ? fronts || 3 : fronts || (w > 500 ? 2 : 1);
  const door = (a, b, c, d, pull) => { put('char', a + 1.5, b - 1.5, c + 1.5, d - 1.5, z - 21, z - 2);
    if (pull === 'top') put('black', a + 20, b - 20, d - 12, d - .5, z - 20, z); if (pull === 'bottom') put('black', a + 20, b - 20, c + .5, c + 12, z - 20, z);
    if (pull === 'side') { const u = pull && b > x - 1 && n > 1 ? a + 12 : b - 12; put('black', u - 6, u + 6, c + 20, d - 20, z - 20, z); } };
  const doors = (c, d, pull) => { for (let i = 0; i < n; i++) door(-x + w * i / n, -x + w * (i + 1) / n, c, d, pull); };
  if (name === 'cupboard') { // on top of a fridge or an oven tower. Less than 200 is closed with a plain board
    put('char', -x, x, 0, h, -z, z - 22); if (h < 200) door(-x, x, 0, h); else doors(0, h, 'bottom'); return out; }
  if (name === 'wall_unit') { put('char', -x, x, 0, h, -z, z - 22); doors(0, h, 'bottom'); put('light', -x + 30, x - 30, -4, 2, z - 90, z - 75); return out; }
  const top = name === 'tall_unit' ? h : 870;
  put('black', -x, x, 0, 100, -z + 20, z - 70); put('char', -x, x, 100, top, -z, z - 22);
  if (name === 'tall_unit') { const cuts = [105, 1235, ...(h - HIGH >= 200 ? [HIGH] : []), h - 3]; for (let i = 1; i < cuts.length; i++) doors(cuts[i - 1], cuts[i], i === 3 ? 'bottom' : 'side'); return out; }
  put('stone', -x, x, 870, 900, -z, z);
  if (name === 'base_unit') doors(105, 865, 'top');
  else { const small = n > 1 ? Math.min(170, 760 / n) : 760, each = (760 - small) / Math.max(1, n - 1); for (let i = 0; i < n; i++) door(-x, x, i < n - 1 ? 105 + i * each : 865 - small, i < n - 1 ? 105 + (i + 1) * each : 865, 'top'); }
  return out;
}
function cabinetParts(T, cabinet) { // one piece for each material, with the fields that a piece of a model has
  const look = { char: { c: '#3b3a38', r: .5, dye: 'char', tone: 1 }, stone: { c: '#d3cabd', r: .3, dye: 'stone', tone: 1 }, black: { c: '#1b1b1c', r: .45 }, light: { c: '#dfe9ee', r: .3 } }, sorted = {};
  for (const [mat, a, b, c, d, e, f] of cabinetBoxes(cabinet)) (sorted[mat] ||= []).push(new T.BoxGeometry((b - a) / 1000, (d - c) / 1000, (f - e) / 1000).translate((a + b) / 2000, (c + d) / 2000, (e + f) / 2000));
  return Object.entries(sorted).map(([mat, list]) => { const g = new T.BufferGeometry(), n = list.length * 24;
    for (const [key, w] of [['position', 3], ['normal', 3], ['uv', 2]]) { const a = new Float32Array(n * w); list.forEach((q, i) => a.set(q.attributes[key].array, i * 24 * w)); g.setAttribute(key, new T.BufferAttribute(a, w)); }
    g.setIndex(new T.BufferAttribute(Uint16Array.from(list.flatMap((q, i) => Array.from(q.index.array, v => v + i * 24))), 1));
    return { geo: g, p: { n, m: 0, mean: look[mat].c, ...look[mat] } }; });
}
/*endCabinets*/
const modelNames = i => i.model ? [i.model] : [...(i.units || []), ...(i.above || [])].filter(u => u[0] && !(u[2] && DRAWN[u[0]])).map(u => u[0]);
const TALL = ['tall_unit', 'tall_oven', 'fridge'];
// where every model of an item stands: x and z from the item's middle and the height above its floor, in metres, then its size
function placed(i, MODELS) {
  if (i.model) { const [w, h, l] = MODELS[i.model].size, sx = i.w / w, sz = i.l / l; return [{ name: i.model, x: 0, y: 0, z: 0, s: [sx, i.height ? i.height / h : Math.sqrt(sx * sz), sz] }]; }
  const own = (name, made) => made && (DRAWN[name] || made.height && 600) || MODELS[name].size[2], // a fridge that is built in is as deep as the cabinets
     deep = Math.max(...i.units.map(u => u[0] ? own(u[0], u[2]) : 0)), k = i.l / deep; // the deepest unit fills the place, and all stand against the back
  const row = (units, y) => { let x = -i.w / 2; return units.flatMap(([name, wide, made]) => { const x0 = x; x += wide; if (!name) return [];
    const at = (name, l, y, more) => ({ name, x: (x0 + wide / 2) / 1000, y, z: (l * k - i.l) / 2000, front: y >= 1.5 && !more?.over ? 'wall' : TALL.includes(name) || more?.over ? 'tall' : 'base', ...more });
    const drawn = (name, h, y, over) => { const c = { name, w: wide, h, l: DRAWN[name], fronts: made.fronts }; return at(name, c.l, y, { over, name: `${name} ${wide} ${h} ${c.fronts || ''}`, cabinet: c, s: [1, 1, k] }); };
    if (made && DRAWN[name]) return [drawn(name, made.height || (name === 'wall_unit' ? 720 : HIGH), y)];
    const [w, h, deepest] = MODELS[name].size, l = own(name, made), piece = at(name, l, y, { s: [wide / w, 1, k * l / deepest] });
    return made?.height > h + 1 ? [piece, drawn('cupboard', made.height - h, h / 1000, true)] : [piece]; }); };
  return [...row(i.units, 0), ...row(i.above || [], 1.5)]; // wall units and the cooker hood hang 1500 above the floor
}
const dyed = (p, palette) => { const c = p.dye && palette?.[p.dye]; if (!c) return p; // a piece in one of the plan's colours
  return { ...p, c, mean: '#' + [1, 3, 5].map(a => Math.round(parseInt(c.slice(a, a + 2), 16) * p.tone).toString(16).padStart(2, '0')).join('') }; };
// one entry for every piece of every placed model: g group, name and k which piece, matrix where it stands
function buildThings(T, PLAN, MODELS, ready = {}) {
  return PLAN.items.filter(i => i.model || i.units).flatMap(i => placed(i, MODELS).flatMap(({ name, x, y, z, s, front, cabinet }) => {
    const a = i.turn * Math.PI / 2 - (i.angle || 0) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
    const matrix = new T.Matrix4().makeRotationY(a).multiply(new T.Matrix4().makeScale(...s)).setPosition(i.x / 1000 + x * c + z * n, (i.above_floor || 0) / 1000 + y, i.d / 1000 - x * n + z * c);
    const hue = front && i.fronts, own = hue ? { ...PLAN.palette, ...(hue[front] && { char: hue[front] }), ...(hue.worktop && { stone: hue.worktop }) } : PLAN.palette, look = hue ? `${name} ${hue[front] || ''} ${hue.worktop || ''}` : name; // a run can have colours of its own
    return (ready[name] ||= cabinet ? cabinetParts(T, cabinet) : modelParts(T, MODELS[name])).map(({ geo, p }, k) => ({ g: i.added ? 'style' : 'base', name: look, k, p: dyed(p, own), geo, matrix })); }));
}
if (typeof module !== 'undefined') module.exports = { cabinetBoxes, placed, inflate, unpack, shape, modelNames, ownItems, modelParts, buildThings };
