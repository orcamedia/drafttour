{ // Floor plan viewer, shared by every project. Everything about the building comes from PLAN (plan-data.js), in mm: x right, d down. World is metres: x, y up, z = d.
const $ = i => document.getElementById(i), T = THREE, M = v => v / 1000, stage = $('stage'), cv = $('c');
const ft = mm => { const t = Math.round(mm / 25.4 * 10); return `${Math.floor(t / 120)}' ${(t % 120 / 10).toFixed(1)}"`; };
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;

const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const { X, Y, ceil: CEIL, rooms: ROOMS, items: ITEMS } = PLAN, CX = M(X) / 2, CZ = M(Y) / 2, SIZE = Math.max(M(X), M(Y)), E = PLAN.extent;
const roomAt = (x, d) => ROOMS.find(r => r.rects.some(q => x >= q[0] && x <= q[2] && d >= q[1] && d <= q[3]));

// ---------- renderer, light
let rend;
try { rend = new T.WebGLRenderer({ canvas: cv, antialias: true, alpha: true }); }
catch (e) { $('say').textContent = 'This browser could not start 3D graphics. Try another browser or device.'; throw e; }
rend.setPixelRatio(Math.min(devicePixelRatio, 2)); rend.shadowMap.type = T.PCFSoftShadowMap;
rend.shadowMap.autoUpdate = false; rend.toneMapping = T.ACESFilmicToneMapping;
const scene = new T.Scene(), cam = new T.PerspectiveCamera(40, 1, .05, 300);
let dirty = true; const redraw = sh => { dirty = true; if (sh) rend.shadowMap.needsUpdate = true; };
// simple live light, used until the project has been baked
const hemi = new T.HemisphereLight(0xffffff, 0xd9c3a3, 1);
const sun = new T.DirectionalLight(0xfff0d8, 3); { const k = SIZE / 15.7; const q = 26 * k / Math.hypot(...PLAN.sun); sun.position.set(CX + PLAN.sun[0] * q, PLAN.sun[1] * q, CZ + PLAN.sun[2] * q); sun.target.position.set(CX, 0, CZ); }
Object.assign(sun.shadow.camera, { left: -SIZE * .83, right: SIZE * .83, top: SIZE * .83, bottom: -SIZE * .83, near: 1, far: SIZE * 3.2 + 10 });
sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -.0003; sun.shadow.normalBias = .02;
{ const e = new T.Scene(), add = (c, w, h, l, x, y, z) => { const m = new T.Mesh(new T.BoxGeometry(w, h, l), new T.MeshBasicMaterial({ color: c, side: T.BackSide })); m.material.color.multiplyScalar(w > 9 ? 1 : 7); if (w < 9) m.material.side = T.FrontSide; m.position.set(x, y, z); e.add(m); };
  add(0x8d8880, 10, 5, 10, 0, 0, 0); add(0xffffff, 6, .1, 1, 0, 2.3, -2); add(0xffffff, 6, .1, 1, 0, 2.3, 2); add(0xfff4e4, .1, 3, 6, -4.8, 0, 0);
  const pm = new T.PMREMGenerator(rend); scene.environment = pm.fromScene(e, .04).texture; pm.dispose(); }

// ---------- building and furniture (scene.js), coloured here and lit by the baked light when there is one
const SC = buildScene(T, PLAN), total = SC.parts.reduce((a, p) => a + p.geo.attributes.position.count, 0);
const BAKED = typeof LIGHT !== 'undefined' && LIGHT && LIGHT.n === total ? LIGHT : null, KL = BAKED ? BAKED.top * Math.PI : 0;
if (BAKED) { // surfaces take their light from the maps; reflections fade where the baked light is dim
  T.ShaderChunk.lights_fragment_maps = T.ShaderChunk.lights_fragment_maps.replace('iblIrradiance += getIBLIrradiance( geometryNormal );', '')
    .replace('texture2D( lightMap, vLightMapUv )', '( texture2D( lightMap, vLightMapUv + vec2( .6, .2 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( -.2, .6 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( -.6, -.2 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( .2, -.6 ) / LM ) ) * .25').replace(/\bLM\b/g, 'vec2( textureSize( lightMap, 0 ) )') + `
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
#ifdef USE_VLIGHT
	irradiance += vLight;
#endif
	radiance *= min( 1.0, dot( irradiance, vec3( .1, .17, .05 ) ) );
#endif`; }
else { scene.add(hemi, sun, sun.target); rend.shadowMap.enabled = true; }
const maps = {}, lm = n => { if (!BAKED) return null; n = BAKED[n] ? n : n.replace('0', ''); if (!maps[n]) { const t = maps[n] = new T.Texture(); t.colorSpace = T.SRGBColorSpace; t.flipY = false; t.channel = 1; t.anisotropy = 4; if (n.startsWith('atlas')) { t.generateMipmaps = false; t.minFilter = T.LinearFilter; } } return maps[n]; };

// painted textures, sized in metres
let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647, aniso = rend.capabilities.getMaxAnisotropy();
const tex = (w, h, f, sx, sy) => { const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d'), w, h); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = aniso; if (sx) { t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(1 / sx, 1 / sy); } return t; };
const grain = (g, x, y, w, h, n, rgb) => { g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip(); for (let i = 0; i < n; i++) { const a = y + rnd() * h, b = rnd() * h * .14; rnd(); g.strokeStyle = `rgba(${rgb},${.03 + rnd() * .1})`; g.lineWidth = .6 + rnd() * 2.2; g.beginPath(); g.moveTo(x, a); g.bezierCurveTo(x + w * .3, a + b, x + w * .6, a - b, x + w, a + b * .4); g.stroke(); } g.restore(); };
const mottle = (g, w, h, n, k) => { for (let i = 0; i < n; i++) { const x = rnd() * w, y = rnd() * h, r = 20 + rnd() * 110, c = rnd() > .5 ? '255,255,255' : '120,104,84'; for (const a of [-w, 0, w]) for (const b of [-h, 0, h]) { const X0 = x + a, Y0 = y + b; if (X0 + r < 0 || X0 - r > w || Y0 + r < 0 || Y0 - r > h) continue; const q = g.createRadialGradient(X0, Y0, 0, X0, Y0, r); q.addColorStop(0, `rgba(${c},${k})`); q.addColorStop(1, `rgba(${c},0)`); g.fillStyle = q; g.fillRect(X0 - r, Y0 - r, 2 * r, 2 * r); } } };
const PAINT = {
  wood: c => tex(1024, 512, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); grain(g, 0, 0, w, h, 150, '96,56,22'); grain(g, 0, 0, w, h, 60, '255,230,190'); }, 1.6, .8),
  weave: c => tex(256, 256, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let y = 0; y < h; y += 4) for (let x = 0; x < w; x += 4) { g.fillStyle = `rgba(${rnd() > .5 ? '255,250,240' : '70,58,44'},${rnd() * .16})`; g.fillRect(x, y, (x + y) % 8 ? 4 : 2, (x + y) % 8 ? 2 : 4); } }, .5, .5),
  plaster: c => tex(512, 512, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); mottle(g, w, h, 130, .05); }, 3, 3) };
const hsl = c => { const q = new T.Color(c).getHSL({}, T.SRGBColorSpace); return [q.h * 360, q.s * 100, q.l * 100]; }, [FH, FS, FL] = hsl(SC.MATS.floor.c); // every board varies a little around the floor colour
const planks = tex(2048, 1024, (g, w, h) => { const u = h / 8; for (let r = 0; r < 8; r++) { const L = w / 2, off = rnd() * L, two = [0, 1].map(() => [FH + rnd() * 4 - 2, Math.max(0, FS + rnd() * 7 - 3.5), FL + rnd() * 9 - 4.5]); for (let k = -1; k < 3; k++) { const q = (k + 2) % 2, x = off + k * L, keep = seed; seed = 1000 + r * 37 + q * 911; for (let i = 0; i < 5; i++) rnd(); const [a, b, c] = two[q]; g.fillStyle = `hsl(${a},${b}%,${c}%)`; g.fillRect(x, r * u, L + 1, u); grain(g, x, r * u, L, u, 46, '112,70,30'); grain(g, x, r * u, L, u, 14, '255,232,190'); g.fillStyle = 'rgba(60,36,14,.5)'; g.fillRect(x, r * u, 2, u); g.fillRect(x, r * u, L, 1.6); seed = keep; } } }, 3.2, 1.44);
const tiles = tex(512, 512, (g, w, h) => { g.fillStyle = SC.MATS.tile.c; g.fillRect(0, 0, w, h); mottle(g, w, h, 120, .07); g.strokeStyle = 'rgba(80,78,74,.45)'; g.lineWidth = 3; g.strokeRect(0, 0, w, h); }, .6, .6);
const painted = {}, std = (o, light) => new T.MeshStandardMaterial({ roughness: .9, dithering: true, envMapIntensity: BAKED ? .4 : .55, ...o, ...(light ? { lightMap: light, lightMapIntensity: KL } : {}) });
const matOf = (n, flat) => { const d = SC.MATS[n], t = flat && d.t ? painted[n] ||= PAINT[d.t](d.c) : null; return std({ color: t ? 0xffffff : d.c, map: t, roughness: d.r ?? .95, metalness: BAKED ? (d.m || 0) * .5 : d.m || 0, side: d.two ? T.DoubleSide : T.FrontSide }, flat && lm('atlas')); };
const lit = m => { if (!BAKED) return m; m.defines = { ...m.defines, USE_VLIGHT: '' }; m.onBeforeCompile = s => { s.vertexShader = 'attribute vec3 light;varying vec3 vLight;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\nvLight=light*light*${KL.toFixed(4)};`); s.fragmentShader = 'varying vec3 vLight;\n' + s.fragmentShader; }; return m; };

const groups = {}, swap = []; for (const n of ['base', 'style', 'ceil', 'top', 'cap']) scene.add(groups[n] = new T.Group());
const geoOf = a => { const g = new T.BufferGeometry(); for (const [k, v, n, norm] of a) g.setAttribute(k, new T.BufferAttribute(v, n, norm)); return g; };
const add = (g, geo, mat, shadow = true) => { const m = new T.Mesh(geo, mat); m.matrixAutoUpdate = false; m.castShadow = m.receiveShadow = shadow; groups[g].add(m); return m; };
const sorted = (list, f) => { const o = {}; for (const i of list) (o[i.g + '|' + i.mat] ||= []).push(i); for (const k in o) f(...k.split('|'), o[k]); };
sorted(SC.panels, (g, mat, list) => { const P = [], N = [], U = [], L = [], Z = SC.SIZE; for (const p of list) { const [x, y, w, h, turn] = p.lm, s = p.o[0] * .37 + p.o[2] * .61, wide = p.len[0] >= p.len[1]; for (const [a, b] of [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]) { for (let i = 0; i < 3; i++) P.push(p.o[i] + p.u[i] * a + p.v[i] * b); N.push(...p.n); const u = p.len[0] * a, v = p.len[1] * b; U.push(...(wide ? [u + s, v + s] : [v + s, u + s])); const [i, j] = turn ? [b, a] : [a, b]; L.push((x + .5 + (w - 1) * i) / Z, (y + .5 + (h - 1) * j) / Z); } }
  const m = matOf(mat, true); swap.push([m, 'atlas']); add(g, geoOf([['position', new Float32Array(P), 3], ['normal', new Float32Array(N), 3], ['uv', new Float32Array(U), 2], ['uv1', new Float32Array(L), 2]]), m); });
const VL = new Uint8Array(BAKED ? total * 3 : 0); { let o = 0; for (const p of SC.parts) { p.at = o; o += p.geo.attributes.position.count; } } const vAttr = []; // filled when the light images arrive
sorted(SC.parts, (g, mat, list) => { const n = list.reduce((a, p) => a + p.geo.attributes.position.count, 0), P = new Float32Array(n * 3), N = new Float32Array(n * 3), V = new Uint8Array(BAKED ? n * 3 : 0); let o = 0; for (const p of list) { const k = p.geo.attributes.position.count * 3; P.set(p.geo.attributes.position.array, o); N.set(p.geo.attributes.normal.array, o); vAttr.push([V, o, p.at * 3, k]); o += k; } add(g, geoOf([['position', P, 3], ['normal', N, 3], ...(BAKED ? [['light', V, 3, true]] : [])]), lit(matOf(mat))); });
sorted(SC.glass.map(p => ({ ...p, mat: 'glass' })), (g, _, list) => { const P = new Float32Array(list.reduce((a, p) => a + p.geo.attributes.position.array.length, 0)); let o = 0; for (const p of list) { P.set(p.geo.attributes.position.array, o); o += p.geo.attributes.position.array.length; } const m = add(g, geoOf([['position', P, 3]]), new T.MeshBasicMaterial({ color: 0xb9c5c0, transparent: true, opacity: .13, depthWrite: false }), false); m.renderOrder = 3; });
sorted(SC.lamps, (g, mat, list) => { const P = []; for (const p of list) for (const [a, b] of [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]) for (let i = 0; i < 3; i++) P.push(p.o[i] + p.u[i] * a + p.v[i] * b); add(g, geoOf([['position', new Float32Array(P), 3]]), new T.MeshBasicMaterial({ color: mat === 'c' ? 0xffd79a : 0xfff5e6, toneMapped: false }), false); });

// floor, tiled rooms, ceiling
const shapeOf = (r, holes = []) => { const P = q => q.map(p => new T.Vector2(M(p[0]), M(p[1]))), s = new T.Shape(P(r)); s.holes = holes.map(h => new T.Path(P(h))); return s; };
const sheet = (g, shapes, y, up, mat, shadow) => { const P = [], N = [], U = [], L = []; for (const s of shapes) { const q = new T.ShapeGeometry(s), a = q.attributes.position, ix = q.index.array; for (let i = 0; i < ix.length; i += 3) { const t = [0, 1, 2].map(k => [a.getX(ix[i + k]), a.getY(ix[i + k])]), cw = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]) > 0; if (cw === up) t.reverse(); for (const [x, z] of t) { P.push(x, y, z); N.push(0, up ? 1 : -1, 0); U.push(x, z); L.push((x + .1) / SC.span, (z + .1) / SC.span); } } } return add(g, geoOf([['position', new Float32Array(P), 3], ['normal', new Float32Array(N), 3], ['uv', new Float32Array(U), 2], ['uv1', new Float32Array(L), 2]]), mat, shadow); };
const fm = std({ map: planks, roughness: .5 }, lm('floor')), tm = std({ map: tiles, roughness: .35 }, lm('floor')); swap.push([fm, 'floor'], [tm, 'floor']);
const floor = sheet('base', [shapeOf(PLAN.outline)], 0, true, fm), tiled = ROOMS.filter(r => r.tile).flatMap(r => r.rects.map(([a, b, c, e]) => shapeOf([[a, b], [c, b], [c, e], [a, e]]))); if (tiled.length) sheet('base', tiled, .004, true, tm);
sheet('ceil', [shapeOf(PLAN.outline)], M(CEIL), false, std({ map: PAINT.plaster(SC.MATS.ceil.c), roughness: 1 }, lm('ceil')));
// clean cut faces: on top of the walls from outside, and at 900 mm for low walls
const plain = c => new T.MeshBasicMaterial({ color: c, toneMapped: false }), cut = z => PLAN.bands.filter(b => b.z1 === z).flatMap(b => b.polys.map(p => shapeOf(p[0], p.slice(1)))), thin = PLAN.partitions.flatMap(({ line: [a, b, c, e], v, segs, gaps, thick }) => [...segs, ...(thick >= 40 ? [] : gaps)].map(([p, q]) => { const t = Math.max(22, thick / 2); return shapeOf(v ? [[a - t, p], [a + t, p], [a + t, q], [a - t, q]] : [[p, b - t], [q, b - t], [q, b + t], [p, b + t]]); })), posts = PLAN.columns.map(([x, d, w, l]) => shapeOf([[x - w / 2 - 4, d - l / 2 - 4], [x + w / 2 + 4, d - l / 2 - 4], [x + w / 2 + 4, d + l / 2 + 4], [x - w / 2 - 4, d + l / 2 + 4]]));
sheet('top', [...cut(CEIL), ...posts, ...thin], M(CEIL) + .0001, true, plain('#f4f1eb'), false); sheet('cap', [...cut(900), ...posts], .898, true, plain('#d9d3c8'), false);
{ const k = 1024 / (SIZE * 1.3), o = SIZE * .15, t = tex(1024, 1024, g => { g.filter = 'blur(14px)'; g.fillStyle = 'rgba(30,26,20,.5)'; g.beginPath(); PLAN.outline.forEach((p, i) => g[i ? 'lineTo' : 'moveTo']((M(p[0]) + o) * k, (M(p[1]) + o) * k)); g.fill(); }), g = new T.PlaneGeometry(SIZE * 1.3, SIZE * 1.3); g.rotateX(-Math.PI / 2); g.translate(SIZE * .5, -.03, SIZE * .5); add('top', g, new T.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, opacity: .55 }), false).renderOrder = -1; }

// load the light images, then start drawing
const image = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
const ready = BAKED ? Promise.all([...['atlas', 'atlas0', 'floor', 'floor0', 'ceil'].filter(n => BAKED[n]).map(async n => { lm(n).image = await image(BAKED[n]); lm(n).needsUpdate = true; }), image(BAKED.small).then(i => { const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data; for (let k = 0; k < total; k++) for (let j = 0; j < 3; j++) VL[k * 3 + j] = d[k * 4 + j]; for (const [V, to, from, n] of vAttr) V.set(VL.subarray(from, from + n), to); })]) : Promise.resolve();

// ---------- dimensions lying on the ground
const dimG = new T.Group(); scene.add(dimG);
const css = v => { const s = document.createElement('i'); s.style.color = `var(${v})`; document.body.append(s); const c = getComputedStyle(s).color; s.remove(); return c; };
const DK = Math.max(E[2] - E[0], E[3] - E[1]) / 18700; // text and tick size follow the size of the drawing
const drawDims = () => { if (!PLAN.dims.length) return; for (const o of dimG.children) { o.geometry.dispose(); o.material.map?.dispose(); o.material.dispose(); } dimG.clear(); const ink = css('--ink'), ac = css('--ac'), L = [], LI = [], seg = (a, b, c, d, i) => i ? LI.push(M(a), .02, M(b), M(c), .02, M(d)) : L.push(M(a), 0, M(b), M(c), 0, M(d)), flat = line && mode === 'plan', n = PLAN.dims.length, H = 128;
  const t = tex(512, H * n, g => { g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 52px "Instrument Sans",Arial,sans-serif'; PLAN.dims.forEach((q, i) => { const on = q[6] && !flat; g.fillStyle = on ? '#14161a' : ink; g.fillText(q[4], 256, H * i + 32); g.fillStyle = on ? '#5e3408' : ac; g.fillText(q[5], 256, H * i + 97); }); });
  const P = [], U = []; PLAN.dims.forEach(([a, b, c, d, , , ins], i) => { const v = a === c; seg(a, b, c, d, ins); for (const [x, y] of [[a, b], [c, d]]) { const p = 90 * DK, q = 160 * DK; seg(x - p, y + p, x + p, y - p, ins); v ? seg(x - q, y, x + q, y, ins) : seg(x, y - q, x, y + q, ins); }
    const cx = (a + c) / 2, cy = (b + d) / 2, w = 1500 * DK, h = 378 * DK, k = [[-w, -h], [w, -h], [w, h], [-w, h]].map(([x, y]) => v ? [cx + y, cy - x] : [cx + x, cy + y]), uv = [[0, 1 - i / n], [1, 1 - i / n], [1, 1 - (i + 1) / n], [0, 1 - (i + 1) / n]]; for (const j of [0, 2, 1, 0, 3, 2]) { P.push(M(k[j][0]), ins ? .024 : .004, M(k[j][1])); U.push(...uv[j]); } });
  const lg = new T.BufferGeometry(); lg.setAttribute('position', new T.Float32BufferAttribute(L, 3)); dimG.add(new T.LineSegments(lg, new T.LineBasicMaterial({ color: new T.Color(css('--mute')), toneMapped: false })));
  if (LI.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(LI, 3)); dimG.add(new T.LineSegments(g, new T.LineBasicMaterial({ color: flat ? new T.Color(css('--mute')) : 0x3a2c1c, toneMapped: false }))); }
  const pg = new T.BufferGeometry(); pg.setAttribute('position', new T.Float32BufferAttribute(P, 3)); pg.setAttribute('uv', new T.Float32BufferAttribute(U, 2)); const m = new T.Mesh(pg, new T.MeshBasicMaterial({ map: t, transparent: true, toneMapped: false, depthWrite: false })); m.renderOrder = 3; dimG.add(m); redraw(); };
document.fonts?.load('700 52px "Instrument Sans"').then(drawDims);
const themeWatch = new MutationObserver(drawDims); themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] }); matchMedia('(prefers-color-scheme:dark)').addEventListener('change', drawDims);

// ---------- 2D drawing (line drawing view and mini map)
const svgPlan = full => { const r = (c, a, b, w, h) => `<rect class="${c}" x="${a}" y="${b}" width="${w}" height="${h}"/>`, pts = p => 'M' + p.map(q => q.join()).join('L') + 'Z';
  let s = ITEMS.filter(i => !i.added).map(i => `<path class="fu" transform="translate(${i.x} ${i.d}) rotate(${-90 * i.turn})" d="${i.svg + (full ? i.detail : '')}"/>`).join('');
  for (const { line: [a, b, c, e] } of PLAN.partitions) s += `<path class="th" d="M${a} ${b}L${c} ${e}"/>`;
  for (const { leaves } of PLAN.doors) for (const { h: [x, d], open: o, shut: t, w } of leaves) s += `<path class="sw" d="M${x} ${d}l${o[0] * w} ${o[1] * w}A${w} ${w} 0 0 ${o[0] * t[1] - o[1] * t[0] > 0 ? 1 : 0} ${x + t[0] * w} ${d + t[1] * w}"/>`;
  for (const { at: [a, b, c, e], v } of PLAN.windows) s += r('gl', a, b, c - a, e - b) + `<path class="gl" d="${v ? `M${(a + c) / 2} ${b}V${e}` : `M${a} ${(b + e) / 2}H${c}`}"/>`;
  return s + `<path class="w" fill-rule="evenodd" d="${PLAN.plan.map(p => p.map(pts).join('')).join('')}"/>` + PLAN.columns.map(([x, d, w, l]) => r('col', x - w / 2, d - l / 2, w, l)).join(''); };
const MK = Math.max(X, Y) / 15700; $('map').setAttribute('viewBox', [-300 * MK, -300 * MK, X + 600 * MK, Y + 600 * MK]); $('map').style.maxHeight = '34vh'; $('map').style.setProperty('--k', 70 * MK);
$('draw').innerHTML = svgPlan(true); $('map').innerHTML = svgPlan() + `<g id="me"><g transform="scale(${MK})"><path d="M0 0L-1300 -2200A2560 2560 0 0 1 1300 -2200Z"/><circle r="330"/></g></g>`;

// ---------- walking: grid of free cells, shortest path
const { cell: CELL, nx: NX, ny: NY } = PLAN.grid, free = new Uint8Array(NX * NY); { let k = 0, on = 0; for (const n of PLAN.grid.runs) { free.fill(on, k, k += n); on ^= 1; } }
const ok = (x, d) => { const i = x / CELL | 0, j = d / CELL | 0; return x > 0 && d > 0 && i < NX && j < NY && !!free[j * NX + i]; };
const near = (x, d) => { if (ok(x, d)) return [x, d]; let best = null, bd = 1e9; for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) if (free[j * NX + i]) { const a = (i + .5) * CELL, b = (j + .5) * CELL, q = Math.hypot(a - x, b - d); if (q < bd) { bd = q; best = [a, b]; } } return best; };
const clear = (a, b) => { const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 50); for (let i = 0; i <= n; i++) if (!ok(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) return false; return true; };
const route = (from, to) => { from = near(...from); to = near(...to); const id = p => (p[1] / CELL | 0) * NX + (p[0] / CELL | 0), s = id(from), e = id(to), dist = new Float32Array(NX * NY).fill(1e9), prev = new Int32Array(NX * NY).fill(-1), q = [[0, s]]; dist[s] = 0;
  while (q.length) { let k = 0; for (let i = 1; i < q.length; i++) if (q[i][0] < q[k][0]) k = i; const [, u] = q[k]; q[k] = q[q.length - 1]; q.pop(); if (u === e) break; const ux = u % NX, uy = u / NX | 0; for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) { const x = ux + a, y = uy + b, v = y * NX + x; if (!(a || b) || x < 0 || y < 0 || x >= NX || y >= NY || !free[v] || (a && b && !(free[uy * NX + x] && free[y * NX + ux]))) continue; const nd = dist[u] + (a && b ? 1.414 : 1); if (nd < dist[v] - 1e-4) { dist[v] = nd; prev[v] = u; q.push([nd + Math.hypot(x - e % NX, y - (e / NX | 0)), v]); } } }
  if (dist[e] > 1e8) return null; const raw = [to]; for (let u = prev[e]; u > -1 && u !== s; u = prev[u]) raw.unshift([(u % NX + .5) * CELL, ((u / NX | 0) + .5) * CELL]); raw.unshift(from); const out = [raw[0]]; let i = 0; while (i < raw.length - 1) { let j = raw.length - 1; while (j > i + 1 && !clear(raw[i], raw[j])) j--; out.push(raw[j]); i = j; } return out; };

// ---------- camera state
const EW = M(E[2] - E[0]), EH = M(E[3] - E[1]), EX = M(E[0] + E[2]) / 2, EZ = M(E[1] + E[3]) / 2, ES = Math.max(EW, EH), HOME = { x: EX, z: EZ + ES * .02, y: 0, az: -.42, el: .95, span: ES * 1.18, fov: 32 }, PLANV = { x: EX, z: EZ, y: 0, az: 0, el: Math.PI / 2 - .0001, span: EH * 1.09, fov: 8 };
let mode = 'over', V = { ...HOME }, goal = null, me = { x: PLAN.start.at[0], d: PLAN.start.at[1], yaw: 0, pitch: -.04 }, path = null, look = null, tour = null, sel = null, W = 1, Hh = 1;
const fit = v => { const a = W / Hh, need = v === PLANV ? EW * 1.06 : ES * 1.42; return { ...v, span: Math.max(v.span, need / a) }; };
const aim = () => { if (mode === 'walk') { cam.fov = W < Hh ? 78 : 64; cam.near = .05; cam.position.set(M(me.x), 1.6, M(me.d)); cam.rotation.set(me.pitch, me.yaw, 0, 'YXZ'); } else { const r = V.span / 2 / Math.tan(V.fov * Math.PI / 360); cam.fov = V.fov; cam.near = Math.max(.1, r / 20); cam.up.set(0, 1, 0); cam.position.set(V.x + r * Math.cos(V.el) * Math.sin(V.az), V.y + r * Math.sin(V.el), V.z + r * Math.cos(V.el) * Math.cos(V.az)); cam.lookAt(V.x, V.y, V.z); } cam.aspect = W / Hh; cam.updateProjectionMatrix(); cam.updateMatrixWorld(); };
const size = () => { if (rend.xr.isPresenting) return; const b = stage.getBoundingClientRect(); if (!b.width || !b.height) return; const first = W === 1; W = b.width; Hh = b.height; rend.setSize(W, Hh, false); if (first) V = fit(HOME); redraw(); };
const ro = new ResizeObserver(size); ro.observe(stage); size();
const tween = to => { goal = { a: { ...V }, b: to, t: still ? 1 : 0 }; redraw(); };
const tmp = new T.Vector3(), proj = (x, d, y = 0) => { tmp.set(M(x), y, M(d)).project(cam); return [(tmp.x + 1) * W / 2, (1 - tmp.y) * Hh / 2, tmp.z < 1]; };
const ray = new T.Raycaster(), floorAt = (cx, cy) => { const b = cv.getBoundingClientRect(); ray.setFromCamera({ x: (cx - b.left) / W * 2 - 1, y: 1 - (cy - b.top) / Hh * 2 }, cam); const o = ray.ray.origin, v = ray.ray.direction; if (v.y > -.001) return null; const t = -o.y / v.y; return [(o.x + v.x * t) * 1000, (o.z + v.z * t) * 1000]; };

// ---------- view state
let line = false, meas = false, pts = [];
const say = s => { $('say').innerHTML = s || ''; $('say').hidden = !s; };
const glowHere = () => (BAKED ? 1 : .92) * (roomAt(me.x, me.d)?.bright || 1); // some rooms are shown brighter, as eyes would adjust
const apply = () => { const w = mode === 'walk', ln = line && mode === 'plan'; document.body.classList.toggle('walking', w); document.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === (tour ? 'tour' : mode)));
  $('walk').hidden = !w; $('tools').hidden = w; $('bLine').hidden = mode !== 'plan'; $('bLine').setAttribute('aria-pressed', line); $('bMeas').setAttribute('aria-pressed', meas); cv.classList.toggle('measure', meas); $('draw').toggleAttribute('hidden', !ln);
  for (const i of ['tDim', 'tLab', 'tLow']) $(i).disabled = w; $('tSty').disabled = ln; $('tLow').disabled ||= ln;
  const low = $('tLow').checked && !w; const sty = $('tSty').checked; groups.ceil.visible = w; groups.top.visible = !w && !low && !ln; groups.cap.visible = low && !ln; groups.base.visible = !ln; groups.style.visible = sty && !ln; dimG.visible = $('tDim').checked && !w;
  rend.clippingPlanes = low ? [new T.Plane(new T.Vector3(0, -1, 0), .9)] : []; if (BAKED) for (const [m, n] of swap) m.lightMap = lm(sty ? n : n + '0');
  hemi.intensity = w ? 1.5 : 1.05; sun.intensity = w ? 5 : 2.6; rend.toneMappingExposure = w ? glowHere() : BAKED ? 1.2 : 1; scene.background = w ? new T.Color(0xeaf2f5) : null; redraw(true); };
const card = r => { sel = r; $('card').hidden = !r; $('room').value = r ? ROOMS.indexOf(r) : ''; if (r) { const z = r.size || r.box.map(v => [v, false]), t = r.size ? '' : 'Irregular shape, up to '; $('cn').textContent = r.name; $('cm').textContent = t + z.map(([v, g]) => (g ? '' : '~') + v).join(' × ') + ' mm'; $('cf').textContent = z.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × '); $('ca').textContent = `About ${r.area.toFixed(1)} sq m / ${Math.round(r.area * 10.7639)} sq ft`; } redraw(); };
const setMode = m => { path = look = null; if (m !== 'tour') tour = null; if (m === 'walk' || m === 'tour') { meas = false; pts = []; card(null); goal = null; mode = 'walk'; say(m === 'tour' ? '' : `Drag to look around. Tap the floor to walk there, or use the joysticks${matchMedia('(pointer:coarse)').matches ? '' : ' or W A S D'}.`); if (m === 'tour') startTour(); } else { const from = mode; mode = m; say(meas ? 'Tap two points to measure' : ''); if (from === 'walk') V = fit(m === 'plan' ? { ...PLANV, el: 1.2 } : { ...HOME, span: HOME.span * .65 }); tween(fit(m === 'plan' ? PLANV : HOME)); } apply(); };
const face = (x, d) => Math.atan2(-(x - me.x), -(d - me.d));
const enter = r => { setMode('walk'); [me.x, me.d] = near(...r.spot); me.yaw = face(...r.look); me.pitch = -Math.min(.32, Math.atan2(500, Math.hypot(r.look[0] - me.x, r.look[1] - me.d))); say(''); redraw(); };
let routeError = '';
const startTour = () => { routeError = ''; const stops = PLAN.tour.map(n => ROOMS.find(r => r.name === n)); [me.x, me.d] = near(...PLAN.start.at); me.yaw = face(...PLAN.start.look); me.pitch = -.06; tour = { stops, i: 0, wait: 1.2 }; nextStop(); };
const nextStop = () => { const r = tour.stops[tour.i]; if (!r) { tour = null; say('End of the tour. You can walk on from here.'); apply(); return; } path = route([me.x, me.d], r.spot); if (!path) {
    const message = `No walking route to ${r.name}. Check the doors and furniture.`;
    routeError = message;
    tour = null;
    say(esc(message));
    apply();
    return;
  } look = r.look; say(`<b>${esc(r.name)}</b>${r.size ? `<br>${r.size.map(([v, g]) => (g ? '' : '~') + v).join(' × ')} mm, ${r.size.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × ')}` : ''}`); };
const stopTour = () => { if (tour) { tour = null; say('Tour paused. Choose Play tour to start again.'); apply(); } };

// ---------- measuring, snapped to wall corners
const corners = PLAN.plan.flat(2).concat(PLAN.outline, PLAN.bands[0].polys.flat(2));
const addPt = p => { let s = p, bd = V.span * 12; for (const c of corners) { const q = Math.hypot(c[0] - p[0], c[1] - p[1]); if (q < bd) { bd = q; s = c; } } if (pts.length === 2) pts = []; if (pts.length === 1) { const [a] = pts, dx = Math.abs(s[0] - a[0]), dy = Math.abs(s[1] - a[1]); if (dx < dy * .035) s = [a[0], s[1]]; else if (dy < dx * .035) s = [s[0], a[1]]; } pts.push(s);
  if (pts.length === 2) { const mm = Math.round(Math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])); say(`<b>${mm} mm, ${ft(mm)}</b><br>Measured on the model. Tap again for a new measurement.`); } else say('Tap the second point'); redraw(); };

// ---------- input
const ptr = new Map(); let moved = 0, pinch = 0, keys = new Set(), stick = [0, 0], gaze = [0, 0];
const pan = (dx, dy) => { const k = V.span / Hh, c = Math.cos(V.az), s = Math.sin(V.az), f = dy * k / Math.max(.35, Math.sin(V.el)); V.x = Math.min(M(X) + 4, Math.max(-4, V.x - dx * k * c - f * s)); V.z = Math.min(M(Y) + 4, Math.max(-4, V.z + dx * k * s - f * c)); };
const zoom = f => { V.span = Math.min(ES * 3.2, Math.max(2.5, V.span * f)); };
cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); ptr.set(e.pointerId, [e.clientX, e.clientY]); if (ptr.size === 1) moved = 0; pinch = 0; });
cv.addEventListener('pointermove', e => { const p = ptr.get(e.pointerId); if (!p) return; const dx = e.clientX - p[0], dy = e.clientY - p[1]; p[0] = e.clientX; p[1] = e.clientY; moved += Math.abs(dx) + Math.abs(dy); if (moved < 6) return;
  if (mode === 'walk') { stopTour(); look = null; me.yaw += dx * .0042; me.pitch = Math.max(-1.2, Math.min(1.1, me.pitch + dy * .0042)); } else { goal = null; if (ptr.size === 2) { const [a, b] = [...ptr.values()], q = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) zoom(pinch / q); pinch = q; pan(dx / 2, dy / 2); } else if (mode === 'plan' || e.buttons === 2 || e.shiftKey) pan(dx, dy); else { V.az -= dx * .006; V.el = Math.max(.15, Math.min(1.55, V.el + dy * .005)); } } redraw(); });
const up = e => { if (!ptr.delete(e.pointerId)) return; pinch = 0; if (e.type === 'pointercancel' || moved >= 6 || ptr.size) return; const p = floorAt(e.clientX, e.clientY); if (!p) return; if (mode === 'walk') { stopTour(); look = null; if (p[0] > 0 && p[0] < X && p[1] > 0 && p[1] < Y) { path = route([me.x, me.d], p); say(path ? '' : 'No walking route here.'); } } else if (meas) addPt(p); else card(roomAt(...p) || null); redraw(); };
cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up); cv.addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('wheel', e => { e.preventDefault(); if (mode === 'walk') return; goal = null; zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * .002)); redraw(); }, { passive: false });
const KEY = { KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b', KeyA: 'l', KeyD: 'r', ArrowLeft: 'tl', ArrowRight: 'tr' };
addEventListener('keydown', e => { if (/SELECT|INPUT/.test(e.target.tagName) || e.ctrlKey || e.metaKey || e.altKey) return; const k = KEY[e.code]; if (e.code === 'Escape') { card(null); if (meas) { meas = false; pts = []; say(''); apply(); } } if (!k) { if (mode !== 'walk' && /^[-=+]$/.test(e.key)) { goal = null; zoom(e.key === '-' ? 1.15 : .87); redraw(); } return; } e.preventDefault(); if (mode === 'walk') { stopTour(); path = look = null; keys.add(k); say(''); } else { goal = null; const v = { f: [0, 1], b: [0, -1], l: [1, 0], r: [-1, 0], tl: [1, 0], tr: [-1, 0] }[k]; pan(v[0] * 40, v[1] * 40); } redraw(); });
addEventListener('keyup', e => keys.delete(KEY[e.code])); addEventListener('blur', () => keys.clear());
for (const [name, put] of [['sMove', v => stick = v], ['sLook', v => gaze = v]]) { const st = $(name), k = st.firstElementChild; let id = null; // each joystick follows its own finger
  const mv = e => { const b = st.getBoundingClientRect(), R = b.width / 2; let x = (e.clientX - b.left - R) / R, y = (e.clientY - b.top - R) / R; const l = Math.hypot(x, y); if (l > 1) { x /= l; y /= l; } put([x, y]); k.style.transform = `translate(${x * R * .55}px,${y * R * .55}px)`; redraw(); };
  st.addEventListener('pointerdown', e => { if (id !== null) return; id = e.pointerId; st.setPointerCapture(id); stopTour(); look = null; if (name === 'sMove') path = null; say(''); mv(e); }); st.addEventListener('pointermove', e => { if (e.pointerId === id) mv(e); });
  const end = e => { if (e.pointerId !== id) return; id = null; put([0, 0]); k.style.transform = ''; }; st.addEventListener('pointerup', end); st.addEventListener('pointercancel', end); st.addEventListener('contextmenu', e => e.preventDefault()); }
$('map').addEventListener('click', e => { const m = $('map').getScreenCTM().inverse(), p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m); stopTour(); path = look = null; [me.x, me.d] = near(p.x, p.y); say(''); redraw(); });
document.querySelector('.seg').addEventListener('click', e => { const m = e.target.dataset.m; if (m) setMode(m); });
$('bMeas').onclick = () => { meas = !meas; pts = []; card(null); say(meas ? 'Tap two points to measure. Points snap to wall corners.' : ''); apply(); };
$('bLine').onclick = () => { line = !line; apply(); drawDims(); }; $('bReset').onclick = () => { card(null); tween(fit(mode === 'plan' ? PLANV : HOME)); };
$('x').onclick = () => card(null); $('go').onclick = () => enter(sel); for (const i of ['tDim', 'tLab', 'tLow', 'tSty']) $(i).onchange = apply;
$('room').insertAdjacentHTML('beforeend', ROOMS.map((r, i) => `<option value="${i}">${esc(r.name)}</option>`).join(''));
$('room').onchange = e => { const r = ROOMS[e.target.value]; if (!r) return card(null); if (mode === 'walk') { enter(r); $('room').value = ''; } else { card(r); tween({ ...V, x: M(r.pin[0]), z: M(r.pin[1]), span: Math.max(8, 8 * Hh / W) }); } };
ROOMS.forEach(r => { const b = r.el = document.createElement('button'); b.className = 'pin'; b.textContent = r.name; b.setAttribute('aria-label', r.name); b.onclick = () => card(r); $('pins').append(b); });

// ---------- overlays
const SPOTS = [[0, 0], [0, 29], [0, -29], [.5, 0], [-.5, 0], [.5, -29], [-.5, -29], [.5, 29], [-.5, 29], [0, -58], [0, 58], [.8, -44], [-.8, -44], [.9, 0], [-.9, 0]]; // places to try for a label, in label widths and pixels
const overlay = () => { const w = mode === 'walk', used = []; for (const r of [...ROOMS].sort((a, b) => (b === sel) - (a === sel) || b.area - a.area)) { let vis = !w && $('tLab').checked; if (vis) { const [x0, y0] = proj(...r.pin, line && mode === 'plan' ? 0 : .6), names = W < 640 && r.short ? [r.short] : r.short ? [r.name, r.short] : [r.name]; vis = false;
    if (x0 > 0 && x0 < W && y0 > 0 && y0 < Hh) find: for (const n of names) for (const [sx, sy] of SPOTS) { const bw = n.length * 7.6 + 20, y = y0 + sy, x = x0 + sx * bw, q = [x - bw / 2, y - 13, x + bw / 2, y + 13]; if (used.some(u => q[0] < u[2] + 2 && q[2] > u[0] - 2 && q[1] < u[3] + 2 && q[3] > u[1] - 2)) continue; used.push(q); vis = true; if (r.el.textContent !== n) r.el.textContent = n; r.el.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`; r.el.classList.toggle('on', r === sel); break find; } } r.el.hidden = !vis; }
  if (line && mode === 'plan') { const a = proj(0, 0), b = proj(10000, 10000); $('draw').setAttribute('transform', `translate(${a[0]} ${a[1]}) scale(${(b[0] - a[0]) / 10000} ${(b[1] - a[1]) / 10000})`); }
  let s = ''; if (!w && pts.length) { const q = pts.map(p => proj(...p)); if (q[1]) { const mm = Math.round(Math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])), x = (q[0][0] + q[1][0]) / 2, y = (q[0][1] + q[1][1]) / 2; s = `<path d="M${q[0][0]} ${q[0][1]}L${q[1][0]} ${q[1][1]}" stroke="#e0218a" stroke-width="3"/><rect x="${x - 48}" y="${y - 21}" width="96" height="42" rx="5" fill="#e0218a"/><text x="${x}" y="${y - 4}" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">${mm}<tspan x="${x}" dy="17">${ft(mm)}</tspan></text>`; } s += q.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="6" fill="#e0218a" stroke="#fff" stroke-width="2"/>`).join(''); } $('meas').innerHTML = s;
  if (w) { $('me').setAttribute('transform', `translate(${me.x} ${me.d}) rotate(${-me.yaw * 180 / Math.PI})`); $('where').textContent = roomAt(me.x, me.d)?.name || 'Doorway'; } };
const adapt = dt => { const e = glowHere(), q = rend.toneMappingExposure; if (Math.abs(e - q) > .004) { rend.toneMappingExposure = q + (e - q) * Math.min(1, dt * 3.5); dirty = true; } };
const step = dt => { if (goal) { goal.t = Math.min(1, goal.t + dt / .9); const e = 1 - (1 - goal.t) ** 3; for (const k in V) V[k] = goal.a[k] + (goal.b[k] - goal.a[k]) * e; if (goal.t === 1) goal = null; dirty = true; }
  if (mode !== 'walk') return; adapt(dt);
  const turn = (to, sp) => { let a = (to - me.yaw + Math.PI) % (2 * Math.PI); if (a < 0) a += 2 * Math.PI; a -= Math.PI; me.yaw += a * Math.min(1, dt * sp); dirty = true; return Math.abs(a); };
  if (path) { let go = (tour ? 1.5 : 2.2) * 1000 * dt; while (path && go > 0) { const p = path[0], q = Math.hypot(p[0] - me.x, p[1] - me.d); if (q <= go) { [me.x, me.d] = p; go -= q; path.shift(); if (!path.length) path = null; } else { if (q > 120 && (!tour || true)) turn(face(...p), 3.2); me.x += (p[0] - me.x) / q * go; me.d += (p[1] - me.d) / q * go; go = 0; } } dirty = true; }
  else if (tour) { turn(face(...look), 2); tour.wait -= dt; if (tour.wait < 0) { tour.i++; tour.wait = 2.6; nextStop(); } }
  const h = k => keys.has(k) ? 1 : 0; me.yaw += (h('tl') - h('tr')) * 1.9 * dt; const f = h('f') - h('b') - stick[1], s = h('r') - h('l') + stick[0]; if (gaze[0] || gaze[1]) { const c = v => v * Math.abs(v); me.yaw -= c(gaze[0]) * 2 * dt; me.pitch = Math.max(-1.2, Math.min(1.1, me.pitch - c(gaze[1]) * 1.3 * dt)); dirty = true; } if (h('tl') || h('tr')) dirty = true;
  if (f || s) { const l = Math.max(1, Math.hypot(f, s)), v = 2300 * dt / l, dx = (-Math.sin(me.yaw) * f + Math.cos(me.yaw) * s) * v, dd = (-Math.cos(me.yaw) * f - Math.sin(me.yaw) * s) * v; if (ok(me.x + dx, me.d)) me.x += dx; if (ok(me.x, me.d + dd)) me.d += dd; dirty = true; } };
let last = 0; const frame = t => { const dt = Math.min(.05, (t - last) / 1000); last = t; if (rend.xr.isPresenting) { requestAnimationFrame(frame); return; } step(dt); if (dirty) { dirty = false; aim(); rend.render(scene, cam); overlay(); } requestAnimationFrame(frame); };
me.yaw = face(...PLAN.start.look); if (!ITEMS.some(i => i.added)) $('tSty').parentElement.hidden = true; if (!PLAN.dims.length) $('tDim').parentElement.hidden = true;
// ---------- virtual reality (vr.js)
const vr = setupVR({ T, rend, scene, cam, groups, rooms: ROOMS, ok, near, me, face, adapt, say, button: $('bVR'), accent: PLAN.accent, tour: PLAN.tour.map(n => ROOMS.find(r => r.name === n)),
  walls: [...PLAN.plan.flat().flatMap(q => q.map((p, i) => [p, q[(i + 1) % q.length]])), ...PLAN.partitions.flatMap(({ line: [a, b, c, e], v, segs }) => segs.map(([p, q]) => v ? [[a, p], [a, q]] : [[p, b], [q, b]]))],
  sizes: { here: (x, d) => roomAt(x, d)?.name, text: r => r.size ? `${r.size.map(([v, g]) => (g ? '' : '~') + v).join(' × ')} mm    ${r.size.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × ')}` : `About ${r.area.toFixed(1)} sq m / ${Math.round(r.area * 10.7639)} sq ft` },
  begin: () => { if (mode !== 'walk' || tour) setMode('walk'); path = look = null; }, finish: () => { say(''); size(); apply(); } });
window.__kit = { vr: vr.state, hidden: () => ROOMS.filter(r => r.el.hidden).map(r => r.name), // used by plan2tour/check.py
  rooms: ROOMS.map(r => r.name), enter: i => enter(ROOMS[i]), free: () => ok(me.x, me.d), at: () => [me.x, me.d], inRoom: () => roomAt(me.x, me.d)?.name,
  ahead: () => { aim(); const list = ['base', 'style', 'ceil'].flatMap(n => groups[n].children.filter(m => !m.material.transparent)), q = [[0, 0], [-.35, 0], [.35, 0], [0, -.3]].map(([x, y]) => { ray.setFromCamera({ x, y }, cam); return ray.intersectObjects(list, false)[0]?.distance ?? 99; }); return Math.max(...q); },
  tour: () => { setMode('tour'); const bad = new Set(); let n = 0, p = [me.x, me.d]; for (; tour && n < 20000; n++) { step(.05); if (Math.hypot(me.x - p[0], me.d - p[1]) > 250) bad.add(`the tour jumps near ${Math.round(me.x)}, ${Math.round(me.d)} because there is no way through on foot`); if (!ok(me.x, me.d)) bad.add(`the tour goes through something near ${Math.round(me.x / 100) * 100}, ${Math.round(me.d / 100) * 100}`); p = [me.x, me.d]; } if (routeError) bad.add(routeError); return { bad: [...bad], done: !tour && !routeError, seconds: n * .05 }; } };
ready.then(() => { say(''); apply(); drawDims(); requestAnimationFrame(frame); }, () => say('The light images could not be read. Reload the page to try again.'));
}
