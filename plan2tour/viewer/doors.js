// Moving door leaves for the walkthrough. scene.js still draws the open leaves used by the light bake.
function setupDoors(T, FL, scene, { M, posed }) {
const group = new T.Group(); scene.add(group);
const mats = {
  door: new T.MeshStandardMaterial({ color: '#bd9d78', roughness: .55 }),
  black: new T.MeshStandardMaterial({ color: '#1d1d1e', roughness: .5 }),
  glass: new T.MeshBasicMaterial({ color: 0xb9c5c0, transparent: true, opacity: .18, depthWrite: false })
};
const box = (mat, w, h, l) => { const m = new T.Mesh(new T.BoxGeometry(w, h, l), mats[mat]); m.castShadow = m.receiveShadow = mat !== 'glass'; if (mat === 'glass') m.renderOrder = 3; return m; };
const leafMesh = (leaf, DH) => {
  const g = new T.Group(), W = M(leaf.w), thick = .04;
  if (leaf.glass) {
    const pane = box('glass', W - .02, DH - .12, .016); pane.position.set(W / 2, DH / 2, 0); g.add(pane);
    for (const [x, y, w, h] of [[W / 2, .04, W, .08], [W / 2, DH - .08, W, .06], [.022, DH / 2, .045, DH - .16], [W - .022, DH / 2, .045, DH - .16]]) {
      const b = box('black', w, h, .04); b.position.set(x, y, 0); g.add(b);
    }
    const handle = box('black', .025, .6, .08); handle.position.set(W - .08, 1.05, .05); g.add(handle);
  } else {
    const p = box('door', W, DH - .06, thick); p.position.set(W / 2, (DH - .06) / 2 + .01, 0); g.add(p);
    const handle = box('black', .02, .3, .12); handle.position.set(W - .075, 1.05, .05); g.add(handle);
  }
  g.userData.leaf = leaf; return g;
};
const doors = [];
for (const f of FL) for (const d of f.P.doors) {
  const DH = M(f.P.doorH), item = { f, d, t: 1, to: 1, leaves: d.leaves.map(leaf => { const m = leafMesh(leaf, DH); m.userData.door = null; group.add(m); return m; }) };
  item.leaves.forEach(m => m.userData.door = item); doors.push(item);
}
const put = (item, leaf, mesh, origin, dir) => {
  const [x, d] = posed(item.d.pose, origin), [dx, dd] = posed(item.d.pose, [origin[0] + dir[0], origin[1] + dir[1]]);
  mesh.position.set(M(x), item.f.y, M(d)); mesh.rotation.y = Math.atan2(-(dd - d), dx - x);
};
const swing = (leaf, t) => { const a = t * Math.PI / 2, c = Math.cos(a), s = Math.sin(a); return [leaf.shut[0] * c + leaf.open[0] * s, leaf.shut[1] * c + leaf.open[1] * s]; };
const place = item => {
  const { d, t } = item, DH = M(item.f.P.doorH);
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
let walking = false;
const shown = walk => { for (const item of doors) for (const m of item.leaves) m.visible = walk && item.f.g.base.visible; };
const show = walk => { group.visible = walk; if (walk !== walking) { walking = walk; for (const item of doors) { item.t = item.to = walk ? 0 : 1; } } for (const item of doors) place(item); shown(walk); };
const step = dt => { let moving = false; for (const item of doors) { if (Math.abs(item.t - item.to) < .001) { item.t = item.to; continue; } item.t += Math.sign(item.to - item.t) * Math.min(Math.abs(item.to - item.t), dt / .45); place(item); moving = true; } if (moving) shown(walking); return moving; };
const inDoor = (item, x, d, grow = 80) => {
  const hole = item.d.hole, p = item.d.pose ? (() => { const t = -item.d.pose[2] * Math.PI / 180, c = Math.cos(t), s = Math.sin(t), dx = x - item.d.pose[0], dd = d - item.d.pose[1]; return [dx * c - dd * s, dx * s + dd * c]; })() : [x, d];
  return p[0] > hole[0] - grow && p[0] < hole[2] + grow && p[1] > hole[1] - grow && p[1] < hole[3] + grow;
};
const walkable = (x, d, f) => !doors.some(item => item.f === f && item.t < .82 && inDoor(item, x, d, 40));
const openNear = (f, x, d, path) => { for (const item of doors) if (item.f === f && (inDoor(item, x, d, 700) || path && path.some(p => inDoor(item, p[0], p[1], 400)))) item.to = 1; };
const ready = item => item.t > .82;
const blocked = (f, x, d) => doors.find(item => item.f === f && item.t < .82 && inDoor(item, x, d, 220));
const tap = (cx, cy, cam, W, H, canvas) => {
  const b = canvas.getBoundingClientRect(), ray = new T.Raycaster(); ray.setFromCamera({ x: (cx - b.left) / W * 2 - 1, y: 1 - (cy - b.top) / H * 2 }, cam);
  const hit = ray.intersectObjects(group.children, true)[0]; if (!hit) return false;
  let o = hit.object; while (o && !o.userData.door) o = o.parent; if (!o) return false;
  o.userData.door.to = o.userData.door.to > .5 ? 0 : 1; return true;
};
for (const item of doors) place(item); show(false);
return { doors, show, step, walkable, openNear, ready, blocked, tap, placeAll: () => doors.forEach(place) };
}
