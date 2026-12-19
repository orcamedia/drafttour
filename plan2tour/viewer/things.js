// Furniture shown with a model (plan2tour/models.py). Used by the web tour, the editor and the light bake, like scene.js.
// MODELS holds each model once. A plan can place it many times, and every copy shares the same numbers.
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer;
const rails = (doors, top) => doors.filter(d => d.rail).map(({ rail: [a, b, c, e], pose }) => { const x = (a + c) / 2, y = (b + e) / 2, t = (pose ? pose[2] : 0) * Math.PI / 180; // the rail a sliding door hangs from
  return { type: 'box', material: 'black', turn: 0, angle: pose ? pose[2] : 0, x: pose ? pose[0] + x * Math.cos(t) - y * Math.sin(t) : x, d: pose ? pose[1] + x * Math.sin(t) + y * Math.cos(t) : y, w: c - a, l: e - b, height: 50, above_floor: top - 45 }; });
const ownItems = (items, doors = [], top = 0) => [...items.filter(i => !i.model && !i.units).map(i => i.type === 'table' && i.seats === 0 ? { ...i, seats: -1 } : i), ...rails(doors, top)]; // what scene.js builds. It reads 0 seats as "choose yourself"
function modelParts(T, m) { // the pieces of one model as three.js geometry, in metres, standing on the floor around its middle
  const open = (q, w) => { const a = new Uint16Array(bytes(q.d)), out = new Float32Array(a.length); for (let i = 0; i < a.length; i++) out[i] = q.lo[i % w] + a[i] * q.k[i % w]; return new T.BufferAttribute(out, w); };
  return m.prims.map(p => { const g = new T.BufferGeometry(); g.setAttribute('position', open(p.pos, 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(new Int8Array(bytes(p.nor)), v => v / 127), 3)); if (p.uv) g.setAttribute('uv', open(p.uv, 2));
    g.setIndex(new T.BufferAttribute(new (p.n < 65536 ? Uint16Array : Uint32Array)(bytes(p.idx)), 1)); return { geo: g, p }; });
}
const modelNames = i => i.model ? [i.model] : [...(i.units || []), ...(i.above || [])].map(u => u[0]).filter(Boolean);
// where every model of an item stands: x and z from the item's middle and the height above its floor, in metres, then its size
function placed(i, MODELS) {
  if (i.model) { const [w, h, l] = MODELS[i.model].size, sx = i.w / w, sz = i.l / l; return [{ name: i.model, x: 0, y: 0, z: 0, s: [sx, i.height ? i.height / h : Math.sqrt(sx * sz), sz] }]; }
  const deep = Math.max(...i.units.map(u => u[0] ? MODELS[u[0]].size[2] : 0)), k = i.l / deep; // the deepest unit fills the place, and all stand against the back
  const row = (units, y) => { let x = -i.w / 2; return units.flatMap(([name, wide]) => { const x0 = x; x += wide; if (!name) return []; const [w, , l] = MODELS[name].size; return [{ name, x: (x0 + wide / 2) / 1000, y, z: (l * k - i.l) / 2000, s: [wide / w, 1, k] }]; }); };
  return [...row(i.units, 0), ...row(i.above || [], 1.5)]; // wall units and the cooker hood hang 1500 above the floor
}
const dyed = (p, palette) => { const c = p.dye && palette?.[p.dye]; if (!c) return p; // a piece in one of the plan's colours
  return { ...p, c, mean: '#' + [1, 3, 5].map(a => Math.round(parseInt(c.slice(a, a + 2), 16) * p.tone).toString(16).padStart(2, '0')).join('') }; };
// one entry for every piece of every placed model: g group, name and k which piece, matrix where it stands
function buildThings(T, PLAN, MODELS, ready = {}) {
  return PLAN.items.filter(i => i.model || i.units).flatMap(i => placed(i, MODELS).flatMap(({ name, x, y, z, s }) => {
    const a = i.turn * Math.PI / 2 - (i.angle || 0) * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
    const matrix = new T.Matrix4().makeRotationY(a).multiply(new T.Matrix4().makeScale(...s)).setPosition(i.x / 1000 + x * c + z * n, (i.above_floor || 0) / 1000 + y, i.d / 1000 - x * n + z * c);
    return (ready[name] ||= modelParts(T, MODELS[name])).map(({ geo, p }, k) => ({ g: i.added ? 'style' : 'base', name, k, p: dyed(p, PLAN.palette), geo, matrix })); }));
}
if (typeof module !== 'undefined') module.exports = { modelNames, ownItems, modelParts, buildThings };
