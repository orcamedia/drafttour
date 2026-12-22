// Client review: pin comments on a wall or a room, then sign off. Only a page built with --review has it, the tour has REVIEW=null.
// Everything stays in this browser until it is downloaded as a file. A file can come from anyone, so clean() trusts nothing in it.
window.tourReady.then(() => {
  if (typeof REVIEW === 'undefined' || !REVIEW || !window.__view) return;
  const V = __view, $ = V.$, small = matchMedia('(max-width:640px)'), store = 'plan2tour-review:' + PLAN.name;
  let notes = [], sign = null, on = false, draft = null, marks = [];
  const current = () => sign?.version === REVIEW.version, locked = () => sign?.decision === 'approved' && current(); // an approval counts for the plan it was given for
  const text = (v, most) => typeof v === 'string' ? v.trim().slice(0, most) : '';
  const clean = q => {
    if (!q || !Array.isArray(q.comments)) throw Error('This file is not a review.');
    if (q.plan !== PLAN.name) throw Error(`This review is for another plan${text(q.plan, 80) ? ': ' + text(q.plan, 80) : ''}.`);
    const [a, b, c, d] = PLAN.extent, far = 5000, inside = p => Number.isFinite(p.x) && Number.isFinite(p.d) && p.x > a - far && p.x < c + far && p.d > b - far && p.d < d + far;
    const good = q.comments.slice(0, 500).filter(p => p && text(p.text, 500) && Number.isInteger(p.floor) && PLAN.floors[p.floor] && inside(p));
    const s = q.sign, ok = s && ['approved', 'changes'].includes(s.decision) && text(s.name, 80);
    return { lost: q.comments.length - good.length,
      notes: good.map(p => ({ floor: p.floor, x: Math.round(p.x), d: Math.round(p.d), y: Number.isFinite(p.y) ? Math.max(0, Math.min(10000, Math.round(p.y))) : 0, room: text(p.room, 80), wall: p.wall === true, text: text(p.text, 500) })),
      sign: ok ? { name: text(s.name, 80), decision: s.decision, at: /^\d{4}-\d\d-\d\d$/.test(s.at) ? s.at : '', version: text(s.version, 40) } : null };
  };
  const pack = () => ({ plan: PLAN.name, comments: notes, sign });
  const save = () => { try { localStorage.setItem(store, JSON.stringify(pack())); } catch (e) { V.say('This browser cannot keep the comments. Download the review before you close the page.'); } };
  const use = q => { ({ notes, sign } = q); if (sign) $('reviewer').value = sign.name; draw(); };
  const where = c => (c.room || 'Plan') + (c.wall ? ', wall' : '') + (V.many ? ', ' + (PLAN.floors[c.floor].title || 'floor ' + (c.floor + 1)) : '');
  const make = (tag, name, words) => { const e = document.createElement(tag); if (name) e.className = name; e.textContent = words; return e; };
  const draw = () => {
    $('notes').replaceChildren(...notes.map((c, i) => { const li = make('li', '', ''), b = make('button', '', `${i + 1}. ${c.text}`); b.type = 'button'; b.onclick = () => { jump(c); open(c); }; li.append(b, make('span', 'meta', where(c))); return li; }));
    if (!notes.length) $('notes').append(make('li', 'meta', 'No comments yet.'));
    marks = notes.map((c, i) => { const b = make('button', 'mark', i + 1); b.type = 'button'; b.setAttribute('aria-label', 'Comment ' + (i + 1)); b.onclick = () => open(c); return b; });
    $('marks').replaceChildren(...marks);
    $('reviewState').textContent = sign ? `${sign.decision === 'approved' ? 'Approved' : 'Changes requested'} by ${sign.name}${sign.at ? ' on ' + sign.at : ''}${current() ? '.' : ', for an earlier version of this plan. Please check it again.'}` : 'Pin a comment on a wall or room, or approve the plan as it is.';
    $('count').textContent = sign && current() ? (locked() ? 'approved' : 'changes requested') : notes.length || '';
    $('bNote').disabled = $('approve').disabled = $('reviewer').disabled = locked(); $('changes').textContent = locked() ? 'Reopen review' : 'Request changes';
    place();
  };
  const place = () => notes.forEach((c, i) => { const p = c.floor === V.floor() && V.proj(c.x, c.d, c.y / 1000), [w, h] = V.size(); marks[i].hidden = !p || !p[2] || p[0] < 0 || p[1] < 0 || p[0] > w || p[1] > h; if (!marks[i].hidden) marks[i].style.transform = `translate(${p[0]}px,${p[1]}px) translate(-50%,-50%)`; });
  const fold = shut => { $('review').classList.toggle('shut', shut); $('fold').setAttribute('aria-expanded', !shut); };
  const setOn = v => { on = v && !locked(); $('bNote').setAttribute('aria-pressed', on); V.canvas().classList.toggle('note', on); if (on && small.matches) fold(true); V.say(on ? 'Tap a wall or room to pin a comment.' : ''); };
  const open = c => { // a comment that exists, or a new one
    draft = c; const fixed = locked(), old = notes.includes(c);
    $('note').hidden = false; $('noteWhere').textContent = where(c); $('noteText').value = c.text; $('noteText').readOnly = fixed; $('saveNote').hidden = fixed; $('dropNote').hidden = !old || fixed; if (!fixed) $('noteText').focus();
  };
  const close = () => { $('note').hidden = true; draft = null; };
  const jump = c => { V.setFloor(c.floor); if (V.mode() === 'walk') V.stand(c.x, c.d); else V.lookAt(c.x, c.d); if (small.matches) fold(true); };
  const start = (x, d, y, room, wall) => open({ floor: V.floor(), x: Math.round(x), d: Math.round(d), y: Math.max(0, Math.round(y)), room: room?.name || '', wall, text: '' });
  $('review').hidden = $('bNote').hidden = false; document.body.classList.add('reviewing');
  $('fold').onclick = () => fold(!$('review').classList.contains('shut'));
  $('bNote').onclick = () => setOn(!on);
  $('saveNote').onclick = () => { const words = $('noteText').value.trim(); if (!draft) return; if (!words) { $('noteText').focus(); return; } draft.text = words; if (!notes.includes(draft)) notes.push(draft); close(); setOn(false); draw(); save(); };
  $('dropNote').onclick = () => { notes = notes.filter(c => c !== draft); close(); draw(); save(); };
  $('closeNote').onclick = close;
  const decide = decision => {
    const name = $('reviewer').value.trim(); if (!name) { $('reviewer').focus(); V.say('Write your name before signing off.'); return; }
    if (decision === 'changes' && !notes.length) { V.say('Pin a comment first, so it is clear what should change.'); return; }
    const t = new Date(), two = n => String(n).padStart(2, '0'); // the day where the client is
    setOn(false); close(); sign = { name, decision, at: `${t.getFullYear()}-${two(t.getMonth() + 1)}-${two(t.getDate())}`, version: REVIEW.version }; draw(); save(); V.say('Saved in this browser. Download the review and send the file back.');
  };
  $('approve').onclick = () => decide('approved');
  $('changes').onclick = () => { if (locked()) { sign = null; close(); draw(); save(); } else decide('changes'); };
  $('saveReview').onclick = () => { const a = document.createElement('a'), url = URL.createObjectURL(new Blob([JSON.stringify(pack(), null, 2)], { type: 'application/json' })); a.href = url; a.download = (PLAN.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'plan') + '-review.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 10000); };
  $('loadReview').onclick = () => $('reviewFile').click();
  $('reviewFile').onchange = async e => {
    const f = e.target.files[0]; if (!f) return; let q;
    try { if (f.size > 2e6) throw Error('This file is too large to be a review.'); q = clean(JSON.parse(await f.text())); } catch (err) { V.say(V.esc(err instanceof SyntaxError ? 'This file is not a review.' : err.message)); return; } finally { e.target.value = ''; }
    if (notes.length && !confirm('Replace the comments on this page with the ones in the file?')) return;
    close(); setOn(false); use(q); save(); V.say(q.lost ? `Review loaded. ${q.lost} of its comments could not be read.` : 'Review loaded.');
  };
  addEventListener('keydown', e => { if (e.code === 'Escape') { if (!$('note').hidden) close(); else if (on) setOn(false); } });
  window.__review = { place,
    tap: e => { if (!on) return false; const hit = V.hit(e.clientX, e.clientY); if (hit) start(hit.x, hit.d, hit.y, hit.room, hit.wall); else V.say('Tap a wall or a room.'); return true; },
    room: r => { if (!on) return false; start(...r.pin, 0, r, false); return true; } };
  fold(small.matches); try { const q = localStorage.getItem(store); if (q) use(clean(JSON.parse(q))); else draw(); } catch (e) { draw(); }
  if (window.__kit) __kit.review = { notes: () => notes, sign: () => sign, open: () => on };
}, () => {});
