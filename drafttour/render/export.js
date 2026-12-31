// Expand the tour's geometry once for all cameras. Vertex layout is
// position XYZ, shading normal XYZ, UV, material number, all float32.
const fs = require('fs'), T = require('../vendor/three.min.js');
const build = require('../viewer/scene.js'), {ownItems, buildThings, cabinetLights, roomFloors, layCloth, panelShape} = require('../viewer/things.js');
const {buildOutside, shoreLand, outerWalls} = require('../viewer/outside.js');
const {floors, models, outside:around} = JSON.parse(fs.readFileSync('scene.json', 'utf8'));
const out = fs.openSync('vertices.bin', 'w'), materials = [], lights = [];
const buffer = new Float32Array(9 * 16384);
// What a thing is made of when its name says it: a material of the scene, or the colour of the plan that a part of a model takes.
// looks.py has the pattern, the relief and the shine of each.
const LOOK = {fabric:'fabric', linen:'linen', leather:'leather', stone:'stone', oak:'grain'}, WALL = /^wf(\d+)(f?)$/;
const CLOTH = ['fabric', 'linen'];                         // with a picture of its own it is still cloth, and shines as cloth does
let offset = 0;
function flush() {
  fs.writeFileSync(out, buffer.subarray(0, offset));
  offset = 0;
}
let face;                                                  // the colour of the outer walls when the plan gives them none
for (const [level, floor] of floors.entries()) {
  const scene = build(T, {...floor, items:ownItems(floor.items, floor.doors, floor.doorH)});
  face ||= scene.MATS.wall.c;
  if (around?.walls) { outerWalls(scene.panels, floor, around, level); scene.MATS.facade = scene.MATS.wall; }
  const elevation = floor.y / 1000, ids = new Map();
  // box: on a solid thing the pattern is laid on from the six sides, as its faces have no measure of their own
  function material(name, spec, box) {
    const key = box ? name+' box' : name;
    if (!ids.has(key)) {
      const base = scene.MATS[name] || {}, made = name.split(' #')[0], wall = WALL.exec(name), on = wall && floor.wallFinishes[+wall[1]];
      const own = /^rf(\d+)$/.exec(name), finish = (name === 'facade' && around.walls) || floor.finishes[name] || (own && floor.rooms[+own[1]].finish) || (on && !wall[2] && on.finish) || base.cloth || null;         // of the level, of the floor of one room, or of one wall
      // boards on the floor, but plain grain on the timber of furniture and doors. On a wall: paint, or the battens and reeds that stand out from it
      const kind = finish?.kind || (on ? (wall[2] ? (on.kind==='panels'?'plain':'grain') : on.kind==='paint'?'plaster':'plain')
        : LOOK[made] || (/^drape\d+$/.test(name) ? 'linen' : base.t==='wood'?'grain':base.t) || (name==='floor'?'wood':made));
      const m = spec || {color:finish?.color || base.c, kind, r:base.r, m:base.m, scale:finish?.scale, rotation:finish?.rotation, image:finish?.image};
      if (box) m.box = 1;
      ids.set(key, materials.push(m) - 1);
    }
    return ids.get(key);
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
  function geometry(geo,id,textured=false,up=1) {          // up: -1 when its place on the picture is measured upwards, as cloth is
    const {position:p,normal:n,uv} = geo.attributes;
    const index = geo.index?.array;
    for (let k=0;k<(index?.length??p.count);k++) {
      const i = index ? index[k] : k;
      vertex(id,p.getX(i),p.getY(i),p.getZ(i),n.getX(i),n.getY(i),n.getZ(i),
        textured && uv ? uv.getX(i) : undefined, textured && uv ? up*uv.getY(i) : undefined);
    }
  }
  const whole = [[0,0],[1,0],[1,1],[0,1]];
  function panel({o,u,v,cut=whole,bent},id) { // cut: the part that is left under a slope
    const normal = new T.Vector3(...u).cross(new T.Vector3(...v)).normalize().toArray();
    for (let k=2;k<cut.length;k++) for (const [a,b] of [cut[0],cut[k-1],cut[k]])
      vertex(id,...o.map((x,i)=>x+a*u[i]+b*v[i]),...(bent?bent[0].map((n,i)=>n+(bent[1][i]-n)*a):normal),...(bent?[bent[2]+a*Math.hypot(...u),-o[1]-b*v[1]]:[]));
  }
  const through = {frosted:'sheer',ribbed:'ribbed',tinted:'tinted'}, seen = name => (through[name] || name.startsWith('tint ')) && {color:scene.MATS[name].c,kind:through[name] || 'tint'};    // glass that is not clear
  // what has a finish of its own (things.js) is laid on along each board, so all the panels in it go together
  const covered = (geo,mat) => geometry(layCloth(T,geo,undefined,scene.MATS[mat].cloth.grain),material(mat),true,-1), boards = {};
  for (const p of scene.panels) if (scene.MATS[p.mat]?.cloth) (boards[p.mat] ||= []).push(p); else panel(p,material(p.mat,seen(p.mat)));
  for (const mat in boards) covered(panelShape(T,boards[mat]),mat);
  for (const p of scene.parts) if (scene.MATS[p.mat]?.cloth) covered(p.geo,p.mat); else geometry(p.geo,p.mat==='sheer'?material('sheer',{color:scene.MATS.sheer.c,kind:'sheer'}):material(p.mat,seen(p.mat)||undefined,true));
  for (const p of scene.lamps) panel(p,material('lamp',{color:'#fff1d9',kind:'lamp'}));
  for (const p of scene.glass) geometry(p.geo,material('glass',{color:'#edf8ff',kind:'glass'}));
  for (const {name,k,p,geo,matrix} of buildThings(T,floor,models)) {
    if (p.cloth) { geometry(geo.clone().applyMatrix4(matrix),material('model cloth '+p.cloth.kind+' '+p.c,{color:p.c,kind:p.cloth.kind,scale:p.cloth.scale}),true,-1); continue; }
    // its own pictures: the colour, the relief and how it shines. Without a picture, a part in a colour of the plan is made of what that colour names
    const look = !p.map && !p.bump && LOOK[p.dye];
    const id = material('model '+name+' '+k,{color:p.c,gain:p.gain,r:p.r,m:p.m,image:p.map,normal:p.bump,shine:p.rough,holes:p.holes,
      kind:p.diffuser?'lamp':p.clear?'glass':look||undefined,box:look?1:undefined,model:1,cloth:CLOTH.includes(p.dye)?1:undefined});
    geometry(geo.clone().applyMatrix4(matrix),id,true);
  }
  // Flat on the plan, or at a slope: plane is the height in mm at 0, 0 and the rise per metre along x and z.
  function sheet([outer,...holes],plane,dir,name,spec,bend) {
    const [h,sx,sz] = Array.isArray(plane) ? [plane[0]/1000,plane[1],plane[2]] : [plane,0,0];
    const normal = new T.Vector3(-sx,1,-sz).normalize().multiplyScalar(dir).toArray();
    const round = p => {                                 // a strip of a curved ceiling, with its picture along the curve
      const {slope:[a,b],flat:[u,v]} = build.round(bend,p.x,p.y);
      return [...new T.Vector3(-a,1,-b).normalize().multiplyScalar(dir).toArray(),u,v];
    };
    const id = material(name,spec);
    const ring = points => points.map(([x,z])=>new T.Vector2(x/1000,z/1000));
    const edge = ring(outer), cuts = holes.map(ring);
    const faces = T.ShapeUtils.triangulateShape(edge,cuts), points = edge.concat(...cuts);
    for (const face of faces) for (const i of face)
      vertex(id,points[i].x,h+sx*points[i].x+sz*points[i].y,points[i].y,...(bend ? round(points[i]) : normal));
  }
  for (const part of floor.floor) sheet(part,0,1,'floor');
  for (const part of floor.roof) sheet(part,floor.ceil/1000,-1,'ceil');
  // Rooms with their own ceiling, and the roof over them. Without these they would stand open to the sky.
  for (const {polys,plane,bend} of floor.tops||[]) for (const part of polys) sheet(part,plane,-1,'ceil',undefined,bend);
  const outside = {color:'#cfc8bc',kind:'plain'};
  for (const {polys,plane} of floor.caps||[]) for (const part of polys) sheet(part,plane,1,'outside',outside);
  for (const part of floor.slab?.over||[]) sheet(part,-floor.slab.drop/1000,-1,'outside',outside);
  for (const {mat,polys,up} of roomFloors(floor)) for (const part of polys) sheet(part,.002+up,1,mat);
  for (const l of [...scene.lights, ...cabinetLights(T, floor.items, models)]) lights.push({...l,p:[l.p[0],l.p[1]+elevation,l.p[2]]});
}
// What lies around the building, and the land beyond its plot as far as one can see
if (around) {
  const {parts, mats} = buildOutside(T, around, around.planting === 'realistic', 1500), ids = {}, green = {leaves:1, needles:1, fronds:1}, photos = {hedge:1, grass:1, paving:1, decking:1, gravel:1, flowerbed:1};      // the other grounds have their pattern from looks.py
  mats.outerwall = {...mats.outerwall, c:face};
  if (mats.seabed) mats.seabed.c = '#'+new T.Color(mats.seabed.c).lerp(new T.Color((around.shore || around.ground).color), .5).getHexString();      // the water here takes no colour from what lies deep
  const id = name => ids[name] ??= (() => { const d = mats[name], f = name === 'outerwall' && around.walls;
    if (d.t && f) delete d.t;
    if (d.glow) return materials.push({color:'#fff1d9', kind:'lamp'}) - 1;
    if (photos[d.t]) return materials.push({color:d.c, photo:d.t, kind:d.t === 'hedge' ? 'plain' : d.t, r:d.r, dim:d.lies && d.t !== 'hedge' ? .68 : 1}) - 1;      // dim: what lies flat gets the most sun, and is as much darker in the tour
    return materials.push(f ? {color:f.color, kind:f.kind, scale:f.scale, rotation:f.rotation, image:f.image}
      : {color:green[name] ? '#'+new T.Color(d.c).lerp(new T.Color('#b9cf8a'),.3).getHexString() : d.c, kind:/^water/.test(name) ? 'water' : name === 'outerwall' ? 'plaster' : d.t === 'planks' ? 'grain' : d.t || (green[name] ? 'leafy' : 'plain'), r:d.r, box:green[name]}) - 1; })();
  // Realistic plants have a colour in every corner. Here a material has one, so near shades go together. In real light leaves shade each other, so they are lighter than in the tour. photo: a picture of viewer/ground, which __init__.py adds
  const shades = new Map(), shade = (name, c) => { const near = c.map(v => Math.round(Math.sqrt(Math.max(0, v)) * 14)), key = name+near; if (!shades.has(key)) { const d = mats[name];
    shades.set(key, materials.push({color:'#ffffff', gain:near.map(v => (v / 14) ** 2 * (d.cut ? 1.6 : 1)), photo:d.t, kind:d.cut ? 'leaf' : 'plain', r:d.r, holes:d.cut}) - 1); } return shades.get(key); };
  const put = (n, p, u, v, i) => { if (offset === buffer.length) flush(); buffer.set([...p, ...n, u, v, i], offset); offset += 9; };
  for (const {mat, geo} of parts) { const {position:p, normal:n, uv, color:c} = geo.attributes, tint = mats[mat].tint, once = mats[mat].cut; let i = tint ? 0 : id(mat);
    for (let k=0;k<p.count;k++) { if (once && k%12 > 5) continue;                                                        // a leaf is there once: a renderer sees both its sides
      if (tint && k%3 === 0) i = shade(mat, [0,1,2].map(j => (c.array[k*3+j] + c.array[k*3+3+j] + c.array[k*3+6+j]) / 3));
      put([n.getX(k),n.getY(k),n.getZ(k)], [p.getX(k),p.getY(k),p.getZ(k)], uv.getX(k), -uv.getY(k), i); } }
  if (!around.sea) { const at = ([x,d]) => new T.Vector2(x/1000,d/1000), [a,b,c,d] = around.bounds, far = 1500e3, y = -around.drop/1000 - .01;
  if (around.shore) { const ring = shoreLand(around, far).ring.map(at), land = materials.push({color:'#93a878', kind:'land', r:.95}) - 1; for (const f of T.ShapeUtils.triangulateShape(ring,[])) for (const i of f) put([0,1,0], [ring[i].x,y,ring[i].y], ring[i].x, ring[i].y, land); }
  else { const edge = [[a-far,b-far],[c+far,b-far],[c+far,d+far],[a-far,d+far]].map(at), hole = around.plot.map(at), all = edge.concat(hole), land = materials.push({color:'#93a878', kind:'land', r:.95}) - 1;
  for (const f of T.ShapeUtils.triangulateShape(edge,[hole])) for (const i of f) put([0,1,0], [all[i].x,y,all[i].y], all[i].x, all[i].y, land); } }
}
flush();
fs.closeSync(out);
fs.writeFileSync('surfaces.json',JSON.stringify({materials,lights}));
