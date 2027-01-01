// What shiny things reflect: the room they stand in. A small picture all around is taken inside a room when someone first walks into it, and kept.
// The shader looks it up where the reflected ray meets the walls, floor or ceiling of the room, so a window shows where it is.
// Everything outside that room keeps the plain studio of daylight.js, and so does a tour without calculated light, and virtual reality.
// Only the reflection changes: the light on matt surfaces comes from the light maps.

// The walls around a room, as [x, z, x, z] in the units of the plan. A room of several rectangles has none where two of them meet.
function roomWalls({ poly, rects }) {
  if (poly) return poly.map((p, i) => [...p, ...poly[(i + 1) % poly.length]]);
  const cuts = k => [...new Set(rects.flatMap(q => [q[k], q[k + 2]]))].sort((a, b) => a - b), xs = cuts(0), zs = cuts(1), out = [];
  const full = (i, j) => rects.some(q => q[0] <= xs[i] && q[2] >= xs[i + 1] && q[1] <= zs[j] && q[3] >= zs[j + 1]); // false past the last one too
  const along = (lines, steps, edge, put) => lines.forEach((at, i) => { let from = null; for (let j = 0; j < steps.length; j++) { const wall = j < steps.length - 1 && edge(i, j); if (wall && from === null) from = steps[j]; if (!wall && from !== null) { out.push(put(at, from, steps[j])); from = null; } } });
  along(xs, zs, (i, j) => full(i - 1, j) !== full(i, j), (x, a, b) => [x, a, x, b]);
  along(zs, xs, (j, i) => full(i, j - 1) !== full(i, j), (z, a, b) => [a, z, b, z]);
  return out;
}

function setupReflections({ T, rend, scene, baked, most = 8 }) {
  const SIZE = 256, WALLS = 16, SLOPES = 4, FADE = .2, kept = new Map();
  const uniforms = { roomMap: { value: null }, roomOn: { value: 0 }, roomEye: { value: new T.Vector3() }, roomLow: { value: new T.Vector3() }, roomHigh: { value: new T.Vector3() },
    roomWall: { value: Array.from({ length: WALLS }, () => new T.Vector4()) }, roomWallCount: { value: 0 }, roomSlope: { value: Array.from({ length: SLOPES }, () => new T.Vector3()) }, roomSlopeCount: { value: 0 } };
  let on = baked && !!rend.isWebGLRenderer, shown = null, job = null, again = false, taken = 0, last = 0, cube = null, look = null, maker = null;
  if (baked) { // ownRoom is always there: the shader asks it how much to dim a reflection
    const chunk = T.ShaderChunk.envmap_physical_pars_fragment, from = 'vec4 envMapColor = textureCubeUV( envMap, envMapRotation * reflectVec, roughness );';
    if (!chunk.includes(from)) on = false; // another three.js: the studio stays
    T.ShaderChunk.envmap_physical_pars_fragment = 'float ownRoom = 0.0;\n' + (!on ? chunk : `uniform sampler2D roomMap; uniform float roomOn; uniform vec3 roomEye; uniform vec3 roomLow; uniform vec3 roomHigh; uniform vec4 roomWall[ ${WALLS} ]; uniform int roomWallCount; uniform vec3 roomSlope[ ${SLOPES} ]; uniform int roomSlopeCount;
// how far a ray goes from here to the wall it meets, or -1 when here is not in the room
float toRoomWall( vec3 here, vec3 way ) {
	if ( any( lessThan( here, roomLow - 0.03 ) ) || any( greaterThan( here, roomHigh + 0.03 ) ) ) return -1.0;
	vec3 far = max( ( roomHigh - here ) / way, ( roomLow - here ) / way );
	float side = min( far.x, far.z ); bool within = false, on = false;
	for ( int i = 0; i < roomWallCount; i ++ ) {
		vec2 a = roomWall[ i ].xy - here.xz, e = roomWall[ i ].zw - roomWall[ i ].xy, b = a + e;
		if ( ( a.y > 0.0 ) != ( b.y > 0.0 ) && a.x - a.y * e.x / e.y > 0.0 ) within = ! within;
		if ( length( a + e * clamp( - dot( a, e ) / dot( e, e ), 0.0, 1.0 ) ) < 0.03 ) on = true; // on the wall itself
		float across = way.x * e.y - way.z * e.x;
		if ( abs( across ) > 1e-6 ) { float t = ( a.x * e.y - a.y * e.x ) / across, s = ( a.x * way.z - a.y * way.x ) / across; if ( t > 0.04 && s >= 0.0 && s <= 1.0 ) side = min( side, t ); }
	}
	for ( int i = 0; i < roomSlopeCount; i ++ ) { // a ceiling under the roof: its height is x + y * east + z * south
		vec3 q = roomSlope[ i ]; float up = way.y - q.y * way.x - q.z * way.z;
		if ( up > 1e-5 ) far.y = min( far.y, max( 0.0, ( q.x + q.y * here.x + q.z * here.z - here.y ) / up ) );
	}
	if ( roomWallCount > 0 && ! within && ! on ) return -1.0;
	return max( 0.0, min( side, far.y ) );
}
` + chunk.replace(from, `if ( roomOn > 0.0 ) {
				vec3 here = cameraPosition - inverseTransformDirection( normalize( vViewPosition ), viewMatrix ) * length( vViewPosition );
				float far = toRoomWall( here, reflectVec );
				if ( far >= 0.0 ) {
					vec3 own = textureCubeUV( roomMap, here + reflectVec * far - roomEye, roughness ).rgb;
					ownRoom = roomOn;
					return roomOn > 0.99 ? own : mix( textureCubeUV( envMap, envMapRotation * reflectVec, roughness ).rgb * envMapIntensity, own, roomOn );
				}
			}
			` + from));
  }
  const rest = () => { uniforms.roomOn.value = 0; shown = job = null; };
  const tools = () => { if (!cube) { cube = new T.WebGLCubeRenderTarget(SIZE, { type: T.HalfFloatType }); look = new T.CubeCamera(.05, 60, cube); maker = new T.PMREMGenerator(rend); } };
  // One of the six sides of the picture. All six at once would stop a slow phone for a second
  const side = (eye, i, hide) => {
    const share = uniforms.roomOn.value, old = rend.getRenderTarget(), face = rend.getActiveCubeFace(); hide(); uniforms.roomOn.value = 0;
    if (look.coordinateSystem !== rend.coordinateSystem) { look.coordinateSystem = rend.coordinateSystem; look.updateCoordinateSystem(); }
    look.position.copy(eye); look.updateMatrixWorld(true); rend.setRenderTarget(cube, i); rend.render(scene, look.children[i]); rend.setRenderTarget(old, face); uniforms.roomOn.value = share;
  };
  // The colours of a picture that is not the screen need shaders of their own. They are made while the tour loads, with those for the screen, and one picture is taken from eye and thrown away,
  // so that walking in does not wait for any of it
  const warm = async (eye, hide = () => {}, within = job => job(), pause = () => {}) => { // within: what each step is done in
    if (!on) return; tools(); const old = rend.getRenderTarget(), made = []; within(() => { try { for (const to of [cube, old]) { rend.setRenderTarget(to); made.push(rend.compileAsync(scene, look.children[0])); } } finally { rend.setRenderTarget(old); } });
    const soon = (p, ms) => Promise.race([p, new Promise(r => setTimeout(r, ms))]); await soon(Promise.all(made), 4000);
    for (let i = 0; eye && i < 6; i++) { await pause(); within(() => side(eye, i, hide)); await soon(new Promise(requestAnimationFrame), 60); } // a page in the background gets no frames
    if (eye) maker.fromCubemap(cube.texture).dispose();
  };
  const put = room => {
    const had = kept.get(room.id); kept.delete(room.id); kept.set(room.id, had); // the last one is the newest
    while (kept.size > most) { const [id, old] = kept.entries().next().value; old.dispose(); kept.delete(id); }
    uniforms.roomMap.value = had.texture; uniforms.roomEye.value.copy(room.eye); uniforms.roomLow.value.copy(room.low); uniforms.roomHigh.value.copy(room.high);
    const walls = room.walls.length > 4 && room.walls.length <= WALLS ? room.walls : []; uniforms.roomWallCount.value = walls.length; walls.forEach((w, i) => uniforms.roomWall.value[i].set(...w));
    const slopes = room.slopes.length <= SLOPES ? room.slopes : []; uniforms.roomSlopeCount.value = slopes.length; slopes.forEach((q, i) => uniforms.roomSlope.value[i].set(...q));
    shown = room.id;
  };
  // Something in the building changed, such as a door: every picture is out of date. The one being shown stays until its room has a new one
  const refresh = () => { for (const [id, k] of kept) if (id !== shown) { k.dispose(); kept.delete(id); } job = null; again = !!shown; };
  // Before each picture. room: { id, low, high, eye, walls, slopes } in metres; null keeps the last room, as in a doorway. hide: puts away what no reflection should show.
  // A room is taken in seven steps, one with each picture. Going from one room into another fades over the studio. Says whether there is more to do
  const draw = (inside, room, hide) => {
    const now = performance.now(), dt = Math.min(.05, (now - last) / 1000); last = now;
    if (!on || !inside) { rest(); return false; }
    if (room && job?.room.id !== room.id) job = !kept.has(room.id) || again && room.id === shown ? { room, step: 0 } : null;
    if (job) {
      tools(); if (job.step < 6) side(job.room.eye, job.step++, hide);
      else { const id = job.room.id, old = kept.get(id); kept.set(id, maker.fromCubemap(cube.texture)); if (id === shown) { put(job.room); again = false; } old?.dispose(); job = null; taken++; }
    }
    const there = room && kept.has(room.id);
    if (!shown) { if (there) { put(room); uniforms.roomOn.value = .001; } return !!there || !!job; }
    const other = there && room.id !== shown;
    let k = uniforms.roomOn.value + (other ? -dt : dt) / FADE;
    if (other && k <= 0) { const was = shown; put(room); if (again) { kept.get(was)?.dispose(); kept.delete(was); again = false; } k = .001; }
    uniforms.roomOn.value = Math.max(.001, Math.min(1, k)); return uniforms.roomOn.value < 1 || !!job;
  };
  // At once, for a single picture
  const settle = (room, hide) => { if (!on || !room) return; if (!kept.has(room.id) || again) { tools(); for (let i = 0; i < 6; i++) side(room.eye, i, hide); kept.get(room.id)?.dispose(); kept.set(room.id, maker.fromCubemap(cube.texture)); taken++; } job = null; again = false; put(room); uniforms.roomOn.value = 1; };
  // after the graphics card was lost, everything it held is made again
  const lost = () => { kept.clear(); cube = look = maker = null; rest(); };
  return { draw, settle, rest, refresh, lost, warm, tell: s => Object.assign(s.uniforms, uniforms), state: () => ({ on, room: shown, kept: [...kept.keys()], taken, busy: !!job, share: uniforms.roomOn.value, walls: uniforms.roomWallCount.value, slopes: uniforms.roomSlope.value.slice(0, uniforms.roomSlopeCount.value).map(q => q.toArray()), eye: uniforms.roomEye.value.toArray(), high: uniforms.roomHigh.value.y }) };
}
