// Furniture shown with a model (plan2tour/models.py). Used by the web tour, the editor and the light bake, like scene.js.
// MODELS holds each model once. A plan can place it many times, and every copy shares the same numbers.
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer;
const rails = (doors, top) => doors.filter(d => d.rail).map(({ rail: [a, b, c, e], pose }) => { const x = (a + c) / 2, y = (b + e) / 2, t = (pose ? pose[2] : 0) * Math.PI / 180; // the rail a sliding door hangs from
  return { type: 'box', material: 'black', turn: 0, angle: pose ? pose[2] : 0, x: pose ? pose[0] + x * Math.cos(t) - y * Math.sin(t) : x, d: pose ? pose[1] + x * Math.sin(t) + y * Math.cos(t) : y, w: c - a, l: e - b, height: 50, above_floor: top - 45 }; });
const ownItems = (items, doors = [], top = 0) => [...items.filter(i => !i.model).map(i => i.type === 'table' && i.seats === 0 ? { ...i, seats: -1 } : i), ...rails(doors, top)]; // what scene.js builds. It reads 0 seats as "choose yourself"
function modelParts(T, m) { // the pieces of one model as three.js geometry, in metres, standing on the floor around its middle
  const open = (q, w) => { const a = new Uint16Array(bytes(q.d)), out = new Float32Array(a.length); for (let i = 0; i < a.length; i++) out[i] = q.lo[i % w] + a[i] * q.k[i % w]; return new T.BufferAttribute(out, w); };
  return m.prims.map(p => { const g = new T.BufferGeometry(); g.setAttribute('position', open(p.pos, 3)); g.setAttribute('normal', new T.BufferAttribute(Float32Array.from(new Int8Array(bytes(p.nor)), v => v / 127), 3)); if (p.uv) g.setAttribute('uv', open(p.uv, 2));
    g.setIndex(new T.BufferAttribute(new (p.n < 65536 ? Uint16Array : Uint32Array)(bytes(p.idx)), 1)); return { geo: g, p }; });
}
// one entry for every piece of every placed model: g group, name and k which piece, matrix where it stands
function buildThings(T, PLAN, MODELS, ready = {}) {
  return PLAN.items.filter(i => i.model).flatMap(i => { const m = MODELS[i.model], [w, h, l] = m.size, sx = i.w / w, sz = i.l / l, sy = i.height ? i.height / h : Math.sqrt(sx * sz);
    const matrix = new T.Matrix4().makeRotationY(i.turn * Math.PI / 2 - (i.angle || 0) * Math.PI / 180).multiply(new T.Matrix4().makeScale(sx, sy, sz)).setPosition(i.x / 1000, (i.above_floor || 0) / 1000, i.d / 1000);
    return (ready[i.model] ||= modelParts(T, m)).map(({ geo, p }, k) => ({ g: i.added ? 'style' : 'base', name: i.model, k, p, geo, matrix })); });
}
if (typeof module !== 'undefined') module.exports = { ownItems, modelParts, buildThings };
