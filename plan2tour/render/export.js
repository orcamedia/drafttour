// Expand the tour's geometry once for all cameras. Vertex layout is
// position XYZ, shading normal XYZ, UV, material number, all float32.
const fs = require('fs'), T = require('../vendor/three.min.js');
const build = require('../viewer/scene.js'), {ownItems, buildThings} = require('../viewer/things.js');
const {floors, models} = JSON.parse(fs.readFileSync('scene.json', 'utf8'));
const out = fs.openSync('vertices.bin', 'w'), materials = [], lights = [];
const buffer = new Float32Array(9 * 16384);
let offset = 0;
function flush() {
  fs.writeFileSync(out, buffer.subarray(0, offset));
  offset = 0;
}
for (const floor of floors) {
  const scene = build(T, {...floor, items:ownItems(floor.items, floor.doors, floor.doorH)});
  const elevation = floor.y / 1000, ids = new Map();
  function material(name, spec) {
    if (!ids.has(name)) {
      const base = scene.MATS[name] || {}, finish = floor.finishes[name];
      const m = spec || {color:finish?.color || base.c, kind:finish?.kind || base.t || (name==='floor'?'wood':name),
        r:base.r, m:base.m, scale:finish?.scale, rotation:finish?.rotation, image:finish?.image};
      ids.set(name, materials.push(m) - 1);
    }
    return ids.get(name);
  }
  function vertex(id,x,y,z,nx,ny,nz,u,v) {
    if (offset === buffer.length) flush();
    if (u === undefined) {
      u = Math.abs(ny) > .5 ? x : x*nz-z*nx;
      v = Math.abs(ny) > .5 ? z : -y;
    }
    buffer.set([x,y+elevation,z,nx,ny,nz,u,v,id], offset);
    offset += 9;
  }
  function geometry(geo,id,textured=false) {
    const {position:p,normal:n,uv} = geo.attributes;
    const index = geo.index?.array;
    for (let k=0;k<(index?.length??p.count);k++) {
      const i = index ? index[k] : k;
      vertex(id,p.getX(i),p.getY(i),p.getZ(i),n.getX(i),n.getY(i),n.getZ(i),
        textured && uv ? uv.getX(i) : undefined, textured && uv ? uv.getY(i) : undefined);
    }
  }
  function panel({o,u,v},id) {
    const normal = new T.Vector3(...u).cross(new T.Vector3(...v)).normalize().toArray();
    for (const [a,b] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]])
      vertex(id,...o.map((x,i)=>x+a*u[i]+b*v[i]),...normal);
  }
  for (const p of scene.panels) panel(p,material(p.mat));
  for (const p of scene.parts) geometry(p.geo,material(p.mat));
  for (const p of scene.lamps) panel(p,material('lamp',{color:'#fff1d9',kind:'lamp'}));
  for (const p of scene.glass) geometry(p.geo,material('glass',{color:'#edf8ff',kind:'glass'}));
  for (const {name,k,p,geo,matrix} of buildThings(T,floor,models)) {
    const id = material('model '+name+' '+k,{color:p.c,r:p.r,m:p.m,image:p.map,holes:p.holes});
    geometry(geo.clone().applyMatrix4(matrix),id,true);
  }
  function sheet([outer,...holes],y,dir,name) {
    const ring = points => points.map(([x,z])=>new T.Vector2(x/1000,z/1000));
    const edge = ring(outer), cuts = holes.map(ring);
    const faces = T.ShapeUtils.triangulateShape(edge,cuts), points = edge.concat(...cuts);
    for (const face of faces) for (const i of face)
      vertex(material(name),points[i].x,y,points[i].y,0,dir,0);
  }
  for (const part of floor.floor) sheet(part,0,1,'floor');
  for (const part of floor.roof) sheet(part,floor.ceil/1000,-1,'ceil');
  if (!floor.finishes.floor) for (const r of floor.rooms.filter(r=>r.tile)) {
    const rings = r.poly ? [r.poly] : r.rects.map(([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]]);
    for (const ring of rings) sheet([ring],.002,1,'tile');
  }
  for (const l of scene.lights) lights.push({...l,p:[l.p[0],l.p[1]+elevation,l.p[2]]});
}
flush();
fs.closeSync(out);
fs.writeFileSync('surfaces.json',JSON.stringify({materials,lights}));
