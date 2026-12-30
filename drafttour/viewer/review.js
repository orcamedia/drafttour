// Client review: pin comments on a wall or a room, then sign off. Only a page built with --review has it, the tour has REVIEW=null.
// A comment says which object it is about, by the id that object has in the plan, and stays with it: a page built again after the sofa was moved shows the pin on the sofa.
// Everything stays in this browser until it is downloaded as a file. A file can come from anyone, so clean() trusts nothing in it.
window.tourReady.then(() => {
  if (typeof REVIEW === 'undefined' || !REVIEW || !window.__view) return;
  const tr = SPEECH.say, called = SPEECH.name, V = __view, $ = V.$, small = matchMedia('(max-width:640px)'), store = 'plan2tour-review:' + PLAN.name;
  let notes = [], sign = null, on = false, draft = null, marks = [];
  const current = () => sign?.version === REVIEW.version, locked = () => sign?.decision === 'approved' && current(); // an approval counts for the plan it was given for
  const tied = p => typeof p.id === 'string' && /^[a-z0-9][a-z0-9_-]{0,39}$/.test(p.id) ? { id: p.id, ...(text(p.thing, 60) ? { thing: text(p.thing, 60) } : {}), ...(Array.isArray(p.from) && p.from.length === 2 && p.from.every(v => Number.isFinite(v) && Math.abs(v) < 1e7) ? { from: [...p.from] } : {}) } : {};
  const text = (v, most) => typeof v === 'string' ? v.trim().slice(0, most) : '';
  // ---------- what a comment is about. REVIEW.things has the objects of each floor that have an id
  const M = v => v / 1000, byId = new Map((REVIEW.things || []).flatMap((list, floor) => list.map(t => [t.id, { ...t, floor }]))), LATE = 'plan fullWalls lowWalls niches doors windows partitions columns solid lifts stairs rises skyholes open voids leans hoods fittings curves curtains railings wallFinishes skirting'.split(' ');
  const within = (ring, x, d) => { let c = false; ring.forEach(([a, b], i) => { const [e, f] = ring[(i + 1) % ring.length]; if (b > d !== f > d && x < (e - a) * (d - b) / (f - b) + a) c = !c; }); return c; };
  const nearest = (rings, x, d) => rings.flatMap(ring => ring.map(([a, b], i) => { const [e, f] = ring[(i + 1) % ring.length], l = (e - a) ** 2 + (f - b) ** 2, t = l ? Math.max(0, Math.min(1, ((x - a) * (e - a) + (d - b) * (f - b)) / l)) : 0, p = [a + (e - a) * t, b + (f - b) * t]; return [Math.hypot(p[0] - x, p[1] - d), p]; })).sort((p, q) => p[0] - q[0])[0];
  const off = (t, x, d) => t.rings.some(r => within(r, x, d)) ? 0 : nearest(t.rings, x, d)[0];
  const built = new Map(), shapes = (floor, t) => { // one piece of furniture on its own, as meshes to aim at
    if (built.has(t.id)) return built.get(t.id);
    const P = PLAN.floors[floor], item = P.items[t.i], put = [], T = THREE, own = buildScene(T, { ...P, ...Object.fromEntries(LATE.map(k => [k, []])), items: ownItems([item], [], P.doorH, P.palette), slab: null }), look = new T.MeshBasicMaterial({ side: T.DoubleSide });
    for (const { geo } of own.parts) put.push(new T.Mesh(geo, look));
    for (const { o, u, v } of own.panels) { const at = (i, j) => o.map((p, k) => p + u[k] * i + v[k] * j); put.push(new T.Mesh(new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute([at(0, 0), at(1, 0), at(1, 1), at(0, 0), at(1, 1), at(0, 1)].flat(), 3)), look)); }
    for (const { geo, matrix } of buildThings(T, { items: [item], palette: P.palette }, MODELS)) put.push(new T.Mesh(geo.clone().applyMatrix4(matrix), look));
    built.set(t.id, put); return put;
  };
  const about = (floor, hit) => { // a plant in front, furniture that was really hit, then a door, a window or its glass, a partition, a wall, a column, a railing, a lift, what hangs from the ceiling, stairs, a pool, what lies on the ground, and else the room
    const list = REVIEW.things?.[floor] || [], of = kind => list.filter(t => t.kind === kind), { x, d, y, way, far, leaf } = hit, up = M(PLAN.floors[floor].y);
    const close = (kind, reach) => of(kind).map(t => [t, off(t, x, d)]).filter(([t, far]) => far < reach && y > (t.z0 ?? 2) - 60 && y < (t.z1 ?? 1e5) + 60).sort((a, b) => a[1] - b[1])[0]?.[0];
    const pane = way && [...of('windows'), ...of('railings').filter(t => t.glass)].flatMap(t => t.rings.map(ring => [t, ring])).map(([t, ring]) => { // glass lets the tap through: where it crosses the middle of the window, or of a glass railing
      const [a, b, c] = ring, at = [(a[0] + c[0]) / 2, (a[1] + c[1]) / 2], long = Math.hypot(b[0] - a[0], b[1] - a[1]) >= Math.hypot(c[0] - b[0], c[1] - b[1]) ? [a, b] : [b, c], n = [long[0][1] - long[1][1], long[1][0] - long[0][0]], q = [way.origin.x * 1000, way.origin.z * 1000], v = [way.direction.x, way.direction.z], s = v[0] * n[0] + v[1] * n[1];
      const k = ((at[0] - q[0]) * n[0] + (at[1] - q[1]) * n[1]) / s, z = (way.origin.y - up) * 1000 + way.direction.y * k;
      return k > 0 && k / 1000 < far && z > t.z0 && z < t.z1 && within(ring, q[0] + v[0] * k, q[1] + v[1] * k) && { t, k, x: q[0] + v[0] * k, d: q[1] + v[1] * k, y: z };
    }).filter(Boolean).sort((a, b) => a.k - b.k)[0];
    const plant = leaf && of('plants').filter(t => !off(t, leaf.x, leaf.d)).sort((a, b) => Math.hypot(a.at[0] - leaf.x, a.at[1] - leaf.d) - Math.hypot(b.at[0] - leaf.x, b.at[1] - leaf.d))[0];
    if (plant && !(pane?.k / 1000 < leaf.far)) { Object.assign(hit, { x: leaf.x, d: leaf.d, y: leaf.y, room: leaf.room, wall: false }); return plant; } // it stands in front of what the tap met behind it
    if (way && far < Infinity) { const ray = new THREE.Raycaster(way.origin.clone(), way.direction); ray.ray.origin.y -= up;
      for (const t of of('items').filter(t => off(t, x, d) < 900).sort((a, b) => off(a, x, d) - off(b, x, d))) if (ray.intersectObjects(shapes(floor, t), false).some(h => Math.abs(h.distance - far) < .02)) return t; }
    if (pane) { Object.assign(hit, { x: pane.x, d: pane.d, y: pane.y }); return pane.t; }
    const size = t => { const [a, , c] = t.rings[0]; return Math.abs((c[0] - a[0]) * (c[1] - a[1])); }, lamp = () => of('fittings').filter(t => off(t, x, d) < 60 && y > t.z0 && y < t.z1).sort((a, b) => size(a) - size(b))[0]; // a downlight in a lowered ceiling, not that ceiling
    return (y > 5 || far === undefined) && (close('doors', 60) || close('windows', 60) || close('partitions', 40) || close('walls', 60) || close('columns', 60) || close('railings', 60) || close('lifts', 60) || lamp() || close('stairs', 1)) || of('lights').find(t => !off(t, x, d)) || of('pools').find(t => off(t, x, d) <= t.edge + 30) || roomThing(floor, hit.room) || of('areas').findLast(t => !off(t, x, d)); // of two areas the later one lies on top
  };
  const roomThing = (floor, room) => room && (REVIEW.things?.[floor] || []).find(t => t.kind === 'rooms' && PLAN.floors[floor].rooms[t.i] === room);
  const WORDS = { doors: 'door', windows: 'window', partitions: 'partition', walls: 'wall', stairs: 'stairs', columns: 'column', railings: 'railing', lifts: 'lift' }, nameOf = t => t.name ? t.name : WORDS[t.kind] || '';
  // Where the pin is now: with its object if that was moved, and where it was put if the object is gone
  const spot = c => {
    const t = c.id && byId.get(c.id); if (!t) return { floor: c.floor, x: c.x, d: c.d, gone: !!c.id && !!REVIEW.things };
    const by = c.from ? [t.at[0] - c.from[0], t.at[1] - c.from[1]] : [0, 0], room = t.kind === 'rooms' && PLAN.floors[t.floor].rooms[t.i], on = (x, d) => room ? (room.poly ? [room.poly] : room.rects.map(([a, b, e, f]) => [[a, b], [e, b], [e, f], [a, f]])).some(r => within(r, x, d)) : off(t, x, d) < 80 + (t.edge || 0);
    const tries = [[c.x, c.d], [c.x + by[0], c.d + by[1]]]; if (['items', 'doors', 'windows', 'stairs', 'fittings', 'pools', 'columns', 'lifts', 'plants', 'lights'].includes(t.kind)) tries.shift(); // these are carried, the others are stretched
    const [x, d] = tries.find(p => on(...p)) || (room ? room.pin : t.kind === 'items' && off(t, ...tries[0]) < 900 ? tries[0] : nearest(t.rings, ...tries.at(-1))[1]);
    return { floor: t.floor, x, d, gone: false };
  };
  const clean = q => {
    if (!q || !Array.isArray(q.comments)) throw Error(tr('This file is not a review.'));
    if (q.plan !== PLAN.name) throw Error(text(q.plan, 80) ? tr('This review is for another plan: {plan}.', { plan: text(q.plan, 80) }) : tr('This review is for another plan.'));
    const [a, b, c, d] = PLAN.extent, far = 5e4, [e, f, g, h] = PLAN.outside?.bounds || PLAN.extent, inside = p => Number.isFinite(p.x) && Number.isFinite(p.d) && p.x > Math.min(a - far, e) && p.x < Math.max(c + far, g) && p.d > Math.min(b - far, f) && p.d < Math.max(d + far, h); // a garden can be large
    const good = q.comments.slice(0, 500).filter(p => p && text(p.text, 500) && Number.isInteger(p.floor) && PLAN.floors[p.floor] && inside(p));
    const s = q.sign, ok = s && ['approved', 'changes'].includes(s.decision) && text(s.name, 80);
    return { lost: q.comments.length - good.length,
      notes: good.map(p => ({ floor: p.floor, x: Math.round(p.x), d: Math.round(p.d), y: Number.isFinite(p.y) ? Math.max(0, Math.min(10000, Math.round(p.y))) : 0, room: text(p.room, 80), wall: p.wall === true, text: text(p.text, 500), ...tied(p) })),
      sign: ok ? { name: text(s.name, 80), decision: s.decision, at: /^\d{4}-\d\d-\d\d$/.test(s.at) ? s.at : '', version: text(s.version, 40) } : null };
  };
  const pack = () => ({ plan: PLAN.name, comments: notes, sign });
  const save = () => { try { localStorage.setItem(store, JSON.stringify(pack())); } catch (e) { V.say(tr('This browser cannot keep the comments. Download the review before you close the page.')); } };
  const use = q => { ({ notes, sign } = q); if (sign) $('reviewer').value = sign.name; draw(); };
  const where = c => { const s = spot(c); return (called(c.room) || tr('Plan')) + (c.thing ? ', ' + called(c.thing) : c.wall ? ', ' + tr('wall') : '') + (V.many ? ', ' + (called(PLAN.floors[s.floor].title) || tr('floor {number}', { number: s.floor + 1 })) : '') + (s.gone ? ' · ' + tr('no longer in the plan') : ''); };
  const make = (tag, name, words) => { const e = document.createElement(tag); if (name) e.className = name; e.textContent = words; return e; };
  const SIGNED = { approved: ['Approved by {name}.', 'Approved by {name} on {date}.'], changes: ['Changes requested by {name}.', 'Changes requested by {name} on {date}.'] };
  const draw = () => {
    $('notes').replaceChildren(...notes.map((c, i) => { const li = make('li', '', ''), b = make('button', '', `${i + 1}. ${c.text}`); b.type = 'button'; b.onclick = () => { jump(c); open(c); }; li.append(b, make('span', 'meta', where(c))); return li; }));
    if (!notes.length) $('notes').append(make('li', 'meta', tr('No comments yet.')));
    marks = notes.map((c, i) => { const b = make('button', 'mark', i + 1); b.type = 'button'; b.setAttribute('aria-label', tr('Comment {number}', { number: i + 1 })); b.onclick = () => open(c); return b; });
    $('marks').replaceChildren(...marks);
    $('reviewState').textContent = sign ? tr(SIGNED[sign.decision][sign.at ? 1 : 0], { name: sign.name, date: sign.at }) + (current() ? '' : ' ' + tr('That was an earlier version of this plan. Please check it again.')) : tr('Pin a comment on a wall or room, or approve the plan as it is.');
    $('count').textContent = sign && current() ? tr(locked() ? 'approved' : 'changes requested') : notes.length || '';
    $('bNote').disabled = $('approve').disabled = $('reviewer').disabled = locked(); SPEECH.label($('changes'), 'textContent', locked() ? 'Reopen review' : 'Request changes');
    place();
  };
  const place = () => notes.forEach((c, i) => { const s = spot(c), p = s.floor === V.floor() && V.proj(s.x, s.d, c.y / 1000), [w, h] = V.size(); marks[i].hidden = !p || !p[2] || p[0] < 0 || p[1] < 0 || p[0] > w || p[1] > h; if (!marks[i].hidden) marks[i].style.transform = `translate(${p[0]}px,${p[1]}px) translate(-50%,-50%)`; });
  const fold = shut => { $('review').classList.toggle('shut', shut); $('fold').setAttribute('aria-expanded', !shut); };
  const setOn = v => { on = v && !locked(); $('bNote').setAttribute('aria-pressed', on); V.canvas().classList.toggle('note', on); if (on && small.matches) fold(true); V.say(on ? tr('Tap a wall, a piece of furniture or a room to pin a comment.') : ''); };
  const open = c => { // a comment that exists, or a new one
    draft = c; const fixed = locked(), old = notes.includes(c);
    $('note').hidden = false; $('noteWhere').textContent = where(c); $('noteText').value = c.text; $('noteText').readOnly = fixed; $('saveNote').hidden = fixed; $('dropNote').hidden = !old || fixed; if (!fixed) $('noteText').focus();
  };
  const close = () => { $('note').hidden = true; draft = null; };
  const jump = c => { const s = spot(c); V.setFloor(s.floor); if (V.mode() === 'walk') V.stand(s.x, s.d); else V.lookAt(s.x, s.d); if (small.matches) fold(true); };
  const start = (hit, t = about(V.floor(), hit)) => open({ floor: V.floor(), x: Math.round(hit.x), d: Math.round(hit.d), y: Math.max(0, Math.round(hit.y)), room: hit.room?.name || '', wall: hit.wall, text: '', ...(t ? { id: t.id, ...(nameOf(t) ? { thing: nameOf(t) } : {}), from: t.at } : {}) });
  $('review').hidden = $('bNote').hidden = false; document.body.classList.add('reviewing');
  $('fold').onclick = () => fold(!$('review').classList.contains('shut'));
  $('bNote').onclick = () => setOn(!on);
  $('saveNote').onclick = () => { const words = $('noteText').value.trim(); if (!draft) return; if (!words) { $('noteText').focus(); return; } draft.text = words; if (!notes.includes(draft)) notes.push(draft); close(); setOn(false); draw(); save(); };
  $('dropNote').onclick = () => { notes = notes.filter(c => c !== draft); close(); draw(); save(); };
  $('closeNote').onclick = close;
  const decide = decision => {
    const name = $('reviewer').value.trim(); if (!name) { $('reviewer').focus(); V.say(tr('Write your name before signing off.')); return; }
    if (decision === 'changes' && !notes.length) { V.say(tr('Pin a comment first, so it is clear what should change.')); return; }
    const t = new Date(), two = n => String(n).padStart(2, '0'); // the day where the client is
    setOn(false); close(); sign = { name, decision, at: `${t.getFullYear()}-${two(t.getMonth() + 1)}-${two(t.getDate())}`, version: REVIEW.version }; draw(); save(); V.say(tr('Saved in this browser. Download the review and send the file back.'));
  };
  $('approve').onclick = () => decide('approved');
  $('changes').onclick = () => { if (locked()) { sign = null; close(); draw(); save(); } else decide('changes'); };
  $('saveReview').onclick = () => { const a = document.createElement('a'), url = URL.createObjectURL(new Blob([JSON.stringify(pack(), null, 2)], { type: 'application/json' })); a.href = url; a.download = (PLAN.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'plan') + '-review.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 10000); };
  $('loadReview').onclick = () => $('reviewFile').click();
  $('reviewFile').onchange = async e => {
    const f = e.target.files[0]; if (!f) return; let q;
    try { if (f.size > 2e6) throw Error(tr('This file is too large to be a review.')); q = clean(JSON.parse(await f.text())); } catch (err) { V.say(V.esc(err instanceof SyntaxError ? tr('This file is not a review.') : err.message)); return; } finally { e.target.value = ''; }
    if (notes.length && !confirm(tr('Replace the comments on this page with the ones in the file?'))) return;
    close(); setOn(false); use(q); save(); V.say(q.lost ? tr('Review loaded. {number} of its comments could not be read.', { number: q.lost }) : tr('Review loaded.'));
  };
  addEventListener('keydown', e => { if (e.code === 'Escape') { if (!$('note').hidden) close(); else if (on) setOn(false); } });
  SPEECH.heard(() => { draw(); if (draft) $('noteWhere').textContent = where(draft); });
  window.__review = { place,
    tap: e => { if (!on) return false; const hit = V.hit(e.clientX, e.clientY); if (hit) start(hit); else V.say(tr('Tap a wall or a room.')); return true; },
    room: r => { if (!on) return false; start({ x: r.pin[0], d: r.pin[1], y: 0, room: r, wall: false }, roomThing(V.floor(), r)); return true; } };
  fold(small.matches); try { const q = localStorage.getItem(store); if (q) use(clean(JSON.parse(q))); else draw(); } catch (e) { draw(); }
  if (window.__kit) __kit.review = { notes: () => notes, sign: () => sign, open: () => on, spots: () => notes.map(spot) };
}, () => {});
