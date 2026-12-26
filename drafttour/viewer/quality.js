// Picture quality, chosen by the visitor. High is always sharp. Fast draws fewer pixels and simpler shadows.
// Auto starts sharp. When the picture moves too slowly it is drawn with fewer pixels, until it stands still again.
function setupQuality({ rend, daylight, select, redraw, most = 4096 }) {
  const SLOW = 40, LIMIT = 45, sharp = Math.min(devicePixelRatio || 1, 2), low = Math.max(.7, sharp / 2), steps = [sharp, (sharp + low) / 2, low], KEY = 'plan2tour-quality';
  let mode = 'auto', level = 0, plain = false, ratio = sharp, gaps = [], moved = false, last = 0, rest = 0, first = 0, limited = false;
  const draw = r => { if (r !== ratio) { ratio = r; rend.setPixelRatio(r); } };
  const shadows = simple => { if (simple !== plain) { plain = simple; daylight?.detail(simple ? Math.min(1024, most) : most); } };
  const use = m => { mode = ['high', 'fast'].includes(m) ? m : 'auto'; select.value = mode; level = 0; gaps = []; moved = false; limited = false; shadows(mode === 'fast'); draw(mode === 'fast' ? low : sharp); redraw(true); };
  // Called before every picture. dirty: something moved. Returns whether to draw.
  const frame = (t, dirty) => {
    const gap = t - last; last = t;
    if (mode !== 'auto') return dirty;
    if (!dirty) { // standing still: one sharp picture
      moved = false;
      if (ratio === sharp || t - rest < 250) return false;
      draw(sharp); return true;
    }
    if (moved && gap < 1000) gaps.push(gap); // longer: the page was in the background
    if (gaps.length >= 10 && gaps.reduce((a, b) => a + b) > 700) {
      const mid = gaps.sort((a, b) => a - b)[gaps.length >> 1];
      if (!level) first = mid;
      // A phone that saves its battery draws no page faster than 24 times a second. Fewer pixels do not help there, so it stays sharp
      if (level === steps.length - 1 && mid < LIMIT && mid > first * .95) { limited = true; level = 0; }
      else if (mid > (limited ? LIMIT : SLOW)) { if (level < steps.length - 1) level++; else if (!plain && daylight) { shadows(true); redraw(true); } }
      gaps = [];
    }
    moved = true; rest = t; draw(steps[level]);
    return true;
  };
  let kept; try { kept = localStorage.getItem(KEY); } catch (e) { /* not allowed here: the choice lasts for this visit */ }
  select.onchange = () => { use(select.value); try { localStorage.setItem(KEY, mode); } catch (e) { /* as above */ } };
  use(kept);
  return { frame, state: () => ({ mode, level, ratio, plain, sharp, low, limited }) };
}
