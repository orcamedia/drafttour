// node export.js plan.json outdir : builds the scene the web tour uses and writes it for Blender
const fs = require('fs'), path = require('path'), [, , planFile, out] = process.argv;
const T = require('../vendor/three.min.js'), build = require('../viewer/scene.js'), { ownItems, buildThings, cabinetLights } = require('../viewer/things.js');
const plan = JSON.parse(fs.readFileSync(planFile, 'utf8')), models = JSON.parse(fs.readFileSync(path.join(path.dirname(planFile), 'models.json'), 'utf8'));
const s = build(T, { ...plan, items: ownItems(plan.items, plan.doors, plan.doorH, plan.palette) }), things = buildThings(T, plan, models), mats = Object.fromEntries(Object.entries(s.MATS).map(([k, v]) => [k, v.c]));
// A door that slides along the wall is drawn open, flat against it. The tour starts with it closed, so it must not keep the light off that wall
const hung = plan.doors.filter(d => d.slide === 'wall').length ? build(T, { ...plan, items: [], doors: plan.doors.map(d => d.slide === 'wall' ? { ...d, leaves: [] } : d) }) : null;
const spot = p => p.geo ? Array.from(p.geo.attributes.position.array.slice(0, 9)).join() : [...p.o, ...p.u, ...p.v].join();
if (hung) for (const k of ['panels', 'parts']) { const stay = new Set(hung[k].filter(p => p.leaf).map(spot)); for (const p of s[k]) if (p.leaf && !stay.has(spot(p))) p.free = 1; }
s.lights.push(...cabinetLights(T, plan.items, models));
const own = s.parts.reduce((a, p) => a + p.geo.attributes.position.count, 0), index = []; let first = 0;
for (const t of things) { // models are measured like small parts, and index tells which corner of the model each value belongs to
  const mat = `model ${t.name} ${t.k}`; mats[mat] = t.p.mean; for (const i of t.geo.index.array) index.push(first + i); first += t.p.n;
  const geo = t.geo.toNonIndexed().applyMatrix4(t.matrix), q = geo.attributes.normal; for (let i = 0; i < q.count; i++) { const l = Math.hypot(q.getX(i), q.getY(i), q.getZ(i)) || 1; q.setXYZ(i, q.getX(i) / l, q.getY(i) / l, q.getZ(i) / l); }
  s.parts.push({ g: t.g, mat, geo, ...(t.p.clear && { free: 1 }) }); // light goes through glass
}
const parts = s.parts.map(p => ({ g: p.g, mat: p.mat, n: p.geo.attributes.position.count, free: p.free })), total = parts.reduce((a, p) => a + p.n, 0);
const pos = new Float32Array(total * 3), nor = new Float32Array(total * 3); let o = 0;
for (const p of s.parts) { pos.set(p.geo.attributes.position.array, o); nor.set(p.geo.attributes.normal.array, o); o += p.geo.attributes.position.count * 3; }
fs.writeFileSync(path.join(out, 'pos.f32'), pos); fs.writeFileSync(path.join(out, 'nor.f32'), nor); fs.writeFileSync(path.join(out, 'index.u32'), new Uint32Array(index));
// The ground lies just under the lowest floor, or where the things of a garden stand when that is lower: under it they would get no light
const ground = Math.min(-.05 - (plan.y || 0) / 1000, ...plan.items.map(i => (i.above_floor || 0) / 1000 - .005), ...(plan.wells || []).map(q => q.lo / 1000 - .05));
fs.writeFileSync(path.join(out, 'scene.json'), JSON.stringify({ ground, parts, total: own, corners: first, panels: s.panels, lights: s.lights, size: s.SIZE, span: s.span, mats }));
