// Picture quality, chosen by the visitor. High is always sharp. Fast draws fewer pixels and simpler shadows.
// Auto finds out what the device can do: a short trial while the tour loads, and after that the time between pictures. It goes down one
// step at a time, first in pixels, which only shows while the picture moves, and then in shadows. Where it ended is where the
// next visit starts, and the trial then goes up again when that turns out to be easy: a phone may only have been hot.
// No browser says that a phone saves its battery. It then calls the page less often, also while there is nothing to draw, and that can be
// measured. Such a phone gets fewer pixels while the picture moves.
// finished(): waits until the graphics card has drawn everything
function setupQuality({ rend, daylight, select, redraw, most = 4096, finished = null, key = 'plan2tour-quality', viewport = () => rend.domElement }) {
  const SLOW = 40, LIMIT = 45, BUSY = 28, EASY = 12, KEY = key, FOUND = KEY + '-found';
  let sharp = Math.min(globalThis.devicePixelRatio || 1, 2), low = sharp, top = sharp;
  // Recheck when rotating a phone, moving to another display or resizing Studio.
  // Full detail stays available at rest. On a 4K screen even one pixel per CSS
  // pixel can be too costly, so keep a further reduction available below the cap.
  const touch = globalThis.matchMedia?.('(pointer: coarse)');
  let pixels = -1, coarse;
  const measure = () => {
    const canvas = viewport(), area = canvas.clientWidth * canvas.clientHeight || 0;
    const density = Math.min(globalThis.devicePixelRatio || 1, 2);
    if (area === pixels && sharp === density && coarse === touch?.matches) return;
    pixels = area; sharp = density; coarse = touch?.matches;
    const budget = coarse ? 1200000 : 4000000;
    top = area ? Math.min(sharp, Math.max(.5, Math.sqrt(budget / area))) : sharp;
    low = Math.min(top, Math.max(Math.min(.7, top * .75), top / 2));
  };
  const movingRatio = () => top - (top - low) * level() / 2;
  const last = 2, end = last + (daylight ? 1 : 0);
  let mode = 'auto', step = 0, plain = false, ratio = sharp, gaps = [], idle = [], still = 0, moved = false, was = 0, rest = 0, first = 0, limited = false, saving = false, beat = 0;
  let easy = 0, revision = 0;
  const draw = r => { if (r !== ratio) { ratio = r; rend?.setPixelRatio(r); } };
  const shadows = simple => { if (simple !== plain) { plain = simple; daylight?.detail(simple ? Math.min(1024, most) : most); } };
  const level = () => Math.max(Math.min(step, last), saving ? 1 : 0), middle = list => list.sort((a, b) => a - b)[list.length >> 1];
  const go = n => { step = n; shadows(n > last); redraw(true); };
  const read = key => { try { return localStorage.getItem(key); } catch (e) { return null; /* not allowed here: the choice lasts for this visit */ } }, write = (key, v) => { try { localStorage.setItem(key, v); } catch (e) { /* as above */ } };
  const use = m => {
    measure();
    revision++; easy = still = was = first = beat = 0;
    mode = ['high', 'fast'].includes(m) ? m : 'auto'; select.value = mode; gaps = []; idle = []; moved = false; limited = saving = false;
    if (mode === 'auto') { go(Math.min(end, Math.max(0, Math.floor(+read(FOUND)) || 0))); draw(sharp); } else { step = 0; shadows(mode === 'fast'); draw(mode === 'fast' ? low : sharp); redraw(true); } };
  const down = () => { go(step + 1); if (!saving) write(FOUND, step); };
  // While the tour loads: how long the graphics card takes for a picture. show() draws one. It takes about a second at most
  const trial = async show => {
    if (mode !== 'auto' || !finished) return;
    const started = revision, until = performance.now() + 1000; let up = false, fell = false;
    const cost = async () => { draw(movingRatio()); const all = []; for (let i = 0; i < 7; i++) { const t = performance.now(); show(); await finished(); if (revision !== started) return; if (i > 1) all.push(performance.now() - t); if (all.length > 1 && performance.now() > until) break; } return middle(all); };
    try {
      while (performance.now() < until) {
        const ms = await cost();
        if (revision !== started) return;
        if (ms > BUSY && step < end) { go(step + 1); if (up) break; fell = true; }
        else if (ms < EASY && step && !fell) { go(step - 1); up = true; }
        else break;
      }
      write(FOUND, step);
    } catch (e) { /* the graphics card was lost: the tour says so itself */ }
    if (revision === started) { draw(sharp); redraw(true); }
  };
  const full = () => { if (mode === 'auto') { go(0); draw(sharp); } }; // for a picture to keep, whatever this device can do
  // Called before every picture. dirty: something moved. Returns whether to draw.
  const frame = (t, dirty) => {
    const gap = t - was; was = t;
    if (dirty) measure();
    if (mode !== 'auto') {
      if (dirty) draw(mode === 'high' ? sharp : low);
      return dirty;
    }
    if (gap >= 1000 || gap <= 0) { gaps = []; idle = []; easy = still = 0; moved = false; }
    if (!dirty) { // standing still: one sharp picture
      moved = false;
      if (t - rest > 250) { gaps = []; easy = 0; }
      if (++still > 10 && gap < 200) idle.push(gap);
      if (idle.length >= 30) { beat = middle(idle); saving = beat > BUSY && idle[24] - idle[5] < beat * .3; if (!saving) limited = false; idle = []; } // steadily slow with nothing to do: the browser holds back
      if (ratio === sharp || t - rest < 250) return false;
      draw(sharp); return true;
    }
    still = 0; idle = [];
    if (moved && gap < 1000) gaps.push(gap); // longer: the page was in the background
    if (gaps.length >= 10 && gaps.reduce((a, b) => a + b) > 700) {
      const mid = middle(gaps);
      // Recovery needs four good windows, while a single slow one can
      // lower detail. Avoid bouncing between settings at the threshold.
      easy = step && !saving && mid <= 20 && gaps[Math.floor(gaps.length * .9)] < BUSY ? easy + 1 : 0;
      if (!step) first = mid;
      // Fewer pixels made no difference, at a pace that phones use to save their battery: not a slow device
      if (step === last && !saving && first > SLOW && mid < LIMIT && mid > first * .95) { limited = saving = true; beat = mid; go(0); write(FOUND, 0); }
      else if (mid > (saving ? Math.max(LIMIT, beat * 1.3) : SLOW) && step < end) down();
      else if (easy >= 4) { easy = 0; go(step - 1); write(FOUND, step); }
      gaps = [];
    }
    moved = true; rest = t; draw(movingRatio());
    return true;
  };
  select.onchange = () => { use(select.value); write(KEY, mode); };
  use(read(KEY));
  const resize = () => {
    measure();
    if (mode !== 'auto' || !moved) draw(mode === 'fast' ? low : sharp);
  };
  return { frame, trial, full, resize, state: () => ({ mode, step, level: level(), ratio, plain, simple: plain || (mode === 'auto' && step === end), sharp, low, limited, saving, beat }) };
}
