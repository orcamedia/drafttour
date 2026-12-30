// Mirrors that show the room. Someone who stands in front of one sees the room from as far behind the glass as they stand before it.
// The glass itself is the picture frame of that second camera, so its picture fits the glass exactly and nothing behind the wall gets in.
// It is drawn only for the nearest mirrors in view. Any other mirror keeps the plain sheen it has in scene.js.
function setupMirrors({ T, rend, scene, cam }) {
  const NEAR = .05, FAR = 6, MOST = 2, list = [], eye = new T.PerspectiveCamera(), view = new T.Frustum(), m4 = new T.Matrix4(), ball = new T.Sphere(), at = new T.Vector3(), seen = new T.Vector3();
  eye.matrixAutoUpdate = false; eye.matrixWorldAutoUpdate = false; eye.coordinateSystem = rend.coordinateSystem;
  const add = (group, { m, x, y0, y1, z, r, arch }) => {
    const s = new T.Shape(), top = arch ? y1 - r : y1;
    s.moveTo(x - r, y0); s.lineTo(x + r, y0); s.lineTo(x + r, top); if (arch) s.absarc(x, top, r, 0, Math.PI, false); else s.lineTo(x - r, top); s.lineTo(x - r, y0);
    const geo = new T.ShapeGeometry(s, 32), p = geo.attributes.position, uv = geo.attributes.uv, mesh = new T.Mesh(geo, new T.MeshBasicMaterial({ color: 0xf1f5f3 }));
    for (let i = 0; i < p.count; i++) { const v = (p.getY(i) - y0) / (y1 - y0); uv.setXY(i, 1 - (p.getX(i) - x + r) / (2 * r), rend.isWebGLRenderer ? v : 1 - v); } // the picture is taken from behind, so left is right. WebGPURenderer keeps pictures top down
    mesh.matrixAutoUpdate = false; mesh.matrix.fromArray(m).multiply(m4.makeTranslation(0, 0, z)); mesh.visible = false; group.add(mesh);
    list.push({ mesh, group, x, r, y0, y1 });
  };
  const rest = () => { for (const q of list) q.mesh.visible = false; };
  const shown = o => { for (; o; o = o.parent) if (!o.visible) return false; return true; };
  // Before each picture. inside: someone walks through the rooms. fast: fewer pixels
  const draw = (inside, fast) => {
    rest(); if (!inside || !list.length || rend.xr?.isPresenting) return;
    view.setFromProjectionMatrix(m4.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse), rend.coordinateSystem); seen.setFromMatrixPosition(cam.matrixWorld);
    const near = [];
    for (const q of list) {
      if (!shown(q.group)) continue;
      q.mesh.updateWorldMatrix(true, false); q.to = q.mesh.matrixWorld.clone().invert(); at.copy(seen).applyMatrix4(q.to); // where the visitor stands, as the mirror sees it
      ball.center.set(q.x, (q.y0 + q.y1) / 2, 0).applyMatrix4(q.mesh.matrixWorld); ball.radius = Math.hypot(q.r, (q.y1 - q.y0) / 2);
      const d = seen.distanceTo(ball.center); if (at.z > NEAR && d < FAR && view.intersectsSphere(ball)) near.push({ q, d, at: at.clone() });
    }
    near.sort((a, b) => a.d - b.d);
    const old = rend.getRenderTarget();
    for (const { q, at } of near.slice(0, MOST)) take(q, at, fast);
    rend.setRenderTarget(old);
    for (const { q } of near.slice(0, MOST)) q.mesh.visible = true;
  };
  // While the tour loads: the picture of one mirror, and one with that mirror in it, so that nothing has to be prepared when someone comes near
  const warm = show => { const q = list.find(q => shown(q.group)), old = rend.getRenderTarget(); if (!q) return; q.mesh.updateWorldMatrix(true, false); take(q, at.set(q.x, (q.y0 + q.y1) / 2, 1)); rend.setRenderTarget(old); q.mesh.visible = true; show(); rest(); };
  const take = (q, at, fast) => {
    const high = fast ? 480 : 960, size = [Math.round(high * 2 * q.r / (q.y1 - q.y0)), high];
    if (!q.sheet) { q.sheet = new (rend.isWebGLRenderer ? T.WebGLRenderTarget : T.RenderTarget)(...size, { type: T.HalfFloatType, samples: 4 }); q.mesh.material.map = q.sheet.texture; q.mesh.material.needsUpdate = true; }
    else if (q.sheet.height !== high) q.sheet.setSize(...size);
    // it stands behind the glass and looks out of it, so its right is the left of the mirror
    eye.matrixWorld.copy(q.mesh.matrixWorld).multiply(m4.makeTranslation(at.x, at.y, -at.z)).multiply(m4.makeRotationY(Math.PI)); eye.matrixWorldInverse.copy(eye.matrixWorld).invert();
    const n = at.z + .001; eye.projectionMatrix.makePerspective(at.x - q.x - q.r, at.x - q.x + q.r, q.y1 - at.y, q.y0 - at.y, n, n + 60, rend.coordinateSystem); eye.projectionMatrixInverse.copy(eye.projectionMatrix).invert();
    rend.setRenderTarget(q.sheet); const back = lightPanes(); try { rend.render(scene, eye); } finally { back(); }
  };
  // Glass that bends the light needs a copy of the picture so far, and that copy is made anew whenever the size changes: twice in each frame, with a mirror in view. In a mirror the panes are light ones
  let panes = null; const light = new Map();
  const lightPanes = () => {
    if (!panes) { panes = []; scene.traverse(o => { if (o.isMesh && o.material?.userData?.pane) panes.push(o); }); }
    const was = panes.map(o => o.material);
    for (const o of panes) { const m = o.material; if (!light.has(m)) { const easy = m.clone(); glassQuality(easy, true); light.set(m, easy); } const easy = light.get(m); if (easy.envMap !== m.envMap) { easy.envMap = m.envMap; easy.needsUpdate = true; } easy.envMapIntensity = m.envMapIntensity; easy.envMapRotation.copy(m.envMapRotation); o.material = easy; }
    return () => panes.forEach((o, i) => { o.material = was[i]; });
  };
  return { add, draw, rest, warm, dispose: () => { for (const q of list) q.sheet?.dispose(); for (const m of light.values()) m.dispose(); }, count: () => list.filter(q => q.mesh.visible).length };
}
