// Expand the tour's geometry once for all cameras. Vertex layout is
// position XYZ, shading normal XYZ, UV, material number, all float32.
const fs = require('fs'), T = require('../vendor/three.min.js');
const build = require('../viewer/scene.js'), {ownItems, buildThings, cabinetLights} = require('../viewer/things.js');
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
      // boards on the floor, but plain grain on the timber of furniture and doors
      const m = spec || {color:finish?.color || base.c, kind:finish?.kind || (base.t==='wood'?'grain':base.t) || (name==='floor'?'wood':name),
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
  const whole = [[0,0],[1,0],[1,1],[0,1]];
  function panel({o,u,v,cut=whole},id) { // cut: the part that is left under a slope
    const normal = new T.Vector3(...u).cross(new T.Vector3(...v)).normalize().toArray();
    for (let k=2;k<cut.length;k++) for (const [a,b] of [cut[0],cut[k-1],cut[k]])
      vertex(id,...o.map((x,i)=>x+a*u[i]+b*v[i]),...normal);
  }
  for (const p of scene.panels) panel(p,material(p.mat));
  for (const p of scene.parts) geometry(p.geo,material(p.mat));
  for (const p of scene.lamps) panel(p,material('lamp',{color:'#fff1d9',kind:'lamp'}));
  for (const p of scene.glass) geometry(p.geo,material('glass',{color:'#edf8ff',kind:'glass'}));
  for (const {name,k,p,geo,matrix} of buildThings(T,floor,models)) {
    const id = material('model '+name+' '+k,{color:p.c,r:p.r,m:p.m,image:p.map,holes:p.holes,kind:p.diffuser?'lamp':p.clear?'glass':undefined});
    geometry(geo.clone().applyMatrix4(matrix),id,true);
  }
  // Flat on the plan, or at a slope: plane is the height in mm at 0, 0 and the rise per metre along x and z.
  function sheet([outer,...holes],plane,dir,name,spec) {
    const [h,sx,sz] = Array.isArray(plane) ? [plane[0]/1000,plane[1],plane[2]] : [plane,0,0];
    const normal = new T.Vector3(-sx,1,-sz).normalize().multiplyScalar(dir).toArray();
    const id = material(name,spec);
    const ring = points => points.map(([x,z])=>new T.Vector2(x/1000,z/1000));
    const edge = ring(outer), cuts = holes.map(ring);
    const faces = T.ShapeUtils.triangulateShape(edge,cuts), points = edge.concat(...cuts);
    for (const face of faces) for (const i of face)
      vertex(id,points[i].x,h+sx*points[i].x+sz*points[i].y,points[i].y,...normal);
  }
  for (const part of floor.floor) sheet(part,0,1,'floor');
  for (const part of floor.roof) sheet(part,floor.ceil/1000,-1,'ceil');
  // Rooms with their own ceiling, and the roof over them. Without these they would stand open to the sky.
  for (const {polys,plane} of floor.tops||[]) for (const part of polys) sheet(part,plane,-1,'ceil');
  const outside = {color:'#cfc8bc',kind:'plain'};
  for (const {polys,plane} of floor.caps||[]) for (const part of polys) sheet(part,plane,1,'outside',outside);
  for (const part of floor.slab?.over||[]) sheet(part,-floor.slab.drop/1000,-1,'outside',outside);
  if (!floor.finishes.floor) for (const r of floor.rooms.filter(r=>r.tile)) {
    const rings = r.poly ? [r.poly] : r.rects.map(([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]]);
    for (const ring of rings) sheet([ring],.002,1,'tile');
  }
  for (const l of [...scene.lights, ...cabinetLights(T, floor.items, models)]) lights.push({...l,p:[l.p[0],l.p[1]+elevation,l.p[2]]});
}
flush();
fs.closeSync(out);
fs.writeFileSync('surfaces.json',JSON.stringify({materials,lights}));
