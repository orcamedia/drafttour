// The finished model as one GLB file, binary glTF 2.0, which Blender, SketchUp and most 3D programs open. In metres with Y up, as the tour.
// build.py --glb runs it in Node (glb/export.js), the editor runs it in the page. plan: { name, floors, models }, the floors as the tour has them.
// kit: build (scene.js) and ownItems, buildThings, roomFloors, layCloth, panelShape (things.js). Returns { pictures, pack }. pack(files) gives the bytes of the file. files has
// plan.photos: the photo finishes that the plan shows, as photofinish.py gives them. files has
// for each of pictures its { mime, bytes }, or nothing when it is added later. A picture is { src }, a data URL, with gain how much more red, green and blue
// light it gives (a glTF file has no colour brighter than its picture), or { pattern, color }:
// one repeat of a finish in its colour. Each level is an object with Walls, Glass, Floor, Ceiling and Furniture in it, and every piece of
// furniture is an object of its own, so that a ceiling can be hidden and a chair moved or replaced.
function tourGlb(T, plan, kit) {
  const doc = { asset: { version: '2.0', generator: 'DraftTour' }, scene: 0, scenes: [{ nodes: [0] }], nodes: [{ name: plan.name || 'Model', children: [] }],
    meshes: [], materials: [], textures: [], samplers: [], images: [], accessors: [], bufferViews: [], buffers: [{}] };
  const chunks = [], pictures = []; let size = 0;
  const view = (a, target) => { const bytes = new Uint8Array(a.buffer, a.byteOffset, a.byteLength), pad = -bytes.length & 3; chunks.push(bytes); if (pad) chunks.push(new Uint8Array(pad));
    doc.bufferViews.push({ buffer: 0, byteOffset: size, byteLength: bytes.length, target }); size += bytes.length + pad; return doc.bufferViews.length - 1; };
  const accessor = (a, type, more) => doc.accessors.push({ bufferView: view(a, type === 'SCALAR' ? 34963 : 34962), componentType: a instanceof Float32Array ? 5126 : a instanceof Uint16Array ? 5123 : 5125,
    count: a.length / { SCALAR: 1, VEC2: 2, VEC3: 3 }[type], type, ...more }) - 1;
  const bounds = P => { const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity]; for (let i = 0; i < P.length; i++) { const v = P[i], k = i % 3; if (v < min[k]) min[k] = v; if (v > max[k]) max[k] = v; } return { min, max }; };
  const indices = (I, corners) => accessor(corners > 65535 ? Uint32Array.from(I) : Uint16Array.from(I), 'SCALAR');
  const node = (parent, name, more) => { const i = doc.nodes.push({ name, ...more }) - 1; (doc.nodes[parent].children ||= []).push(i); return i; };

  // ---------- materials. A colour is written as light, not as it is on a screen
  const linear = c => { const h = new T.Color(c || '#cccccc').getHexString(); return [0, 2, 4].map(i => { const v = parseInt(h.slice(i, i + 2), 16) / 255; return +(v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).toFixed(5); }); };
  const made = new Map(), material = m => { const key = JSON.stringify(m); if (!made.has(key)) made.set(key, doc.materials.push(m) - 1); return made.get(key); };
  const drawn = new Map(), texture = spec => { const key = JSON.stringify(spec); if (!drawn.has(key)) { drawn.set(key, pictures.push(spec) - 1); doc.textures.push({ source: pictures.length - 1, sampler: 0 }); doc.samplers[0] = { wrapS: 10497, wrapT: 10497, magFilter: 9729, minFilter: 9987 }; }
    return { index: drawn.get(key) }; };
  // how wide a picture is for its height, read from the head of the file: PNG, JPEG or WebP
  const shape = src => { try { const text = src.slice(src.indexOf(',') + 1), b = typeof Buffer !== 'undefined' ? Buffer.from(text, 'base64') : Uint8Array.from(atob(text), c => c.charCodeAt(0)), be = i => b[i] << 8 | b[i + 1], le = (i, n = 2) => { let v = 0; for (let k = n - 1; k >= 0; k--) v = v * 256 + b[i + k]; return v; };
      if (b[0] === 0x89) return (be(16) * 65536 + be(18)) / (be(20) * 65536 + be(22));
      if (b[0] === 0xff) { for (let i = 2; i + 9 < b.length;) { const m = b[i + 1]; if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) return be(i + 7) / be(i + 5); i += 2 + be(i + 2); } }
      const kind = String.fromCharCode(b[12], b[13], b[14], b[15]);
      if (kind === 'VP8X') return (le(24, 3) + 1) / (le(27, 3) + 1);
      if (kind === 'VP8 ') return (le(26) & 0x3fff) / (le(28) & 0x3fff);
      if (kind === 'VP8L') { const v = le(21, 4); return ((v & 0x3fff) + 1) / ((v >>> 14 & 0x3fff) + 1); } } catch (e) { }
    return 1; };
  // as finishPresets in finishes.js has them
  const ROUGH = { paint: .9, wood: .52, marble: .24, tile: .32, carpet: 1, concrete: .92, handmade: .16 };
  const NAMES = { col: 'column', ceil: 'ceiling', oakD: 'oak dark', oakP: 'oak plain', char: 'charcoal', w: 'lamp' };
  const called = (n, floor) => { const own = /^rf(\d+)$/.exec(n); if (own) return `floor of ${floor.rooms[+own[1]].name}`; const wall = /^wf(\d+)(f?)$/.exec(n), drape = /^drape(\d+)$/.exec(n); return wall ? `wall finish ${+wall[1] + 1}${wall[2] ? ' raised' : ''}` : drape ? `curtain ${+drape[1] + 1}` : NAMES[n] || n; };
  // what a surface of the scene is made of: [material, how a point of it lies on the picture, or nothing]. A finish of the level or of one wall goes first, as in the tour
  const surfaces = (floor, MATS) => { const known = new Map(); return n => { if (known.has(n)) return known.get(n);
    const d = MATS[n] || { outside: { c: '#cfc8bc' }, under: { c: '#a9a297' } }[n] || {}, wall = /^wf(\d+)$/.exec(n), own = /^rf(\d+)$/.exec(n), s = (n === 'facade' && plan.outside.walls) || floor.finishes?.[n] || (own && floor.rooms[+own[1]].finish) || (wall && floor.wallFinishes?.[+wall[1]]?.finish) || null; let out;
    if (d.cloth) { const wide = d.cloth.scale; out = [material({ name: called(n, floor), ...covered({ c: d.cloth.color, cloth: d.cloth }) }), (u, v) => [u / wide, 1 - v / wide], d.cloth]; known.set(n, out); return out; }
    if (n === 'glass') out = [material({ name: 'glass', pbrMetallicRoughness: { baseColorFactor: [...linear('#edf8ff'), .22], roughnessFactor: .05, metallicFactor: 0 }, alphaMode: 'BLEND', doubleSided: true })];
    else if (n === 'lamp') out = [material({ name: 'lamp', pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], roughnessFactor: .75, metallicFactor: 0 }, emissiveFactor: linear('#fff1d9'), doubleSided: true })];
    else if (!s) out = [material({ name: called(n, floor), pbrMetallicRoughness: { baseColorFactor: [...linear(d.c), d.clear || 1], roughnessFactor: d.r ?? .95, metallicFactor: d.m || 0 }, ...(d.clear && { alphaMode: 'BLEND' }), ...((d.two || d.clear) && { doubleSided: true }) })];
    else { const pbr = { baseColorFactor: [...linear(s.color), 1], roughnessFactor: ROUGH[s.kind] ?? .75, metallicFactor: 0 }, plain = s.kind === 'paint' || s.kind === 'custom' && !s.image, photo = plan.photos?.[s.kind];
      if (plain) out = [material({ name: called(n, floor), pbrMetallicRoughness: pbr })];
      else { const own = s.kind === 'custom', wide = s.scale || 1, high = wide / (own ? shape(s.image) : 1), t = (s.rotation || 0) * Math.PI / 180, c = Math.cos(t), sn = Math.sin(t);
        if (own) pbr.baseColorTexture = texture({ src: s.image }); else if (photo) { pbr.baseColorTexture = texture({ src: photo.map, gain: linear(s.color).map(v => +(v * photo.gain).toFixed(4)) }); pbr.baseColorFactor = [1, 1, 1, 1]; pbr.roughnessFactor = photo.rough; } else { pbr.baseColorTexture = texture({ pattern: s.kind, color: '#' + new T.Color(s.color).getHexString() }); pbr.baseColorFactor = [1, 1, 1, 1]; }
        out = [material({ name: called(n, floor), pbrMetallicRoughness: pbr, ...(photo?.bumps && { normalTexture: texture({ src: photo.bumps }) }) }), (u, v) => [(c * u + sn * v) / wide, 1 - (c * v - sn * u) / high]]; } }
    known.set(n, out); return out; }; };
  // a piece of a model of the library: its own colour and pictures. plain: the name of a model without the colours that a kitchen gives it
  const plain = look => look.replace(/^wood /, '').split(' ')[0].replace(/_/g, ' ');
  const covered = p => { const photo = plan.photos[p.cloth.kind]; return { pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], baseColorTexture: texture({ src: photo.map, gain: linear(p.c).map(v => +(v * photo.gain).toFixed(4)) }), roughnessFactor: photo.rough, metallicFactor: 0 }, ...(photo.bumps && { normalTexture: texture({ src: photo.bumps }) }) }; };
  const skin = (look, k, p, uv) => { if (p.cloth) return material({ name: `${plain(look)} ${k + 1}`, ...covered(p), ...(p.two && { doubleSided: true }) });  const pbr = { baseColorFactor: [...linear(p.c), p.clear || 1], roughnessFactor: p.r ?? 1, metallicFactor: p.m ?? 0 }, m = { name: `${plain(look)} ${k + 1}`, pbrMetallicRoughness: pbr };
    if (p.diffuser) return material({ name: 'lamp shade', pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], roughnessFactor: .75, metallicFactor: 0 }, emissiveFactor: linear('#fff1d9'), doubleSided: true });
    if (uv && p.grain) { pbr.baseColorTexture = texture({ pattern: 'grain', color: '#' + new T.Color(p.c).getHexString() }); pbr.baseColorFactor = [1, 1, 1, 1]; }
    else if (uv) { if (p.map && p.gain?.some(v => v > 1)) { pbr.baseColorTexture = texture({ src: p.map, gain: p.gain.map(v => +v.toFixed(4)) }); pbr.baseColorFactor = [1, 1, 1, p.clear || 1]; } else if (p.map) pbr.baseColorTexture = texture({ src: p.map }); if (p.rough) pbr.metallicRoughnessTexture = texture({ src: p.rough }); if (p.bump) m.normalTexture = texture({ src: p.bump }); }
    if (p.two || p.clear) m.doubleSided = true; if (p.holes) { m.alphaMode = 'MASK'; m.alphaCutoff = p.holes; } else if (p.clear) m.alphaMode = 'BLEND';
    return material(m); };

  // ---------- the triangles of one object, a piece for each material. Corners that are the same are stored once, and every triangle faces the way its corners do
  // a point of a face on a picture that is measured in metres, as finishUV in finishes.js: across the face and up it. far: how far along a curved wall it is
  const flat = (p, n) => Math.abs(n[1]) > .5 ? [p[0], -p[2]] : [p[0] * n[2] - p[2] * n[0], p[1]];
  const solid = (move = [0, 0, 0]) => { const pieces = new Map();
    const corner = (q, [p, n, far, own, tint, on], lay) => { const l = Math.hypot(...n) || 1, N = n.map(v => v / l), uv = own || (lay ? lay(...(on ? on : far === undefined ? flat(p, N) : [far, p[1]])) : []), key = [...p, ...N, ...uv, ...(tint || [])].map(v => Math.round(v * 2e4)).join(); let i = q.seen.get(key);
      if (i === undefined) { i = q.P.length / 3; q.seen.set(key, i); q.P.push(p[0] - move[0], p[1] - move[1], p[2] - move[2]); q.N.push(...N); q.U.push(...uv); if (tint) q.C.push(...tint); } return i; };
    return {
      tri([m, lay], a, b, c) { let q = pieces.get(m); if (!q) pieces.set(m, q = { P: [], N: [], U: [], C: [], I: [], seen: new Map() });
        const e = [0, 1, 2].map(k => b[0][k] - a[0][k]), f = [0, 1, 2].map(k => c[0][k] - a[0][k]), x = [e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]];
        if (Math.hypot(...x) < 1e-10) return;
        if ([0, 1, 2].reduce((s, k) => s + x[k] * (a[1][k] + b[1][k] + c[1][k]), 0) < 0) [b, c] = [c, b];
        for (const at of [a, b, c]) q.I.push(corner(q, at, lay)); },
      empty: () => !pieces.size,
      done(name) { const primitives = []; for (const [m, q] of pieces) if (q.I.length) { const P = Float32Array.from(q.P);
        primitives.push({ attributes: { POSITION: accessor(P, 'VEC3', bounds(P)), NORMAL: accessor(Float32Array.from(q.N), 'VEC3'), ...(q.U.length && { TEXCOORD_0: accessor(Float32Array.from(q.U), 'VEC2') }), ...(q.C.length && { COLOR_0: accessor(Float32Array.from(q.C), 'VEC3') }) }, indices: indices(q.I, P.length / 3), material: m }); }
        return primitives.length ? doc.meshes.push({ name, primitives }) - 1 : -1; } }; };
  const FULL = [[0, 0], [1, 0], [1, 1], [0, 1]];
  const panel = (to, m, { o, u, v, cut = FULL, bent }) => { const face = bent ? null : [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], len = Math.hypot(...u);
    const at = ([a, b]) => [o.map((x, i) => x + a * u[i] + b * v[i]), bent ? bent[0].map((n, i) => n + (bent[1][i] - n) * a) : face, ...(bent ? [bent[2] + a * len] : [])];
    for (let k = 2; k < cut.length; k++) to.tri(m, at(cut[0]), at(cut[k - 1]), at(cut[k])); };
  const shaped = (to, m, geo) => { if (m[2]) kit.layCloth(T, geo, undefined, m[2].grain); const { position: p, normal: n } = geo.attributes, on = m[2] && geo.attributes.uv, ix = geo.index?.array, at = k => { const i = ix ? ix[k] : k; return [[p.getX(i), p.getY(i), p.getZ(i)], [n.getX(i), n.getY(i), n.getZ(i)], undefined, undefined, undefined, on && [on.getX(i), on.getY(i)]]; };
    for (let k = 0; k < (ix ? ix.length : p.count); k += 3) to.tri(m, at(k), at(k + 1), at(k + 2)); };
  // with the picture and the colours that its corners have of their own. once: a leaf, which is there for both its sides and is stored for one
  const pictured = (to, m, { attributes: { position: p, normal: n, uv, color } }, once, tint) => { const c = tint && color, three = (a, i) => [a.getX(i), a.getY(i), a.getZ(i)], at = i => [three(p, i), three(n, i), undefined, [uv.getX(i) / m[2], 1 - uv.getY(i) / m[2]], c && three(c, i).map(v => Math.min(1, v * m[3]))];     // the format has no colour above 1
    for (let k = 0; k < p.count; k += 3) if (!once || k % 12 < 6) to.tri(m, at(k), at(k + 1), at(k + 2)); };
  // flat on the plan or at a slope: plane is a height in metres, or the height in mm at 0, 0 with the rise for each metre along x and z
  const sheet = (to, m, [outer, ...holes], plane, dir, bend) => { const round = p => { const { slope: [a, b], flat: [x, z] } = kit.build.round(bend, p.x, p.y); return [[-a * dir, dir, -b * dir], undefined, undefined, undefined, [x, -z]]; }; // a strip of a curved ceiling
    const [h, sx, sz] = Array.isArray(plane) ? [plane[0] / 1000, plane[1], plane[2]] : [plane, 0, 0], n = [-sx * dir, dir, -sz * dir];
    const ring = q => q.map(([x, z]) => new T.Vector2(x / 1000, z / 1000)), edge = ring(outer), cuts = holes.map(ring), faces = T.ShapeUtils.triangulateShape(edge, cuts), points = edge.concat(...cuts);
    for (const face of faces) to.tri(m, ...face.map(i => [[points[i].x, h + sx * points[i].x + sz * points[i].y, points[i].y], ...(bend ? round(points[i]) : [n])])); };
  // everything a built scene has, into the object that its group says. to: the group of a piece gives its object
  const pour = (scene, of, to) => { const boards = new Map(); for (const p of scene.panels) { const m = of(p.mat); if (!m[2]) panel(to(p), m, p); else if (boards.has(m)) boards.get(m).push(p); else boards.set(m, [p]); }
    for (const [m, list] of boards) shaped(to(list[0]), m, kit.panelShape(T, list)); for (const p of scene.parts) shaped(to(p), of(p.mat), p.geo);
    for (const p of scene.glass) shaped(to(p, 1), of('glass'), p.geo); for (const p of scene.lamps) panel(to(p), of('lamp'), p); };

  // ---------- models of the library: the same model is stored once, and stands wherever a piece of furniture has it
  const shapes = new Map(), meshes = new Map(), ready = {};
  const shapeOf = (geo, grain, cloth) => { const key = cloth ? 'cloth ' + cloth.scale : grain ? 'grain' : 'own'; let all = shapes.get(geo); if (!all) shapes.set(geo, all = {}); if (all[key]) return all[key];
    const base = all.base ||= (() => { const P = Float32Array.from(geo.attributes.position.array), N = Float32Array.from(geo.attributes.normal.array);
      for (let i = 0; i < N.length; i += 3) { const l = Math.hypot(N[i], N[i + 1], N[i + 2]); if (l) { N[i] /= l; N[i + 1] /= l; N[i + 2] /= l; } else N[i + 1] = 1; }
      return { attributes: { POSITION: accessor(P, 'VEC3', bounds(P)), NORMAL: accessor(N, 'VEC3') }, ...(geo.index && { indices: indices(geo.index.array, P.length / 3) }) }; })();
    const uv = geo.attributes.uv && Float32Array.from(geo.attributes.uv.array); if (uv && cloth) for (let i = 0; i < uv.length; i += 2) { uv[i] /= cloth.scale; uv[i + 1] = 1 - uv[i + 1] / cloth.scale; } else if (uv && grain) for (let i = 0; i < uv.length; i += 2) { uv[i] /= .9; uv[i + 1] = 1 - uv[i + 1] / 2.6; } // a sheet of veneer is 0.9 m by 2.6 m
    return all[key] = { ...base, attributes: { ...base.attributes, ...(uv && { TEXCOORD_0: accessor(uv, 'VEC2') }) } }; };
  const stand = (under, item, palette, title) => { const things = kit.buildThings(T, { items: [item], palette }, plan.models || {}, ready), groups = new Map(); if (!things.length) return;
    for (const t of things) { if (!groups.has(t.matrix)) groups.set(t.matrix, []); groups.get(t.matrix).push(t); }
    const one = groups.size === 1, top = one ? under() : node(under(), title());
    for (const [matrix, list] of groups) { const key = list.map(t => t.name + '|' + t.k + '|' + JSON.stringify([t.p.c, t.p.grain, t.p.cloth])).join();
      if (!meshes.has(key)) meshes.set(key, doc.meshes.push({ name: plain(list[0].name), primitives: list.map(t => { const s = shapeOf(t.geo, t.p.grain, t.p.cloth); return { ...s, material: skin(t.name, t.k, t.p, 'TEXCOORD_0' in s.attributes) }; }) }) - 1);
      node(top, one ? title() : plain(list[0].name), { mesh: meshes.get(key), matrix: matrix.toArray().map(v => +v.toFixed(6)) }); } };

  // ---------- the levels
  const O = plan.outside && kit.outside ? plan.outside : null;
  plan.floors.forEach((floor, level) => { const M = v => v / 1000, home = node(0, floor.title || 'Level ' + (level + 1), floor.y ? { translation: [0, M(floor.y), 0] } : {});
    const walls = solid(), glass = solid(), ground = solid(), ceiling = solid();
    // The scene as the tour builds it, and the same without furniture: the shell. The pieces between are the furniture that the scene draws itself
    const rails = kit.ownItems([], floor.doors, floor.doorH, floor.palette), own = (floor.items || []).map(item => kit.ownItems([item], [], 0, floor.palette));
    const built = items => kit.build(T, { ...floor, items: [...items, ...rails] }), shell = built([]), whole = built(own.flat()); if (O?.walls) { kit.outside.outerWalls(shell.panels, floor, O, level); whole.MATS.facade = whole.MATS.wall; } const of = surfaces(floor, whole.MATS);
    pour(shell, of, (p, clear) => p.g === 'ceil' ? ceiling : p.g === 'slab' ? ground : clear ? glass : walls);
    for (const part of floor.floor || []) sheet(ground, of('floor'), part, 0, 1);
    for (const part of floor.slab?.polys || []) sheet(ground, of('outside'), part, -.012, 1);
    for (const part of floor.slab?.over || []) sheet(ground, of('under'), part, -M(floor.slab.drop), -1);
    for (const { mat, polys, up } of kit.roomFloors(floor)) for (const part of polys) sheet(ground, of(mat), part, .002 + up, 1);
    for (const { h, polys } of [...(floor.floorLevels || []), ...(floor.treads || [])]) for (const part of polys) sheet(ground, of('floor'), part, M(h), 1);
    for (const part of floor.roof || []) sheet(ceiling, of('ceil'), part, M(floor.ceil), -1);
    for (const { polys, plane, bend } of floor.tops || []) for (const part of polys) sheet(ceiling, of('ceil'), part, plane, -1, bend);
    for (const { polys, plane } of floor.caps || []) for (const part of polys) sheet(ceiling, of('outside'), part, plane, 1);
    for (const [name, made] of [['Walls', walls], ['Glass', glass], ['Floor', ground], ['Ceiling', ceiling]]) { const mesh = made.done(name); if (mesh >= 0) node(home, name, { mesh }); }
    // Furniture. A model of the library stands where it is put. A piece that the scene draws is built once more with nothing else in the room, which
    // tells where its pieces are among all of them. A plant has its leaves by chance, and so have the books of a shelf: alone it is not the same, and
    // then all the furniture up to it is built, to count
    const LISTS = ['panels', 'parts', 'glass', 'lamps'], sizes = s => LISTS.map(l => s[l].length), print = p => p.mat + (p.geo ? [p.geo.attributes.position.count, ...p.geo.attributes.position.array.subarray(0, 9)] : [...p.o, ...p.u, ...p.v]).join();
    const alone = own.map(o => o.length ? built(o) : null), bare = sizes(shell), count = {}; let all = -1;
    const first = LISTS.map((l, j) => Math.min(...[whole, ...alone.filter(Boolean)].map(s => { let i = 0; while (i < bare[j] && i < s[l].length && print(s[l][i]) === print(shell[l][i])) i++; return i; })));
    let at = first; const under = () => all < 0 ? all = node(home, 'Furniture') : all;
    (floor.items || []).forEach((item, k) => { let name; const title = () => { if (!name) { const n = String(item.model || item.type || 'furniture').replace(/_/g, ' '); count[n] = (count[n] || 0) + 1; name = count[n] > 1 ? `${n} ${count[n]}` : n; } return name; };
      if (item.model || item.units) stand(under, item, floor.palette, title);
      if (!alone[k]) return;
      const n = sizes(alone[k]).map((v, j) => v - bare[j]), same = LISTS.every((l, j) => { for (let i = 0; i < n[j]; i++) if (!whole[l][at[j] + i] || print(whole[l][at[j] + i]) !== print(alone[k][l][first[j] + i])) return false; return true; });
      const end = same ? at.map((v, j) => v + n[j]) : sizes(built(own.slice(0, k + 1).flat())).map((v, j) => first[j] + v - bare[j]), move = [M(item.x), 0, M(item.d)], made = solid(move);
      pour(Object.fromEntries(LISTS.map((l, j) => [l, whole[l].slice(at[j], end[j])])), of, () => made); at = end;
      if (!made.empty()) node(under(), title(), { mesh: made.done(title()), translation: move }); }); });

  // ---------- what lies around the building: the roof, the garden, the pools, each an object that can be hidden. In the same colours as in the tour, with the photos
  // of the ground and of realistic plants, plan.ground, and a pattern on roof tiles, pool tiles, sand and concrete. Simple plants and fences are plain
  if (O) { const { parts, mats } = kit.outside.buildOutside(T, O, O.planting === 'realistic' && !!plan.ground), objects = new Map(), made = {}, home = node(0, 'Outside'); mats.outerwall.c = O.walls?.color || kit.build(T, { ...plan.floors[0], items: [] }).MATS.wall.c;
    const look = n => made[n] ||= (() => { const d = mats[n], photo = plan.ground?.[d.t], wide = { rooftile: 1.2, thatch: 1.6, pooltile: 1.2, sand: 2, concrete: 2 }[d.t], name = { plants: 'leaves', bark: 'bark', hedge: 'hedge' }[d.t] || n.replace(/^ground_([a-z]+).*/, '$1').replace(/^pool\d+$/, 'pool');
      // a photo says how much lighter or darker each spot is than the colour, times its gain. That goes into the colour of the corners or of the material, and what is more than 1 there into the picture
      if (photo) { const own = linear(d.c).map(v => v * (d.tint ? 1 : photo.gain)), more = Math.max(1, ...own);
        return [material({ name, pbrMetallicRoughness: { baseColorTexture: texture({ src: photo.map, ...(more > 1 && { gain: [more, more, more].map(v => +v.toFixed(4)) }) }), baseColorFactor: [...own.map(v => +(v / more).toFixed(5)), 1], roughnessFactor: d.r, metallicFactor: 0 },
          ...(photo.bumps && { normalTexture: texture({ src: photo.bumps }) }), ...(d.cut && { alphaMode: 'MASK', alphaCutoff: d.cut, doubleSided: true }) }), null, photo.size, d.tint ? photo.gain : 1]; }
      if (wide && plan.ground) return [material({ name, pbrMetallicRoughness: { baseColorTexture: texture({ pattern: d.t, color: '#' + new T.Color(d.c).getHexString(), ground: 1 }), baseColorFactor: [1, 1, 1, 1], roughnessFactor: d.r, metallicFactor: 0 } }), null, wide, 1];
      return [material({ name: n.replace(/^ground_([a-z]+).*/, '$1').replace(/^(outer)(wall)$/, '$1 $2'), pbrMetallicRoughness: { baseColorFactor: [...linear(d.c), d.clear || 1], roughnessFactor: d.r, metallicFactor: 0 }, ...(d.glow && { emissiveFactor: linear(d.c) }), ...(d.clear && { alphaMode: 'BLEND' }), ...((d.two || d.clear) && { doubleSided: true }) })]; })();
    for (const { name, mat, geo } of parts) { if (!objects.has(name)) objects.set(name, solid()); const as = look(mat); if (as[2]) pictured(objects.get(name), as, geo, mats[mat].cut, mats[mat].tint); else shaped(objects.get(name), as, geo); }
    for (const [name, made] of objects) { const mesh = made.done(name); if (mesh >= 0) node(home, name, { mesh }); } }

  const pack = (files = []) => { const out = { ...doc, bufferViews: doc.bufferViews.slice(), images: [] }, tail = []; let end = size;
    pictures.forEach((spec, i) => { const f = files[i]; if (!f) return out.images.push({ extras: spec.src ? {} : spec });
      const pad = -f.bytes.length & 3; tail.push(f.bytes); if (pad) tail.push(new Uint8Array(pad));
      out.images.push({ mimeType: f.mime, bufferView: out.bufferViews.push({ buffer: 0, byteOffset: end, byteLength: f.bytes.length }) - 1, ...(f.gain && { extras: { gain: f.gain } }) }); end += f.bytes.length + pad; });
    out.buffers = end ? [{ byteLength: end }] : []; for (const k in out) if (Array.isArray(out[k]) && !out[k].length) delete out[k];
    const text = new TextEncoder().encode(JSON.stringify(out)), gap = -text.length & 3, bytes = new Uint8Array(20 + text.length + gap + (end && 8 + end)), dv = new DataView(bytes.buffer);
    dv.setUint32(0, 0x46546c67, true); dv.setUint32(4, 2, true); dv.setUint32(8, bytes.length, true); dv.setUint32(12, text.length + gap, true); dv.setUint32(16, 0x4e4f534a, true);
    bytes.set(text, 20); bytes.fill(32, 20 + text.length, 20 + text.length + gap); let o = 20 + text.length + gap; if (!end) return bytes;
    dv.setUint32(o, end, true); dv.setUint32(o + 4, 0x4e4942, true); o += 8;
    for (const c of [...chunks, ...tail]) { bytes.set(c, o); o += c.length; }
    return bytes; };
  return { pictures, pack };
}
if (typeof module !== 'undefined') module.exports = tourGlb;
