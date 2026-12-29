// Virtual reality for headsets such as Meta Quest, through the browser (WebXR). app.js hands over what is needed.
// Point and release the trigger to move. Left stick walks, right stick turns. A or X, or pointing up, opens the room list.
function setupVR({ T, rend, scene, cam, rooms, doors, floor, ground: under = () => 0, setFloor, showFloors, stairs, lifts = [], stepAt, ok, near, me, face, tour, accent, walls, adapt, begin, finish, sizes, button, say }) {
const M = v => v / 1000, v3 = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z), UP = v3(0, 1, 0);
const supported = navigator.xr?.isSessionSupported ? navigator.xr.isSessionSupported('immersive-vr').catch(() => false) : Promise.resolve(false);
const headset = /OculusBrowser|Quest|PicoBrowser/.test(navigator.userAgent);
supported.then(yes => { button.hidden = !yes && !headset; button.onclick = yes ? start : () => say(SPEECH.say('This address does not allow VR. Open the tour from its own https:// web address in the headset browser.')); });

// things that exist only in VR: the visitor's platform, the pointer, the landing spot and the room list
const rig = new T.Group(), flat = (c, o = {}) => new T.MeshBasicMaterial({ color: c, toneMapped: false, ...o }), on = flat(accent), off = flat('#8a8580');
const hands = [0, 1].map(i => { const h = rend.xr.getController(i), g = rend.xr.getControllerGrip(i), b = new T.Mesh(new T.CylinderGeometry(.014, .018, .11, 12), flat('#2b2a28')); b.rotation.x = Math.PI / 2; g.add(b); rig.add(h, g);
  h.addEventListener('connected', e => {
    h.src = e.data;
    if (!hands[active]?.src) active = i;
  });
  h.addEventListener('disconnected', () => {
    if (h.src) delete was[h.src.handedness];
    turned = false;
    h.src = null;
    if (active === i) { held = false; active = 1 - i; }
  });
  h.addEventListener('selectstart', () => {
    if (!fresh && !held && h.visible && h.src && rend.xr.getSession()?.visibilityState === 'visible') { active = i; held = true; }
  });
  h.addEventListener('selectend', () => {
    if (active !== i || !held) return;
    held = false;
    if (h.visible && rend.xr.getSession()?.visibilityState === 'visible') choose();
  });
  return h;
});
const DOTS = 28, dots = new T.InstancedMesh(new T.SphereGeometry(.008, 8, 6), on, DOTS), spot = new T.Mesh(new T.RingGeometry(.16, .22, 40), on); spot.rotation.x = -Math.PI / 2; dots.frustumCulled = false;
const perPage = 8, pages = Math.ceil(rooms.length / perPage);
let page = 0, buttons = [], teleportOnly = matchMedia('(prefers-reduced-motion: reduce)').matches;
const PW = 1.3, rows = Math.ceil(Math.min(rooms.length, perPage) / 2) + (pages > 1 ? 3 : 2), RH = Math.max(72, Math.min(124, 1100 / rows)), PX = 1040, PY = 250 + rows * RH + 120, cv = document.createElement('canvas'); cv.width = PX; cv.height = PY;
const tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 8;
const panel = new T.Mesh(new T.PlaneGeometry(PW, PW * PY / PX), new T.MeshBasicMaterial({ map: tex, toneMapped: false, depthTest: false, transparent: true })); panel.renderOrder = 20; dots.renderOrder = spot.renderOrder = 21; on.depthTest = false;
const extra = new T.Group(); extra.add(rig, dots, spot, panel);
let active = 1, held = false, aim = null, hover = -1, last = 0, fresh = true, turned = false, stop = -1, lift = 0, was = {};

const draw = () => { const g = cv.getContext('2d'), here = rooms.find(r => r.name === sizes.here(me.x, me.d)), F = '"Instrument Sans",Arial,sans-serif'; g.clearRect(0, 0, PX, PY); g.fillStyle = '#fffdf9'; g.beginPath(); g.roundRect(0, 0, PX, PY, 36); g.fill(); g.textBaseline = 'middle'; g.textAlign = 'left';
  g.fillStyle = '#211e1a'; g.font = `700 60px ${F}`; g.fillText(here ? SPEECH.name(here.name) : SPEECH.say('Doorway'), 48, 80, PX - 96); g.fillStyle = accent; g.font = `600 36px ${F}`; g.fillText(here ? sizes.text(here) : '', 48, 152, PX - 96);
  buttons = rooms.slice(page * perPage, (page + 1) * perPage).map(room => ({
    text: SPEECH.name(room.name), select: () => go(room)
  }));
  if (pages > 1) {
    const flip = delta => { page = (page + delta + pages) % pages; draw(); };
    buttons.push({ text: SPEECH.say('Previous'), select: () => flip(-1) },
      { text: SPEECH.say('Next') + ' · ' + (page + 1) + '/' + pages, select: () => flip(1) });
  }
  buttons.push(
    { text: SPEECH.say(teleportOnly ? 'Teleport only' : 'Stick walking on'), select: () => { teleportOnly = !teleportOnly; draw(); } },
    { text: SPEECH.say('Face room'), select: () => {
      track();
      const target = rooms.find(r => r.name === sizes.here(me.x, me.d));
      place(me.x, me.d, target ? face(...target.look) : 0);
      show(false);
    } },
    { text: SPEECH.say('Resume'), select: () => show(false) },
    { text: SPEECH.say('Leave VR'), select: () => rend.xr.getSession().end() }
  );
  buttons.forEach((b, i) => {
    const x = 40 + i % 2 * (PX - 80) / 2, y = 210 + (i >> 1) * RH;
    const w = (PX - 80) / 2 - 12, h = RH - 14, hot = i === hover, end = i === buttons.length - 1;
    b.contains = (u, v) => u >= x && u <= x + w && v >= y && v <= y + h;
    g.fillStyle = hot ? accent : end ? '#211e1a' : '#efe9df';
    g.beginPath(); g.roundRect(x, y, w, h, 18); g.fill();
    g.fillStyle = hot || end ? '#fff' : '#211e1a';
    g.font = '600 ' + Math.round(RH * .34) + 'px ' + F;
    g.fillText(b.text, x + 28, y + h / 2, w - 56);
  });
  g.fillStyle = '#6f675d'; g.font = '400 30px ' + F;
  g.fillText(SPEECH.say('Trigger or pinch to choose, open doors, teleport or take a lift. Right stick turns 30°.'), 48, PY - 92, PX - 96);
  g.fillText(SPEECH.say('A or X opens this menu. B or Y visits the next room.'), 48, PY - 48, PX - 96);
  tex.needsUpdate = true;
};
const head = () => { const p = cam.getWorldPosition(v3()), f = cam.getWorldDirection(v3()); return { p, yaw: Math.atan2(-f.x, -f.z) }; };
const track = () => { const { p } = head(); me.x = p.x * 1000; me.d = p.z * 1000; };
// put the visitor's head above a point of the plan, wherever they stand in their real room
const place = (x, d, yaw) => { const h = head(); if (yaw !== undefined) rig.rotation.y += yaw - h.yaw; rig.updateMatrixWorld(true); cam.updateMatrixWorld(true); const q = head().p; rig.position.x += M(x) - q.x; rig.position.z += M(d) - q.z; rig.position.y = lift + floor().y + under(x, d); rig.updateMatrixWorld(true); me.x = x; me.d = d; };
const go = r => { setFloor(r.f.i); const [x, d] = near(...r.spot); me.x = x; me.d = d; place(x, d, face(...r.look)); show(false); };
const show = yes => { panel.visible = yes; if (!yes) return; const { p, yaw } = head(); panel.position.set(p.x - Math.sin(yaw) * 1.15, Math.max(floor().y + 1.1, p.y - .12), p.z - Math.cos(yaw) * 1.15); panel.rotation.y = yaw; panel.updateMatrixWorld(true); hover = -1; draw(); };
const crosses = (a, b, c, d) => { const o = (p, q, r) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])); return o(a, b, c) !== o(a, b, d) && o(c, d, a) !== o(c, d, b); };
const open = (a, b) => doors.clearPath(floor(), a, b) && !walls().some(([c, d]) => crosses(a, b, c, d)); // no moving through walls or glass

// pointing at stairs takes the visitor to their other end: gliding up steps makes many people sick
const onStairs = (p, Y) => stairs.find(q => { const own = floor(); if (q.lo !== own && q.hi !== own) return false; const h = stepAt(q, p.x * 1000, p.z * 1000); return h !== null && p.y < Y + (q.hi === own ? 0 : M(h)) + .05; });
const climb = ({ q, up }) => { const [a, b] = up ? q.head : q.foot, p = up ? q.line.at(-1) : q.line[0]; setFloor((up ? q.hi : q.lo).i); const [x, d] = near(a, b); place(x, d, Math.atan2(-(a - p[0]), -(b - p[1]))); };
// pointing into a lift takes the visitor to its next floor: up one by one, and from the top down to the lowest
const onLift = (x, d) => lifts.find(l => l.floors.includes(floor()) && x > l.inner[0] && x < l.inner[2] && d > l.inner[1] && d < l.inner[3]);
const ride = l => { setFloor(l.floors[(l.floors.indexOf(floor()) + 1) % l.floors.length].i); const [x, d] = near(...floor().P.lifts.find(q => q.id === l.id).front); place(x, d, Math.atan2(-(x - l.inside[0]), -(d - l.inside[1]))); };
// where the pointer lands: the list, a free bit of floor, nowhere, or up at the ceiling
const point = (h, selecting = false) => { const o = h.getWorldPosition(v3()), dir = v3(0, 0, -1).transformDirection(h.matrixWorld);
  if (panel.visible) { const ray = new T.Raycaster(o, dir), hit = ray.intersectObject(panel)[0]; if (hit) { const x = hit.uv.x * PX, y = (1 - hit.uv.y) * PY, i = buttons.findIndex(b => b.contains(x, y)); return { kind: 'list', i, path: [...Array(DOTS)].map((_, k) => o.clone().lerp(hit.point, k / (DOTS - 1))) }; } }
  if (!panel.visible && (held || selecting)) {
    const hit = doors.pick(new T.Raycaster(o,dir),floor());
    if (hit) return { kind:'door', item:hit.item, good:true,
      path:Array.from({length:DOTS}, (_,i)=>o.clone().lerp(hit.point,i/(DOTS-1))) };
  }
  if (dir.y > .6) return { kind: 'up', path: [] };
  const path = [], Y = floor().y + under(me.x, me.d); let p = o.clone(), v = dir.clone().multiplyScalar(6.5), q = null; for (let k = 0; k < 90 && p.y > Y && !(q = onStairs(p, Y)); k++) { path.push(p.clone()); v.y -= 9.8 * .02; p = p.clone().addScaledVector(v, .02); }
  q ||= onStairs(p, Y); const bend = () => [...Array(DOTS)].map((_, k) => (path[Math.floor(k * (path.length - 1) / (DOTS - 1))] || p)); if (q) { const up = q.lo === floor(), [x, d] = up ? q.foot : q.head; return { kind: 'stairs', good: Math.hypot(x - me.x, d - me.d) < 4500 && open([me.x, me.d], [x, d]), q, up, x: p.x * 1000, d: p.z * 1000, y: p.y, path: bend() }; }
  const l = onLift(p.x * 1000, p.z * 1000); if (l) return { kind: 'lift', l, good: Math.hypot(l.inside[0] - me.x, l.inside[1] - me.d) < 4500 && open([me.x, me.d], l.inside), x: l.inside[0], d: l.inside[1], path: bend() };
  const x = p.x * 1000, d = p.z * 1000, good = p.y <= Y && ok(x, d) && open([me.x, me.d], [x, d]); return { kind: 'floor', good, x, d, path: bend() }; };
const choose = () => { const a = aim = point(hands[active],true); if (a.kind === 'door') doors.toggle(a.item); else if (a.kind === 'list') { buttons[a.i]?.select(); } else if (a.kind === 'up') show(true); else if (panel.visible) show(false); else if (a.kind === 'stairs') { if (a.good) climb(a); } else if (a.kind === 'lift') { if (a.good) ride(a.l); } else if (a.good) place(a.x, a.d); };

const tick = t => { const dt = Math.min(.05, (t - last) / 1000 || 0); last = t; const s = rend.xr.getSession(); if (!s) return;
  if (s.visibilityState !== 'visible') { held = false; turned = false; last = 0; return; }
  if (fresh) { if (!rend.xr.getFrame()?.getViewerPose(rend.xr.getReferenceSpace())) { rend.render(scene, cam); return; } rend.xr.updateCamera(cam); fresh = false; const h = cam.position.y; lift = h < 1.35 ? 1.6 - h : 0; rig.position.y = lift + floor().y; place(me.x, me.d, me.yaw); rend.xr.updateCamera(cam); show(true); } // seated visitors are raised to standing eye height
  for (const src of s.inputSources) { const g = src.gamepad; if (!g) continue; const x = g.axes[2] ?? g.axes[0] ?? 0, y = g.axes[3] ?? g.axes[1] ?? 0, k = src.handedness;
    if (!panel.visible && !teleportOnly && k === 'left' && Math.hypot(x, y) > .18) { const { p, yaw } = head(), v = 1.7 * dt * 1000, a = p.x * 1000, b = p.z * 1000, dx = (Math.cos(yaw) * x + Math.sin(yaw) * y) * v, dd = (-Math.sin(yaw) * x + Math.cos(yaw) * y) * v, out = !ok(a, b); const nextX = (out || ok(a + dx, b)) && doors.walkable(a + dx, b, floor(), [a,b]) ? a + dx : a;
      rig.position.x += M(nextX-a);
      if ((out || ok(nextX, b + dd)) && doors.walkable(nextX,b+dd,floor(),[nextX,b])) rig.position.z += M(dd); }
    if (!panel.visible && k === 'right') { if (Math.abs(x) > .6 && !turned) { turned = true; const { p, yaw } = head(); place(p.x * 1000, p.z * 1000, yaw - Math.sign(x) * Math.PI / 6); } else if (Math.abs(x) < .3) turned = false; }
    const A = !!g.buttons[4]?.pressed, B = !!g.buttons[5]?.pressed, w = was[k] || {}; if (A && !w.A) show(!panel.visible); if (B && !w.B && tour.length) { stop = (stop + 1) % tour.length; go(tour[stop]); } was[k] = { A, B }; }
  track(); rig.position.y = lift + floor().y + under(me.x, me.d); showFloors(); doors.shown();
  if (doors.step(dt, floor(), [me.x,me.d])) rend.shadowMap.needsUpdate = true;
  adapt(dt); rig.updateMatrixWorld(true); aim = hands[active].src && hands[active].visible ? point(hands[active]) : null;
  const list = aim?.kind === 'list', ground = (aim?.kind === 'floor' || aim?.kind === 'stairs' || aim?.kind === 'lift') && held && !panel.visible, i = list ? aim.i : -1; if (panel.visible && i !== hover) { hover = i; draw(); }
  dots.visible = list || ground || aim?.kind === 'door'; if (dots.visible) { dots.material = list || aim.good ? on : off; const q = new T.Matrix4(); aim.path.forEach((p, k) => dots.setMatrixAt(k, q.makeTranslation(p.x, p.y, p.z))); dots.instanceMatrix.needsUpdate = true; } spot.visible = ground && aim.good; if (spot.visible) spot.position.set(M(aim.x), (aim.y ?? floor().y) + .03, M(aim.d));
  rend.render(scene, cam); };

// back to the page, in the same spot. 'sessionend' comes after three.js has given the canvas back, so the page can be resized
const leave = () => { if (!rig.children.includes(cam)) return; const { yaw } = head(); [me.x, me.d] = near(me.x, me.d); me.yaw = yaw; me.pitch = -.06; rend.setAnimationLoop(null); rend.xr.enabled = false; rig.remove(cam); scene.remove(extra); cam.scale.set(1, 1, 1); finish(); };
rend.xr.addEventListener('sessionend', leave);
let busy = false; const start = async () => { if (busy || rend.xr.isPresenting) return; busy = true; let s; try { s = await navigator.xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor', 'hand-tracking', 'bounded-floor'] });
    // Some seated devices expose only the local reference space. The first
    // tracked pose already lifts a seated visitor to eye level.
    let space = 'local-floor';
    try { await s.requestReferenceSpace(space); }
    catch { space = 'local'; }
    begin(); rend.xr.enabled = true; rend.xr.setReferenceSpaceType(space); rend.xr.setFoveation(1); fresh = true; held = turned = false; page = 0; last = 0; was = {}; stop = -1; panel.visible = dots.visible = spot.visible = false; rig.position.set(0, 0, 0); rig.rotation.set(0, 0, 0); scene.add(extra); cam.position.set(0, 0, 0); cam.rotation.set(0, 0, 0); cam.near = .05; rig.add(cam);
    await rend.xr.setSession(s);
    if (rend.xr.getSession() === s && rig.children.includes(cam)) rend.setAnimationLoop(tick); } catch (e) { console.warn('VR did not start', e); await s?.end().catch(() => {}); leave(); say(SPEECH.say('VR could not start. Check that the headset is on and allows this page to use VR.')); } finally { busy = false; } };
return { state: () => ({ at: [Math.round(me.x), Math.round(me.d)], rig: rig.position.toArray(), yaw: head().yaw, eye: head().p.y, list: panel.visible, teleportOnly, page, hover, aim: aim && { kind: aim.kind, good: aim.good, i: aim.i }, presenting: rend.xr.isPresenting }) };
}
