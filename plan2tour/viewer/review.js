// Client review: pin comments on a wall or room, then sign off. The public tour never loads a key, so this stays idle.
(() => {
  const key = new URLSearchParams(location.hash.slice(1)).get('k');
  if (typeof REVIEW !== 'undefined' && REVIEW) addEventListener('hashchange', () => location.reload());
  if (typeof REVIEW === 'undefined' || !REVIEW || !key || key !== REVIEW.key || !window.__view) return;
  const V = __view, $ = V.$, notes = [], store = 'plan2tour-review:' + PLAN.name + ':' + REVIEW.key;
  let on = false, draft = null, editing = null, sign = null;
  const locked = () => sign?.decision === 'approved';
  const save = () => { try { localStorage.setItem(store, JSON.stringify({ comments: notes, sign })); } catch (e) {} };
  const load = () => { try { const q = JSON.parse(localStorage.getItem(store) || 'null'); if (q) applyPack(q, false); } catch (e) {} };
  const pack = () => ({ plan: PLAN.name, comments: notes, sign });
  const applyPack = (q, persist = true) => {
    if (!q || !Array.isArray(q.comments)) throw Error('This file is not a review.');
    notes.splice(0, notes.length, ...q.comments.filter(c => c && typeof c.text === 'string').map((c, i) => ({
      id: c.id || i + 1, floor: +c.floor || 0, x: +c.x, d: +c.d, y: +c.y || 0, room: String(c.room || ''), wall: !!c.wall, text: String(c.text).slice(0, 500)
    })));
    sign = q.sign && (q.sign.decision === 'approved' || q.sign.decision === 'changes') ? { name: String(q.sign.name || '').slice(0, 80), decision: q.sign.decision, at: String(q.sign.at || '') } : null;
    if (q.sign?.name) $('reviewer').value = String(q.sign.name).slice(0, 80);
    draw(); if (persist) save();
  };
  const where = c => (c.room || 'Plan') + (c.wall ? ', wall' : '') + (V.many ? ', floor ' + (c.floor + 1) : '');
  const draw = () => {
    $('notes').innerHTML = notes.map((c, i) => `<li><button type="button" data-id="${c.id}">${i + 1}. ${V.esc(c.text)}</button><span class="meta">${V.esc(where(c))}</span></li>`).join('') || '<li class="meta">No comments yet.</li>';
    $('reviewState').textContent = sign ? `${sign.decision === 'approved' ? 'Approved' : 'Changes requested'} by ${sign.name || 'the reviewer'}${sign.at ? ' on ' + sign.at : ''}.` : 'Pin a comment on a wall or room, then sign off.';
    $('bNote').disabled = locked(); $('approve').disabled = $('changes').disabled = !notes.length && !sign;
    place();
  };
  const place = () => {
    const box = $('marks'); box.replaceChildren();
    notes.forEach((c, i) => {
      if (c.floor !== V.floor()) return;
      const p = V.proj(c.x, c.d, (c.y || 0) / 1000);
      if (!p[2] || p[0] < 0 || p[1] < 0 || p[0] > V.size()[0] || p[1] > V.size()[1]) return;
      const b = document.createElement('button'); b.className = 'mark'; b.textContent = i + 1; b.style.transform = `translate(${p[0]}px,${p[1]}px) translate(-50%,-50%)`;
      b.setAttribute('aria-label', 'Comment ' + (i + 1)); b.onclick = () => open(c); box.append(b);
    });
  };
  const setOn = v => { on = v && !locked(); $('bNote').setAttribute('aria-pressed', on); V.canvas().classList.toggle('note', on); if (on) V.say('Tap a wall or room to pin a comment.'); };
  const open = c => {
    editing = c || null; draft = c ? { ...c } : draft; if (!draft) return;
    $('note').hidden = false; $('noteWhere').textContent = where(draft); $('noteText').value = draft.text || ''; $('noteText').readOnly = locked(); $('saveNote').hidden = locked(); $('dropNote').hidden = !c || locked(); if (!locked()) $('noteText').focus();
  };
  const close = () => { $('note').hidden = true; draft = editing = null; };
  const jump = c => { V.setFloor(c.floor); if (V.mode() === 'walk') V.stand(c.x, c.d); else V.lookAt(c.x, c.d); };
  $('review').hidden = false; $('bNote').hidden = false;
  $('bNote').onclick = () => setOn(!on);
  $('notes').onclick = e => { const id = +e.target.closest('button')?.dataset.id; const c = notes.find(q => q.id === id); if (c) { jump(c); open(c); } };
  $('saveNote').onclick = () => {
    const text = $('noteText').value.trim(); if (!text || !draft) return;
    if (editing) editing.text = text; else notes.push({ ...draft, id: (notes.at(-1)?.id || 0) + 1, text });
    close(); setOn(false); draw(); save(); V.say('');
  };
  $('dropNote').onclick = () => { if (editing) notes.splice(notes.indexOf(editing), 1); close(); draw(); save(); };
  $('closeNote').onclick = close;
  const decide = decision => {
    const name = $('reviewer').value.trim(); if (!name) { $('reviewer').focus(); V.say('Write your name before signing off.'); return; }
    sign = { name, decision, at: new Date().toISOString().slice(0, 10) }; setOn(false); draw(); save();
  };
  $('approve').onclick = () => decide('approved'); $('changes').onclick = () => decide('changes');
  $('saveReview').onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(pack(), null, 2)], { type: 'application/json' })); a.download = (PLAN.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'plan') + '-review.json'; a.click(); URL.revokeObjectURL(a.href); };
  $('loadReview').onclick = () => $('reviewFile').click();
  $('reviewFile').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (!f) return; try { applyPack(JSON.parse(await f.text())); V.say('Review loaded.'); } catch (err) { V.say(err.message || 'Could not read that review.'); } };
  $('copyReview').onclick = async () => { const url = location.href.split('#')[0] + '#k=' + REVIEW.key; try { await navigator.clipboard.writeText(url); V.say('Private review link copied.'); } catch (e) { V.say(url); } };
  addEventListener('keydown', e => { if (e.code === 'Escape' && !$('note').hidden) close(); });
  window.__review = {
    tap: e => {
      if (!on || locked()) return false;
      const hit = V.hit(e.clientX, e.clientY); if (!hit) { V.say('Tap a wall or a room.'); return true; }
      const room = (V.roomAt || (() => null))(hit.x, hit.d);
      draft = { floor: V.floor(), x: Math.round(hit.x), d: Math.round(hit.d), y: Math.round(hit.y), room: room?.name || '', wall: hit.wall, text: '' };
      open(null); return true;
    },
    place
  };
  load(); draw();
  if (window.__kit) __kit.review = { notes: () => notes, sign: () => sign, open: () => on, unlock: true };
})();
