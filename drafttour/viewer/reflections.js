// What shiny things reflect: the room they stand in. A small picture all around is taken from the middle of a room when someone first walks into it,
// and kept. The shader looks it up where the reflected ray meets the walls, floor or ceiling of the room, so a window shows where it is.
// Outside that room, and in tours without calculated light, everything keeps the plain studio of daylight.js.
// Only the reflection changes: the light on matt surfaces comes from the light maps.
function setupReflections({ T, rend, scene, baked, on }) {
  const SIZE = 256, kept = new Map(), uniforms = { roomMap: { value: null }, roomOn: { value: 0 }, roomEye: { value: new T.Vector3() }, roomLow: { value: new T.Vector3() }, roomHigh: { value: new T.Vector3() } };
  on = on && baked && !!rend.isWebGLRenderer;
  if (baked) { // ownRoom is always there: the shader asks it whether to dim the studio
    const chunk = T.ShaderChunk.envmap_physical_pars_fragment, from = 'vec4 envMapColor = textureCubeUV( envMap, envMapRotation * reflectVec, roughness );';
    if (!chunk.includes(from)) on = false; // another three.js: the studio stays
    if (!on) T.ShaderChunk.envmap_physical_pars_fragment = 'float ownRoom = 0.0;\n' + chunk;
    else T.ShaderChunk.envmap_physical_pars_fragment = `uniform sampler2D roomMap; uniform float roomOn; uniform vec3 roomEye; uniform vec3 roomLow; uniform vec3 roomHigh; float ownRoom = 0.0;
` + chunk.replace(from, `if ( roomOn > 0.5 ) {
				vec3 here = cameraPosition - inverseTransformDirection( normalize( vViewPosition ), viewMatrix ) * length( vViewPosition );
				if ( all( greaterThan( here, roomLow - 0.03 ) ) && all( lessThan( here, roomHigh + 0.03 ) ) ) {
					vec3 far = max( ( roomHigh - here ) / reflectVec, ( roomLow - here ) / reflectVec );
					ownRoom = 1.0;
					return textureCubeUV( roomMap, here + reflectVec * max( 0.0, min( min( far.x, far.y ), far.z ) ) - roomEye, roughness ).rgb;
				}
			}
			` + from);
  }
  const forget = () => { for (const k of kept.values()) k.dispose(); kept.clear(); uniforms.roomOn.value = 0; };
  const take = (eye, rest) => { // the room as it stands, with its light, seen from eye
    const cube = new T.WebGLCubeRenderTarget(SIZE, { type: T.HalfFloatType }), look = new T.CubeCamera(.05, 60, cube), maker = new T.PMREMGenerator(rend);
    rest(); uniforms.roomOn.value = 0; look.position.copy(eye); scene.add(look); look.updateMatrixWorld(true); look.update(rend, scene); scene.remove(look);
    const made = maker.fromCubemap(cube.texture); maker.dispose(); cube.dispose(); return made;
  };
  // Before each picture. room: { id, low, high, eye } in metres, or null. rest: puts away what no reflection should show
  const draw = (room, rest) => {
    if (!on || !room) { uniforms.roomOn.value = 0; return; }
    if (!kept.has(room.id)) kept.set(room.id, take(room.eye, rest));
    uniforms.roomMap.value = kept.get(room.id).texture; uniforms.roomEye.value.copy(room.eye); uniforms.roomLow.value.copy(room.low); uniforms.roomHigh.value.copy(room.high); uniforms.roomOn.value = 1;
  };
  return { draw, forget, tell: s => Object.assign(s.uniforms, uniforms), count: () => kept.size };
}
