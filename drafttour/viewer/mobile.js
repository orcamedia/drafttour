// Keep the normal controls available when full screen or sensors are unavailable.
function setupMobileWalk({ T, me, $, say, redraw, release, manual }) {
  const bar = $('walkOptions'), expand = $('expandWalk'), motion = $('motionLook'), centre = $('levelLook');
  let full = false, native = false, enabled = false, previous = null, generation = 0, timer;
  const orientation = window.DeviceOrientationEvent;
  motion.hidden = !(window.isSecureContext && orientation && navigator.maxTouchPoints);
  const label = (button, on, text) => {
    button.setAttribute('aria-pressed', String(on));
    SPEECH.label(button, 'aria-label', text);
    SPEECH.label(button, 'data-tip', text);
  };
  function focus(on) {
    full = on;
    document.body.classList.toggle('focusWalk', on);
    label(expand, on, on ? 'Exit full view' : 'Full view');
    release();
    if (!on) {
      if (native && document.fullscreenElement === document.documentElement)
        document.exitFullscreen().catch(() => {});
      native = false;
    }
  }
  expand.onclick = async () => {
    focus(!full);
    say('');
    if (!full || !document.fullscreenEnabled || document.fullscreenElement) return;
    try {
      await document.documentElement.requestFullscreen();
      native = true;
      if (!full) focus(false);
    } catch { /* The page still fills the available viewport. */ }
  };
  document.addEventListener('fullscreenchange', () => {
    if (native && !document.fullscreenElement) focus(false);
  });
  window.addEventListener('keydown', e => { if (full && e.key === 'Escape') focus(false); });

  // The back of the phone points along its negative Z axis. Screen rotation
  // rolls around that axis, so the same heading works in either orientation.
  const euler = new T.Euler(), direction = new T.Vector3();
  function sample({ alpha, beta, gamma }) {
    if (!enabled || ![alpha, beta, gamma].every(Number.isFinite)) return;
    const rad = Math.PI / 180;
    direction.set(0, -1, 0).applyEuler(euler.set(beta * rad, alpha * rad, -gamma * rad, 'YXZ'));
    if (Math.abs(direction.y) > .995) { previous = null; return; }
    clearTimeout(timer);
    const yaw = Math.atan2(-direction.x, -direction.z), pitch = Math.asin(direction.y);
    if (previous && manual()) {
      const change = yaw - previous.yaw;
      me.yaw += Math.atan2(Math.sin(change), Math.cos(change));
      me.pitch = Math.max(-1.2, Math.min(1.1, me.pitch + pitch - previous.pitch));
      redraw();
    }
    previous = { yaw, pitch };
  }
  function stop() {
    generation++;
    enabled = false;
    previous = null;
    clearTimeout(timer);
    window.removeEventListener('deviceorientation', sample);
    label(motion, false, 'Look around by turning the phone');
    centre.hidden = true;
  }
  motion.onclick = async () => {
    if (enabled) { stop(); say(''); return; }
    const id = ++generation;
    try {
      if (orientation.requestPermission && await orientation.requestPermission() !== 'granted') throw Error();
      if (id !== generation) return;
      enabled = true;
      label(motion, true, 'Stop looking by turning the phone');
      centre.hidden = false;
      say('');
      window.addEventListener('deviceorientation', sample);
      timer = setTimeout(() => { stop(); say(SPEECH.say('No motion readings. Drag to look around.')); }, 4000);
    } catch {
      if (id === generation) { stop(); say(SPEECH.say('Motion unavailable. Drag to look around.')); }
    }
  };
  centre.onclick = () => { previous = null; me.pitch = 0; redraw(); };
  window.addEventListener('orientationchange', () => { previous = null; });
  const pause = () => { release(); stop(); };
  window.addEventListener('blur', () => { release(); previous = null; });
  window.addEventListener('pagehide', pause);
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
  return {
    update(walking) {
      bar.hidden = !walking;
      if (!walking) { stop(); if (full) focus(false); }
    }
  };
}

// Each pad owns a single pointer, so two thumbs can move and turn independently.
function bindWalkStick(pad, put, begin, redraw) {
  let id = null;
  const knob = pad.firstElementChild;
  function move(e) {
    if (id !== e.pointerId) return;
    const box = pad.getBoundingClientRect(), radius = box.width / 2;
    if (!radius) return;
    const x = (e.clientX - box.left) / radius - 1, y = (e.clientY - box.top) / radius - 1;
    const length = Math.max(1, Math.hypot(x, y));
    put([x / length, y / length]);
    knob.style.transform = 'translate(' + x / length * radius * .55 + 'px,' + y / length * radius * .55 + 'px)';
    redraw();
  }
  function reset() {
    id = null;
    put([0, 0]);
    knob.style.transform = '';
  }
  pad.addEventListener('pointerdown', e => {
    if (id !== null || e.button !== 0) return;
    id = e.pointerId;
    pad.setPointerCapture(id);
    begin();
    move(e);
  });
  pad.addEventListener('pointermove', move);
  for (const type of ['lostpointercapture', 'pointerup', 'pointercancel'])
    pad.addEventListener(type, e => { if (id === e.pointerId) reset(); });
  pad.addEventListener('contextmenu', e => e.preventDefault());
  return reset;
}
