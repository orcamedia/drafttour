// node export.js plan.json outdir : builds the scene the web tour uses and writes it for Blender
const fs = require('fs'), path = require('path'), [, , planFile, out] = process.argv;
const T = require('../vendor/three.min.js'), build = require('../viewer/scene.js');
const s = build(T, JSON.parse(fs.readFileSync(planFile, 'utf8')));
const parts = s.parts.map(p => ({ g: p.g, mat: p.mat, n: p.geo.attributes.position.count })), total = parts.reduce((a, p) => a + p.n, 0);
const pos = new Float32Array(total * 3), nor = new Float32Array(total * 3); let o = 0;
for (const p of s.parts) { pos.set(p.geo.attributes.position.array, o); nor.set(p.geo.attributes.normal.array, o); o += p.geo.attributes.position.count * 3; }
fs.writeFileSync(path.join(out, 'pos.f32'), pos); fs.writeFileSync(path.join(out, 'nor.f32'), nor);
fs.writeFileSync(path.join(out, 'scene.json'), JSON.stringify({ parts, total, panels: s.panels, lights: s.lights, size: s.SIZE, span: s.span, mats: Object.fromEntries(Object.entries(s.MATS).map(([k, v]) => [k, v.c])) }));
