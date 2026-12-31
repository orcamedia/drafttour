// Moving door leaves for the walkthrough. scene.js still draws the open leaves used by the light bake.
function setupDoors(T, FL, scene, { M, posed, lit = m => m, baked = false, frame = '#1d1d1e', skin = null, pane = null }) {
const group = new T.Group(); scene.add(group);
const mats = {
  door: lit(new T.MeshStandardMaterial({ color: '#bd9d78', roughness: .55 })),
  steel: lit(new T.MeshStandardMaterial({ color: '#8a8c8e', roughness: .35, metalness: baked ? .36 : .6 })),
  black: lit(new T.MeshStandardMaterial({ color: '#1d1d1e', roughness: .5 })),
  frame: lit(new T.MeshStandardMaterial({ color: frame, roughness: .38, metalness: baked ? .125 : .25 })),          // black unless the palette gives frames a colour: then coated metal
  frosted: lit(new T.MeshStandardMaterial({ color: '#e8eeec', roughness: .6, transparent: true, opacity: .78, depthWrite: false })),
  tinted: lit(new T.MeshStandardMaterial({ color: '#39464a', roughness: .15, transparent: true, opacity: .55, depthWrite: false })),
  ribbed: lit(new T.MeshStandardMaterial({ color: '#cddbd6', roughness: .12, transparent: true, opacity: .62, depthWrite: false })),
  glass: pane || new T.MeshBasicMaterial({ color: 0xb9c5c0, transparent: true, opacity: .18, depthWrite: false })
};
// What a door is made of: wood or stone from a photo, a colour of its own, or the door colour of the plan
const madeOf = (d, usual) => { const c = d.paint || usual; return d.cloth ? skin(d.cloth) : c ? mats['door ' + c] ||= lit(new T.MeshStandardMaterial({ color: c, roughness: .55 })) : mats.door; };
// The wooden parts of a leaf. Two leaves side by side do not show the same piece of the photo
const dress = (g, d, leaf, usual) => { const own = madeOf(d, usual); for (const m of g.children) if (m.material === mats.door) { m.material = own;
  if (d.cloth) { const { light } = m.geometry.attributes, geo = layCloth(T, m.geometry, undefined, d.cloth.grain, [M(leaf.h[0]) * .37, 0, M(leaf.h[1]) * .61]); if (light) geo.setAttribute('light', new T.BufferAttribute(new Uint8Array(geo.attributes.position.count * 3).fill(150), 3, true)); m.geometry = geo; } } return g; };
const box = (mat, w, h, l) => { const m = new T.Mesh(new T.BoxGeometry(w, h, l), mats[mat]); m.castShadow = m.receiveShadow = !mats[mat].transparent && !mats[mat].transmission; if (!m.castShadow) m.renderOrder = 3;
  if (mat !== 'glass' && baked) m.geometry.setAttribute('light', new T.BufferAttribute(new Uint8Array(m.geometry.attributes.position.count * 3).fill(150), 3, true)); return m; };
const carved = (g, d, W, DH) => { if (!d.relief) return; const f = M(d.frame), len = M(d.v ? d.hole[3] - d.hole[1] : d.hole[2] - d.hole[0]), arch = d.arch && !d.slide && { shape: d.arch.shape, rise: d.arch.rise - d.frame };
  for (const geo of buildScene.relief(T, d.relief, W, DH - (arch ? f : .05), arch, len - 2 * f)) { if (baked) geo.setAttribute('light', new T.BufferAttribute(new Uint8Array(geo.attributes.position.count * 3).fill(150), 3, true)); const m = new T.Mesh(geo, mats.door); m.castShadow = m.receiveShadow = true; g.add(m); }
  if (d.relief !== 'panels' && d.relief !== 'arch') { let deep = 0; for (const m of g.children) m.geometry.attributes.position.array.forEach((v, i) => { if (i % 3 === 2) deep = Math.max(deep, Math.abs(v) - .02); }); for (const m of g.children) m.userData = { ...m.userData, deep, low: d.arch || d.relief === 'shaker' ? .91 : d.relief === 'barn' ? .84 : .76 }; } };
// One light for a whole side would hide what is carved: what lies deeper is darker, and so is what faces down
const shade = ({ deep, low }, z, up) => Math.min(1.12, (deep ? low + (1 - low) * Math.min(1, Math.max(0, Math.abs(z) - .02) / deep) : 1) * (1 + .3 * up));
const leafMesh = (leaf, DH, lift, look = 'glass', d) => {
  const g = new T.Group(), W = M(leaf.w), thick = .04;
  if (d.arch && !d.slide) { // under a curve
    const f = M(d.frame), len = M(d.v ? d.hole[3] - d.hole[1] : d.hole[2] - d.hole[0]);
    for (const { mat, geo } of buildScene.archLeaf(T, { shape: d.arch.shape, rise: d.arch.rise - d.frame }, W, len - 2 * f, DH - f, leaf.glass)) { const m = box(mat === 'glass' ? look : mat, 1, 1, 1); if (m.geometry.attributes.light) geo.setAttribute('light', new T.BufferAttribute(new Uint8Array(geo.attributes.position.count * 3).fill(150), 3, true)); m.geometry.dispose(); m.geometry = geo; g.add(m); }
    carved(g, d, W, DH); const handle = box('frame', .025, .45, .1); handle.position.set(W - .08, 1.02, .05); if (!d.parts?.handle) g.add(handle); g.userData.leaf = leaf; return g;
  }
  if (leaf.glass) {
    const wide = (d?.trim?.w || 45) / 1000, half = wide / 2, trim = d?.trim?.c ? 'trim ' + d.trim.c : 'frame'; if (d?.trim?.c) mats[trim] ||= lit(new T.MeshStandardMaterial({ color: d.trim.c, roughness: .45 }));
    const pane = box(look, W - .02, DH - .12, .016); if (look === 'ribbed') { const geo = buildScene.ribs(T, W - .02, DH - .12), n = geo.attributes.position.count; if (pane.geometry.attributes.light) geo.setAttribute('light', new T.BufferAttribute(new Uint8Array(n * 3).fill(150), 3, true)); pane.geometry.dispose(); pane.geometry = geo; } pane.position.set(W / 2, DH / 2, 0); g.add(pane);
    for (const [x, y, w, h] of [[W / 2, .04, W, .08], [W / 2, DH - .08, W, .06], [half, DH / 2, wide, DH - .16], [W - half, DH / 2, wide, DH - .16]]) {
      const b = box(trim, w, h, .04); b.position.set(x, y, 0); g.add(b);
    }
    const handle = box(trim, .025, .6, .08); handle.position.set(W - .08, 1.05, .05); if (!d?.parts?.handle) g.add(handle);
  } else {
    const p = box(lift ? 'steel' : 'door', W, DH - .06, thick); p.position.set(W / 2, (DH - .06) / 2 + .01, 0); g.add(p);
    if (lift) { g.userData.leaf = leaf; return g; }
    carved(g, d, W, DH);
    const handle = box('frame', .02, .3, .12); handle.position.set(W - .075, 1.05, .05); if (!d.parts?.handle) g.add(handle);
  }
  g.userData.leaf = leaf; return g;
};
const extras = (g, leaf, d, DH) => { if (!d.parts) return g; const more = d.parts, wide = (d.trim?.w || 45) / 1000;
  for (const { mat, geo } of buildScene.doorParts(T, more, leaf, DH, { slide: d.slide, arch: d.arch, frame: d.frame, wide })) { const key = mat === 'frame' ? d.trim?.c ? 'trim ' + d.trim.c : 'frame' : 'handle ' + mat, q = mat !== 'frame' && buildScene.metal(mat);
    if (d.trim?.c) mats['trim ' + d.trim.c] ||= lit(new T.MeshStandardMaterial({ color: d.trim.c, roughness: .45 })); if (q) mats[key] ||= lit(new T.MeshStandardMaterial({ color: q.c, roughness: q.r, metalness: baked ? q.m / 2 : q.m }));
    if (baked) geo.setAttribute('light', new T.BufferAttribute(new Uint8Array(geo.attributes.position.count * 3).fill(150), 3, true)); const m = new T.Mesh(geo, mats[key]); m.userData.deep = 0; m.castShadow = m.receiveShadow = true; g.add(m); }
  return g; };
const doors = [];
for (const f of FL) for (const d of f.P.doors) {
  if (!d.leaves.length) continue; // a passage
  const DH = M(d.height || f.P.doorH), item = { f, d, t: 1, to: 1, leaves: d.leaves.map(leaf => { const m = dress(extras(leafMesh(leaf, DH, d.lift !== undefined, d.look, d), leaf, d, DH), d, leaf, (f.P.palette || {}).door); m.userData.door = null; group.add(m); return m; }) };
  item.leaves.forEach(m => m.userData.door = item); doors.push(item);
}
const put = (item, leaf, mesh, origin, dir) => {
  const [x, d] = posed(item.d.pose, origin), [dx, dd] = posed(item.d.pose, [origin[0] + dir[0], origin[1] + dir[1]]);
  // Keep the collision segment in the same plan coordinates as the rendered leaf.
  mesh.userData.segment = [[x, d], [x + (dx - x) * leaf.w, d + (dd - d) * leaf.w]];
  mesh.position.set(M(x), item.f.y + M(item.d.base || 0), M(d)); mesh.rotation.y = Math.atan2(-(dd - d), dx - x);
};
const swing = (leaf, t) => { const a = t * Math.PI / 2, c = Math.cos(a), s = Math.sin(a); return [leaf.shut[0] * c + leaf.open[0] * s, leaf.shut[1] * c + leaf.open[1] * s]; };
const place = item => {
  const DH = M(item.f.P.doorH);
  moveLeaves(item, DH); item.glow?.();
};
const moveLeaves = (item, DH) => {
  const { d, t } = item;
  d.leaves.forEach((leaf, i) => {
    const mesh = item.leaves[i];
    if (d.slide) {
      const rest = leaf.rest || leaf.h, h = [rest[0] + (leaf.h[0] - rest[0]) * (leaf.stay ? 0 : t), rest[1] + (leaf.h[1] - rest[1]) * (leaf.stay ? 0 : t)];
      put(item, leaf, mesh, h, leaf.open); return;
    }
    if (d.fold) {
      const first = d.leaves[i - leaf.pair], hinge = first.h, n = first.shut, wide = first.w, s = first.open;
      const a1 = t * Math.PI / 2, a2 = t * Math.PI;
      const dir1 = [n[0] * Math.cos(a1) + s[0] * Math.sin(a1), n[1] * Math.cos(a1) + s[1] * Math.sin(a1)];
      if (!leaf.pair) { put(item, leaf, mesh, hinge, dir1); return; }
      const joint = [hinge[0] + dir1[0] * wide, hinge[1] + dir1[1] * wide];
      const dir2 = [n[0] * Math.cos(a1 - a2) + s[0] * Math.sin(a1 - a2), n[1] * Math.cos(a1 - a2) + s[1] * Math.sin(a1 - a2)];
      put(item, leaf, mesh, joint, dir2); return;
    }
    put(item, leaf, mesh, leaf.h, swing(leaf, t));
  });
};
// A visitor has a 190 mm radius. Include the 20 mm half-thickness of the leaf.
const clearance = 210;
function distance([x, z], [[a, b], [c, d]]) {
  const u = c - a, v = d - b;
  const t = Math.max(0, Math.min(1, ((x - a) * u + (z - b) * v) / (u * u + v * v || 1)));
  return Math.hypot(x - a - u * t, z - b - v * t);
}
const touches = (p, segments) => segments.some(s => distance(p, s) < clearance);
const segments = item => item.leaves.map(m => m.userData.segment);
for (const item of doors) {
  item.t = 0; place(item); item.closed = segments(item);
  item.t = 1; place(item); item.parked = segments(item);
}
// With baked light nothing else lights a moving leaf, so each side takes the light its door frame has on that side.
function light() {
  for (const { f, d, leaves } of doors) {
    const ends = d.leaves.map(l => posed(d.pose, l.rest || l.h)), far = p => Math.min(...ends.map(([x, z]) => Math.hypot(p[0] - M(x), p[1] - M(z))));
    const [[x, z], [u, v]] = [[0, 0], d.v ? [0, 1] : [1, 0]].map(p => posed(d.pose, p)), n = [z - v, u - x], sides = [[0, 0, 0, 0], [0, 0, 0, 0]];
    for (const { geo, mat, leaf, at } of f.SC.parts) {
      if (leaf || !['door', 'black', 'frame', 'steel'].includes(mat.split(' ')[0])) continue;
      const p = geo.attributes.position, q = geo.attributes.normal;
      if (far([p.getX(0), p.getZ(0)]) > 1.2) continue;
      for (let i = 0; i < p.count; i++) {
        const way = q.getX(i) * n[0] + q.getZ(i) * n[1], c = [0, 1, 2].map(k => f.VL[(at + i) * 3 + k]);
        if (Math.abs(way) < .7 || far([p.getX(i), p.getZ(i)]) > .3 || c[0] + c[1] + c[2] < 30) continue; // corners inside the wall are black
        const s = sides[way > 0 ? 0 : 1]; s[3]++; c.forEach((a, k) => s[k] += a);
      }
    }
    if (!sides[0][3] && !sides[1][3]) continue;
    if (d.lift !== undefined) { const sum = s => s[3] ? (s[0] + s[1] + s[2]) / s[3] : 0; sides[sum(sides[0]) > sum(sides[1]) ? 1 : 0] = [0, 0, 0, 0]; } // the cabin covers the frame on its side
    const [front, back] = sides.map((s, i) => { const q = s[3] ? s : sides[1 - i]; return q.slice(0, 3).map(a => a / q[3]); });
    leaves.forEach((m, i) => { const a = d.leaves[i], way = d.slide ? a.open : a.shut, same = (d.v ? way[1] : way[0]) > 0; // the leaf's own front is to the left of the way it points
      for (const b of m.children) { const g = b.geometry, L = g.attributes.light, own = b.userData; if (!L) continue; for (let k = 0; k < L.count; k++) { const w = g.attributes.normal.getZ(k) * (same ? 1 : -1), c = w > .5 ? front : w < -.5 ? back : front.map((v, j) => (v + back[j]) / 2); const f = own.deep === undefined ? 1 : shade(own, g.attributes.position.getZ(k), g.attributes.normal.getY(k)); L.setXYZ(k, ...c.map(v => Math.min(1, v * f / 255))); } L.needsUpdate = true; } });
  }
}
// The plan can have doors stand open from the start. Lift doors still wait for the lift.
const first = item => item.f.P.doorsOpen && item.d.lift === undefined ? 1 : 0;
// The lamps of the garden shine on the doors in the outer walls, closed or on their way. glow: from sideGlow. list: gets the materials that shine at night
function catchLamps(glow, list) {
  const own = new Map();
  for (const item of doors) {
    if (!item.d.hole || !item.f.open?.length) continue;
    const middle = posed(item.d.pose, [(item.d.hole[0] + item.d.hole[2]) / 2, (item.d.hole[1] + item.d.hole[3]) / 2]);
    if (!item.f.open.some(q => inOpening(q, ...middle) !== null)) continue;
    const t = item.t, parts = []; item.t = 0; place(item);
    for (const leaf of item.leaves) { leaf.updateMatrix(); for (const m of leaf.children) {
      if (!m.material.isMeshStandardMaterial || m.material.transparent || m.material.transmission) continue; m.updateMatrix();
      const at = new T.Matrix4().multiplyMatrices(leaf.matrix, m.matrix); if (!glow.reach(m.geometry, at)) continue;
      if (!own.has(m.material)) { const s = m.material.clone(); s.lightMap = glow.map; s.lightMapIntensity = 0; own.set(m.material, s); list.push(s); }
      m.material = own.get(m.material); m.geometry = glow.finer(m.geometry, at); parts.push([leaf, m, at]);
    } }
    if (parts.length) item.glow = () => { for (const [leaf, m, at] of parts) { leaf.updateMatrix(); glow.lay(m.geometry, at.multiplyMatrices(leaf.matrix, m.matrix)); } };
    item.t = t; place(item);
  }
}
let walking = false;
function shown() {
  for (const item of doors) for (const m of item.leaves) m.visible = walking && item.f.g.base.visible;
}
function show(walk) {
  group.visible = walk;
  if (walk !== walking) {
    walking = walk;
    for (const item of doors) {
      item.t = item.to = walk ? first(item) : 1;
      place(item);
    }
  }
  shown();
}
function step(dt, floor, visitor) {
  let moving = false;
  for (const item of doors) {
    if (item.t === item.to) continue;
    const before = item.t;
    const delta = dt / .45;
    item.t = item.to ? Math.min(1, before + delta) : Math.max(0, before - delta);
    place(item);
    // Reopen if a visitor is in the closing arc.
    if (!item.to && item.f === floor && visitor && touches(visitor, segments(item))) {
      item.t = before; item.to = 1; place(item);
    }
    moving = true;
  }
  return moving;
}
function walkable(x, z, floor, from) {
  return !doors.some(item => item.f === floor && item.leaves.some(m => {
    const line = m.userData.segment, gap = distance([x, z], line);
    // A leaf may have swung towards the visitor. Always allow backing away.
    return gap < clearance && (!from || gap <= distance(from, line));
  }));
}
function clearPath(floor, a, b) {
  const n = Math.max(1, Math.ceil(Math.hypot(b[0]-a[0], b[1]-a[1])/40));
  for (let i = 1; i <= n; i++) {
    if (!walkable(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n, floor)) return false;
  }
  return true;
}
// Plan around fully open leaves without reserving their parking space during free walking.
function routeFloor(floor) {
  if (floor.doorGrid) return floor.doorGrid;
  const { nx, ny, cell, x0 = 0, y0 = 0 } = floor.P.grid, free = floor.free.slice();
  const parked = doors.filter(item => item.f === floor).flatMap(item => item.parked);
  for (const line of parked) {
    const [[x, z], [u, v]] = line;
    const lo = a => Math.max(0, Math.floor((a-clearance)/cell));
    for (let j = lo(Math.min(z,v)-y0); j < ny && j*cell+y0 <= Math.max(z,v)+clearance; j++)
      for (let i = lo(Math.min(x,u)-x0); i < nx && i*cell+x0 <= Math.max(x,u)+clearance; i++)
        if (distance([(i+.5)*cell+x0,(j+.5)*cell+y0],line) < clearance) free[j*nx+i] = 0;
  }
  return floor.doorGrid = { free, P:floor.P };
}
// Test the upcoming part of the segment, including routes with no waypoint in the doorway.
function advance(floor, from, to) {
  const length = Math.hypot(to[0]-from[0], to[1]-from[1]);
  if (!length) return true;
  const p = d => from.map((v,i) => v + (to[i]-v)*d/length);
  let ready = true;
  for (const item of doors) {
    if (item.f !== floor || item.t === 1 && item.to === 1) continue;
    const current = segments(item), end = Math.min(1200,length);
    for (let d = 0; d < end+80; d += 80) {
      const next = p(Math.min(d,end));
      if (touches(next,item.closed) || touches(next,current)) {
        item.to = 1;
        ready = false;
        break;
      }
    }
  }
  return ready;
}
function pick(ray, floor) {
  if (!walking || !floor.g.base.visible) return null;
  const leaves = doors.filter(item => item.f === floor).flatMap(item => item.leaves.filter(m => m.visible));
  const hit = ray.intersectObjects(leaves, true)[0];
  if (!hit) return null;
  // Only the active level accepts input. Visible geometry on any level can occlude it.
  for (const f of FL) for (const g of Object.values(f.g)) {
    if (!g.visible) continue;
    const front = ray.intersectObjects(g.children.filter(m => m.visible && m.material?.visible && !m.material.transparent && !m.material.transmission), false)[0];
    if (front && front.distance < hit.distance) return null;
  }
  return { item:hit.object.parent.userData.door, point:hit.point };
}
function toggle(item) { item.to = item.to ? 0 : 1; }
function tap(cx, cy, cam, canvas, floor) {
  const b = canvas.getBoundingClientRect(), ray = new T.Raycaster();
  ray.setFromCamera({ x:(cx-b.left)/b.width*2-1, y:1-(cy-b.top)/b.height*2 },cam);
  const hit = pick(ray,floor);
  if (!hit) return false;
  toggle(hit.item);
  return true;
}
// For the keyboard: the door looked at, or else the nearest one ahead. The doors of a lift wait for the lift.
function reach(cam, floor, visitor, yaw) {
  const near = item => Math.min(...item.closed.map(s => distance(visitor, s))) < 1600;
  const ray = new T.Raycaster(); ray.setFromCamera({ x:0, y:0 }, cam);
  let item = pick(ray, floor)?.item;
  if (!item || item.d.lift !== undefined || !near(item)) {
    const ahead = doors.filter(q => q.f === floor && q.d.lift === undefined && near(q)).map(q => {
      const ends = q.closed.flat(), [x, z] = [0, 1].map(k => ends.reduce((n, p) => n + p[k], 0) / ends.length - visitor[k]), far = Math.hypot(x, z);
      return { q, far, way: (-Math.sin(yaw) * x - Math.cos(yaw) * z) / (far || 1) };
    }).filter(q => q.way > .5).sort((a, b) => a.far - b.far);
    item = ahead[0]?.q;
  }
  if (!item) return false;
  toggle(item);
  return true;
}
show(false);
const ofLift = (f, id) => doors.filter(item => item.f === f && item.d.lift === id);
return { doors, light, catchLamps, ofLift, show, shown, step, walkable, clearPath, routeFloor, advance, pick, toggle, tap, reach };
}
