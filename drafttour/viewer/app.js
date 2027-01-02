window.tourReady = (async () => { // Floor plan viewer, shared by every project. Everything about the building comes from PLAN (plan-data.js), in mm: x right, d down. World is metres: x, y up, z = d.
const $ = i => document.getElementById(i), T = THREE, M = v => v / 1000, stage = $('stage');
const ft = mm => { const t = Math.round(mm / 25.4 * 10); return `${Math.floor(t / 120)}' ${(t % 120 / 10).toFixed(1)}"`; };
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;

// While the tour loads, its floor plan is shown and a light runs over it. Only transforms move, which go on while the page is busy
const opening = $('opening'), cover = on => { opening.classList.toggle('done', !on); document.body.classList.toggle('opening', on); }, opened = () => { cover(false); setTimeout(() => opening.remove(), still ? 0 : 400); };
{ const walls = (PLAN.floors[0].fullWalls || PLAN.floors[0].plan).flatMap(p => p), at = walls.flat(), xs = at.map(p => p[0]), ys = at.map(p => p[1]), low = [Math.min(...xs), Math.min(...ys)], size = [Math.max(...xs) - low[0], Math.max(...ys) - low[1]];
  const d = walls.map(q => 'M' + q.map(p => p.map(Math.round).join(' ')).join('L') + 'Z').join(''), drawing = `<svg viewBox="${[...low, ...size].map(Math.round).join(' ')}"><path fill-rule="evenodd" d="${d}"/><path class="line" d="M${(PLAN.floors[0].outline || walls[0]).map(p => p.map(Math.round).join(' ')).join('L')}Z"/></svg>`;
  if (at.length) { opening.style.setProperty('--shape', size[0] / size[1]); opening.innerHTML = `<div>${drawing}<div class="run"><div>${drawing}</div></div></div>`; }
  cover(true); await new Promise(r => { requestAnimationFrame(() => setTimeout(r)); setTimeout(r, 200); }); } // on the screen before the work starts
const tr = SPEECH.say, called = SPEECH.name; SPEECH.start($('language')); SPEECH.label(document.querySelector('title'), 'textContent', '{name} interactive plan', { name: PLAN.name });
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const { X, Y } = PLAN, FL = PLAN.floors.map((P, i) => ({ P, i, y: M(P.y), g: {}, low: {}, swap: [], maps: {}, VL: null, vAttr: [], rooms: P.rooms })); const OUT = PLAN.outside || null, G0 = OUT ? -M(OUT.drop) : 0; // OUT: what lies around the building, and G0 the height of its ground. FL every floor, F the one being looked at or walked on
FL.forEach(f => f.rooms.forEach(q => { q.f = f; })); if (OUT) { FL[0].rooms = FL[0].rooms.concat(OUT.places.map(q => ({ ...q, tile: false, bright: 1, out: true, f: FL[0], rects: [] }))); FL[0].P.grid = OUT.grid; } const ROOMS = FL.flatMap(f => f.rooms), MANY = FL.length > 1; let F = FL[0];
const within = (q, x, d) => { let c = false; for (let i = 0, j = q.length - 1; i < q.length; j = i++) { const [a, b] = q[i], [e, f] = q[j]; if (b > d !== f > d && x < (e - a) * (d - b) / (f - b) + a) c = !c; } return c; };
const posed = (pose, [x, d]) => { if (!pose) return [x, d]; const t = pose[2] * Math.PI / 180, c = Math.cos(t), s = Math.sin(t); return [pose[0] + x * c - d * s, pose[1] + x * s + d * c]; }; // from along and across an angled wall to the plan
const CX = M(X) / 2, CZ = M(Y) / 2, SIZE = Math.max(M(X), M(Y)), E = PLAN.extent;
const indoors = (x, d) => within(FL[0].P.outline, x, d), roomAt = (x, d) => F.rooms.find(r => r.out ? false : r.poly ? within(r.poly, x, d) : r.rects.some(q => x >= q[0] && x <= q[2] && d >= q[1] && d <= q[3])) || (OUT && F.i === 0 && !indoors(x, d) ? F.rooms.filter(r => r.out && within(r.poly, x, d)).sort((a, b) => a.area - b.area)[0] : undefined);

// ---------- building and furniture (scene.js), coloured here and lit by the baked light when there is one
const leafy = [], shared = {}; for (const f of FL) { f.SC = buildScene(T, { ...f.P, items: ownItems(f.P.items, f.P.doors, f.P.doorH, f.P.palette) }); if (OUT?.walls || OUT && typeof LIGHT !== 'undefined' && LIGHT && !PLAN.finishes?.wall && !f.P.finishes?.wall) { outerWalls(f.SC.panels, f.P, OUT, f.i); f.SC.MATS.facade = f.SC.MATS.wall; } const fine = !!(typeof LIGHT !== 'undefined' && LIGHT && LIGHT[f.i]?.fine); f.TH = buildThings(T, f.P, MODELS, shared[fine] ||= {}, fine); if (OUT && !f.i) inGarden(f.P, f.SC, f.TH); f.more = f.TH.reduce((a, t) => a + t.p.n, 0); f.total = f.SC.parts.reduce((a, p) => a + p.geo.attributes.position.count, 0); }
const SC = FL[0].SC, BAKED = typeof LIGHT !== 'undefined' && LIGHT && FL.every(f => LIGHT[f.i]?.n === f.total && (LIGHT[f.i].m || 0) === f.more), KL = BAKED ? LIGHT[0].top * Math.PI : 0;
const BOTH = BAKED && typeof NIGHT !== 'undefined' && FL.every(f => NIGHT[f.i]?.n === f.total && (NIGHT[f.i].m || 0) === f.more); // baked by day and by night

// ---------- renderer, light
let rend, environment;
// The bake injects GLSL, and immersive WebXR sessions need the WebGL path.
const immersive = navigator.xr?.isSessionSupported && await navigator.xr.isSessionSupported('immersive-vr').catch(() => false);
// The graphics card can be lost while the tour is open. The page is then loaded again at the same place, without WebGPU
const placeKey = 'drafttour-place:' + PLAN.name; let kept = null;
try { kept = JSON.parse(sessionStorage.getItem(placeKey)); sessionStorage.removeItem(placeKey); } catch (e) { /* not allowed here: the tour starts as always */ }
try { ({renderer:rend, environment} = await createRenderer($('c'), {studio:true, webgl:BAKED || immersive || !!kept})); }
catch (e) { opened(); $('say').textContent = SPEECH.say('This browser could not start 3D graphics. Try another browser or device.'); throw e; }
const cv = rend.domElement;
rend.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new T.Scene(), cam = new T.PerspectiveCamera(40, 1, .05, OUT?.shore ? 600 : 300);
let dirty = true; const redraw = sh => { dirty = true; if (sh) { rend.shadowMap.needsUpdate = true; if (nodes) daylight.sun.shadow.needsUpdate = true; } };
let lighting = previewLighting(PLAN.lighting, false);
scene.environment = environment.texture;
const panorama = panoramaView(T), optics = PLAN.environment || {};
rend.toneMapping = walkTone(T, optics);
const textile = textileFinish(T, !BAKED && optics.textile);
const bounce = !BAKED && optics.bounce ? floorBounce(T, scene) : null;
const pane = walkGlass(T, optics, () => null, rend);
if (optics.auto_exposure) for (const f of FL) f.meter = windowMeter(f.P.windows || []);
const SKY = skyDome(T, PLAN.sun || defaultSun); SKY.visible = false; scene.add(SKY);
// three r180 asks the plain material, not the node material it makes of it, whether the graphics card does the cut. A plain material has no answer, so nothing was cut
// on the WebGL 2 backend, nor with WebGPU on a card without clip distances. With "no" for an answer, the fragment shader cuts on every backend
if (rend.isWebGPURenderer) T.Material.prototype.hardwareClipping = false;
// The node renderer clips descendants of a ClippingGroup.
const building = rend.isWebGPURenderer ? new T.ClippingGroup() : scene;
if (building !== scene) scene.add(building);
const clip = rend.isWebGPURenderer ? building : rend;
// Low walls lowers the building itself and nothing else (scene.js marks what keeps its height). Each group of a floor keeps those pieces in a group of their own:
// the node renderer clips that group, the WebGL one clips their materials, which no other piece shares
if (!rend.isWebGPURenderer) rend.localClippingEnabled = true;
let lowering = false; const lowOf = g => { if (!now.low[g]) now.g[g].add(now.low[g] = rend.isWebGPURenderer ? new T.ClippingGroup() : new T.Group()); return now.low[g]; };
const lower = planes => { for (const f of FL) for (const g of Object.values(f.low)) { if (g.isClippingGroup) { g.clippingPlanes = planes || []; g.enabled = !!planes; } else for (const m of g.children) m.material.clippingPlanes = planes; } };
const solids = g => g.children.flatMap(m => m.isMesh ? [m] : m.children); // every mesh of a group, with those that Low walls lowers

if (BAKED) for (const f of FL) f.L = LIGHT[f.i];
if (BAKED) { // read the light maps inside each surface only: at its edge the map next to it would show as a dotted line
  for (const n of ['uv_pars_vertex', 'uv_pars_fragment']) T.ShaderChunk[n] = T.ShaderChunk[n].replace('varying vec2 vLightMapUv;', n === 'uv_pars_vertex' ? 'centroid out vec2 vLightMapUv;' : 'centroid in vec2 vLightMapUv;');
  // surfaces take their light from the maps; reflections fade where the baked light is dim
  T.ShaderChunk.lights_fragment_maps = T.ShaderChunk.lights_fragment_maps.replace('iblIrradiance += getIBLIrradiance( geometryNormal );', '')
    .replace('texture2D( lightMap, vLightMapUv )', '( texture2D( lightMap, vLightMapUv + vec2( .6, .2 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( -.2, .6 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( -.6, -.2 ) / LM ) + texture2D( lightMap, vLightMapUv + vec2( .2, -.6 ) / LM ) ) * .25').replace(/\bLM\b/g, 'vec2( textureSize( lightMap, 0 ) )') + `
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
#ifdef USE_VLIGHT
	irradiance += vLight * clamp( 1.0 + 1.5 * dot( normal - nonPerturbedNormal, normalize( ( viewMatrix * vec4( .45, .7, .55, 0.0 ) ).xyz ) ), .5, 1.5 ); // the relief of cloth, as light from one side shows it
#endif
	radiance *= min( 1.0, dot( irradiance, vec3( .1, .17, .05 ) ) * ( ownRoom > 0.5 ? 3.0 : 1.0 ) ); // the room's own picture has its real brightness: only closed-in places, such as a sink, dim it
#endif`; }
const reflections = setupReflections({ T, rend, scene, baked: !!BAKED, most: matchMedia('(pointer: coarse)').matches ? 3 : 8 }); // each room it keeps takes about 6 MB
const daylight = BAKED ? null : createDaylight(T,scene,M(X),M(Y),Math.max(...FL.map(f=>f.y+Math.max(M(f.P.ceil),...(f.P.rises||[]).flatMap(r=>r.slice(4)).map(M)))),Math.min(4096,textureLimit(rend)));
rend.shadowMap.enabled = !!daylight;
const nodes = !!daylight && !!rend.isWebGPURenderer, shadowsDue = () => !!daylight && (nodes ? daylight.sun.shadow.needsUpdate : rend.shadowMap.needsUpdate); /* with baked light there are none, and nothing would ever say they are done */ // WebGPURenderer asks the light itself, and would draw its shadows again for every picture
if (nodes) daylight.sun.shadow.autoUpdate = false;
// Baked light never reached a face that stood against a wall, such as the back of a wardrobe. Low walls shows those faces above the wall, so it adds a little light from everywhere
const bare = BAKED ? new T.AmbientLight(0xffffff, 0) : null; if (bare) scene.add(bare);
const lm = (n, { maps, L } = now) => { if (!BAKED) return null; n = L[n] ? n : n.replace('0', ''); if (!maps[n]) { const t = maps[n] = new T.Texture(); t.colorSpace = T.SRGBColorSpace; t.flipY = false; t.channel = 1; t.anisotropy = 4; if (n.startsWith('atlas')) { t.generateMipmaps = false; t.minFilter = T.LinearFilter; } } return maps[n]; };

// painted textures, sized in metres
let now = FL[0]; // the floor being put together
let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647, aniso = rend.capabilities?.getMaxAnisotropy() ?? rend.getMaxAnisotropy();
const tex = (w, h, f, sx, sy) => { const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d'), w, h); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = aniso; if (sx) { t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(1 / sx, 1 / sy); } return t; };
const grain = (g, x, y, w, h, n, rgb) => { g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip(); for (let i = 0; i < n; i++) { const a = y + rnd() * h, b = rnd() * h * .14; rnd(); g.strokeStyle = `rgba(${rgb},${.03 + rnd() * .1})`; g.lineWidth = .6 + rnd() * 2.2; g.beginPath(); g.moveTo(x, a); g.bezierCurveTo(x + w * .3, a + b, x + w * .6, a - b, x + w, a + b * .4); g.stroke(); } g.restore(); };
const mottle = (g, w, h, n, k) => { for (let i = 0; i < n; i++) { const x = rnd() * w, y = rnd() * h, r = 20 + rnd() * 110, c = rnd() > .5 ? '255,255,255' : '120,104,84'; for (const a of [-w, 0, w]) for (const b of [-h, 0, h]) { const X0 = x + a, Y0 = y + b; if (X0 + r < 0 || X0 - r > w || Y0 + r < 0 || Y0 - r > h) continue; const q = g.createRadialGradient(X0, Y0, 0, X0, Y0, r); q.addColorStop(0, `rgba(${c},${k})`); q.addColorStop(1, `rgba(${c},0)`); g.fillStyle = q; g.fillRect(X0 - r, Y0 - r, 2 * r, 2 * r); } } };
const PAINT = {
  wood: c => tex(1024, 512, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); grain(g, 0, 0, w, h, 150, '96,56,22'); grain(g, 0, 0, w, h, 60, '255,230,190'); }, 1.6, .8),
  weave: c => tex(256, 256, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); for (let y = 0; y < h; y += 4) for (let x = 0; x < w; x += 4) { g.fillStyle = `rgba(${rnd() > .5 ? '255,250,240' : '70,58,44'},${rnd() * .16})`; g.fillRect(x, y, (x + y) % 8 ? 4 : 2, (x + y) % 8 ? 2 : 4); } }, .5, .5),
  plaster: c => tex(512, 512, (g, w, h) => { g.fillStyle = c; g.fillRect(0, 0, w, h); mottle(g, w, h, 130, .05); }, 3, 3) };
const hsl = c => { const q = new T.Color(c).getHSL({}, T.SRGBColorSpace); return [q.h * 360, q.s * 100, q.l * 100]; }, [FH, FS, FB] = hsl(SC.MATS.floor.c); // every board varies a little around the floor colour
const planks = tex(2048, 1024, (g, w, h) => { const u = h / 8; for (let r = 0; r < 8; r++) { const L = w / 2, off = rnd() * L, two = [0, 1].map(() => [FH + rnd() * 4 - 2, Math.max(0, FS + rnd() * 7 - 3.5), FB + rnd() * 9 - 4.5]); for (let k = -1; k < 3; k++) { const q = (k + 2) % 2, x = off + k * L, keep = seed; seed = 1000 + r * 37 + q * 911; for (let i = 0; i < 5; i++) rnd(); const [a, b, c] = two[q]; g.fillStyle = `hsl(${a},${b}%,${c}%)`; g.fillRect(x, r * u, L + 1, u); grain(g, x, r * u, L, u, 46, '112,70,30'); grain(g, x, r * u, L, u, 14, '255,232,190'); g.fillStyle = 'rgba(60,36,14,.5)'; g.fillRect(x, r * u, 2, u); g.fillRect(x, r * u, L, 1.6); seed = keep; } } }, 3.2, 1.44);
const tiles = tex(512, 512, (g, w, h) => { g.fillStyle = SC.MATS.tile.c; g.fillRect(0, 0, w, h); mottle(g, w, h, 120, .07); g.strokeStyle = 'rgba(80,78,74,.45)'; g.lineWidth = 3; g.strokeRect(0, 0, w, h); }, .6, .6);
if (typeof PHOTOS !== 'undefined') addFinishPhotos(PHOTOS);
const told = m => { if (BAKED) m.onBeforeCompile = reflections.tell; return m; };
const painted = {}, std = (o, light) => told(new T.MeshStandardMaterial({ roughness: .9, dithering: true, envMapIntensity: BAKED ? .4 : .55 * lighting.sky, ...o, ...(light ? { lightMap: light, lightMapIntensity: KL } : {}) }));
const matOf = (n, flat) => { const d = now.SC.MATS[n];
  const fabric = !d.cloth && textile(n, d.c, d.clear ? { transparent: true, opacity: d.clear, depthWrite: false } : {});
  if (fabric) return fabric;
  if (d.cloth) { const m = std({ ...finishOptions(T, d.cloth, redraw), side: d.two ? T.DoubleSide : T.FrontSide }, flat && lm('atlas')); m.userData.cloth = d.cloth; return m; } const t = flat && d.t ? painted[n] ||= PAINT[d.t](d.c) : null; return std({ color: t ? 0xffffff : d.c, map: t, roughness: d.r ?? .95, metalness: BAKED ? (d.m || 0) * .5 : d.m || 0, side: d.two ? T.DoubleSide : T.FrontSide, ...(d.clear && { transparent: true, opacity: d.clear, depthWrite: false }) }, flat && lm('atlas')); };
// what reliefLight needs to know of the finish s, and of the openings in the walls of a level. On a phone the wall stays flat
const stones = (s, { P }) => ({ photo: finishPhotos[s.kind], scale: s.scale, steps: s.rotation || matchMedia('(pointer: coarse)').matches ? 0 : 20, redraw: () => redraw(), openings: P ? [...P.windows.map(w => [w.pose, w.hole || w.at, w.z0, w.z1]), ...P.doors.map(d => [d.pose, d.hole || d.at, 0, P.doorH])].filter(q => !q[0]).map(([, [a, b, c, d], low, high]) => [a, low, b, c, high, d].map(M)) : [] });
const reliefs = [], BESIDE = { value: 1 }, facades = new Set(), OPEN = { value: 1 }, INDOORS = { value: 1 }, LEAST = { value: 0 }; // what stands in the garden is lit by the whole sun, on a scale that is made for rooms: by day it gets as much of it as the ground there, and never less than the sky gives (least)
const lit = (m, open) => { if (!BAKED) return m; m.defines = { ...m.defines, USE_VLIGHT: '' }; m.onBeforeCompile = s => { reflections.tell(s); s.uniforms.openAir = open === true ? OPEN : open || INDOORS; s.uniforms.least = open === true ? LEAST : { value: 0 }; s.vertexShader = 'attribute vec3 light;varying vec3 vLight;uniform float openAir;uniform float least;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\nvLight=max(light*light*openAir,vec3(least))*${KL.toFixed(4)};`); s.fragmentShader = 'varying vec3 vLight;\n' + s.fragmentShader; }; return m; };

// pictures of the models (things.js): one material for each piece, shared by every copy
const pictures = new Map(), picture = (src, srgb) => { const key = (srgb ? 'colour ' : 'detail ') + src; if (pictures.has(key)) return pictures.get(key); const t = new T.Texture(); pictures.set(key, t); // models that share a picture also share its memory
  if (srgb) t.colorSpace = T.SRGBColorSpace; t.flipY = false; t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = aniso; waiting.push(image(src).then(i => { t.image = i; t.needsUpdate = true; })); return t; }, waiting = [], image = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
let linens = null; const threaded = q => linens ||= (() => { const both = [0, 1].map(i => { const t = new T.Texture(); if (!i) t.colorSpace = T.SRGBColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(.25, .25); t.anisotropy = aniso; return t; }); waiting.push(Promise.all([image(q.map), image(q.bumps)]).then(im => threadedLinen(...im).forEach((c, i) => { both[i].image = c; both[i].needsUpdate = true; }))); return both; })();
const lampSurface = new T.MeshStandardMaterial({side:T.DoubleSide,roughness:.75}), wallLamp = lampSurface.clone(); // wallLamp: a glow that belongs to a wall, and is lowered with it
setLampSurface(lampSurface,lighting.lamps, !!BAKED); setLampSurface(wallLamp,lighting.lamps, !!BAKED);
const haloLight = []; // the glow of hidden strips. Baked light has the real one
const lampShades = []; // the shades of the lamps, which glow with them
let grained = null; const veneer = () => { if (!grained) { grained = new T.CanvasTexture(finishPattern('grain')); grained.colorSpace = T.SRGBColorSpace; grained.wrapS = grained.wrapT = T.RepeatWrapping; grained.repeat.set(1 / .9, 1 / 2.6); grained.anisotropy = 8; } return grained; };
const skins = {}, skin = ({ name, k, p, g }) => p.diffuser ? lampSurface : (skins[(BAKED && g === 'site' ? 'open|' : '') + (p.cloth ? 'cloth|' + JSON.stringify([p.cloth, p.two]) : name + '|' + k)] ||= (() => { if (p.cloth) return lit(std({ ...finishOptions(T, p.cloth, redraw), side: p.two ? T.DoubleSide : T.FrontSide }), g === 'site'); const fabric = !p.clear && !p.shade && textile(p.dye, p.mean || p.c);
  if (fabric) return fabric;
  const linen = plainCloth(p) && finishPhotos.woven_linen; if (linen) return lit(std({ color: finishColour(new T.Color(), { kind: 'woven_linen', color: p.mean }), map: threaded(linen)[0], normalMap: threaded(linen)[1], roughness: linen.rough, metalness: 0, side: p.two ? T.DoubleSide : T.FrontSide }), g === 'site'); const rough = p.rough ? picture(p.rough) : null; const m = lit(std({ color: p.gain ? new T.Color().setRGB(...p.gain) : p.c, map: p.grain ? veneer() : p.map ? picture(p.map, true) : null, normalMap: p.bump ? picture(p.bump) : null, roughnessMap: rough, metalnessMap: rough, roughness: p.r, metalness: BAKED ? p.m * .6 : p.m, side: p.two ? T.DoubleSide : T.FrontSide, alphaTest: p.holes || 0, ...(p.tinted && { vertexColors: true }), ...(p.clear && { transparent: true, opacity: p.clear, depthWrite: false }) }), g === 'site'); if (p.shade) { lampShades.push(m); setLampShade(m, lighting.lamps); } return m; })());
const geoOf = a => { const g = new T.BufferGeometry(); for (const [k, v, n, norm] of a) g.setAttribute(k, new T.BufferAttribute(v, n, norm)); return g; };
const add = (g, geo, mat, shadow = true) => { const m = new T.Mesh(mat.userData.finish ? finishUV(T, geo) : mat.userData.cloth ? layCloth(T, geo, undefined, mat.userData.cloth.grain) : geo, mat); m.matrixAutoUpdate = false; m.castShadow = m.receiveShadow = shadow; (lowering ? lowOf(g) : now.g[g]).add(m); return m; };
const sorted = (list, f) => { const o = {}; for (const i of list) (o[i.g + '|' + i.mat + '|' + (i.whole ? 1 : '')] ||= []).push(i); for (const k in o) { const [g, mat] = k.split('|'); lowering = !o[k][0].whole; f(g, mat, o[k]); } lowering = false; };
// floor, tiled rooms, ceiling
const shapeOf = (r, holes = []) => { const P = q => q.map(p => new T.Vector2(M(p[0]), M(p[1]))), s = new T.Shape(P(r)); s.holes = holes.map(h => new T.Path(P(h))); return s; };
const FULL = [[0, 0], [1, 0], [1, 1], [0, 1]], fan = p => { const c = p.cut || FULL, out = []; for (let i = 2; i < c.length; i++) out.push(c[0], c[i - 1], c[i]); return out; }; // the triangles of a panel
const faces = (shapes, y, up, bend, out = { P: [], N: [], U: [], L: [] }) => { const [h, hx, hz] = y.length ? y : [y, 0, 0], way = up ? 1 : -1, k = way / Math.hypot(hx, 1, hz), { P, N, U, L } = out, off = Math.max(.045, now.SC.span / 400); for (const s of shapes) { const q = new T.ShapeGeometry(s), a = q.attributes.position, ix = q.index.array; for (let i = 0; i < ix.length; i += 3) { const t = [0, 1, 2].map(k => [a.getX(ix[i + k]), a.getY(ix[i + k])]), cw = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]) > 0; if (cw === up) t.reverse(); for (const [x, z] of t) { P.push(x, h + hx * x + hz * z, z); let at = [x, z];
  if (bend) { const { slope: [sx, sz], flat } = buildScene.round(bend, x, z), g = Math.hypot(sx, sz), l = way / Math.hypot(g, 1), in_ = g ? off * Math.min(1, g / 1.5) / g : 0; N.push(-sx * l, l, -sz * l); U.push(...flat); at = [x + sx * in_, z + sz * in_]; } // where it is steep, a point of its light covers a long way: it is taken a little further in, away from the dark inside of the wall
  else { N.push(-hx * k, k, -hz * k); U.push(x, z); } L.push((at[0] + .1) / now.SC.span, (at[1] + .1) / now.SC.span); } } } return out; };
const joined = (g, { P, N, U, L }, mat, shadow, flat) => add(g, geoOf([['position', new Float32Array(P), 3], ['normal', new Float32Array(N), 3], ['uv', new Float32Array(U), 2], ['uv1', new Float32Array(L), 2], ...(flat ? [['flat', new Float32Array(U), 2]] : [])]), mat, shadow), sheet = (g, shapes, y, up, mat, shadow) => joined(g, faces(shapes, y, up), mat, shadow);
const whole = polys => polys.map(p => shapeOf(p[0], p.slice(1))), plain = c => new T.MeshBasicMaterial({ color: c, toneMapped: false });
const mirrors = setupMirrors({ T, rend, scene, cam }), person = setupPerson({ T, parent: building, baked: BAKED });
const raise = f => { now = f; const { P, SC, total } = f, CEIL = P.ceil, root = new T.Group(); root.position.y = f.y; building.add(root); for (const n of ['base', 'style', 'ceil', 'top', 'cap', 'slab', 'site']) root.add(f.g[n] = new T.Group());
const finish = (key, light, fallback) => {
  const s = (key === 'facade' && OUT.walls) || P.finishes?.[key] || (/^rf\d+$/.test(key) ? P.rooms[key.slice(2)].finish : null) || (/^wf\d+$/.test(key) ? P.wallFinishes[key.slice(2)].finish : null); // a finish of the level, of the floor of one room, or of one wall
  if (!s) return fallback();
  const material = std(finishOptions(T, s, redraw), lm(light));
  material.userData.finish = true;
  if (BAKED && light !== 'floor' && finishPhotos[s.kind]?.deep) { const r = reliefLight(T, { ...stones(s, now, key), ...(key === 'facade' ? { sun: new T.Vector3(...(PLAN.sun || defaultSun)).normalize().toArray(), ground: f.i ? null : G0, corners: P.outline.map(p => p.map(M)) } : lightsOf(now, key)) }); material.onBeforeCompile = q => { reflections.tell(q); r.tell(q); }; material.customProgramCacheKey = () => 'relief'; reliefs.push(r); }
  return material;
};
// where the light of a wall comes from, for reliefLight: the windows of its level by day and the lamps by night, nearest first
const lightsOf = ({ P, SC }, key) => {
  const rooms = P.rooms.map(r => { const q = r.poly || r.rects.flatMap(([a, b, c, d]) => [[a, b], [c, d]]), x = q.map(p => p[0]), z = q.map(p => p[1]); return [Math.min(...x), Math.min(...z), Math.max(...x), Math.max(...z)].map(M); });
  const roomAt = (x, z) => rooms.find(([a, b, c, d]) => x >= a && x <= c && z >= b && z <= d) || [-1e3, -1e3, 1e3, 1e3], runs = /^wf/.test(key) ? P.wallFinishes[key.slice(2)].runs : [];
  const mid = runs.length ? [0, 1].map(k => M(runs.reduce((a, r) => a + r[k] + r[k + 2], 0) / runs.length / 2)) : [M(P.X || 0) / 2, M(P.Y || 0) / 2], near = list => list.sort((p, q) => Math.hypot(p.at[0] - mid[0], p.at[2] - mid[1]) - Math.hypot(q.at[0] - mid[0], q.at[2] - mid[1]));
  const most = Math.max(...SC.lights.map(l => l.e), 1e-6);
  return { day: near(insideWindows(T, P.windows, P.outline).map(w => ({ at: [w.center.x, (w.low + w.high) / 2, w.center.z], way: w.normal.toArray(), power: w.width * (w.high - w.low), room: roomAt(w.center.x + w.normal.x * .3, w.center.z + w.normal.z * .3) }))),
    night: near(SC.lights.map(l => ({ at: l.p, way: l.dir, power: 1.2 * l.e / most, room: roomAt(l.p[0], l.p[2]) }))) };
};
f.leaf = []; f.outer = []; f.trim = []; f.open = OUT && !BAKED ? outerOpenings(P, posed) : []; // outer: the meshes with the outer faces of the walls. trim: the frames in their openings (open)
const take = (list, leaf) => list.filter(p => !!p.leaf === leaf);
sorted(SC.panels, (g, mat, list) => { for (const leaf of [false, true]) { const chunk = take(list, leaf); if (!chunk.length) continue; const P = [], N = [], U = [], L = [], Z = SC.SIZE, R = chunk.some(p => p.bent) ? [] : null; for (const p of chunk) { const [x, y, w, h, turn] = p.lm, s = p.bent ? p.bent[2] : p.o[0] * .37 + p.o[2] * .61, wide = p.bent || p.len[0] >= p.len[1]; for (const [a, b] of fan(p)) { for (let i = 0; i < 3; i++) P.push(p.o[i] + p.u[i] * a + p.v[i] * b); N.push(...(p.bent ? p.bent[0].map((n, i) => n + (p.bent[1][i] - n) * a) : p.n)); const u = p.len[0] * a, v = p.len[1] * b; if (R) R.push(p.bent ? 1 : 0, s + u); U.push(...(p.from ? [p.from[0] + u, p.from[1] + v] : p.bent ? [u + s, v] : wide ? [u + s, v + s] : [v + s, u + s])); const [i, j] = turn ? [b, a] : [a, b]; L.push((x + .5 + (w - 1) * i) / Z, (y + .5 + (h - 1) * j) / Z); } }
  const m = finish(mat, 'atlas', () => matOf(mat, true)); f.swap.push([m, 'atlas']); const mesh = add(g, geoOf([['position', new Float32Array(P), 3], ['normal', new Float32Array(N), 3], ['uv', new Float32Array(U), 2], ['uv1', new Float32Array(L), 2], ...(R ? [['bent', new Float32Array(R), 2]] : [])]), m); if (leaf) f.leaf.push(mesh); else if (mat === 'wall' || mat === 'facade') f.outer.push(mesh); if (mat === 'facade' && BAKED) facades.add(m); } });
f.VL = new Uint8Array(BAKED ? total * 3 : 0); { let o = 0; for (const p of SC.parts) { p.at = o; o += p.geo.attributes.position.count; } } // filled when the light images arrive
const inWall = p => { if (p.leaf || !f.open.length) return false; if (!p.geo.boundingSphere) p.geo.computeBoundingSphere(); const c = p.geo.boundingSphere.center; return f.open.some(q => inOpening(q, c.x * 1000, c.z * 1000, 150) !== null); };
sorted(SC.parts, (g, mat, list) => { const trim = new Set(mat === 'lamp' || SC.MATS[mat]?.clear ? [] : list.filter(inWall)); for (const leaf of [false, true, 'trim']) { const chunk = leaf === 'trim' ? [...trim] : take(list, leaf).filter(p => !trim.has(p)); if (!chunk.length) continue; const n = chunk.reduce((a, p) => a + p.geo.attributes.position.count, 0), P = new Float32Array(n * 3), N = new Float32Array(n * 3), V = new Uint8Array(BAKED ? n * 3 : 0); let o = 0; for (const p of chunk) { const k = p.geo.attributes.position.count * 3; P.set(p.geo.attributes.position.array, o); N.set(p.geo.attributes.normal.array, o); f.vAttr.push([V, o, p.at * 3, k]); o += k; } const cloth = SC.MATS[mat]?.cloth, along = cloth && Float32Array.from(chunk.flatMap(p => Array.from(layCloth(T, p.geo, undefined, cloth.grain).attributes.uv.array))); /* each board by itself, before they are one shape */ const m = add(g, geoOf([['position', P, 3], ['normal', N, 3], ...(along ? [['along', along, 2]] : []), ...(BAKED ? [['light', V, 3, true]] : [])]), mat === 'lamp' ? lowering ? wallLamp : lampSurface : lit(matOf(mat), g === 'site'), !SC.MATS[mat]?.clear); if (BAKED) for (const q of f.vAttr.slice(-chunk.length)) q.push(m.geometry.attributes.light); if (leaf === 'trim') f.trim.push(m); else if (leaf) f.leaf.push(m); else if (g !== 'site' && mat !== 'lamp') inPieces(T, m, 900); } });
sorted(SC.glass.map(p => ({ ...p, mat: 'glass' })), (g, _, list) => { for (const leaf of [false, true]) { const chunk = take(list, leaf); if (!chunk.length) continue; const P = new Float32Array(chunk.reduce((a, p) => a + p.geo.attributes.position.array.length, 0)); let o = 0; for (const p of chunk) { P.set(p.geo.attributes.position.array, o); o += p.geo.attributes.position.array.length; } const geo = geoOf([['position', P, 3]]); if (pane) geo.computeVertexNormals(); const m = add(g, geo, pane || new T.MeshBasicMaterial({ color: 0xb9c5c0, transparent: true, opacity: .13, depthWrite: false }), false); m.renderOrder = 3; if (leaf) f.leaf.push(m); } });
sorted(SC.lamps, (g, mat, list) => { const P = []; for (const p of list) for (const [a, b] of [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]) for (let i = 0; i < 3; i++) P.push(p.o[i] + p.u[i] * a + p.v[i] * b); const geo = geoOf([['position', new Float32Array(P), 3]]); geo.computeVertexNormals(); /* without them WebGL works out no number for the light, and the picture of the room for reflections turns black */ add(g, geo, lowering ? wallLamp : lampSurface, false); });
if (!BAKED && SC.halos.length) { const m = haloMesh(T, SC.halos, rend); setHalo(m.material, lighting.lamps); haloLight.push(m.material); f.g.ceil.add(m); }

for (const q of SC.mirrors) mirrors.add(f.g[q.g], q);
f.tLight = []; { for (const t of joinPlain(T, f.TH, shared.joined ||= {})) { let g = t.geo; if (BAKED) { g = new T.BufferGeometry(); g.setIndex(t.geo.index); for (const n in t.geo.attributes) g.setAttribute(n, t.geo.attributes[n]); const V = new Uint8Array(t.p.n * 3), a = new T.BufferAttribute(V, 3, true); g.setAttribute('light', a); for (const [from, to, n] of t.runs) f.tLight.push([V.subarray(to * 3, (to + n) * 3), from, a]); } const m = add(t.g, g, skin(t), !t.p.clear); m.matrix.copy(t.matrix); if (t.plant) leafy.push(m); } }

const fm = finish('floor', 'floor', () => std({ map: planks, roughness: .5 }, lm('floor'))), tm = std({ map: tiles, roughness: .35 }, lm('floor')); f.swap.push([fm, 'floor'], [tm, 'floor']);
if (bounce || optics.casing && !BAKED) {
  f.openings = insideWindows(T, P.windows, P.outline);
  if (optics.casing) {
    const trim = windowCasing(T, f.openings, optics.casing, P.ceil / 1000);
    if (trim) f.g.ceil.add(trim);
  }
}
if (optics.rays) {
  f.beam = windowRays(T, P.windows, P.outline, P.solid, PLAN.sun || defaultSun);
  if (f.beam) f.g.ceil.add(f.beam);
}
const shadeStart = f.g.base.children.length;
sheet('base', whole(P.floor), 0, true, fm); for (const q of [...(P.floorLevels || []), ...(P.treads || [])]) sheet('base', whole(q.polys), M(q.h), true, fm);
const laid = roomFloors(P), tiled = laid.filter(l => !l.finish && !l.up).flatMap(l => whole(l.polys)); if (tiled.length) sheet('base', tiled, .004, true, tm); for (const l of laid) if (!l.finish && l.up) sheet('base', whole(l.polys), .004 + l.up, true, tm);
for (const l of laid) if (l.finish) { const m = finish(l.mat, 'floor'); f.swap.push([m, 'floor']); sheet('base', whole(l.polys), .004 + l.up, true, m); }
if (!BAKED && (PLAN.environment?.contact || PLAN.environment?.occlusion)) {
  f.shading = tourFloorShade(T, X, Y, f.g.base.children.slice(shadeStart), P, PLAN.environment);
}
sheet('ceil', whole(P.roof), M(CEIL), false, finish('ceil', 'ceil', () => std({ map: PAINT.plaster(SC.MATS.ceil.c), roughness: 1 }, lm('ceil'))));
{ const ceilings = () => finish('ceil', 'ceil', () => std({ map: PAINT.plaster(SC.MATS.ceil.c), roughness: 1 }, lm('ceil'))), curved = (P.tops || []).filter(q => q.bend), at = ([a, b, c]) => [M(a), b, c]; // rooms with their own ceiling, and the roof over them
  for (const { polys, plane, bend } of P.tops || []) if (!bend) sheet('ceil', whole(polys), at(plane), false, ceilings());
  if (curved.length) joined('ceil', curved.reduce((out, { polys, plane, bend }) => faces(whole(polys), at(plane), false, bend, out), undefined), ceilings(), undefined, true); // all its strips as one
  for (const { polys, plane } of P.caps || []) sheet('ceil', whole(polys), at(plane), true, plain('#cfc8bc')); }
// clean cut faces: on top of the walls from outside, and at 900 mm for low walls
const cut = z => P.bands.filter(b => b.z1 === z).flatMap(b => whole(b.polys)), thin = P.partitions.flatMap(({ pose, line: [a, b, c, e], v, segs, gaps, thick }) => [...segs, ...(thick >= 40 ? [] : gaps)].map(([p, q]) => { const t = Math.max(22, thick / 2); return shapeOf((v ? [[a - t, p], [a + t, p], [a + t, q], [a - t, q]] : [[p, b - t], [q, b - t], [q, b + t], [p, b + t]]).map(k => posed(pose, k))); })), posts = P.columns.map(([x, d, w, l]) => shapeOf([[x - w / 2 - 4, d - l / 2 - 4], [x + w / 2 + 4, d - l / 2 - 4], [x + w / 2 + 4, d + l / 2 + 4], [x - w / 2 - 4, d + l / 2 + 4]]));
for (const [shapes, y] of P.wallTops ? P.wallTops.map(({ polys, plane: [a, b, c] }) => [whole(polys), [M(a) + .0001, b, c]]) : [[[...cut(CEIL), ...posts, ...thin], M(CEIL) + .0001]]) sheet('top', shapes, y, true, plain('#f4f1eb'), false); sheet('cap', [...cut(900), ...posts], .898, true, plain('#d9d3c8'), false);
if (P.slab) { sheet('slab', whole(P.slab.polys), -.012, true, OUT && !BAKED ? std({ color: '#cfc8bc' }) : plain('#cfc8bc'), !!OUT && !BAKED); if (P.slab.over.length) sheet('slab', whole(P.slab.over), -M(P.slab.drop), false, plain('#a9a297'), false); } // flat roof where the floor below is larger, underside where this one is
if (!f.i) { const k = 1024 / (SIZE * 1.3), o = SIZE * .15, t = tex(1024, 1024, g => { g.filter = 'blur(14px)'; g.fillStyle = 'rgba(30,26,20,.5)'; g.beginPath(); P.outline.forEach((p, i) => g[i ? 'lineTo' : 'moveTo']((M(p[0]) + o) * k, (M(p[1]) + o) * k)); g.fill(); }), g = new T.PlaneGeometry(SIZE * 1.3, SIZE * 1.3); g.rotateX(-Math.PI / 2); g.translate(SIZE * .5, -.03, SIZE * .5); add('top', g, new T.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, opacity: .55 }), false).renderOrder = -1; }
};
FL.forEach(raise); scene.updateMatrixWorld(true);
// ---------- what lies around the building (outside.js): the roof in a group of its own, so that it can be taken away
const SITE = OUT && (() => { const yard = new T.Group(), roof = new T.Group(), face = FL[0].SC.MATS.wall.c, { parts, mats } = buildOutside(T, OUT, OUT.planting === 'realistic', 400), made = {}, flat = [], outer = [];
  mats.outerwall.c = OUT.walls?.color || face; const kept = {}, shines = [], glows = [], bulbs = [], laid = [], glow = gardenGlow(T, OUT, FL[0].P.outline, BAKED ? .09 : 0, FL[0].g.site.children.filter(m => m.isMesh && m.castShadow).map(m => ({ geo: m.geometry, at: m.matrix }))); let drift = 0; const foliage = gardenMotion();
  const sun = new T.Vector3(...(PLAN.sun || defaultSun)).normalize(), rim = OUT.beyond ? 24 : 9, b = OUT.bounds.map(M), shade = BAKED ? sunShade(T, rend, { box: [b[0] - rim, b[1] - rim, b[2] + rim, b[3] + rim], high: M(Math.max(OUT.top, OUT.roof?.top || 0)) + 6, sun: sun.toArray(), soft: PLAN.lighting?.softness, size: Math.min(matchMedia('(pointer: coarse)').matches ? 2048 : 4096, textureLimit(rend)) }) : null;
  let soon = 0; const shadeSoon = () => { if (!BAKED) return; clearTimeout(soon); soon = setTimeout(() => { shadows(); redraw(); }, 60); }; // again when the picture of a leaf arrives, as its shadow has the same holes
  const look = (n, name) => made[n] ||= (() => { const m = drawn(n), map = glow?.of(name, n); if (map) { laid.push([m, map]); if (!BAKED) { m.lightMap = map; m.lightMapIntensity = 0; } } return m; })();
  const drawn = n => { const d = mats[n], o = outsideLook(T, d, { photos: typeof GROUND === 'undefined' ? {} : GROUND, sharp: aniso, done: () => { shadeSoon(); redraw(!BAKED); }, plain: BAKED, kept });
    if (n === 'outerwall' && OUT.walls) { const m = lit(std(finishOptions(T, OUT.walls, redraw)), BESIDE); m.userData.finish = true; if (BAKED && finishPhotos[OUT.walls.kind]?.deep) { const r = reliefLight(T, { ...stones(OUT.walls, {}), sun: sun.toArray(), ground: G0, corners: FL[0].P.outline.map(p => p.map(M)) }), was = m.onBeforeCompile; m.onBeforeCompile = s => { was(s); r.tell(s); s.fragmentShader = `#define vBright ${KL.toFixed(4)}\n` + s.fragmentShader; }; m.customProgramCacheKey = () => 'relief beside'; reliefs.push(r); } return m; }
    if (d.glow) { const m = new T.MeshBasicMaterial({ color: d.c }); bulbs.push([m, m.color.clone()]); return m; }
    if (BAKED) { const m = new T.MeshBasicMaterial({ ...o, vertexColors: true }); if (!d.clear) shade.tell(m, !d.cut, d.under !== undefined && !/^sea/.test(n) ? kept.shimmer ||= waterPicture(T, 'shimmer', aniso) : null); if (d.lit) m.userData.lit = true; flat.push([m, m.color.clone().multiplyScalar(n === 'outerwall' ? 2.3 : 1.7)]); return m; } // baked light has none for the garden: it is shaded by how it faces the sun, about as bright as the walls beside it
    const m = new T.MeshStandardMaterial({ ...o, envMapIntensity: d.clear ? .45 : .35, dithering: true }); if (m.emissiveMap) { m.userData.lit = d.lit; glows.push(m); } return m; };
  const sea = OUT.shore && rend.isWebGLRenderer ? seaWater(T, kept, OUT, aniso, SKY.material.map, sun.toArray()) : null; if (sea) { sea.name = 'Sea'; yard.add(sea); mats.seabed.c = OUT.shore.sand; }      // it has the colour of the water itself
  for (const { name, mat, geo, level } of parts) { if (sea && /^(watersea|foam)$/.test(mat)) continue; const m = new T.Mesh(geo, look(mat, name)); if (glow?.of(name, mat)) glow.lay(geo); if (m.material.userData.finish) { finishUV(T, geo); if (BAKED) geo.setAttribute('light', new T.BufferAttribute(new Float32Array(geo.attributes.position.count * 3).fill(.5), 3)); } const under = mats[mat].under; if (under !== undefined) underWater(T, geo, under); if (BAKED && m.material.vertexColors) { const deep = geo.attributes.color, n = geo.attributes.normal, c = new Float32Array(n.count * 3); for (let i = 0; i < n.count; i++) c.fill(SUNLIT.sky + SUNLIT.up * n.getY(i) + SUNLIT.sun * Math.max(0, n.getX(i) * sun.x + n.getY(i) * sun.y + n.getZ(i) * sun.z), i * 3, i * 3 + 3); if (deep) for (let i = 0; i < c.length; i++) c[i] *= deep.array[i]; geo.setAttribute('color', new T.BufferAttribute(c, 3)); }
    m.castShadow = !mats[mat].clear && !/^(ground|pool|seabed|far)/.test(mat); m.receiveShadow = !mats[mat].clear; m.matrixAutoUpdate = false; if (mats[mat].clear) m.renderOrder = 2; m.name = name; if (level !== undefined) { m.position.y = -FL[level].y; m.updateMatrix(); } const home = level !== undefined ? FL[level].g.base : name === 'Roof' ? roof : yard; home.add(m); if (optics.breeze) foliage.add(m, mat); if (mat === 'outerwall') outer.push(m); if (name === 'Plants' || name.startsWith('Beyond ')) leafy.push(...inPieces(T, m, 3000, 3));
    if (mats[mat].waves) { const s = mats[mat].far ? seaShine(T, kept, OUT, aniso, rend) : new T.Mesh(geo, waterShine(T, kept, aniso, rend)); shines.push(s); s.name = name; s.position.copy(m.position); s.updateMatrix(); s.matrixAutoUpdate = false; s.renderOrder = 3; home.add(s); } } // a pool on a floor is there whenever that floor is
  if (!OUT.sea) { const land = OUT.shore ? new T.Shape(shoreLand(OUT, 400e3, true).ring.map(q => new T.Vector2(q[0] / 1000, -q[1] / 1000))) : new T.Shape().absarc((OUT.bounds[0] + OUT.bounds[2]) / 2000, -(OUT.bounds[1] + OUT.bounds[3]) / 2000, 400, 0, 2 * Math.PI); if (!OUT.shore) for (const p of OUT.pools) if (p.y === undefined) for (const [ring] of p.water) land.holes.push(new T.Path(ring.map(q => new T.Vector2(q[0] / 1000, -q[1] / 1000)))); // open where a pool goes down through it, or the ground does
  if (!OUT.shore) { const pits = (OUT.pits || []).flatMap(q => q.hi === 0 ? q.polys : []); for (const [ring] of pits) { land.holes = land.holes.filter(h => !withinRing(ring, h.getPoint(0).x * 1000, -h.getPoint(0).y * 1000)); land.holes.push(new T.Path(ring.map(q => new T.Vector2(q[0] / 1000, -q[1] / 1000)))); } }
  const far = new T.Mesh(new T.ShapeGeometry(land, 64).rotateX(-Math.PI / 2).translate(0, G0 - .26, 0), new T.MeshBasicMaterial({ color: 0xa9bd8c })); if (shade) shade.tell(far.material); yard.add(far); flat.push([far.material, far.material.color.clone()]); } // the land beyond the plot, which fades into the sky. The sea goes on by itself
  yard.visible = roof.visible = false; scene.add(yard, roof);
  const all = q => { const out = []; q.traverse(m => { if (m.isMesh) out.push(m); }); return out; }, casters = [yard, roof, ...FL.flatMap(f => ['base', 'slab', 'style', 'site'].map(n => f.g[n]))].flatMap(all).filter(m => m.castShadow), sunny = new Map(), shadows = () => { sunny.clear(); shade?.draw(casters); };
  // The light on someone who stands in the garden, as bright as the things around them: from the sky and the sun, or from the lamps at night. The graphics card is asked once for each half metre
  const lightAt = (x, d, y) => { if (lighting.night) return (glow?.at(x, d) || [.09, .09, .108]).map(v => Math.PI * 1.5 * Math.min(.45, v)); const k = `${Math.round(x / 500)} ${Math.round(d / 500)}`; if (!sunny.has(k)) sunny.set(k, shade.at(M(x), y + 1, M(d))); const v = Math.PI * 1.35 * sunny.get(k); return [v, v, v]; };
  // What the water mirrors: a picture all around, taken once over the first pool, or where the beach meets the sea
  // The gables, and the foot of the house, were not there when the light was calculated. They take it from the wall that they belong to: from its nearest spots that look the same way
  const beside = () => { const own = outer.filter(m => m.geometry.attributes.light); if (!BAKED || !own.length) return; const spots = [];
    for (const f of FL) { const i = lm('atlas', f).image, c = document.createElement('canvas'), Z = f.SC.SIZE, k = i.width / Z; c.width = i.width; c.height = i.height; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data;
      for (const p of f.SC.panels) if (p.mat === 'facade' && !p.leaf && !p.bent) { const [x, y, w, h, turn] = p.lm; for (let a = .06; a < 1; a += .08) for (let b = .06; b < 1; b += .08) { const [u, v] = turn ? [b, a] : [a, b], at = 4 * (Math.floor((y + .5 + (h - 1) * v) * k) * c.width + Math.floor((x + .5 + (w - 1) * u) * k)); spots.push({ at: [0, 1, 2].map(i => p.o[i] + p.u[i] * a + p.v[i] * b + (i === 1 ? f.y : 0)), n: p.n, c: [0, 1, 2].map(i => (d[at + i] / 255) ** 2.2) }); } } }
    for (const { geometry: { attributes: { position: p, normal: n, light: l } } } of own) { for (let i = 0; i < p.count; i++) { const same = spots.filter(s => s.n[0] * n.getX(i) + s.n[2] * n.getZ(i) > .9); if (!same.length) continue; const far = s => Math.abs(s.at[1] - p.getY(i)) + .15 * Math.hypot(s.at[0] - p.getX(i), s.at[2] - p.getZ(i)), least = Math.min(...same.map(far)) + .35, near = same.filter(s => far(s) < least); l.setXYZ(i, ...[0, 1, 2].map(k => Math.sqrt(near.reduce((a, s) => a + s.c[k], 0) / near.length))); } l.needsUpdate = true; } };
  const reflect = () => { if (!shines.length) return; const p = OUT.pools.find(p => p.y === undefined)?.water[0][0], n = p?.length, [k, s] = OUT.shore ? seaward(OUT.shore.side) : [0, 1], mid = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; if (!p) mid[k] = s > 0 ? b[k + 2] : b[k];
    const at = p ? new T.Vector3(M(p.reduce((a, q) => a + q[0], 0) / n), G0 + .7, M(p.reduce((a, q) => a + q[1], 0) / n)) : new T.Vector3(mid[0], G0 + 1, mid[1]);
    const seen = [yard, roof, SKY, ...FL.flatMap(f => ['base', 'slab', 'style', 'site'].map(n => f.g[n]))], was = seen.map(q => q.visible), back = scene.background, fog = scene.fog; for (const q of seen) q.visible = true; for (const q of shines) q.visible = false; scene.background = daylightSky(T, lighting); SKY.tint(scene.background, rend); scene.updateMatrixWorld();
    const maker = new (rend.isWebGPURenderer ? T.WebGPUPMREMGenerator : T.PMREMGenerator)(rend), map = maker.fromScene(scene, 0, .1, 120, { size: 512, position: at }).texture; maker.dispose();
    seen.forEach((q, i) => { q.visible = was[i]; }); for (const q of shines) q.visible = !plainer || q.material === kept.shine; scene.background = back; for (const m of new Set(shines.map(q => q.material))) { m.envMap = map; delete m.userData.scenery; m.needsUpdate = true; } };
  let plainer = false; const simple = on => { plainer = on; for (const q of shines) q.visible = !on || q.material === kept.shine; sea?.simple(on); shade?.simple(on); }; // for a slow device: a sea without its mirror, and shadows with a plain edge
  return { shadows, beside, lightAt, reflect, simple, mirror: () => shines.map(q => [q.visible, !!q.material.envMap]), shaded: (x, y, d) => shade?.at(M(x), M(y), M(d)), yard, roof, outer, belts: yard.children.filter(m => m.name.startsWith('Beyond ')).map(m => [m.name.slice(7), m]), sea: () => !!sea, moving: () => foliage.active() || !!(optics.ripples && kept.ripples),
    flow: dt => {
      if (foliage.active()) foliage.move(dt, optics.breeze);
      if (!kept.ripples) return;
      drift += dt * (optics.ripples ? .3 + 2 * optics.ripples : 1);
      sea?.flow(drift);
      waterDrift(kept, drift);
    }, light: () => { OPEN.value = lighting.night ? 1 : .24; BESIDE.value = lighting.night ? 1 : .42; LEAST.value = lighting.night ? 0 : .05; for (const m of facades) m.lightMapIntensity = KL * (lighting.night ? 1 : .42); shade?.show(!lighting.night); for (const m of glows) { m.emissiveIntensity = lighting.night ? m.userData.lit ? .4 : 0 : .3; m.emissive.set(lighting.night ? '#58c4d6' : '#ffffff'); }
    for (const [m, c] of bulbs) m.color.copy(c).multiplyScalar(lighting.night ? 2.4 : .8);
    for (const [m, map] of laid) if (!BAKED) m.lightMapIntensity = lighting.night ? 3.2 : 0; else if (!!m.lightMap !== !!lighting.night) { m.lightMap = lighting.night ? map : null; m.lightMapIntensity = Math.PI; m.needsUpdate = true; }
    sea?.tell({ night: lighting.night, haze: daylightSky(T, lighting), bright: lighting.night ? .1 : BAKED ? 1.45 : 1 });
    for (const m of [kept.shine, kept.seashine]) if (m) m.envMapIntensity = lighting.night ? .05 : .95; for (const [m, c] of flat) m.color.copy(c).multiplyScalar(!lighting.night || m.lightMap ? 1 : m.userData.lit ? .8 : .09); } }; })();
// The furniture in the garden and the outer walls catch the light of the lamps. Baked light has that already
let nightGlow = null; const lampLit = []; { const glow = nightGlow = OUT && !BAKED ? sideGlow(T, OUT, FL[0].P.outline, FL.flatMap(f => f.open)) : null, own = new Map();
  if (glow) for (const [m, up] of [...FL.flatMap(f => [...f.outer, ...f.trim].map(m => [m, f.y])), ...SITE.outer.map(m => [m, 0])]) { const at = new T.Matrix4().makeTranslation(0, up, 0); if (!glow.reach(m.geometry, at)) continue; const geo = glow.finer(m.geometry, at); glow.lay(geo, at); m.geometry = geo; m.material.lightMap = glow.map; m.material.lightMapIntensity = 0; if (!lampLit.includes(m.material)) lampLit.push(m.material); }
  if (glow) FL[0].g.site.traverse(m => { if (!m.isMesh || !m.material.isMeshStandardMaterial || [lampSurface, wallLamp, ...lampShades].includes(m.material)) return; const near = glow.reach(m.geometry, m.matrix); if (!near) return;
    if (!own.has(m.material)) { const s = m.material.clone(); s.userData = m.material.userData; s.lightMap = glow.map; s.lightMapIntensity = 0; own.set(m.material, s); lampLit.push(s); } m.material = own.get(m.material);
    const geo = new T.BufferGeometry(); geo.setIndex(m.geometry.index); for (const n in m.geometry.attributes) geo.setAttribute(n, m.geometry.attributes[n]); glow.lay(geo, m.matrix, near); m.geometry = geo; }); }
const photoSkin = cloth => skin({ p: { cloth } }); // for the leaves of doors
const plants = farPlants(T, leafy), sight = setupSight({ T, doors: () => DOORS.doors, garden: SITE?.yard, M, posed }), DOORS = setupDoors(T, FL, building, { M, posed, lit, pane, baked: BAKED, skin: photoSkin, frame: (FL[0].P.palette || {}).frame });
if (nightGlow) DOORS.catchLamps(nightGlow, lampLit);

// Baked surfaces already have parallax-corrected room reflections. Only
// capture glass there, leaving the baked shader in charge of polished finishes.
const probe = pane && walkProbe(T, rend, scene, { ...optics, glassOnly: !!BAKED });

// load the light images, then start drawing
const colours = async (src, n) => { const i = await image(src), c = document.createElement('canvas'), V = new Uint8Array(n * 3); c.width = i.width; c.height = i.height; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data; for (let k = 0; k < n; k++) for (let j = 0; j < 3; j++) V[k * 3 + j] = d[k * 4 + j]; return V; };
// Every picture is read first and put in place after that, so that a change between day and night shows at once. Both use the same textures.
const readLight = set => Promise.all(FL.flatMap(f => { const L = set[f.i]; return [...['atlas', 'atlas0', 'floor', 'floor0', 'ceil'].filter(n => L[n]).map(async n => { const i = await image(L[n]); return () => { const t = lm(n, f); t.image = i; t.needsUpdate = true; }; }),
  colours(L.small, f.total).then(V0 => () => { f.VL = V0; for (const [V, to, from, n, a] of f.vAttr) { V.set(V0.subarray(from, from + n), to); a.needsUpdate = true; } }),
  ...(f.more ? [colours(L.things, f.more).then(all => () => { for (const [V, o, a] of f.tLight) { V.set(all.subarray(o * 3, o * 3 + V.length)); a.needsUpdate = true; } })] : [])]; }));
const ready = Promise.all(waiting).then(async () => { if (BAKED) { for (const put of await readLight(LIGHT)) put(); SITE?.beside(); } });

// ---------- the graphics card is lost: after a driver update, after sleep, or when it has too much to do
const broken = () => { if (dead) return; opened(); say(`${tr('The graphics card stopped.')} <button id="again">${tr('Load the tour again')}</button>`); dead = true; document.body.classList.add('dead');
  $('again').onclick = () => { try { sessionStorage.setItem(placeKey, JSON.stringify({ floor: F.i, mode, at: [me.x, me.d], yaw: me.yaw, pitch: me.pitch })); } catch (e) { /* not allowed here: the tour starts as always */ } location.reload(); }; };
if (rend.isWebGPURenderer) { const lost = rend.onDeviceLost; rend.onDeviceLost = info => { lost?.call(rend, info); broken(); }; }
else { let wait; cv.addEventListener('webglcontextlost', () => { say(tr('The graphics card stopped. Waiting for it.')); clearTimeout(wait); wait = setTimeout(broken, 5000); });
  // three.js sends everything again but the reflections, which only the graphics card held
  cv.addEventListener('webglcontextrestored', () => { clearTimeout(wait); if (dead) return; reflections.lost(); probe?.clear(); environment = reflectionStudio(T, rend); panorama.clear(); apply(); say(''); redraw(true); }); }

// ---------- dimensions lying on the ground
const dimG = new T.Group(); building.add(dimG);
const css = v => { const s = document.createElement('i'); s.style.color = `var(${v})`; document.body.append(s); const c = getComputedStyle(s).color; s.remove(); return c; };
const DK = Math.max(E[2] - E[0], E[3] - E[1]) / 18700; // text and tick size follow the size of the drawing
const drawDims = () => { const list = F.P.dims; dimG.position.y = F.y; for (const o of dimG.children) { o.geometry.dispose(); o.material.map?.dispose(); o.material.dispose(); } dimG.clear(); if (!list.length) return redraw(); const ink = css('--ink'), ac = css('--ac'), L = [], LI = [], seg = (a, b, c, d, i) => i ? LI.push(M(a), .02, M(b), M(c), .02, M(d)) : L.push(M(a), 0, M(b), M(c), 0, M(d)), flat = line && mode === 'plan', n = list.length;
  // the labels stand in columns on one picture, and are smaller when there are more than fit: a graphics card takes no picture over its limit
  const most = Math.min(4096, textureLimit(rend)); let H = 128; while (Math.ceil(n / Math.floor(most / H)) * H * 4 > most) H /= 2; const rows = Math.min(n, Math.floor(most / H)), cols = Math.ceil(n / rows), k0 = H / 128;
  const t = tex(H * 4 * cols, H * rows, g => { g.scale(k0, k0); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 52px "Instrument Sans",Arial,sans-serif'; list.forEach((q, i) => { const on = q[6] && !flat; g.fillStyle = on ? '#14161a' : ink; const x = 512 * (i / rows | 0) + 256, y = 128 * (i % rows); g.fillText(q[4], x, y + 32); g.fillStyle = on ? '#5e3408' : ac; g.fillText(q[5], x, y + 97); }); });
  const P = [], U = []; list.forEach(([a, b, c, d, , , ins], i) => { const len = Math.hypot(c - a, d - b) || 1, back = c < a - .01 || (Math.abs(c - a) <= .01 && d > b) ? -1 : 1, t = [(c - a) / len * back, (d - b) / len * back], n2 = [-t[1], t[0]], to = (x, y, u, w) => [x + t[0] * u + n2[0] * w, y + t[1] * u + n2[1] * w]; seg(a, b, c, d, ins); for (const [x, y] of [[a, b], [c, d]]) { const p = 90 * DK, q = 160 * DK; seg(...to(x, y, -p, p), ...to(x, y, p, -p), ins); seg(...to(x, y, 0, -q), ...to(x, y, 0, q), ins); }
    const cx = (a + c) / 2, cy = (b + d) / 2, w = 1500 * DK, h = 378 * DK, k = [[-w, -h], [w, -h], [w, h], [-w, h]].map(([x, y]) => to(cx, cy, x, y)), c0 = i / rows | 0, r0 = i % rows, uv = [[0, 0], [1, 0], [1, 1], [0, 1]].map(([u, v]) => [(c0 + u) / cols, 1 - (r0 + v) / rows]); for (const j of [0, 2, 1, 0, 3, 2]) { P.push(M(k[j][0]), ins ? .024 : .004, M(k[j][1])); U.push(...uv[j]); } });
  const lg = new T.BufferGeometry(); lg.setAttribute('position', new T.Float32BufferAttribute(L, 3)); dimG.add(new T.LineSegments(lg, new T.LineBasicMaterial({ color: new T.Color(css('--mute')), toneMapped: false })));
  if (LI.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(LI, 3)); dimG.add(new T.LineSegments(g, new T.LineBasicMaterial({ color: flat ? new T.Color(css('--mute')) : 0x3a2c1c, toneMapped: false }))); }
  const pg = new T.BufferGeometry(); pg.setAttribute('position', new T.Float32BufferAttribute(P, 3)); pg.setAttribute('uv', new T.Float32BufferAttribute(U, 2)); const m = new T.Mesh(pg, new T.MeshBasicMaterial({ map: t, transparent: true, toneMapped: false, depthWrite: false })); m.renderOrder = 3; dimG.add(m); redraw(); };
document.fonts?.load('700 52px "Instrument Sans"').then(drawDims);
const themeWatch = new MutationObserver(drawDims); themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] }); matchMedia('(prefers-color-scheme:dark)').addEventListener('change', drawDims);

// ---------- 2D drawing (line drawing view and mini map)
const svgPlan = (P, full) => { const turned = (pose, t) => pose ? `<g transform="translate(${pose[0]} ${pose[1]}) rotate(${pose[2]})">${t}</g>` : t, r = (c, a, b, w, h) => `<rect class="${c}" x="${a}" y="${b}" width="${w}" height="${h}"/>`, pts = p => 'M' + p.map(q => q.join()).join('L') + 'Z';
  let s = P.items.filter(i => !i.added && !(full && OUT && P === FL[0].P && gardenItems(P).includes(i))).map(i => `<path class="fu" transform="translate(${i.x} ${i.d}) rotate(${i.angle - 90 * i.turn})${i.symbolScale ? ` scale(${i.symbolScale.join(' ')})` : ''}" d="${i.svg + (full ? i.detail : '')}"/>`).join('');
  for (const { pose, line: [a, b, c, e], v, shown } of P.partitions) s += turned(pose, `<path class="th" d="${shown ? shown.map(([p, q]) => v ? `M${a} ${p}V${q}` : `M${p} ${b}H${q}`).join('') : `M${a} ${b}L${c} ${e}`}"/>`);
  for (const { path } of P.railings || []) s += `<path class="th" d="M${path.map(q => q.join(' ')).join('L')}"/>`;
  for (const q of OUT?.pools || []) if (q.level === P.level) s += [...q.edge, ...q.water].map(k => `<path class="gl" d="${k.map(r => 'M' + r.map(p => p.join(' ')).join('L') + 'Z').join('')}"/>`).join('');
  for (const q of [...P.stairs, ...(FL[P.level - 1]?.P.stairs || [])]) s += `<path class="st" d="${q.symbol.map(([a, b, c, e]) => `M${a} ${b}L${c} ${e}`).join('')}"/>`;
  for (const { inner: [a, b, c, e] } of P.lifts || []) s += `<path class="st" d="M${a} ${b}H${c}V${e}H${a}ZL${c} ${e}M${a} ${e}L${c} ${b}"/>`;
  for (const { open, ring } of P.voids) if (open) { const [x0, x1, y0, y1] = [0, 1].flatMap(k => [Math.min, Math.max].map(f => f(...ring.map(p => p[k])))); s += `<path class="st" d="${pts(ring)}${ring.length === 4 ? `M${x0} ${y0}L${x1} ${y1}M${x1} ${y0}L${x0} ${y1}` : ''}"/>`; } // open to the floor below
  for (const { pose, leaves, arrow } of P.doors) if (arrow) s += turned(pose, `<path class="sw" d="${leaves.map(({ h: [x, d], open: o, shut: t, w }) => `M${x} ${d}l${o[0] * w} ${o[1] * w}l${t[0] * 40} ${t[1] * 40}l${-o[0] * w} ${-o[1] * w}Z`).join('')}${arrow.map(([a, b, c, e]) => `M${a} ${b}L${c} ${e}`).join('')}"/>`);
    else for (const { h: [x, d], open: o, shut: t, w } of leaves) s += turned(pose, `<path class="sw" d="M${x} ${d}l${o[0] * w} ${o[1] * w}A${w} ${w} 0 0 ${o[0] * t[1] - o[1] * t[0] > 0 ? 1 : 0} ${x + t[0] * w} ${d + t[1] * w}"/>`);
  for (const { ring } of P.skyholes || []) s += `<path class="gl" style="fill:none;stroke-dasharray:180 110" d="M${ring.map(p => p.join(' ')).join('L')}Z"/>`;
  for (const { lines } of P.curtains || []) for (const l of lines) s += `<path class="fu" d="M${l.map(p => p.join(' ')).join('L')}"/>`;
  for (const { pose, at: [a, b, c, e], v, design, hatch } of P.windows) s += turned(pose, hatch ? `<path class="gl" style="fill:none" d="M${a} ${b}H${c}V${e}H${a}Z"/>` : r('gl', a, b, c - a, e - b) + `<path class="gl" d="${v ? `M${(a + c) / 2} ${b}V${e}` : `M${a} ${(b + e) / 2}H${c}`}"/>` + (design ? `<path class="sw" d="${design.moves.map(l => 'M' + l.map(p => p.join(' ')).join('L')).join('')}"/>` : ''));
  return s + `<path class="w" fill-rule="evenodd" d="${P.plan.map(p => p.map(pts).join('')).join('')}"/>` + P.columns.map(([x, d, w, l]) => r('col', x - w / 2, d - l / 2, w, l)).join(''); };
let yard = false; const MK = Math.max(X, Y) / 15700; const mapped = () => { const [a, b, c, d] = OUT && yard ? OUT.bounds : [0, 0, X, Y], k = Math.max(c - a, d - b) / 15700; $('map').setAttribute('viewBox', [a - 300 * k, b - 300 * k, c - a + 600 * k, d - b + 600 * k]); $('map').style.setProperty('--k', 70 * k); $('me')?.firstElementChild.setAttribute('transform', `scale(${k})`); }; // in the garden the map shows the plot
const plotted = !OUT ? '' : `<path class="st" d="M${OUT.plot.map(p => p.join(' ')).join('L')}Z"/>` + OUT.areas.flatMap(q => q.polys).map(q => `<path class="st" d="${q.map(r => 'M' + r.map(p => p.join(' ')).join('L') + 'Z').join('')}"/>`).join('') + OUT.pools.filter(q => q.level === undefined).flatMap(q => q.water).map(q => `<path class="gl" d="${q.map(r => 'M' + r.map(p => p.join(' ')).join('L') + 'Z').join('')}"/>`).join('') + OUT.plants.map(p => `<circle class="st" cx="${p.x}" cy="${p.d}" r="${p.type === 'shrub' ? 350 : 900}"/>`).join(''); $('map').style.maxHeight = '34vh';
const drawPlan = () => { $('draw').innerHTML = svgPlan(F.P, true); $('map').innerHTML = (F.i ? '' : plotted) + svgPlan(F.P) + `<g id="me"><g transform="scale(${MK})"><path d="M0 0L-1300 -2200A2560 2560 0 0 1 1300 -2200Z"/><circle r="330"/></g></g>`; mapped(); }; drawPlan();

// ---------- walking: grid of free cells, shortest path
const CELL = PLAN.floors[0].grid.cell; for (const f of FL) { const { nx, ny, runs } = f.P.grid; f.free = new Uint8Array(nx * ny); let k = 0, on = 0; for (const n of runs) { f.free.fill(on, k, k += n); on ^= 1; } }
const ok = (x, d, { free, P: { grid: { nx: NX, ny: NY, x0 = 0, y0 = 0 } } } = F) => { const i = (x - x0) / CELL | 0, j = (d - y0) / CELL | 0; return x > x0 && d > y0 && i < NX && j < NY && !!free[j * NX + i]; };
const near = (x, d, f = F) => { const { free, P: { grid: { nx: NX, ny: NY, x0 = 0, y0 = 0 } } } = f; if (ok(x, d, f)) return [x, d]; let best = null, bd = 1e9; for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) if (free[j * NX + i]) { const a = (i + .5) * CELL + x0, b = (j + .5) * CELL + y0, q = Math.hypot(a - x, b - d); if (q < bd) { bd = q; best = [a, b]; } } return best; };
// every cell that the line between two points crosses has to be free, also where it only cuts a corner. Where four cells meet, all four
const clear = (a, b, f) => { const cuts = [0, 1]; for (const k of [0, 1]) { const lo = Math.min(a[k], b[k]), hi = Math.max(a[k], b[k]); for (let v = Math.ceil(lo / CELL) * CELL; v < hi; v += CELL) if (v > lo) cuts.push((v - a[k]) / (b[k] - a[k])); } cuts.sort((p, q) => p - q);
  const free = (t, e, g) => ok(a[0] + (b[0] - a[0]) * t + e, a[1] + (b[1] - a[1]) * t + g, f);
  return free(0, 0, 0) && free(1, 0, 0) && cuts.every((t, i) => !i || (t - cuts[i - 1] > 1e-9 ? free((t + cuts[i - 1]) / 2, 0, 0) : [-.1, .1].every(e => free(t, e, e) && free(t, e, -e)))); };
const route = (from, to, f = F) => { f = DOORS.routeFloor(f); const { free, P: { grid: { nx: NX, ny: NY, x0 = 0, y0 = 0 } } } = f; from = near(...from, f); to = near(...to, f); if (!from || !to) return null; const id = p => ((p[1] - y0) / CELL | 0) * NX + ((p[0] - x0) / CELL | 0), s = id(from), e = id(to), dist = new Float32Array(NX * NY).fill(1e9), prev = new Int32Array(NX * NY).fill(-1), q = [[0, s]]; dist[s] = 0;
  while (q.length) { let k = 0; for (let i = 1; i < q.length; i++) if (q[i][0] < q[k][0]) k = i; const [, u] = q[k]; q[k] = q[q.length - 1]; q.pop(); if (u === e) break; const ux = u % NX, uy = u / NX | 0; for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) { const x = ux + a, y = uy + b, v = y * NX + x; if (!(a || b) || x < 0 || y < 0 || x >= NX || y >= NY || !free[v] || (a && b && !(free[uy * NX + x] && free[y * NX + ux]))) continue; const nd = dist[u] + (a && b ? 1.414 : 1); if (nd < dist[v] - 1e-4) { dist[v] = nd; prev[v] = u; q.push([nd + Math.hypot(x - e % NX, y - (e / NX | 0)), v]); } } }
  if (dist[e] > 1e8) return null; const raw = [to]; for (let u = prev[e]; u > -1 && u !== s; u = prev[u]) raw.unshift([(u % NX + .5) * CELL + x0, ((u / NX | 0) + .5) * CELL + y0]); raw.unshift(from); const out = [raw[0]]; let i = 0; while (i < raw.length - 1) { let j = raw.length - 1; while (j > i + 1 && !clear(raw[i], raw[j], f)) j--; out.push(raw[j]); i = j; } return out; };

// ---------- stairs. A climb follows a line from the foot to the head: s is how far along, dir 1 is up
const STAIRS = FL.flatMap(f => f.P.stairs.map(q => { const pts = [[...q.foot, 0], ...q.line, [...q.head, q.rise]], far = [0]; for (let i = 1; i < pts.length; i++) far.push(far[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); return { ...q, lo: f, hi: FL[f.i + 1], pts, far, len: far.at(-1) }; }));
const onLine = (q, s) => { let i = 1; while (i < q.pts.length - 1 && q.far[i] < s) i++; const t = Math.max(0, Math.min(1, (s - q.far[i - 1]) / (q.far[i] - q.far[i - 1] || 1))), a = q.pts[i - 1], b = q.pts[i], l = q.far[i] - q.far[i - 1] || 1; return { x: a[0] + (b[0] - a[0]) * t, d: a[1] + (b[1] - a[1]) * t, h: a[2] + (b[2] - a[2]) * t, dx: (b[0] - a[0]) / l, dd: (b[1] - a[1]) / l }; };
const stepAt = (q, x, d) => { if (q.spiral) { const s = q.spiral, r = Math.hypot(x - s.c[0], d - s.c[1]); if (r > s.r || r < s.post) return null; const a = ((s.way * (Math.atan2(d - s.c[1], x - s.c[0]) * 180 / Math.PI - s.start) + s.step / 2) % 360 + 360) % 360; return Math.min(q.rise, (Math.floor(a / s.step) + 1) * q.rise / s.n); } for (const { ring, h } of q.winders || []) if (ring.reduce((odd, p, i) => { const o = ring[(i + 1) % ring.length]; return p[1] > d !== o[1] > d && x < p[0] + (d - p[1]) * (o[0] - p[0]) / (o[1] - p[1]) ? !odd : odd; }, false)) return h; for (const { rect: [a, b, c, e], h } of q.landings) if (x > a && x < c && d > b && d < e) return h; for (const { rect: [a, b, c, e], dir, h0, h1 } of q.flights) if (x > a && x < c && d > b && d < e) return h0 + (h1 - h0) * ({ right: x - a, left: c - x, down: d - b, up: e - d }[dir]) / (dir === 'left' || dir === 'right' ? c - a : e - b); return null; };
// everything between two places that may be on different floors: walks and climbs, or null when there is no way
const LIFTS = Object.values(Object.fromEntries(FL.flatMap(f => (f.P.lifts || []).map(l => [l.id, l])))).map(l => ({ ...l, floors: FL.slice(l.lo, l.hi + 1) })), DETOUR = 15000; // stairs are the first choice, unless the lift is much nearer
const frontsOf = (l, f = F) => { const q = f.P.lifts.find(q => q.id === l.id); return [q.front, ...(q.also ? [q.also.front] : [])]; }; // where people stand before its doors on a floor
const inLift = (l, x, d) => x > l.inner[0] && x < l.inner[2] && d > l.inner[1] && d < l.inner[3];
const journey = (from, a, to, b) => { const legs = []; let p = from; while (a !== b) { const up = b.i > a.i; let best = null, bl = 1e12; for (const q of STAIRS) if ((up ? q.lo : q.hi) === a) { const w = route(p, up ? q.foot : q.head, a); if (!w) continue; const l = w.reduce((n, v, i) => i ? n + Math.hypot(v[0] - w[i - 1][0], v[1] - w[i - 1][1]) : 0, 0); if (l < bl) { bl = l; best = [w, q]; } }
    for (const q of LIFTS) { const stop = q.floors.includes(b) ? b : FL[a.i + (up ? 1 : -1)]; if (!q.floors.includes(a) || !q.floors.includes(stop)) continue; const w = route(p, q.inside, a); if (!w) continue; const l = DETOUR + w.reduce((n, v, i) => i ? n + Math.hypot(v[0] - w[i - 1][0], v[1] - w[i - 1][1]) : 0, 0); if (l < bl) { bl = l; best = [w, null, q, stop]; } }
    if (!best) return null; if (best[2]) { legs.push({ walk: best[0] }, { ride: best[2], to: best[3] }); p = best[2].inside; a = best[3]; continue; } legs.push({ walk: best[0] }, { climb: best[1], dir: up ? 1 : -1 }); p = up ? best[1].head : best[1].foot; a = FL[a.i + (up ? 1 : -1)]; } const w = route(p, to, a); return w && [...legs, { walk: w }]; };

// ---------- camera state
const EW = M(E[2] - E[0]), EH = M(E[3] - E[1]), EX = M(E[0] + E[2]) / 2, EZ = M(E[1] + E[3]) / 2, ES = Math.max(EW, EH), HOME = { x: EX, z: EZ + ES * .02, y: 0, az: -.42, el: .95, span: ES * 1.18, fov: 32 }, PLANV = { x: EX, z: EZ, y: 0, az: 0, el: Math.PI / 2 - .0001, span: EH * 1.09, fov: 8 };
const OB = OUT ? OUT.bounds.map(M) : [0, 0, 0, 0], OS = Math.hypot(OB[2] - OB[0], OB[3] - OB[1]), HIGH = OUT ? M(Math.max(OUT.top, OUT.roof?.top || 0)) : 0; // the plot, and how high the building is
const OUTV = OUT && (() => { const r = OUT.places[0]?.spot || [X / 2, Y * 2], a = Math.atan2(r[0] - X / 2, r[1] - Y / 2) + .45; return { x: (OB[0] + OB[2]) / 2 * .5 + CX * .5, z: (OB[1] + OB[3]) / 2 * .5 + CZ * .5, y: HIGH * .3, az: a, el: .3, span: Math.max(OS * .62, HIGH * 2.2), fov: 36 }; })();
let mode = 'over', V = { ...HOME }, goal = null, me = { x: PLAN.start.at[0], d: PLAN.start.at[1], yaw: 0, pitch: -.04, h: 0 }, climb = null, todo = [], settle = null, ride = null, path = null, look = null, tour = null, sel = null, W = 1, Hh = 1;
const halt = () => { path = look = settle = null; todo = []; }, land = () => { climb = null; me.h = 0; };
const travel = (to, f) => { halt(); const c = climb, from = ride ? ride.to : c ? (c.dir > 0 ? c.q.hi : c.q.lo) : F, start = ride ? ride.l.inside : c ? (c.dir > 0 ? c.q.head : c.q.foot) : [me.x, me.d], legs = journey(start, from, to, f); if (legs) todo = legs; return !!legs; };
const homeOf = m => m === 'plan' ? PLANV : m === 'out' ? OUTV : HOME; // where each view starts
const fit = v => { if (v === OUTV) return { ...v, span: Math.max(v.span, OS * .62 / (W / Hh)) }; const a = W / Hh, need = v === PLANV ? EW * 1.06 : ES * 1.42; const high = v === PLANV ? 0 : F.y; return { ...v, y: F.y - high * .35, span: Math.max(v.span, need / a) + high * .55 }; }; // from outside, the floors below stay in the picture
// the person: how far the camera can stand behind them, and the light on the floor where they are
let sunk = 0; const rises = OUT ? gardenHeight(OUT) : null, LEVELS = OUT ? [...new Set([0, ...(OUT.levels || []).map(q => q.level), ...OUT.steps.filter(q => q.garden).map(q => q.height)])].sort((a, b) => b - a) : [], UNEVEN = FL.some(f => f.P.floorLevels), groundAt = (x, d) => OUT && F.i === 0 && !indoors(x, d) ? G0 + M(rises(x, d)) : M(floorHeight(F.P, x, d)); // sunk: how far the ground of the garden lies under the floor where the visitor is
let follow = false; const back = new T.Raycaster(), freeWay = (from, way, far) => { back.set(from, way); back.far = far; const list = FL.flatMap(f => [f.g.base, f.g.style, f.g.ceil]).filter(g => g?.visible).flatMap(g => solids(g).filter(m => m.isMesh && m.visible && !m.material.transparent && !m.material.transmission)); return back.intersectObjects(list, false)[0]?.distance ?? far; };
// Under a rug or a cabinet the floor has no light, but whoever stands there has: such places take it from the floor around them
const uncovered = (p, n) => { const dark = k => p[k * 4] + p[k * 4 + 1] + p[k * 4 + 2] < 30, around = k => { const x = k % n, y = k / n | 0, out = []; for (let b = -1; b < 2; b++) for (let a = -1; a < 2; a++) if ((a || b) && x + a >= 0 && y + b >= 0 && x + a < n && y + b < n) out.push(k + a + b * n); return out; }, all = [...Array(n * n).keys()];
  let left = all.filter(k => dark(k) || around(k).some(dark)); if (left.length === all.length) return p; const open = new Set(left); // with the edge, where the two mix
  while (left.length) { const got = left.map(k => [k, around(k).filter(j => !open.has(j))]).filter(q => q[1].length); for (const [k, from] of got) for (let j = 0; j < 3; j++) p[k * 4 + j] = from.reduce((s, i) => s + p[i * 4 + j], 0) / from.length; for (const [k] of got) open.delete(k); left = left.filter(k => open.has(k)); } return p; };
const floorLight = new Map(), shineHere = () => { if (!BAKED || !person.on()) return; if (OUT && F.i === 0 && !indoors(me.x, me.d)) return person.shine(...SITE.lightAt(me.x, me.d, F.y + sunk)); const i = lm($('tSty').checked ? 'floor' : 'floor0', F).image; if (!i) return; let q = floorLight.get(i);
  if (!q) { const n = 96, c = document.createElement('canvas'); c.width = c.height = n; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(i, 0, 0, n, n); floorLight.set(i, q = { n, p: uncovered(g.getImageData(0, 0, n, n).data, n) }); }
  const at = v => Math.max(0, Math.min(q.n - 1, (M(v) + .1) / F.SC.span * q.n | 0)), k = 4 * (at(me.d) * q.n + at(me.x)); person.shine(...[0, 1, 2].map(j => { const v = Math.max(.16, q.p[k + j] / 255); return Math.min(5, KL * (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)); })); }; // no brighter than in the sun of the garden: a floor there is much brighter than a room
const movePerson = dt => { if (person.step(dt, M(me.x), F.y + M(me.h) + sunk, M(me.d), me.yaw)) { shineHere(); redraw(!BAKED && !quality.state().plain); } };
const aim = () => { if (mode === 'walk') { cam.fov = walkLens(optics, W / Hh, W < Hh ? 78 : 64); cam.near = .05; if (person.on()) { if (person.camera(cam, me.yaw, me.pitch, freeWay)) follow = true; } else cam.position.set(M(me.x), F.y + M(me.h) + sunk + 1.6, M(me.d)); cam.rotation.set(me.pitch, me.yaw, 0, 'YXZ'); } else { const r = V.span / 2 / Math.tan(V.fov * Math.PI / 360); cam.fov = V.fov; cam.near = Math.max(.1, r / 20); cam.up.set(0, 1, 0); cam.position.set(V.x + r * Math.cos(V.el) * Math.sin(V.az), V.y + r * Math.sin(V.el), V.z + r * Math.cos(V.el) * Math.cos(V.az)); cam.lookAt(V.x, V.y, V.z); }
  if (SITE?.belts.length) { const p = cam.position, b = OUT.bounds, past = { up: M(b[1]) - p.z, down: p.z - M(b[3]), left: M(b[0]) - p.x, right: p.x - M(b[2]) }, most = Math.max(...Object.values(past)); for (const [side, m] of SITE.belts) m.visible = mode === 'walk' || past[side] <= Math.max(0, most / 2); } // seen from outside, no trees between the camera and the plot
  cam.aspect = W / Hh; cam.updateProjectionMatrix(); cam.updateMatrixWorld(); };
const size = () => { if (rend.xr.isPresenting) return; const b = stage.getBoundingClientRect(); if (!b.width || !b.height) return; const first = W === 1, whole = homeOf(mode), was = fit(whole).span; W = b.width; Hh = b.height; rend.setSize(W, Hh, false); if (first) V = fit(HOME); else { const k = fit(whole).span / was; for (const v of new Set([V, goal?.a, goal?.b])) if (v) v.span *= k; } redraw(); }; // a phone that is turned shows as much of the plan as before
const ro = new ResizeObserver(size); ro.observe(stage); size();
const tween = to => { goal = { a: { ...V }, b: to, t: still ? 1 : 0 }; redraw(); };
const tmp = new T.Vector3(), proj = (x, d, y = 0) => { tmp.set(M(x), F.y + y, M(d)).project(cam); return [(tmp.x + 1) * W / 2, (1 - tmp.y) * Hh / 2, tmp.z < 1]; };
const ray = new T.Raycaster(), floorAt = (cx, cy) => { const b = cv.getBoundingClientRect(); ray.setFromCamera({ x: (cx - b.left) / W * 2 - 1, y: 1 - (cy - b.top) / Hh * 2 }, cam); const o = ray.ray.origin, v = ray.ray.direction; if (v.y > -.001) return null; const at = y => { const t = (F.y + y - o.y) / v.y; return [(o.x + v.x * t) * 1000, (o.z + v.z * t) * 1000]; }, p = at(0); if (F.P.floorLevels) for (const h of [...new Set([0, ...F.P.floorLevels.map(q => q.h), ...F.P.treads.map(q => q.h)])].sort((a, b) => b - a)) { const q = at(M(h)); if (floorHeight(F.P, ...q) === h && (h || !OUT || F.i || indoors(...q))) return q; } if (!OUT || F.i || indoors(...p)) return p; for (const h of LEVELS) { const q = at(G0 + M(h)); if (rises(...q) === h && !indoors(...q)) return q; } return at(G0); }; // in the garden the highest ground that the tap meets

const stairsAt = (cx, cy) => { floorAt(cx, cy); const o = ray.ray.origin, v = ray.ray.direction; for (let t = .2; t < 14; t += .04) { const x = (o.x + v.x * t) * 1000, y = (o.y + v.y * t - F.y) * 1000, d = (o.z + v.z * t) * 1000; for (const q of STAIRS) { if (q.lo !== F && q.hi !== F) continue; const h = stepAt(q, x, d); if (h !== null && y < (q.hi === F ? 0 : h) + 20) return q; } if (y < 0) return null; } return null; }; // stairs under the pointer

// ---------- lifts: buttons for every floor, shown in the cabin and in front of it
const callLift = (l, f) => { if (ride || climb || !l.floors.includes(F) || f === F) return false; halt(); const w = route([me.x, me.d], l.inside), out = route(l.inside, frontsOf(l, f)[0], f); if (!w) return false; todo = [{ walk: w }, { ride: l, to: f }, ...(out ? [{ walk: out }] : [])]; return true; };
let liftShown = ''; const liftPanel = () => { const l = mode === 'walk' && !tour && !climb && !ride && !todo.length && LIFTS.find(l => l.floors.includes(F) && (inLift(l, me.x, me.d) || frontsOf(l).some(p => Math.hypot(me.x - p[0], me.d - p[1]) < 1100))), key = l ? `${l.id} ${F.i}` : ''; if (key === liftShown) return; liftShown = key; $('lift').hidden = !l; if (!l) return;
  $('lift').replaceChildren(Object.assign(document.createElement('span'), { textContent: tr('Lift') }), ...[...l.floors].reverse().map(f => { const b = document.createElement('button'); b.textContent = called(f.P.title); b.disabled = f === F; b.onclick = () => callLift(l, f); return b; })); };

// ---------- view state
let line = false, meas = false, pts = [];
let dead = false; const say = s => { if (dead) return; $('say').innerHTML = s || ''; $('say').hidden = !s; };
const glowHere = () => lighting.exposure * (BAKED ? 1 : .92) * (roomAt(me.x, me.d)?.bright || 1) * (F.meter?.(me.x, me.d, me.yaw, me.pitch, lighting) ?? 1); // some rooms are shown brighter, as eyes would adjust
// what is drawn: all floors up to the chosen one from outside, and the own floor with what is seen through a stair opening inside
const nearStairs = f => !rend.xr.isPresenting || f.P.open || F.P.open || STAIRS.some(q => (q.lo === f || q.hi === f) && (q.lo === F || q.hi === F) && Math.hypot((q.at[0] + q.at[2]) / 2 - me.x, (q.at[1] + q.at[3]) / 2 - me.d) < 9000);
const showFloors = () => { const out = mode === 'out'; if (OUT) { const w = mode === 'walk'; yard = w && F.i === 0 && !indoors(me.x, me.d); mapped(); SITE.yard.visible = FL[0].g.site.visible = w || out; SITE.roof.visible = out || w && (yard || F.i >= (OUT.roof?.floor ?? FL.length - 1)); }
  if (out || yard) { for (const f of FL) { for (const n of ['base', 'ceil', 'slab']) f.g[n].visible = true; f.g.style.visible = $('tSty').checked; f.g.top.visible = f.g.cap.visible = false; } return; }
  const w = mode === 'walk', ln = line && mode === 'plan', low = $('tLow').checked && !w, sty = $('tSty').checked; for (const f of FL) { const own = f === F, yes = w ? own || (Math.abs(f.i - F.i) === 1 && nearStairs(f)) : f.i <= F.i && !ln; f.g.base.visible = yes; f.g.style.visible = yes && sty; f.g.ceil.visible = yes && w; f.g.slab.visible = yes; f.g.top.visible = !w && !ln && (f.i === 0 || own); f.g.top.children.forEach(m => { const blob = m.renderOrder === -1; m.visible = blob ? !low : own && !low; }); f.g.cap.visible = own && low && !ln; } };
const setFloor = i => { if (F.i === i) return; F = FL[i]; pts = []; drawPlan(); drawDims(); apply(); };
const apply = () => { const w = mode === 'walk', ln = line && mode === 'plan'; document.body.classList.toggle('walking', w); document.body.classList.toggle('outdoors', mode === 'out'); document.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === (tour && !tour.single ? 'tour' : mode)));
  mobile.update(w && !tour && !rend.xr.isPresenting);
  $('walk').hidden = !w; $('tools').hidden = w; $('bLine').hidden = mode !== 'plan'; $('bLine').setAttribute('aria-pressed', line); $('bMeas').setAttribute('aria-pressed', meas); cv.classList.toggle('measure', meas); $('draw').toggleAttribute('hidden', !ln);
  for (const i of ['tDim', 'tLab', 'tLow']) $(i).disabled = w; $('tSty').disabled = ln; $('tLow').disabled ||= ln; if (mode === 'out') for (const i of ['tDim', 'tLow']) $(i).disabled = true;
  const out = mode === 'out', low = $('tLow').checked && !w && !out, sty = $('tSty').checked; showFloors(); DOORS.show(w || out); for (const f of FL) for (const m of f.leaf) m.visible = !w && !out && f.g.base.visible; document.querySelectorAll('#floors button').forEach(b => b.setAttribute('aria-pressed', +b.dataset.f === F.i)); dimG.visible = $('tDim').checked && !w && !out;
  const level = h => [new T.Plane(new T.Vector3(0, -1, 0), F.y + h)]; clip.clippingPlanes = MANY && !w && !out ? level(M(F.P.ceil) + .15) : []; lower(low ? level(.9) : null); if (bare) bare.intensity = low ? .4 : 0; if (BAKED) for (const f of FL) for (const [m, n] of f.swap) m.lightMap = lm(sty ? n : n + '0', f);
  for (const f of FL) f.shading?.(sty);
  daylight?.reach(OUT && (out || yard) ? [...OB, HIGH] : null); for (const r of reliefs) r.show(lighting.night); if (OUT) SITE.light();
  const fittings = liveFittings(F.SC.lights,sty);
  daylight?.update(PLAN.sun,lighting,w,fittings,F.y);
  bounce?.(w ? optics.bounce : 0,F.openings,F.SC.MATS,PLAN.sun,lighting,fittings,F.y);
  rend.toneMappingExposure = w ? glowHere() : lighting.exposure * (BAKED ? 1.2 : 1);
  scene.background = w || out ? daylightSky(T,lighting) : null; if (OUT) { const f = scene.fog ||= new T.Fog(0xffffff); if (w || out) f.color.copy(scene.background); const by = OUT.shore ? [90, 390] : [0, 0]; /* a beach goes on for 400 m, beside a sea that stays blue */ f.near = w || out ? Math.max(45, OS * 1.4, by[0]) : 1e5; f.far = w || out ? Math.max(170, OS * 4, by[1]) : 2e5; } SKY.visible = w || out; if (scene.background) SKY.tint(scene.background, rend); // always the same one: another, or none, and every material has to be prepared again
  if (optics.rays) for (const f of FL) lightRays(f.beam, w && f === F && optics.rays, lighting);
  if (optics.haze) {
    if (w || out) airHaze(T,scene,optics.haze,scene.background);
    else if (!OUT) scene.fog = null;
  }
  if (panorama.apply(scene, environment.texture, PLAN.environment, w || out, lighting.night, apply)) SKY.visible = false;
  redraw(true);
};
const card = r => { sel = r; $('go').textContent = tr(r?.out ? 'Walk here' : 'Walk into this room'); $('card').hidden = !r; $('room').value = r ? ROOMS.indexOf(r) : ''; if (r) { const z = r.size || r.box.map(v => [v, false]), size = z.map(([v, g]) => (g ? '' : '~') + v).join(' × ') + ' mm'; $('cn').textContent = called(r.name); $('cm').textContent = r.size ? SPEECH.apart(size) : tr('Irregular shape, up to {size}', { size }); $('cf').textContent = SPEECH.apart(z.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × ')); $('ca').textContent = SPEECH.area(r.area); } redraw(); };
const byKeys = !matchMedia('(pointer:coarse)').matches;
const setMode = m => { releaseInputs(); halt(); ride = null; if (climb) { land(); [me.x, me.d] = near(me.x, me.d); } if (m !== 'tour') tour = null; if (m === 'out') { meas = false; pts = []; } if (m === 'walk' || m === 'tour') { meas = false; pts = []; card(null); goal = null; mode = 'walk'; say(m === 'tour' ? '' : tr(byKeys ? 'Drag to look around. Tap a door to open or close it, tap the floor to walk there, or use the joysticks or W A S D, with E for doors.' : 'Drag to look around. Tap a door to open or close it, tap the floor to walk there, or use the joysticks.')); if (m === 'tour') startTour(); } else { const from = mode; mode = m; say(meas ? tr('Tap two points to measure') : ''); if (from === 'walk' || m === 'out' || from === 'out') V = m === 'out' ? { ...fit(OUTV), el: .5, span: fit(OUTV).span * 1.25 } : fit(m === 'plan' ? { ...PLANV, el: 1.2 } : { ...HOME, span: HOME.span * .65 }); tween(fit(homeOf(m))); if (m === 'out' && !meas) card(null); } apply(); };
const face = (x, d) => Math.atan2(-(x - me.x), -(d - me.d));
const enter = r => { setMode('walk'); setFloor(r.f.i); [me.x, me.d] = near(...r.spot); sunk = groundAt(me.x, me.d); if (r.out || yard) apply(); me.yaw = face(...r.look); me.pitch = -Math.min(.32, Math.atan2(500, Math.hypot(r.look[0] - me.x, r.look[1] - me.d))); say(''); redraw(); };
let routeError = ''; // set when the tour has to stop, read by drafttour/check.py
const startTour = () => { routeError = ''; const stops = PLAN.tour.map(n => ROOMS.find(r => r.name === n)); setFloor(0); [me.x, me.d] = near(...PLAN.start.at); me.yaw = face(...PLAN.start.look); me.pitch = -.06; tour = { stops, i: 0, wait: 1.2 }; nextStop(); };
const nextStop = () => { const r = tour.stops[tour.i]; if (!r) { tour = look = null; say(tr('End of the tour. You can walk on from here.')); apply(); return; } if (!travel(r.spot, r.f)) { if (tour.single) { enter(r); return; } routeError = `No walking route to ${r.name}. Check the doors, furniture and stairs.`; tour = null; say(esc(tr('No walking route to {room}. Check the doors, furniture and stairs.', { room: called(r.name) }))); apply(); return; } look = r.look; say(`<b>${esc(called(r.name))}</b>${r.size ? `<br>${SPEECH.apart(`${r.size.map(([v, g]) => (g ? '' : '~') + v).join(' × ')} mm, ${r.size.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × ')}`)}` : ''}`); };
const stopTour = () => { if (tour) { const single = tour.single; tour = null; halt(); if (single) { say(''); apply(); return; } say(tr('Tour paused. Choose Play tour to start again.')); apply(); } };

// ---------- measuring, snapped to wall corners
for (const f of FL) f.corners = f.P.plan.flat(2).concat(f.P.outline, f.P.bands[0].polys.flat(2));
const addPt = p => { let s = p, bd = V.span * 12; for (const c of F.corners) { const q = Math.hypot(c[0] - p[0], c[1] - p[1]); if (q < bd) { bd = q; s = c; } } if (pts.length === 2) pts = []; if (pts.length === 1) { const [a] = pts, dx = Math.abs(s[0] - a[0]), dy = Math.abs(s[1] - a[1]); if (dx < dy * .035) s = [a[0], s[1]]; else if (dy < dx * .035) s = [s[0], a[1]]; } pts.push(s);
  if (pts.length === 2) { const mm = Math.round(Math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])); say(`<b>${SPEECH.apart(`${mm} mm, ${ft(mm)}`)}</b><br>${tr('Measured on the model. Tap again for a new measurement.')}`); } else say(tr('Tap the second point')); redraw(); };

// ---------- input
const ptr = new Map(); let moved = 0, pinch = 0, keys = new Set(), stick = [0, 0], gaze = [0, 0];
const pan = (dx, dy) => { const k = V.span / Hh, c = Math.cos(V.az), s = Math.sin(V.az), f = dy * k / Math.max(.35, Math.sin(V.el)); const o = mode === 'out'; V.x = Math.min(Math.max(M(X) + 4, o ? OB[2] : 0), Math.max(Math.min(-4, o ? OB[0] : 0), V.x - dx * k * c - f * s)); V.z = Math.min(Math.max(M(Y) + 4, o ? OB[3] : 0), Math.max(Math.min(-4, o ? OB[1] : 0), V.z + dx * k * s - f * c)); };
const zoom = f => { V.span = Math.min(Math.max(ES * 3.2, mode === 'out' ? OS * 1.6 : 0), Math.max(2.5, V.span * f)); };
cv.addEventListener('pointerdown', e => { cv.setPointerCapture(e.pointerId); ptr.set(e.pointerId, [e.clientX, e.clientY]); if (ptr.size === 1) moved = 0; pinch = 0; });
cv.addEventListener('pointermove', e => { const p = ptr.get(e.pointerId); if (!p) return; const dx = e.clientX - p[0], dy = e.clientY - p[1]; p[0] = e.clientX; p[1] = e.clientY; moved += Math.abs(dx) + Math.abs(dy); if (moved < 6) return;
  if (mode === 'walk') { stopTour(); look = null; settle = null; if (climb) climb.free = true; me.yaw += dx * .0042; me.pitch = Math.max(-1.2, Math.min(1.1, me.pitch + dy * .0042)); } else { goal = null; if (ptr.size === 2) { const [a, b] = [...ptr.values()], q = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) zoom(pinch / q); pinch = q; pan(dx / 2, dy / 2); } else if (mode === 'plan' || e.buttons === 2 || e.shiftKey) pan(dx, dy); else { V.az -= dx * .006; V.el = Math.max(mode === 'out' ? .04 : .15, Math.min(1.55, V.el + dy * .005)); } } redraw(); });
const up = e => { if (!ptr.delete(e.pointerId)) return; pinch = 0; if (e.type === 'pointercancel' || moved >= 6 || ptr.size) return; if (window.__review?.tap(e)) { redraw(); return; } if (mode === 'walk') { if (climb || ride) return; stopTour(); halt();
    if (DOORS.tap(e.clientX, e.clientY, cam, cv, F)) { say(''); redraw(); return; }
    const q = stairsAt(e.clientX, e.clientY), p = floorAt(e.clientX, e.clientY); if (q) { const up = q.lo === F, w = route([me.x, me.d], up ? q.foot : q.head); if (w) todo = [{ walk: w }, { climb: q, dir: up ? 1 : -1 }]; say(w ? '' : tr('No walking route here.')); } else if (p && (OUT && F.i === 0 ? p[0] > OUT.bounds[0] && p[0] < OUT.bounds[2] && p[1] > OUT.bounds[1] && p[1] < OUT.bounds[3] : p[0] > 0 && p[0] < X && p[1] > 0 && p[1] < Y)) { path = route([me.x, me.d], p); say(path ? '' : tr('No walking route here.')); } redraw(); return; }
  if (mode === 'out') { card(null); redraw(); return; }
  const p = floorAt(e.clientX, e.clientY); if (!p) return; if (meas) addPt(p); else card(roomAt(...p) || null); redraw(); };
cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up); cv.addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('wheel', e => { e.preventDefault(); if (mode === 'walk') return; goal = null; zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * .002)); redraw(); }, { passive: false });
const KEY = { KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b', KeyA: 'l', KeyD: 'r', ArrowLeft: 'tl', ArrowRight: 'tr' };
addEventListener('keydown', e => { if (/SELECT|INPUT|TEXTAREA/.test(e.target.tagName) && e.target.type !== 'checkbox' || e.ctrlKey || e.metaKey || e.altKey) return; if (e.code === 'KeyE' && mode === 'walk' && !e.repeat && !climb && !ride) { stopTour(); halt(); aim(); say(DOORS.reach(cam, F, [me.x, me.d], me.yaw) ? '' : tr('No door in reach.')); redraw(); return; } const k = KEY[e.code]; if (e.code === 'Escape') { card(null); if (meas) { meas = false; pts = []; say(''); apply(); } } if (!k) { if (mode !== 'walk' && /^[-=+]$/.test(e.key)) { goal = null; zoom(e.key === '-' ? 1.15 : .87); redraw(); } return; } e.preventDefault(); if (mode === 'walk') { stopTour(); halt(); keys.add(k); say(''); } else { goal = null; const v = { f: [0, 1], b: [0, -1], l: [1, 0], r: [-1, 0], tl: [1, 0], tr: [-1, 0] }[k]; pan(v[0] * 40, v[1] * 40); } redraw(); });
addEventListener('keyup', e => keys.delete(KEY[e.code]));
const resets = [];
const releaseInputs = () => {
  keys.clear(); ptr.clear(); pinch = 0;
  for (const reset of resets) reset();
};
const mobile = setupMobileWalk({ T, me, $, say, redraw, release: releaseInputs,
  manual: () => mode === 'walk' && !tour && !path && !climb && !ride && !look && !settle && !rend.xr.isPresenting });
resets.push(bindWalkStick($('sMove'), value => { stick = value; }, () => { stopTour(); halt(); say(''); }, redraw));
resets.push(bindWalkStick($('sLook'), value => { gaze = value; }, () => { stopTour(); look = null; say(''); }, redraw));
$('map').addEventListener('click', e => { const m = $('map').getScreenCTM().inverse(), p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m); stopTour(); halt(); land(); ride = null; [me.x, me.d] = near(p.x, p.y); say(''); redraw(); });
document.querySelector('.seg').addEventListener('click', e => { const m = e.target.dataset.m; if (m) setMode(m); });
$('bMeas').onclick = () => { meas = !meas; pts = []; card(null); say(meas ? tr('Tap two points to measure. Points snap to wall corners.') : ''); apply(); };
$('bLine').onclick = () => { line = !line; apply(); drawDims(); }; $('bReset').onclick = () => { card(null); tween(fit(homeOf(mode))); };
// Baked light can only be switched when the night was baked as well.
if (!BAKED || BOTH) {
  let wanted = false;
  $('timeOfDay').hidden = false;
  bindTimeOfDay($, async night => {
    wanted = night;
    if (BAKED) {
      const [puts] = await Promise.all([readLight(night ? NIGHT : LIGHT), ready]);
      if (wanted !== night) return; // the other button was pressed meanwhile
      for (const put of puts) put(); SITE?.beside();
      reflections.refresh(); DOORS.light();
    }
    lighting = previewLighting(PLAN.lighting, night);
    // WebGPURenderer looks at a material only when something of the material itself changed, and not when the surroundings did: so change each one a little
    scene.environmentIntensity = night ? .16 : 1; const all = new Set(); scene.traverse(m => { for (const q of [m.material].flat()) if (q?.envMapIntensity !== undefined) all.add(q); }); for (const q of all) q.envMapIntensity += (night ? 1 : -1) * 1e-5;
    setLampSurface(lampSurface, lighting.lamps, !!BAKED); setLampSurface(wallLamp, lighting.lamps, !!BAKED);
    for (const m of lampShades) setLampShade(m, lighting.lamps);
    for (const m of haloLight) setHalo(m, lighting.lamps); for (const m of lampLit) m.lightMapIntensity = lighting.night ? 3.2 : 0;
    apply(); shineHere();
  });
}
$('x').onclick = () => card(null); $('go').onclick = () => enter(sel);
// A finger cannot rest on an icon to read its name, so a tap says it for a moment.
const named = (name, on) => { if (!matchMedia('(hover:none)').matches) return; const text = tr(on ? '{name} on' : '{name} off', { name }); say(text); setTimeout(() => { if ($('say').textContent === text) say(''); }, 1600); };
for (const i of ['tDim', 'tLab', 'tLow', 'tSty']) $(i).onchange = () => { apply(); named($(i).getAttribute('aria-label'), $(i).checked); };
$('tPerson').onchange = () => { person.use($('tPerson').checked); document.body.classList.toggle('withPerson', person.on()); named(tr('Person'), person.on()); redraw(true); }; // not remembered: every visit starts without them
const showMap = on => { $('bMap').setAttribute('aria-pressed', on); $('mini').classList.toggle('shut', !on); };
$('bMap').onclick = () => { const on = $('bMap').getAttribute('aria-pressed') !== 'true'; showMap(on); named('Map', on); try { localStorage.setItem('drafttour-map', on ? 'on' : 'off'); } catch (e) { /* not allowed here: the choice lasts for this visit */ } };
try { showMap(localStorage.getItem('drafttour-map') !== 'off'); } catch (e) { /* as above */ }

const listed = () => { const was = $('room').value; [...$('room').children].slice(1).forEach(o => o.remove()); $('room').insertAdjacentHTML('beforeend', FL.map(f => { const t = f.rooms.map(r => `<option value="${ROOMS.indexOf(r)}">${esc(called(r.name))}</option>`).join(''); return MANY ? `<optgroup label="${esc(called(f.P.title))}">${t}</optgroup>` : t; }).join('')); $('room').value = was; }; listed();
// Fit the projected floor boundary, allowing for perspective at the near edge.
const roomFrame = (r, view, aspect) => {
  const points = r.poly?.length ? r.poly : r.rects.flatMap(([x,z,b,d]) => [[x,z],[b,z],[b,d],[x,d]]);
  const centre = axis => { const values = points.map(p => p[axis]); return M((Math.min(...values) + Math.max(...values)) / 2); };
  const x = centre(0), z = centre(1), a = Math.sin(view.az), b = Math.cos(view.az);
  const el = mode === 'plan' ? PLANV.el : Math.max(.88, view.el);
  let span = 0;
  for (const [u,v] of points) {
    const dx = M(u) - x, dz = M(v) - z, along = a * dx + b * dz;
    const half = Math.max(Math.abs(b * dx - a * dz) / aspect, Math.abs(along * Math.sin(el)));
    span = Math.max(span, 2 * (half * 1.16 + along * Math.cos(el) * Math.tan(view.fov * Math.PI / 360)));
  }
  return { ...view, el, x, z, y: r.out ? G0 + M(r.up || 0) : r.f.y + M(r.up || 0), span: Math.max(2.4, span) };
};
const showRoom = r => {
  if (!r) return card(null);
  if (mode === 'walk') {
    if (still) return enter(r);
    releaseInputs(); $('room').value = '';
    tour = { stops: [r], i: 0, wait: 0, single: true };
    nextStop(); apply(); redraw();
    return;
  }
  if ((mode === 'out') !== !!r.out) setMode(r.out ? 'out' : 'over');
  setFloor(r.f.i); card(r);
  const view = mode === 'plan' ? PLANV : r.out ? OUTV : { ...HOME, az: V.az };
  tween(roomFrame(r, view, W / Hh));
};
$('room').onchange = e => showRoom(ROOMS[e.target.value]);
const roomButtons = [[$('roomBack'), -1], [$('roomForward'), 1]];
const updateRooms = () => {
  const current = mode === 'walk' ? tour?.stops[tour.i] || roomAt(me.x, me.d) : sel;
  const index = ROOMS.indexOf(current);
  for (const [button, dir] of roomButtons) {
    button.hidden = ROOMS.length < 2;
    if (button.hidden) continue;
    const r = ROOMS[((index < 0 && dir < 0 ? 0 : index) + dir + ROOMS.length) % ROOMS.length];
    const label = (MANY ? called(r.f.P.title) + ' · ' : '') + called(r.name);
    const title = tr('Go to a room') + ' · ' + label;
    if (button.title !== title) { button.title = title; button.setAttribute('aria-label', title); }
    if (button.destination !== r) { button.destination = r; button.onclick = () => showRoom(r); }
  }
};
if (MANY) { $('floors').hidden = false; SPEECH.label($('floors'), 'aria-label', 'Floor'); $('floors').innerHTML = [...FL].reverse().map(f => `<button data-f="${f.i}" aria-pressed="${f === F}">${esc(called(f.P.title))}</button>`).join(''); $('floors').onclick = e => { const i = e.target.dataset.f; if (i === undefined) return; card(null); setFloor(+i); say(meas ? tr('Tap two points to measure') : ''); const v = fit(mode === 'plan' ? PLANV : HOME); tween({ ...V, y: v.y, span: Math.max(V.span, v.span) }); }; }
ROOMS.forEach(r => { const b = r.el = document.createElement('button'); b.className = 'pin'; b.textContent = called(r.name); b.setAttribute('aria-label', called(r.name)); b.onclick = () => { if (!window.__review?.room(r)) card(r); }; $('pins').append(b); });
SPEECH.heard(() => { // the visitor chose another language
  listed(); for (const b of $('floors').children) b.textContent = called(FL[b.dataset.f].P.title); for (const r of ROOMS) { r.el.textContent = called(r.name); r.el.setAttribute('aria-label', called(r.name)); }
  liftShown = ''; say(meas ? tr('Tap two points to measure') : ''); card(sel); if (mode === 'walk') $('room').value = '';
});

// ---------- overlays
const SPOTS = [[0, 0], [0, 29], [0, -29], [.5, 0], [-.5, 0], [.5, -29], [-.5, -29], [.5, 29], [-.5, 29], [0, -58], [0, 58], [.8, -44], [-.8, -44], [.9, 0], [-.9, 0]]; // places to try for a label, in label widths and pixels
const wide = new Map(), ink = document.createElement('canvas');         // the width of a label. By its letters in English, and measured in other scripts, where some stand over each other
const labelWidth = (n, el) => { const now = SPEECH.now(), key = now + n; if (!wide.has(key)) { let w = n.length * 7.6 + 20 + (n.match(/[\u3000-\u9fff]/g)?.length || 0) * 5.5; if (now !== 'en') { const q = ink.getContext('2d'), s = getComputedStyle(el); q.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`; w = q.measureText(n).width + 22; } wide.set(key, w); } return wide.get(key); };
const overlay = () => { const w = mode === 'walk', used = []; for (const r of [...ROOMS].sort((a, b) => (b === sel) - (a === sel) || b.area - a.area)) { let vis = !w && (mode === 'out' ? r.out : r.f === F && !r.out) && $('tLab').checked; if (vis) { const [x0, y0] = proj(...r.pin, line && mode === 'plan' ? 0 : r.out ? .6 - F.y : .6), names = (W < 640 && r.short ? [r.short] : r.short ? [r.name, r.short] : [r.name]).map(called); vis = false;
    if (x0 > 0 && x0 < W && y0 > 0 && y0 < Hh) find: for (const n of names) for (const [sx, sy] of SPOTS) { const bw = labelWidth(n, r.el), y = y0 + sy, x = Math.max(bw / 2 + 4, Math.min(W - bw / 2 - 4, x0 + sx * bw)), q = [x - bw / 2, y - 13, x + bw / 2, y + 13]; if (used.some(u => q[0] < u[2] + 2 && q[2] > u[0] - 2 && q[1] < u[3] + 2 && q[3] > u[1] - 2)) continue; used.push(q); vis = true; if (r.el.textContent !== n) r.el.textContent = n; r.el.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`; r.el.classList.toggle('on', r === sel); break find; } } r.el.hidden = !vis; }
  if (line && mode === 'plan') { const a = proj(0, 0), b = proj(10000, 10000); $('draw').setAttribute('transform', `translate(${a[0]} ${a[1]}) scale(${(b[0] - a[0]) / 10000} ${(b[1] - a[1]) / 10000})`); }
  let s = ''; if (!w && pts.length) { const q = pts.map(p => proj(...p)); if (q[1]) { const mm = Math.round(Math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])), x = (q[0][0] + q[1][0]) / 2, y = (q[0][1] + q[1][1]) / 2; s = `<path d="M${q[0][0]} ${q[0][1]}L${q[1][0]} ${q[1][1]}" stroke="#e0218a" stroke-width="3"/><rect x="${x - 48}" y="${y - 21}" width="96" height="42" rx="5" fill="#e0218a"/><text x="${x}" y="${y - 4}" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">${mm}<tspan x="${x}" dy="17">${ft(mm)}</tspan></text>`; } s += q.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="6" fill="#e0218a" stroke="#fff" stroke-width="2"/>`).join(''); } $('meas').innerHTML = s;
  updateRooms();
  if (w) { $('me').setAttribute('transform', `translate(${me.x} ${me.d}) rotate(${-me.yaw * 180 / Math.PI})`); $('where').textContent = climb ? tr('Stairs') : ride || LIFTS.some(l => l.floors.includes(F) && inLift(l, me.x, me.d)) ? tr('Lift') : called(roomAt(me.x, me.d)?.name) || tr('Doorway'); } liftPanel(); window.__review?.place(); };
const adapt = dt => { const e = glowHere(), q = rend.toneMappingExposure; if (Math.abs(e - q) > .004) { rend.toneMappingExposure = optics.auto_exposure ? eyeAdapt(q, e, dt) : q + (e - q) * Math.min(1, dt * 3.5); dirty = true; } };
let doorsTurned = false;
const step = dt => { if (goal) { goal.t = Math.min(1, goal.t + dt / .9); const e = goal.t ** 3 * (10 + goal.t * (6 * goal.t - 15)); for (const k in V) V[k] = goal.a[k] + (goal.b[k] - goal.a[k]) * e; if (goal.t === 1) goal = null; dirty = true; }
  const turning = DOORS.step(dt, F, [me.x, me.d]); if (turning) redraw(true); else if (doorsTurned) { probe?.refresh(); reflections.refresh(); dirty = true; } doorsTurned = turning; // a reflection shows the doors as they stand
  if (mode !== 'walk') return; adapt(dt);
  if (OUT || UNEVEN) { const to = climb ? 0 : groundAt(me.x, me.d); if (Math.abs(to - sunk) > .001) { sunk += (to - sunk) * Math.min(1, dt * 7); dirty = true; } if (OUT && yard !== (F.i === 0 && !indoors(me.x, me.d))) apply(); }
  if (ride) { // the doors close, the floor changes while they are shut, and they open again
    const { l, to } = ride, shut = DOORS.ofLift(F, l.id), way = face(...frontsOf(l, to)[0]) - me.yaw; dirty = true; me.yaw += Math.atan2(Math.sin(way), Math.cos(way)) * Math.min(1, dt * 3);
    if (ride.there) { if (shut.every(d => d.t === 1)) ride = null; return; }
    for (const d of shut) d.to = 0; if (shut.some(d => d.t > 0)) return;
    ride.t += dt; say(esc(tr(to.i > F.i ? 'Going up to {floor}' : 'Going down to {floor}', { floor: called(to.P.title) }))); if (ride.t < .8 + .5 * Math.abs(to.i - F.i)) return;
    setFloor(to.i); for (const d of DOORS.ofLift(F, l.id)) d.to = 1; ride.there = true; if (!tour) say(''); return; }
  const turn = (to, sp) => { let a = (to - me.yaw + Math.PI) % (2 * Math.PI); if (a < 0) a += 2 * Math.PI; a -= Math.PI; me.yaw += a * Math.min(1, dt * sp); dirty = true; return Math.abs(a); };
  if (!path && !climb && todo.length) { const l = todo.shift(); if (l.walk) path = l.walk; else if (l.ride) { if (l.to !== F) ride = { l: l.ride, to: l.to, t: 0 }; } else climb = { q: l.climb, s: l.dir > 0 ? 0 : l.climb.len, dir: l.dir, off: [0, 0] }; }
  if (climb) { const { q } = climb; climb.s += climb.dir * (tour ? 1150 : 1500) * dt; const p = onLine(q, climb.s), k = Math.exp(-dt * 5); climb.off = climb.off.map(v => v * k); me.x = p.x + climb.off[0]; me.d = p.d + climb.off[1]; if (!climb.free) { turn(Math.atan2(-p.dx * climb.dir, -p.dd * climb.dir), 2.6); me.pitch += ((climb.dir > 0 ? .1 : -.3) - me.pitch) * Math.min(1, dt * 2); }
    setFloor((p.h < q.rise / 2 ? q.lo : q.hi).i); me.h = p.h - (F === q.hi ? q.rise : 0); if (climb.s <= 0 || climb.s >= q.len) { /* turn to the room, not to the wall ahead. Who steers looks around without help */ if (!tour && !climb.own && !climb.free && !todo.length) settle = roomAt(me.x, me.d)?.look; land(); me.pitch = Math.max(-.12, Math.min(.05, me.pitch)); } dirty = true; }
  else if (settle) { if (turn(face(...settle), 2.2) < .04) settle = null; }
  else if (path) {
    let go = (tour ? 1500 : 2200) * dt;
    if (tour && !still) {
      tour.elapsed = (tour.elapsed || 0) + dt;
      const end = !todo.length && path.length === 1 ? Math.hypot(path[0][0] - me.x, path[0][1] - me.d) : Infinity;
      go *= Math.min(1, .32 + tour.elapsed * 1.6, .26 + end / 950);
      me.pitch += (-.06 - me.pitch) * Math.min(1, dt * 3);
    }
    while (path && go > 0) {
      const p = path[0], q = Math.hypot(p[0] - me.x, p[1] - me.d);
      if (!DOORS.advance(F, [me.x, me.d], p)) break;
      if (q <= go) {
        [me.x, me.d] = p; go -= q; path.shift();
        if (!path.length) path = null;
        if (tour && !path) me.pitch = Math.max(-.12, Math.min(0, me.pitch));
      } else {
        if (q > 120) {
          const next = tour && !still && path[1], blend = next ? .42 * Math.max(0, 1 - q / 850) : 0;
          const ahead = next ? blend * Math.min(1, 850 / (Math.hypot(next[0] - p[0], next[1] - p[1]) || 1)) : 0;
          turn(next ? face(p[0] + ahead * (next[0] - p[0]), p[1] + ahead * (next[1] - p[1])) : face(...p), 3.2);
        }
        me.x += (p[0] - me.x) / q * go; me.d += (p[1] - me.d) / q * go; go = 0;
      }
    }
    dirty = true;
  }
  else if (tour && !todo.length) {
    const angle = turn(face(...look), 2.8);
    const pitch = -Math.min(.32, Math.atan2(500, Math.hypot(look[0] - me.x, look[1] - me.d)));
    me.pitch += (pitch - me.pitch) * Math.min(1, dt * 3);
    if (angle < .055 && Math.abs(me.pitch - pitch) < .02) {
      if (tour.single) { tour = look = null; say(''); apply(); }
      else if ((tour.wait -= dt) < 0) { tour.i++; tour.elapsed = 0; tour.wait = 2.6; nextStop(); }
    }
  }
  const h = k => keys.has(k) ? 1 : 0; me.yaw += (h('tl') - h('tr')) * 1.9 * dt; const f = h('f') - h('b') - stick[1], s = h('r') - h('l') + stick[0]; if (gaze[0] || gaze[1]) { const c = v => v * Math.abs(v); me.yaw -= c(gaze[0]) * 2 * dt; me.pitch = Math.max(-1.2, Math.min(1.1, me.pitch - c(gaze[1]) * 1.3 * dt)); dirty = true; } if (h('tl') || h('tr')) dirty = true; me.yaw = Math.atan2(Math.sin(me.yaw), Math.cos(me.yaw));
  if (f || s) { const l = Math.max(1, Math.hypot(f, s)), v = 2300 * dt / l, dx = (-Math.sin(me.yaw) * f + Math.cos(me.yaw) * s) * v, dd = (-Math.cos(me.yaw) * f - Math.sin(me.yaw) * s) * v; dirty = true;
    if (climb) { const p = onLine(climb.q, climb.s), along = (dx * p.dx + dd * p.dd) * climb.dir; if (along < -.5 * Math.hypot(dx, dd) && !climb.back) { climb.dir *= -1; climb.back = true; climb.free = true; } return; } // pushing back turns round on the stairs
    for (const q of STAIRS) for (const [f2, c, p, dir] of [[q.lo, q.foot, q.line[0], 1], [q.hi, q.head, q.line.at(-1), -1]]) { if (f2 !== F) continue; const l = Math.hypot(p[0] - c[0], p[1] - c[1]), ux = (p[0] - c[0]) / l, ud = (p[1] - c[1]) / l, x = me.x - c[0], y = me.d - c[1], a = x * ux + y * ud; if (a > -150 && a < l + 60 && Math.abs(x * ud - y * ux) < q.width / 2 && dx * ux + dd * ud > .6 * Math.hypot(dx, dd)) { climb = { q, dir, s: dir > 0 ? Math.max(1, a) : q.len - Math.max(1, a), off: [0, 0] }; const o = onLine(q, climb.s); climb.off = [me.x - o.x, me.d - o.d]; climb.own = true; climb.free = -Math.sin(me.yaw) * ux - Math.cos(me.yaw) * ud < 0; return; } }
    const canMove = (x, z) => {
      if (!ok(x, z)) return false;
      if (DOORS.walkable(x, z, F, [me.x, me.d])) return true;
      say(tr(byKeys ? 'Tap the door or press E to open it.' : 'Tap the door to open it.')); return false;
    };
    if (dx && canMove(me.x + dx, me.d)) me.x += dx;
    if (dd && canMove(me.x, me.d + dd)) me.d += dd;
    dirty = true;
  }
};
// waits until the graphics card has drawn everything, for the trial of quality.js
const finished = async () => { const card = rend.backend?.device, gl = card ? null : rend.backend?.gl || rend.getContext(); if (card) await card.queue.onSubmittedWorkDone(); else gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); };
const finest = Math.min(4096, textureLimit(rend));
const quality = setupQuality({ rend, daylight: daylight || SITE ? { detail: n => { daylight?.detail(n); SITE?.simple(n < finest); } } : null, select: $('quality'), redraw, most: finest, finished });
// The graphics programs of the first view and of a walk, for the screen and for pictures of a room, made side by side before anything is drawn. Drawing makes
// them one after another, which takes many times as long on a first visit. A browser that cannot do so goes on after a while. The walk comes last: its lights and
// haze are then there for the picture that water mirrors, which would need programs of its own without them
const warmUp = async () => { let through = false; scene.traverse(({ material: m }) => { if (!m?.isMeshStandardMaterial) return; m.dithering = true; through ||= m.transmission > 0; }); // one setting for all, so that more of them share a program
  const from = mode, old = rend.getRenderTarget(), target = new (rend.isWebGPURenderer ? T.RenderTarget : T.WebGLRenderTarget)(4, 4, { type: T.HalfFloatType }), none = new T.Scene(), made = [];
  try { mode = 'walk'; apply(); /* puts up the lamps, which stay */ for (mode of new Set([from, 'walk'])) { apply(); for (const to of mode === 'walk' || through ? [target, old] : [old]) { /* only a walk has reflections */ rend.setRenderTarget(to); rend.render(none, cam); /* tells the renderer how many planes cut the building */ unculled(() => made.push(rend.compileAsync(scene, cam))); } } } finally { rend.setRenderTarget(old); mode = from; }
  await Promise.race([Promise.all(made).catch(() => {}), new Promise(r => setTimeout(r, 20000))]); target.dispose(); };
// The trial shows the garden when there is one, as that is the most to draw. Nobody sees it. Who chose a view in the meantime keeps it
const tryOut = async () => { const from = [mode, V], own = OUT && fit(OUTV), at = [me.x, me.d]; cv.style.visibility = 'hidden';
  mode = 'walk'; apply(); draw(); unculled(() => mirrors.warm(() => rend.render(scene, cam))); if (OUT) { [me.x, me.d] = OUT.places[0]?.spot || [X / 2, Y + 1500]; apply(); draw(); [me.x, me.d] = at; } mode = from[0]; apply();
  if (own) { mode = 'out'; V = own; apply(); } await quality.trial(() => draw()); cv.style.visibility = ''; if (own && mode === 'out' && V === own) [mode, V] = from; apply(); };
// A tour with WebGL 2 shows its first view as soon as that is there, and makes ready for a walk after that: a little at a time, while nothing moves. hurried:
// someone wants to walk already. They see the floor plan again until it is ready, and nothing waits for them any more
// Without a graphics card, or with a weak one, a page that makes ready behind its first view would give no answer: then all of it comes first. LONG: ms for one picture, 0 for never early
const byHand = () => { const gl = rend.getContext(), known = gl.getExtension('WEBGL_debug_renderer_info'); return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(`${gl.getParameter(gl.RENDERER)} ${known ? gl.getParameter(known.UNMASKED_RENDERER_WEBGL) : ''}`); };
const LONG = rend.isWebGPURenderer || byHand() ? 0 : 250;
const early = LONG > 0 && !kept; let walkable = !early, hurried = false, touched = 0, words = null;
for (const on of ['pointerdown', 'pointermove', 'wheel', 'keydown']) addEventListener(on, () => { touched = performance.now(); }, { passive: true, capture: true });
const quiet = () => new Promise(done => { const look = () => rend.xr.isPresenting ? setTimeout(look, 500) : hurried ? setTimeout(done) : ptr.size || goal || performance.now() - touched < 250 ? setTimeout(look, 60) : setTimeout(done, 16); look(); });
const waits = () => { const on = mode === 'walk' && !walkable; if (on !== (words !== null)) { hurried = on; if (on) { words = $('say').innerHTML; say(tr('Loading the 3D model')); } else { if (mode === 'walk') say(words); words = null; dirty = true; } cover(on); } return on; };
// aside: the job leaves the picture on the screen and the shadows as they are, so that neither is drawn again
const inMode = (m, job, place, aside) => { const from = [mode, me.x, me.d], was = [dirty, rend.shadowMap.needsUpdate]; mode = m; if (place) [me.x, me.d] = place; apply(); try { return job(); } finally { [mode, me.x, me.d] = from; apply(); if (aside) [dirty, rend.shadowMap.needsUpdate] = was; } };
// A graphics program takes most of its time when it draws for the first time, and again for each kind of picture: the screen, what shiny things reflect and, finer, what a mirror shows.
// So one thing for each program is drawn by itself, without the shadows, which stay as they are
const LAYER = 7, blank = new T.Scene(), tiny = samples => new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples }), tinies = early ? [tiny(0), tiny(4)] : [];
const onto = (to, job) => { const old = rend.getRenderTarget(); rend.setRenderTarget(to); try { return job(); } finally { rend.setRenderTarget(old); } };
const only = (things, to) => { const mask = cam.layers.mask, was = things.map(q => q.frustumCulled); aim(); rend.shadowMap.needsUpdate = false; for (const q of things) { q.layers.enable(LAYER); q.frustumCulled = false; } cam.layers.set(LAYER);
  try { onto(to, () => rend.render(scene, cam)); } finally { cam.layers.mask = mask; things.forEach((q, i) => { q.layers.disable(LAYER); q.frustumCulled = was[i]; }); } };
// The things in sight that need a program of their own for this kind of picture. The browser begins to make them
const sorts = to => { const all = [], kinds = new Map(); scene.traverseVisible(q => { if (q.isLight) q.layers.enable(LAYER); else if (q.material) all.push(q); });
  onto(to, () => { rend.render(blank, cam); /* tells the renderer how many planes cut the building */ rend.compile({ traverse: f => all.forEach(q => f(q)), traverseVisible: () => {} }, cam, scene); });
  for (const q of all) for (const m of [q.material].flat()) { const key = [rend.properties.get(m).currentProgram?.id, m.transparent, m.blending, Object.keys(q.geometry.attributes)].join(); if (!kinds.has(key)) kinds.set(key, q); } return kinds; };
const firstView = async () => { let through = false; scene.traverse(({ material: m }) => { if (m?.isMeshStandardMaterial) { m.dithering = true; through ||= m.transmission > 0; } }); // one setting for all, so that more of them share a program
  inMode('walk', () => {}); /* puts up the lamps, which stay */ if (OUT) { SITE.shadows(); SITE.light(); } apply(); if (through) sorts(tinies[0]); sorts(null);
  for (const until = performance.now() + 20000; performance.now() < until && !rend.info.programs.every(p => p.isReady());) await new Promise(r => setTimeout(r, 10)); draw(); };
const theRest = async () => { const garden = OUT && (OUT.places[0]?.spot || [X / 2, Y + 1500]), done = new Set(), again = async () => { if (mode !== 'walk') draw(); await finished(); };
  const learn = async (place, to) => { await quiet(); const part = job => { const got = inMode('walk', job, place, true); if (!to && mode !== 'walk') draw(); return got; }, kinds = part(() => sorts(to)), left = [...kinds].filter(([k]) => !done.has(k + tinies.indexOf(to))); let slow = 0;
    while (left.length) { await quiet(); const t = performance.now(), some = left.splice(0, hurried || slow > 2 ? left.length : 1); for (const [k] of some) done.add(k + tinies.indexOf(to)); part(() => only(some.map(([, q]) => q), to)); await finished(); slow = performance.now() - t > 250 ? slow + 1 : 0; } }; // slow each time: no graphics card, and then one pause is better than many
  const places = garden ? [null, garden] : [null]; if (OUT || BAKED) for (const place of places) await learn(place, tinies[0]);
  if (OUT) { await quiet(); inMode('walk', () => { const now = lighting; lighting = previewLighting(PLAN.lighting, false); apply(); SITE.reflect(); lighting = now; }); await again(); } // water keeps the sky of the day, also when someone has switched to night by now
  await reflections.warm(new T.Vector3(M(me.x), F.y + 1.5, M(me.d)), undefined, job => inMode('walk', job), quiet);
  for (const place of places) await learn(place, null); if (SC.mirrors.length) await learn(null, tinies[1]);
  for (const job of [draw, () => unculled(() => mirrors.warm(() => rend.render(scene, cam)))]) { await quiet(); inMode('walk', job); await again(); } if (garden) { await quiet(); inMode('walk', draw, garden); await again(); }
  walkable = true; for (const q of tinies) q.dispose(); await quiet(); if (mode === 'walk') return; const from = [mode, V], own = OUT && fit(OUTV); if (own) { mode = 'out'; V = own; apply(); }
  await quality.trial(() => draw()); [mode, V] = from; apply(); draw(); }; // all of it before the next picture shows, so nobody sees the trial
// the room that shiny things reflect (reflections.js), seen from a place to stand near its middle, so not from inside a cabinet
const around = r => { if (!r || r.out) return null; const key = F.i + '|' + ROOMS.indexOf(r) + ($('tSty').checked ? '' : '|bare'); if (r.around?.id === key) return r.around;
  const walls = roomWalls(r), xs = walls.flatMap(w => [w[0], w[2]]), zs = walls.flatMap(w => [w[1], w[3]]), [x0, x1, z0, z1] = [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)], v = (x, y, z) => new T.Vector3(M(x), F.y + y, M(z));
  const room = p => p && roomAt(...p) === r, gap = (x, z) => Math.min(...walls.map(([a, b, c, d]) => { const e = [c - a, d - b], k = Math.max(0, Math.min(1, ((x - a) * e[0] + (z - b) * e[1]) / (e[0] ** 2 + e[1] ** 2 || 1))); return Math.hypot(x - a - e[0] * k, z - b - e[1] * k); }));
  let best = [(x0 + x1) / 2, (z0 + z1) / 2]; if (walls.length > 4 || !room(best)) { let most = 0; for (let i = 1; i < 16; i++) for (let k = 1; k < 16; k++) { const p = [x0 + (x1 - x0) * i / 16, z0 + (z1 - z0) * k / 16], g = room(p) ? gap(...p) : 0; if (g > most) { most = g; best = p; } } }
  const free = near(...best); if (room(free)) best = free;
  // its ceiling: flat at the usual height, or its own. Under a roof the slopes are kept, but not the small ceilings of dormers
  const own = (F.P.tops || []).map(({ polys, plane }) => { const ring = polys.map(p => p[0]).flat(), size = polys.reduce((n, [q]) => n + Math.abs(q.reduce((t, p, i) => { const o = q[(i + 1) % q.length]; return t + p[0] * o[1] - o[0] * p[1]; }, 0)) / 2, 0); return { plane, ring, size, at: polys[0][0].reduce((t, p, i, q) => [t[0] + p[0] / q.length, t[1] + p[1] / q.length], [0, 0]) }; }).filter(q => room(q.at));
  const all = own.reduce((n, q) => n + q.size, 0), big = own.filter(q => q.size > all * .15), over = ({ plane: [a, b, c] }, [x, z]) => a + b * x + c * z, lowest = p => Math.min(...big.map(q => over(q, p)));
  const slopes = big.some(q => q.plane[1] || q.plane[2]) && big.every(q => q.ring.every(p => over(q, p) < lowest(p) + 5)) ? big : [], top = M(own.length ? Math.max(...own.flatMap(q => q.ring.map(p => over(q, p)))) : F.P.ceil), here = slopes.length ? M(lowest(best)) : top;
  return r.around = { id: key, low: v(x0, 0, z0), high: v(x1, top, z1), eye: v(best[0], Math.min(1.5, here * .6), best[1]), walls: walls.map(w => w.map(M)), slopes: slopes.map(({ plane: [a, b, c] }) => [F.y + M(a), b, c]) }; };
// What is drawn for the first time has to be prepared, which takes long enough to be felt. So the first picture of each view draws all there is in it, also
// what lies out of sight: then nothing is left to prepare while someone turns or walks. tryOut does so for the views of the tour while it loads
const prepared = new Set(), prepare = show => { const key = [mode, yard, F.i, !!lighting.night, lighting.lamps > 0, $('tSty').checked, $('tLow').checked].join(); if (prepared.has(key)) return show(); prepared.add(key); unculled(show); }; // sight.js leaves nothing out then: see draw
const unculled = show => { const all = []; scene.traverse(m => { if (m.frustumCulled && (m.isMesh || m.isLine || m.isPoints)) { m.frustumCulled = false; all.push(m); } }); try { show(); } finally { for (const m of all) m.frustumCulled = true; } };
let plainGlass = false; // glass that became simpler on a slow device stays so, as it would flash each time it changes
const draw = () => { follow = false; aim(); const own = mode === 'walk'; if (plants.look(own && !shadowsDue() ? cam.position : null)) follow = true; // their shadows are those of the whole plants
  if (probe) {
    mirrors.rest(); person.show(false);
    const room = own && roomAt(me.x, me.d);
    const key = [F.i, ROOMS.indexOf(room), lighting.night, $('tSty').checked].join('|');
    const q = quality.state(); plainGlass = q.simple || plainGlass && q.mode === 'auto';
    if (probe.draw(around(room)?.eye, key, plainGlass)) follow = true; // from the middle of the room, so that nothing changes while someone walks in it
  }
  if (reflections.draw(own, own && around(roomAt(me.x, me.d)), () => { mirrors.rest(); person.show(false); })) follow = true; person.show(own || ok(me.x, me.d)); mirrors.draw(own, quality.state().simple); if (own && person.near()) person.show(false); sight.without(own && !climb && !ride && !shadowsDue() ? sight.behind(F, cam.position, indoors(cam.position.x * 1000, cam.position.z * 1000)) : [], () => prepare(() => rend.render(scene, cam))); if (follow) dirty = true; };
// The sea goes on while someone stands and looks at it: outside, on a device that has power to spare, and not faster than 30 pictures a second
let waved = 0; const waves = t => { if (dead || still || !SITE || dirty || t - waved < 32) return false;
  if (SITE.moving() ? mode !== 'walk' && mode !== 'out' : !SITE.sea() || mode !== 'walk' || indoors(me.x, me.d)) return false; const q = quality.state(); return !q.simple && !q.level && !q.saving; };
let last = 0; const frame = t => { const dt = Math.min(.05, (t - last) / 1000); last = t; if (rend.xr.isPresenting) { mirrors.rest(); person.show(false); requestAnimationFrame(frame); return; } if (waits()) { requestAnimationFrame(frame); return; } step(dt); movePerson(dt); if (!dead && quality.frame(t, dirty)) { dirty = false; if (!still && !quality.state().simple) SITE?.flow(dt); draw(); overlay(); } else if (waves(t)) { SITE.flow(Math.min(.1, (t - waved) / 1000)); draw(); } else { requestAnimationFrame(frame); return; } waved = t; requestAnimationFrame(frame); };
$('mOut').hidden = !OUT; me.yaw = face(...PLAN.start.look); if (!FL.some(f => f.P.items.some(i => i.added))) $('tSty').parentElement.hidden = true; if (!FL.some(f => f.P.dims.length)) $('tDim').parentElement.hidden = true;
// ---------- virtual reality (vr.js)
const vr = setupVR({ T, rend, scene, cam, rooms: ROOMS, doors: DOORS, ok, near, me, face, adapt, say, button: $('bVR'), accent: PLAN.accent, tour: PLAN.tour.map(n => ROOMS.find(r => r.name === n)),
  walls: () => F.edges ||= [...F.P.plan.flat().flatMap(q => q.map((p, i) => [p, q[(i + 1) % q.length]])), ...F.P.partitions.flatMap(({ pose, line: [a, b, c, e], v, segs }) => segs.map(([p, q]) => (v ? [[a, p], [a, q]] : [[p, b], [q, b]]).map(k => posed(pose, k))))],
  floor: () => F, ground: (x, d) => groundAt(x, d), setFloor, showFloors, stairs: STAIRS, lifts: LIFTS, stepAt,
  sizes: { here: (x, d) => roomAt(x, d)?.name, text: r => r.size ? `${r.size.map(([v, g]) => (g ? '' : '~') + v).join(' × ')} mm    ${r.size.map(([v, g]) => (g ? '' : '~') + ft(v)).join(' × ')}` : SPEECH.area(r.area) },
  begin: () => { if (mode !== 'walk' || tour) setMode('walk'); mobile.update(false); releaseInputs(); halt(); if (climb) { land(); [me.x, me.d] = near(me.x, me.d); } }, finish: () => { say(''); size(); apply(); } });
// what review.js needs: the place under a tap, and the room it belongs to. A face is a wall when another 200 mm behind it lies outside the room
const roomBy = (x, d) => roomAt(x, d) || [[90, 0], [-90, 0], [0, 90], [0, -90], [180, 0], [-180, 0], [0, 180], [0, -180]].map(([a, b]) => roomAt(x + a, d + b)).find(Boolean);
const leafAt = far => { const hit = SITE?.yard.visible && ray.intersectObjects(SITE.yard.children.filter(m => m.name === 'Plants'), false)[0]; if (!hit || hit.distance >= far) return null; const x = hit.point.x * 1000, d = hit.point.z * 1000; return { x, d, y: (hit.point.y - F.y) * 1000, far: hit.distance, room: roomBy(x, d) }; }; // a plant in front of it
const hitAt = (cx, cy) => { const floor = floorAt(cx, cy), list = FL.flatMap(f => [f.g.base, f.g.style, f.g.ceil]).filter(g => g?.visible && g.parent?.visible !== false).flatMap(g => solids(g).filter(m => m.isMesh && m.visible && !m.material.transparent && !m.material.transmission)), hit = ray.intersectObjects(list, false)[0];
  const way = ray.ray.clone(); if (!hit) return floor && { x: floor[0], d: floor[1], y: 0, room: roomBy(...floor), wall: false, way, far: Infinity, leaf: leafAt(Infinity) };
  const x = hit.point.x * 1000, d = hit.point.z * 1000, n = hit.face.normal.clone().transformDirection(hit.object.matrixWorld); if (n.dot(ray.ray.direction) > 0) n.negate();
  const room = roomAt(x + n.x * 100, d + n.z * 100) || roomBy(x, d); return { x, d, y: (hit.point.y - F.y) * 1000, room, wall: Math.abs(n.y) < .5 && roomAt(x - n.x * 200, d - n.z * 200) !== room, way, far: hit.distance, leaf: leafAt(hit.distance) }; };
window.__view = { behind: () => sight.behind(F, cam.position, indoors(cam.position.x * 1000, cam.position.z * 1000)), shaded: (x, y, d) => SITE?.shaded(x, y, d), sky: () => [SKY.visible, SKY.material.color.toArray()], mirror: () => SITE?.mirror(), $, esc, say, proj, below: (x, d) => { SITE.yard.updateMatrixWorld(true); ray.set(new T.Vector3(M(x), 50, M(d)), new T.Vector3(0, -1, 0)); return ray.intersectObjects(SITE.yard.children, false).map(h => [h.object.name, h.point.y]); },
  // Capture the rendered frame before WebGL releases its drawing buffer.
  night: () => lighting.night,
  roomPhoto: async i => { await window.tourReady; quality.full(); enter(ROOMS[i]); size(); const met = person.on(); person.use(false); draw(); if (probe) for (let k = 0; k < 6; k++) draw(); /* the six sides of what glass shows */ reflections.settle(around(roomAt(me.x, me.d)), () => { mirrors.rest(); person.show(false); }); draw(); person.use(met); return cv.toDataURL('image/jpeg', .88); },
  many: MANY, floor: () => F.i, mode: () => mode, setFloor, canvas: () => cv, size: () => [W, Hh], hit: hitAt,
  stand: (x, d) => { setMode('walk'); [me.x, me.d] = near(x, d); say(''); redraw(); }, face: (x, d, pitch = 0) => { look = null; me.yaw = Math.atan2(me.x - x, me.d - d); me.pitch = pitch; redraw(); }, mirrors: () => mirrors.count(), reflections: () => reflections.state(), person: () => person.state(), lookAt: (x, d) => { if (mode === 'walk') setMode('over'); tween({ ...V, y: F.y, x: M(x), z: M(d), span: Math.max(6, V.span * .7) }); } };
window.__kit = { vr: vr.state, quality: quality.state, floors: FL.map(f => f.P.title), floor: () => F.i, eye: () => cam.position.y, height: () => F.y + M(me.h), setFloor, stairs: STAIRS.length, lifts: LIFTS.map(l => l.floors.map(f => f.i)),
  ride: (i, from, to) => { const l = LIFTS[i]; setMode('walk'); setFloor(from); [me.x, me.d] = near(...frontsOf(l)[0]); if (!callLift(l, FL[to])) return { floor: F.i, free: false }; let n = 0; do step(.05); while ((ride || path || todo.length) && ++n < 1200); return { floor: F.i, free: ok(me.x, me.d), out: !inLift(l, me.x, me.d) }; },
  climb: (i, up) => { const q = STAIRS[i]; setMode('walk'); setFloor((up ? q.lo : q.hi).i); [me.x, me.d] = near(...(up ? q.foot : q.head)); todo = [{ climb: q, dir: up ? 1 : -1 }]; let n = 0, ys = []; do { step(.05); ys.push(F.y + M(me.h)); } while ((climb || todo.length) && ++n < 2000); return { floor: F.i, free: ok(me.x, me.d), ys }; },
  speak: SPEECH.use, hidden: () => F.rooms.filter(r => !r.out && r.el.hidden).map(r => r.name), // used by drafttour/check.py
  lowered: () => { const cut = m => (m.parent.isClippingGroup ? m.parent.enabled && m.parent.clippingPlanes[0] : (m.material.clippingPlanes || [])[0])?.constant ?? null, all = FL.filter(f => f.g.base.visible).flatMap(f => ['base', 'style'].flatMap(n => solids(f.g[n]))), kept = all.filter(m => cut(m) === null), box = new T.Box3();
    return { at: [...new Set(all.map(cut).filter(c => c !== null))].map(c => Math.round((c - F.y) * 1000)), lowered: all.length - kept.length, kept: kept.length, top: Math.round(Math.max(0, ...kept.map(m => box.setFromObject(m).max.y - F.y)) * 1000) }; }, // what Low walls cuts just now and at which height, and how high what it keeps reaches, in mm. For the tests
  rooms: ROOMS.map(r => r.name), enter: i => enter(ROOMS[i]), free: () => ok(me.x, me.d), at: () => [me.x, me.d], inRoom: () => roomAt(me.x, me.d)?.name,
  stand: (x, d, to = [x, d - 1000]) => { setMode('walk'); halt(); [me.x, me.d] = near(x, d); me.yaw = Math.atan2(-(to[0] - me.x), -(to[1] - me.d)); me.pitch = -.12; for (let i = 0; i < 60; i++) step(.05); aim(); return { at: [me.x, me.d], floor: Math.round(groundAt(me.x, me.d) * 1000), eye: Math.round((cam.position.y - F.y) * 1000) }; },
  ahead: () => { aim(); const list = FL.filter(f => f.g.base.visible).flatMap(f => ['base', 'style', 'ceil', ...(f.g.site.visible ? ['site'] : [])].flatMap(n => solids(f.g[n]).filter(m => m.visible && !m.material.transparent && !m.material.transmission))), q = [[0, 0], [-.35, 0], [.35, 0], [0, -.3]].map(([x, y]) => { ray.setFromCamera({ x, y }, cam); return ray.intersectObjects(list, false)[0]?.distance ?? 99; }); return Math.max(...q); },
  tour: () => { setMode('tour'); const bad = new Set(); let n = 0, p = [me.x, me.d]; for (; tour && n < 20000; n++) { step(.05); if (Math.hypot(me.x - p[0], me.d - p[1]) > 250) bad.add(`the tour jumps near ${Math.round(me.x)}, ${Math.round(me.d)} because there is no way through on foot`); if (!climb && !ok(me.x, me.d)) bad.add(`the tour goes through something near ${Math.round(me.x / 100) * 100}, ${Math.round(me.d / 100) * 100}`); p = [me.x, me.d]; } if (routeError) bad.add(routeError); return { bad: [...bad], done: !tour && !routeError, seconds: n * .05 }; } };
rend.xr.addEventListener?.('sessionstart', () => { reflections.rest(); probe?.draw(null, '', true); }); // a headset keeps the studio
const begin = () => { if (BAKED) DOORS.light(); say(''); if (kept && FL[kept.floor] && [...(kept.at || []), kept.yaw, kept.pitch].every(Number.isFinite) && kept.at.length === 2) { if (kept.mode === 'walk' || kept.mode === 'plan') setMode(kept.mode); setFloor(kept.floor); [me.x, me.d] = near(...kept.at) || kept.at; me.yaw = kept.yaw; me.pitch = kept.pitch; } apply(); drawDims(); requestAnimationFrame(frame); };
const tidy = () => { opened(); const ahead = () => { if (plants.next()) setTimeout(ahead, 30); }; setTimeout(ahead, 600); };
const long = async () => { for (let i = 0; i < 3; i++) { const t = performance.now(); draw(); await finished(); if (performance.now() - t < LONG) return false; } return true; }; // one slow picture can have another cause
const allFirst = () => warmUp().then(() => reflections.warm(new T.Vector3(M(me.x), F.y + 1.5, M(me.d)))).then(() => { if (OUT) { SITE.shadows(); SITE.light(); SITE.reflect(); } }).then(tryOut).then(() => { walkable = true; begin(); tidy(); });
await ready.then(early ? async () => { await firstView(); if (await long()) { for (const q of tinies) q.dispose(); return allFirst(); } cover(false); begin(); await theRest().catch(e => { console.error(e); walkable = true; }); waits(); tidy(); } : allFirst)
  .catch(e => { console.error(e); opened(); say(tr('The light images could not be read. Reload the page to try again.')); });
})();
