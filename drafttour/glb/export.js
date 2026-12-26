// node export.js scene.json model.glb : the finished model as a GLB file. A picture goes in as it is and a pattern is left out: __init__.py makes both ready
const fs = require('fs'), [, , from, to] = process.argv;
const T = require('../vendor/three.min.js'), build = require('../viewer/scene.js'), { ownItems, buildThings, roomFloors, layCloth, panelShape } = require('../viewer/things.js'), tourGlb = require('../viewer/glb.js'), outside = require('../viewer/outside.js');
const model = tourGlb(T, JSON.parse(fs.readFileSync(from, 'utf8')), { build, ownItems, buildThings, roomFloors, layCloth, panelShape, outside });
const file = ({ src, gain }) => { if (!src) return null; const [head, data] = src.split(','); return { mime: head.slice(5).split(';')[0], bytes: Buffer.from(data, 'base64'), gain }; };
fs.writeFileSync(to, model.pack(model.pictures.map(file)));
