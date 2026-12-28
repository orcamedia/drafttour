// Someone to compare the rooms with: 1.70 m tall, drawn here without any model file. The person stands where the visitor
// stands and walks when the visitor walks, and the picture is taken from behind them. Metres, y up. The figure looks to +z.
function setupPerson({ T, parent, baked }) {
  const TALL = 1.7, HIP = .88, THIGH = .43, SHIN = .45, BACK = 2.3, SIDE = .32, CLOSE = .75;
  const root = new T.Group(), body = new T.Bone(), light = { value: new T.Vector3(1, 1, 1) }; root.visible = false; parent.add(root); root.add(body);
  const paint = (color, roughness) => {
    const m = new T.MeshStandardMaterial({ color, roughness });
    if (baked) { // baked rooms have no lamps for things that move: the light of the floor there, or of the garden, softer from below
      m.defines = { ...m.defines, USE_VLIGHT: '' };
      m.onBeforeCompile = s => { s.uniforms.here = light; s.vertexShader = 'uniform vec3 here;varying vec3 vLight;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvec3 way=normalize(mat3(modelMatrix)*objectNormal);vLight=here*(.62+.3*way.y+.12*dot(way,vec3(.64,0.,.77)));'); s.fragmentShader = 'varying vec3 vLight;\n' + s.fragmentShader; };
    }
    return m;
  };
  const wear = { skin: ['#b98765', .6], hair: ['#35251c', .8], top: ['#d9d1c3', .95], legs: ['#40403f', .9], shoes: ['#6f4a37', .5], eyes: ['#2a211c', .3] };

  // ---------- the body, made when it is first asked for. Every piece is the surface where a rule gives 0: less inside, more outside
  const { hypot, min, max, sin, cos } = Math, clamp = v => max(0, min(1, v)), ease = (a, b, v) => { v = clamp((v - a) / (b - a)); return v * v * (3 - 2 * v); };
  const join = (a, b, k) => { const h = clamp(.5 + .5 * (b - a) / k); return b + (a - b) * h - k * h * (1 - h); }; // two shapes that flow into each other over k
  const tube = (a, b, r0, r1 = r0) => { const d = b.map((v, i) => v - a[i]), l = d.reduce((s, v) => s + v * v, 0); return (x, y, z) => { const t = clamp(((x - a[0]) * d[0] + (y - a[1]) * d[1] + (z - a[2]) * d[2]) / l); return hypot(x - a[0] - d[0] * t, y - a[1] - d[1] * t, z - a[2] - d[2] * t) - r0 - (r1 - r0) * t; }; };
  const egg = (cx, cy, cz, rx, ry, rz) => (x, y, z) => (hypot((x - cx) / rx, (y - cy) / ry, (z - cz) / rz) - 1) * min(rx, ry, rz);
  // ellipses above one another: [height, half width, how far back, how far forward, middle], with a smooth line through them
  const stack = rows => { const low = rows[0][0], high = rows.at(-1)[0]; return (x, y, z) => { const v = max(low, min(high, y)); let i = 0; while (i < rows.length - 2 && v > rows[i + 1][0]) i++; const p = rows[max(0, i - 1)], q = rows[i], r = rows[i + 1], s = rows[min(rows.length - 1, i + 2)], t = (v - q[0]) / (r[0] - q[0]);
    const at = k => { const [a, b, c, d] = [p, q, r, s].map(w => w[k] ?? 0); return b + .5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))); }, w = at(1), m = z - at(4), l = at(m < 0 ? 2 : 3); return max((hypot(x / w, m / l) - 1) * min(w, l), y - high, low - y); }; };
  // The surface of f inside a box, by surface nets: one corner in every cell that the surface crosses, and a square across every edge that it cuts
  const surface = (f, [x0, y0, z0], [x1, y1, z1], size) => {
    const n = [x1 - x0, y1 - y0, z1 - z0].map(v => Math.ceil(v / size) + 1), V = new Float32Array(n[0] * n[1] * n[2]), id = (i, j, k) => i + n[0] * (j + n[1] * k), cell = new Int32Array(V.length).fill(-1), P = [], I = [];
    for (let k = 0; k < n[2]; k++) for (let j = 0; j < n[1]; j++) for (let i = 0; i < n[0]; i++) V[id(i, j, k)] = f(x0 + i * size, y0 + j * size, z0 + k * size);
    const step = [1, n[0], n[0] * n[1]], corner = [0, 1, 2, 3, 4, 5, 6, 7].map(c => [c & 1, c >> 1 & 1, c >> 2]), edges = []; for (let a = 0; a < 8; a++) for (const b of [1, 2, 4]) if (!(a & b)) edges.push([a, a | b]);
    for (let k = 0; k < n[2] - 1; k++) for (let j = 0; j < n[1] - 1; j++) for (let i = 0; i < n[0] - 1; i++) { const at = id(i, j, k), v = corner.map(([a, b, c]) => V[at + a + b * step[1] + c * step[2]]); let s = [0, 0, 0], m = 0;
      for (const [a, b] of edges) if (v[a] < 0 !== v[b] < 0) { const t = v[a] / (v[a] - v[b]); for (let q = 0; q < 3; q++) s[q] += corner[a][q] + (corner[b][q] - corner[a][q]) * t; m++; }
      if (m) { cell[at] = P.length / 3; P.push(x0 + (i + s[0] / m) * size, y0 + (j + s[1] / m) * size, z0 + (k + s[2] / m) * size); } }
    for (let k = 1; k < n[2] - 1; k++) for (let j = 1; j < n[1] - 1; j++) for (let i = 1; i < n[0] - 1; i++) { const at = id(i, j, k), inside = V[at] < 0; for (let a = 0; a < 3; a++) if (inside !== V[at + step[a]] < 0) { const u = step[(a + 1) % 3], w = step[(a + 2) % 3], q = [cell[at - u - w], cell[at - w], cell[at], cell[at - u]]; if (!inside) q.reverse(); I.push(q[0], q[1], q[2], q[0], q[2], q[3]); } }
    const N = [], e = size * .6; for (let i = 0; i < P.length; i += 3) { const [x, y, z] = P.slice(i, i + 3), g = [f(x + e, y, z) - f(x - e, y, z), f(x, y + e, z) - f(x, y - e, z), f(x, y, z + e) - f(x, y, z - e)], l = hypot(...g) || 1; N.push(g[0] / l, g[1] / l, g[2] / l); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); g.setIndex(I); return g; };

  // The bones. The body is made with its arms held away from it, so that a sleeve does not grow into the side
  const OUT = .55, ARM = .275, NECK = 1.36, legs = [], arms = [], bones = [body];
  const bone = (to, x, y, z = 0) => { const b = new T.Bone(); b.position.set(x, y, z); to.add(b); return bones.push(b) - 1; };
  for (const s of [-1, 1]) { const hip = bone(body, s * .087, HIP), knee = bone(bones[hip], 0, -THIGH), shoulder = bone(body, s * .165, NECK); bones[shoulder].rotation.z = s * OUT; const elbow = bone(bones[shoulder], 0, -ARM); legs.push({ hip, knee, s }); arms.push({ shoulder, elbow, s }); }
  const onArm = (s, t, side = 0, z = 0) => [s * (.165 + t * sin(OUT) + side * cos(OUT)), NECK - t * cos(OUT) + side * sin(OUT), z]; // t along the arm from the shoulder
  let made = false; const make = () => {
    made = true; root.updateMatrixWorld(true); const skeleton = new T.Skeleton(bones), colours = Object.fromEntries(Object.entries(wear).map(([k, v]) => [k, paint(...v)]));
    const put = (mat, geo, weigh) => { const P = geo.attributes.position, A = new Uint16Array(P.count * 4), B = new Float32Array(P.count * 4); for (let i = 0; i < P.count; i++) weigh(P.getX(i), P.getY(i), P.getZ(i)).filter(q => q[1] > 0).slice(0, 4).forEach(([b, w], k) => { A[4 * i + k] = b; B[4 * i + k] = w; });
      geo.setAttribute('skinIndex', new T.BufferAttribute(A, 4)); geo.setAttribute('skinWeight', new T.BufferAttribute(B, 4)); const m = new T.SkinnedMesh(geo, colours[mat]); m.normalizeSkinWeights(); m.castShadow = m.receiveShadow = !baked; m.frustumCulled = false; root.add(m); m.bind(skeleton, root.matrixWorld); };
    const still = () => [[0, 1]];
    const ofArm = (x, y) => { const { shoulder, elbow } = arms[x < 0 ? 0 : 1], u = Math.abs(x) - .165, v = NECK - y, t = u * sin(OUT) + v * cos(OUT), side = u * cos(OUT) - v * sin(OUT), up = ease(-.05, .07, t) * ease(-.125, -.055, side) * ease(.1, .17, Math.abs(x)), low = ease(ARM - .045, ARM + .045, t); return [[0, 1 - up], [shoulder, up * (1 - low)], [elbow, up * low]]; };
    const ofLeg = (x, y) => { const right = ease(-.018, .018, x), up = 1 - ease(HIP - .11, HIP + .03, y), low = 1 - ease(HIP - THIGH - .05, HIP - THIGH + .05, y); return [[0, 1 - up], ...legs.flatMap(({ hip, knee, s }) => { const w = up * (s > 0 ? right : 1 - right); return [[hip, w * (1 - low)], [knee, w * low]]; }).filter(q => q[1] > .001)]; };
    // a jumper: the trunk with two sleeves
    const trunk = stack([[.845, .171, .126, .116], [.9, .17, .125, .117], [1, .16, .113, .113], [1.08, .156, .108, .114], [1.18, .163, .111, .122], [1.27, .168, .114, .122], [1.34, .158, .106, .108], [1.39, .118, .088, .084], [1.425, .078, .069, .062], [1.455, .063, .061, .053]]);
    const sleeves = [-1, 1].map(s => [tube([s * .09, 1.372, -.008], onArm(s, .01), .046, .048), tube(onArm(s, 0), onArm(s, ARM), .049, .041), tube(onArm(s, ARM), onArm(s, .49), .041, .033)]);
    const cuff = (x, y) => (Math.abs(x) - .165) * sin(OUT) + (NECK - y) * cos(OUT) - .487;
    put('top', surface((x, y, z) => { const [a, b, c] = sleeves[x < 0 ? 0 : 1]; return max(join(trunk(x, y, z), join(a(x, y, z), join(b(x, y, z), c(x, y, z), .02), .03), .045), cuff(x, y), .845 - y); }, [-.5, .82, -.16], [.5, 1.48, .16], .0095), ofArm);
    // trousers
    const seat = stack([[.74, .1, .075, .07], [.8, .15, .108, .095], [.87, .161, .117, .106], [.93, .152, .108, .102]]), trouser = [-1, 1].map(s => stack([[.07, .049, .055, .05, -.002], [.2, .052, .059, .052, -.004], [.36, .058, .067, .06, -.003], [.45, .061, .063, .067], [.58, .069, .074, .076], [.74, .081, .094, .09], [.84, .083, .102, .096]]));
    put('legs', surface((x, y, z) => join(seat(x, y, z), min(trouser[0](x + .087 - .01 * ease(.5, .1, y), y, z), trouser[1](x - .087 + .01 * ease(.5, .1, y), y, z)), .025), [-.19, .05, -.14], [.19, .95, .13], .0095), ofLeg);
    for (const s of [-1, 1]) { const { knee } = legs[s < 0 ? 0 : 1], { elbow } = arms[s < 0 ? 0 : 1], fx = s * .08;
      const shoe = (x, y, z) => { const toe = egg(fx + s * .004, .02, .1, .046, .046, .088)(x, y, z), heel = egg(fx, .035, -.018, .038, .07, .056)(x, y, z); return max(join(toe, heel, .05), -y); };
      put('shoes', surface(shoe, [fx - .07, -.012, -.09], [fx + .07, .12, .2], .006), () => [[knee, 1]]);
      // a hand that hangs with its thumb to the front
      const palm = [tube(onArm(s, .47), onArm(s, .52), .023, .02), tube(onArm(s, .535, -s * 0, -.012), onArm(s, .575, 0, -.014), .017), tube(onArm(s, .535, 0, .014), onArm(s, .575, 0, .018), .017)], fingers = [-.027, -.009, .009, .026].map((z, i) => tube(onArm(s, .58, 0, z), onArm(s, [.64, .66, .663, .647][i], -.012, z * .85), .0092, .0072)), thumb = tube(onArm(s, .535, -.004, .022), onArm(s, .597, -.014, .046), .0115, .0085);
      const box = [onArm(s, .45, -.05), onArm(s, .45, .05), onArm(s, .7, -.05), onArm(s, .7, .05)], ends = k => [min(...box.map(p => p[k])), max(...box.map(p => p[k]))], [ax, bx] = ends(0), [ay, by] = ends(1);
      put('skin', surface((x, y, z) => join(fingers.reduce((d, f) => join(d, f(x, y, z), .004), join(palm[0](x, y, z), join(palm[1](x, y, z), palm[2](x, y, z), .02), .02)), thumb(x, y, z), .012), [ax, ay, -.06], [bx, by, .07], .0045), () => [[elbow, 1]]); }
    // the head
    const skull = egg(0, 1.612, -.012, .074, .092, .092), jaw = egg(0, 1.555, .024, .052, .062, .058), neck = tube([0, 1.4, -.012], [0, 1.54, -.004], .05, .047), nose = tube([0, 1.6, .083], [0, 1.572, .096], .006, .0105), ears = [-1, 1].map(s => egg(s * .074, 1.588, -.006, .009, .027, .017));
    const lips = egg(0, 1.539, .073, .02, .007, .009), brow = egg(0, 1.617, .062, .048, .01, .014);
    put('skin', surface((x, y, z) => join(join(join(join(join(skull(x, y, z), jaw(x, y, z), .045), neck(x, y, z), .03), nose(x, y, z), .014), min(ears[0](x, y, z), ears[1](x, y, z)), .008), min(lips(x, y, z), brow(x, y, z)), .012), [-.1, 1.4, -.13], [.1, 1.72, .125], .0055), still);
    const cap = egg(0, 1.622, -.019, .083, .101, .1), nape = egg(0, 1.555, -.052, .06, .06, .05), faceless = egg(0, 1.545, .085, .086, .118, .1);
    put('hair', surface((x, y, z) => { const cut = -faceless(x, y, z), h = clamp(.5 - .5 * (cut - join(cap(x, y, z), nape(x, y, z), .04)) / .012), d = join(cap(x, y, z), nape(x, y, z), .04); return cut + (d - cut) * h + .012 * h * (1 - h); }, [-.11, 1.46, -.14], [.11, 1.74, .11], .0055), still);
    for (const s of [-1, 1]) put('eyes', new T.SphereGeometry(1, 12, 8).scale(.0075, .0052, .004).translate(s * .028, 1.6, .0765), still);
  };
  // what keeps the feet on the floor: a soft shadow
  { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'), q = g.createRadialGradient(64, 64, 4, 64, 64, 64); q.addColorStop(0, 'rgba(20,14,8,.55)'); q.addColorStop(.45, 'rgba(20,14,8,.25)'); q.addColorStop(1, 'rgba(20,14,8,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128);
    const m = new T.Mesh(new T.PlaneGeometry(.95, .8).rotateX(-Math.PI / 2), new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false })); m.position.y = .014; m.renderOrder = 1; root.add(m); }

  let on = false, heading = 0, phase = 0, pace = 0, back = BACK, was = null;
  const pose = () => {
    const swing = legs.map(({ s }) => { const p = phase + (s > 0 ? Math.PI : 0); return { fore: (.44 * Math.sin(p) + .03) * pace, bend: (.12 + .78 * Math.max(0, Math.cos(p)) ** 1.3) * pace }; });
    legs.forEach(({ hip, knee }, i) => { bones[hip].rotation.x = -swing[i].fore; bones[knee].rotation.x = swing[i].bend; });
    arms.forEach(({ shoulder: a, elbow: b, s }, i) => { const shoulder = bones[a], elbow = bones[b]; shoulder.rotation.z = s * .13; elbow.rotation.z = -s * .05; shoulder.rotation.x = -.04 + .42 * pace * Math.sin(phase + (arms[i].s > 0 ? Math.PI : 0)); elbow.rotation.x = -.16 - .3 * pace; });
    body.position.y = Math.max(...swing.map(({ fore, bend }) => THIGH * Math.cos(fore) + SHIN * Math.cos(fore - bend))) - HIP; // the lower foot is on the floor
    body.rotation.x = .035 * pace; root.rotation.y = heading;
  };
  const turnTo = yaw => { heading = yaw + Math.PI; pose(); };
  // Follows x, z on a floor at height y. yaw: where the visitor looks. Returns whether something moved.
  const step = (dt, x, y, z, yaw) => {
    if (!on) return false;
    const [a, b, c] = was || [x, y, z], dx = x - a, dz = z - c, far = Math.hypot(dx, dz), fresh = !was || far > .6 || Math.abs(y - b) > .6; was = [x, y, z];
    root.position.set(x, y, z);
    if (fresh) { pace = 0; back = BACK; turnTo(yaw); return true; }
    const moving = far > 1e-4, old = pace;
    pace += ((moving ? 1 : 0) - pace) * Math.min(1, dt * (moving ? 9 : 7)); if (!moving && pace < .01) pace = 0;
    if (moving) { const to = Math.atan2(dx, dz); heading += Math.atan2(Math.sin(to - heading), Math.cos(to - heading)) * Math.min(1, dt * 9); phase += far * 4.3; }
    if (!moving && !old) return false;
    pose(); return true;
  };
  // The place of the camera, behind the person and a little to their right. reach(from, to): how far it can go that way before something is in between
  const from = new T.Vector3(), to = new T.Vector3();
  const camera = (cam, yaw, pitch, reach) => {
    const c = Math.cos(pitch), r = [Math.cos(yaw), -Math.sin(yaw)]; from.copy(root.position); from.y += 1.52;
    to.set(Math.sin(yaw) * c * BACK + r[0] * SIDE, -Math.sin(pitch) * BACK + .12, Math.cos(yaw) * c * BACK + r[1] * SIDE); const long = to.length(); to.divideScalar(long);
    const free = Math.max(0, Math.min(long, reach(from, to, long + .2) - .2)), old = back; back = free < back ? free : back + (free - back) * .14; if (Math.abs(free - back) < .01) back = free;
    if (back < CLOSE) cam.position.set(root.position.x, root.position.y + 1.6, root.position.z); else cam.position.copy(from).addScaledVector(to, back); // no room behind: through their eyes
    return back !== old || back !== free;
  };
  return { step, camera, turnTo, tall: TALL, on: () => on, use: v => { if (v && !made) make(); on = v; was = null; root.visible = v; },
    near: () => on && back < CLOSE, show: v => { root.visible = on && v; }, shine: (r, g, b) => light.value.set(r, g, b), state: () => ({ on, light: light.value.toArray(), shown: root.visible, at: root.position.toArray(), heading, pace, back }) };
}
