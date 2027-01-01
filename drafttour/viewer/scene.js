// The building and its furniture as plain geometry. Used twice: by the web tour (app.js) and by the light bake
// (bake/export.js, run in Node), so both must get exactly the same result. No page or renderer code in here.
// PLAN is in mm (x right, d down). The scene is in metres: x, y up, z = d.
//   panel  flat faces with their own patch in the light map (walls, tops, doors, cabinets)
//   part   small or round pieces, lit per corner
//   lamp   glowing faces, lights the light sources used by the bake
// A panel with cut shows only that part of it: the corners as [along u, along v] from 0 to 1.
/*parametric*/
// Local bounds in millimetres. Front is +z. The editor projects these same
// boards for its preview, without allocating a WebGL context per change.
function furnitureBoards({type,w,l,height:h,material='oak',parametric:p}){
  const boards=[], t=p.panel, x=w/2, z=l/2;
  const add=(a,b,c,d,e,f,mat=material)=>boards.push({mat,a,b,c,d,e,f});
  function legs(high,side,inset){
    if(!high)return;
    for(const v of [-z+inset,z-inset-side])for(const u of [-x+inset,x-inset-side])
      add(u,u+side,0,high,v,v+side,type==='table'?material:'black');
  }
  if(type==='table'){
    legs(h-t,p.leg,p.inset);
    add(-x,x,h-t,h,-z,z);
    return boards;
  }
  /*robe*/if(type==='cupboard'){
    // A wardrobe: a closed body on a plinth that stands back, and a door in each column.
    // A dark board behind the doors shows as the line between them. The long handles sit where two doors meet.
    const g=p.feet, cw=w/p.columns, back=z-26-t, y0=Math.min(Math.max(g+60,850),h-460);
    if(g)add(-x+30,x-30,0,g,-z+20,back-40,'black');
    add(-x,x,g,h,-z,back);
    add(-x+4,x-4,g+4,h-4,back,back+1,'black');
    for(let col=0;col<p.columns;col++){
      const u=-x+col*cw, hx=col%2?u+34:u+cw-34;
      add(u+1.5,u+cw-1.5,g+2,h-2,back+2,z-24);
      add(hx-7,hx+7,y0,y0+400,z-24,z,'black');
    }
    return boards;
  }
  /*endRobe*/
  legs(p.feet,36,24);
  const cw=(w-t)/p.columns, ch=(h-p.feet-t)/p.rows;
  // Full-width shelves with short vertical webs between them. Doors fill
  // the lower cells first. Each drawer insert has two recessed pulls.
  for(let r=0;r<p.rows;r++){
    const y=p.feet+r*ch;
    add(-x,x,y,y+t,-z,z);
    for(let col=0;col<=p.columns;col++){
      const u=-x+col*cw;
      add(u,u+t,y+t,y+ch,-z,z);
      const n=r*p.columns+col;
      if(col===p.columns||n>=p.doors+p.drawers)continue;
      const count=n<p.doors?1:2, step=(ch-t)/count;
      for(let j=0;j<count;j++){
        const bottom=y+t+j*step, top=bottom+step;
        const mid=count===1?u+cw-22:u+(cw+t)/2;
        add(u+t+2,u+cw-2,bottom+2,top-2,z-t-6,z-6);
        add(mid-12,mid+12,top-21,top-13,z-6,z,'black');
      }
    }
  }
  add(-x,x,h-t,h,-z,z);
  return boards;
}
/*round*/// A cabinet with round ends, as shells that stand on their outline: path holds straight pieces [x, z, normal x, normal z, and the same of
// the other end] in mm, from the back of the left side around the front to the back of the right side. cap: a flat face at its top, its bottom or both.
function sideboardShells({w,l,height:h,parametric:p}){
  const x=w/2, z=l/2, turns=12, gap=3, band=p.strip==='none'?0:18, y1=h-p.top, y0=y1-band;
  const outline=(i,from=-Infinity,to=Infinity)=>{ // i: how far it stands back at the front and the sides
    const r=Math.max(0,p.radius-i), a=x-i, b=z-i, out=[], put=(...q)=>out.push(q);
    const arc=(side)=>{for(let k=0;k<turns&&r;k++){
      const at=t=>{const q=(side<0?t:turns-t)/turns*Math.PI/2, n=[side*Math.cos(q),Math.sin(q)];return [side*(a-r)+n[0]*r,b-r+n[1]*r,...n];};
      put(...at(k),...at(k+1));
    }};
    if(from<-a){put(-a,-z,-1,0,-a,b-r,-1,0);arc(-1);}
    const u=Math.max(from,-a+r), v=Math.min(to,a-r);
    if(v>u)put(u,b,0,1,v,b,0,1);
    if(to>a){arc(1);put(a,b-r,1,0,a,-z,1,0);}
    return out;
  };
  const shells=[], add=(mat,path,c,d,cap='')=>shells.push({mat,path,c,d,cap});
  add('black',outline(12),2,y0);                             // shows as the line between two fronts
  for(let k=0;k<p.fronts;k++)add('body',outline(6,k?-x+k*w/p.fronts+gap/2:undefined,k<p.fronts-1?-x+(k+1)*w/p.fronts-gap/2:undefined),0,y0);
  add('body',outline(6),0,y0,'only');
  if(band)add(p.strip,outline(9),y0,y1);
  add('top',outline(0),y1,h,'both');
  return shells;
}
/*endRound*//*endParametric*/
function buildScene(T, PLAN) {
const M = v => v / 1000, CEIL = M(PLAN.ceil), DH = M(PLAN.doorH), PI = Math.PI;
const MATS = { // c colour, t texture, r roughness, m metalness
  wall: { c: '#e9e2d6', t: 'plaster' }, col: { c: '#ddd5c8', t: 'plaster' }, ceil: { c: '#e9e4db', t: 'plaster' }, stone: { c: '#d3cabd', t: 'plaster', r: .35 },
  oak: { c: '#c2a37d', t: 'wood', r: .55 }, oakD: { c: '#a5835c', t: 'wood', r: .6 }, door: { c: '#bd9d78', t: 'wood', r: .55 }, box: { c: '#b5936c', t: 'wood' }, oakP: { c: '#a98a63', r: .6 },
  char: { c: '#3b3a38', r: .6 }, /*locker*/locker: { c: '#e4d6b0', r: .5 }, /*endLocker*/shelf: { c: '#4a4038', r: .7 }, clad: { c: '#8c8a86', r: .7 }, black: { c: '#1d1d1e', r: .5 }, /*frame*/frame: { c: '#1d1d1e', r: .38, m: .25 }, /*endFrame*/silver: { c: '#c9cacb', r: .35, m: .6 }, steel: { c: '#8a8c8e', r: .35, m: .6 },
  mesh: { c: '#55585b' }, fabric: { c: '#8d8880' }, linen: { c: '#e6dfd3' }, leather: { c: '#9a6a43', r: .55 }, white: { c: '#f3f1ec', r: .3 }, paper: { c: '#efe9dd' }, screen: { c: '#101214', r: .18 }, mirror: { c: '#c8d0d2', r: .05, m: 1 },
  leaf: { c: '#5f7f4a', two: 1 }, leaf2: { c: '#7d9a5e', two: 1 }, pot: { c: '#b9b1a5' }, rug: { c: '#b8ab98', t: 'weave' }, /*timber*/rail: { c: '#8a4b32', t: 'wood', r: .5 }, /*endTimber*/floor: { c: '#c5a984' }, tile: { c: '#bdbab4' }/*bath*/, china: { c: '#f5f4f0', r: .1 }, brass: { c: '#c3a063', r: .28, m: .7 }, amber: { c: '#5a3216', r: .15 }, lamp: { c: '#fff1da' }/*endBath*/ };
for (const k in PLAN.palette) MATS[k].c = PLAN.palette[k];
/*frame*/const FRAME = PLAN.palette && PLAN.palette.frame && 'frame'; // palette colour frame: the frames of glass partitions and of doors in glass, door handles and the rails of sliding doors
/*endFrame*/let seed = 11; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
let cur = 'base', mx = new T.Matrix4();
const panels = [], parts = [], lamps = [], glass = [], lights = [], /*led*/halos = [], /*endLed*//*bath*/mirrors = [], /*endBath*/v3 = (x, y, z) => new T.Vector3(x, y, z);

/*whole*/// Low walls in the tour lowers the building only: walls, partitions, columns, doors, lifts and the finishes on walls. What is made between
// marks() and whole() keeps its height: the frame and glass of a window and the cloth at it, stairs, the guard along an edge, and everything that furnishes
const marks = () => [panels, parts, glass, lamps].map(l => l.length), whole = from => [panels, parts, glass, lamps].forEach((l, k) => { for (let i = from[k]; i < l.length; i++) l[i].whole = 1; });
let since;
/*endWhole*/const at = (x, y, z, r, f) => { const old = mx; mx = old.clone().multiply(new T.Matrix4().makeRotationY(r).setPosition(x, y, z)); f(); mx = old; };
const quad = (mat, o, u, v, list = panels) => { const a = v3(...o).applyMatrix4(mx), d = w => v3(...w).transformDirection(mx).multiplyScalar(Math.hypot(...w)); list.push({ g: cur, mat, o: a.toArray(), u: d(u).toArray(), v: d(v).toArray() }); };
// box of panels: x0..x1, y0..y1, z0..z1. skip lists faces that are never seen: t b n s e w
const pan = (mat, x0, x1, y0, y1, z0, z1, skip = '') => { const w = x1 - x0, h = y1 - y0, l = z1 - z0, y = f => !skip.includes(f);
  if (y('t')) quad(mat, [x0, y1, z1], [w, 0, 0], [0, 0, -l]); if (y('b') && y0 > .02) quad(mat, [x0, y0, z0], [w, 0, 0], [0, 0, l]);
  if (y('s')) quad(mat, [x0, y0, z1], [w, 0, 0], [0, h, 0]); if (y('n')) quad(mat, [x1, y0, z0], [-w, 0, 0], [0, h, 0]);
  if (y('e')) quad(mat, [x1, y0, z1], [0, 0, -l], [0, h, 0]); if (y('w')) quad(mat, [x0, y0, z0], [0, 0, l], [0, h, 0]); };
const part = (mat, g) => { g = g.index ? g.toNonIndexed() : g; g.applyMatrix4(mx); parts.push({ g: cur, mat, geo: g/*tint*/, ...(mat.startsWith('tint ') && { free: 1 })/*endTint*/ }); };
const box = (mat, x, y, z, w, h, l, o = {}) => { let g = o.cyl ? new T.CylinderGeometry(w / 2, (o.b ?? w) / 2, h, o.seg || 14) : o.r ? rounded(w, h, l, o.r) : new T.BoxGeometry(w, h, l);
  if (o.sz) g.scale(1, 1, o.sz); if (o.rx) g.rotateX(o.rx); if (o.rz) g.rotateZ(o.rz); if (o.ry) g.rotateY(o.ry); g.translate(x, y, z); part(mat, g); };
const bar = (mat, x0, x1, y0, y1, z0, z1) => box(mat, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, x1 - x0, y1 - y0, z1 - z0);
const pane = (x0, x1, y0, y1, z0, z1) => { const g = new T.BoxGeometry(x1 - x0, y1 - y0, z1 - z0); g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2); g.applyMatrix4(mx); glass.push({ g: cur, geo: g.toNonIndexed() }); };
const rounded = (w, h, l, r) => { r = Math.min(r, w / 2, h / 2, l / 2); const n = 5, g = new T.BoxGeometry(1, 1, 1, n, n, n).toNonIndexed(), p = g.attributes.position, q = g.attributes.normal, c = v3(), hx = [w / 2 - r, h / 2 - r, l / 2 - r];
  for (let i = 0; i < p.count; i++) { c.fromBufferAttribute(p, i); const s = [c.x, c.y, c.z].map(Math.sign), k = [c.x, c.y, c.z].map((a, j) => a - s[j] * .1), len = Math.hypot(...k), e = k.map(a => a / len); p.setXYZ(i, hx[0] * s[0] + e[0] * r, hx[1] * s[1] + e[1] * r, hx[2] * s[2] + e[2] * r); q.setXYZ(i, ...e); } return g; };
const glow = (x0, x1, y, z0, z1, c = 'w') => quad(c, [x0, y, z0], [x1 - x0, 0, 0], [0, 0, z1 - z0], lamps); // faces down
// area light: centre, length along x and width along z, power in watts, direction, colour
/*cone*/// a lamp that throws a cone: how wide it is where the light is half as strong as in its middle, in degrees. The light fades to nothing at the angle that cone() gives, all around, in radians
const CONES = { narrow: 24, medium: 40, wide: 60 }, cone = deg => { const a = deg * PI / 360; return 2 * Math.atan(Math.sin(a) / (Math.cos(a) - .5)); };
/*endCone*/const WARM = [1, .85, .68], light = (x, y, z, w, l, e, dir = [0, -1, 0], c = WARM/*cone*/, beam/*endCone*/) => { const d = a => v3(...a).transformDirection(mx).toArray(), long = w >= l ? [1, 0, 0] : [0, 0, 1]; lights.push({ g: cur, p: v3(x, y, z).applyMatrix4(mx).toArray(), w: Math.max(w, l), l: Math.min(w, l), e, dir: d(dir), ax: d(long), c/*cone*/, ...(CONES[beam] ? { spread: cone(CONES[beam]) } : {})/*endCone*/ }); };
/*lightFile*/// a lamp with the light its maker measured: a light downwards, one upwards, or both. c0: the direction that the angles around it start from, local to what is drawn or, without one, to the right on the plan
const measured = (name, turn, [x, y, z], [w, l], halves, c0, c) => { const q = PLAN.lightFiles?.[name]; if (!q) return; const b = c0 ? v3(...c0).transformDirection(mx) : v3(1, 0, 0), t = (turn || 0) * PI / 180, a = q.cone * PI / 360;
  for (const [half, dy, by] of [['down', -1, 0], ['up', 1, .02]]) if (halves.includes(half) && q[half] > .01 * (q.down + q.up)) { light(x, y + by, z, w, l, 14 * q[half] / 800, [0, dy, 0], c);
    Object.assign(lights[lights.length - 1], { file: name, up: dy > 0 ? 1 : 0, c0: [b.x * Math.cos(t) - b.z * Math.sin(t), b.x * Math.sin(t) + b.z * Math.cos(t)], ...(half === 'down' && q.cone < 100 ? { live: 2 * Math.atan(Math.sin(a) / (Math.cos(a) - .5)) } : {}) }); } };
/*endLightFile*/// run f where something at an angle stands: pose is [x, d, degrees clockwise on the plan]
const posed = (pose, f) => pose ? at(M(pose[0]), 0, M(pose[1]), -pose[2] * PI / 180, f) : f();
/*round*//*cloth*/
// A shell in wood or stone, in small pieces, because the light is kept at their corners. along: where each point lies on the finish, in metres. It is wrapped around
// the outline as veneer is, so the grain runs on over all the fronts and around both ends
const clothShell = (mat, path, y0, y1, cap) => { const P = [], N = [], A = [], put = (x, y, z, n, u, v) => { P.push(x, y, z); N.push(...n); A.push(u, v); }, step = .15;
  const Q = path.map(q => [M(q[0]), M(q[1]), q[2], q[3], M(q[4]), M(q[5]), q[6], q[7]]), long = Q.map(q => Math.hypot(q[4] - q[0], q[5] - q[1])), front = Q.findIndex(q => q[3] === 1 && q[7] === 1), from = []; // from: how far along the outline each piece starts. Along the front that is x
  from[front] = Q[front][0]; for (let k = front + 1; k < Q.length; k++) from[k] = from[k - 1] + long[k - 1]; for (let k = front - 1; k >= 0; k--) from[k] = from[k + 1] - long[k];
  const grid = (w, h, f) => { const a = Math.max(1, Math.ceil(w / step)), b = Math.max(1, Math.ceil(h / step)); for (let i = 0; i < a; i++) for (let j = 0; j < b; j++) for (const [p, q] of [[i, j], [i + 1, j], [i + 1, j + 1], [i, j], [i + 1, j + 1], [i, j + 1]]) f(p / a, q / b); };
  if (cap !== 'only') { Q.forEach(([a, b, nx, nz, e, f, mx, mz], k) => grid(long[k], y1 - y0, (s, t) => put(a + (e - a) * s, y0 + (y1 - y0) * t, b + (f - b) * s, [nx + (mx - nx) * s, 0, nz + (mz - nz) * s], from[k] + long[k] * s, y0 + (y1 - y0) * t)));
    const [a, b] = Q[0], e = Q.at(-1)[4]; if (Q[0][2] === -1 && Q.at(-1)[6] === 1) grid(e - a, y1 - y0, (s, t) => put(e + (a - e) * s, y0 + (y1 - y0) * t, b, [0, 0, -1], -(e + (a - e) * s), y0 + (y1 - y0) * t)); }
  if (cap) { const turned = Q.filter(q => q[2] !== q[6] || q[3] !== q[7]), x = -Q[0][0], z0 = Q[0][1], z1 = Math.max(...Q.map(q => q[5])), R = turned.length ? z1 - Q[0][5] : 0, rings = 4;
    for (const [y, up] of [[y1, 1], [y0, -1]]) { if (y < .02) continue; const at = (u, z) => put(u, y, z, [0, up, 0], u, -up * z);
      for (const [u, v, w] of [[-x + R, x - R, z1], ...(R ? [[-x, -x + R, z1 - R], [x - R, x, z1 - R]] : [])]) grid(v - u, w - z0, (s, t) => at(u + (v - u) * s, up > 0 ? w - (w - z0) * t : z0 + (w - z0) * t));
      for (const [a, b, , , e, f] of turned) { const cx = Math.sign(a + e) * (x - R), cz = z1 - R, on = (q, s, k) => [cx + (q - cx) * k / rings, cz + (s - cz) * k / rings];
        for (let k = 0; k < rings; k++) { const A = on(a, b, k), B = on(a, b, k + 1), C = on(e, f, k + 1), D = on(e, f, k); for (const q of up > 0 ? [A, B, C, ...(k ? [A, C, D] : [])] : [A, C, B, ...(k ? [A, D, C] : [])]) at(...q); } } } }
  const g = new T.BufferGeometry(); for (const [k, v, n] of [['position', P, 3], ['normal', N, 3], ['along', A, 2]]) g.setAttribute(k, new T.Float32BufferAttribute(v, n)); part(mat, g); };
/*endCloth*/const sideboard = o => { const lift = M(o.above_floor || 0), p = o.parametric, L = M(o.l), hex = (c, r) => { const n = 'c' + c.slice(1) + (r < .3 ? 's' : ''); MATS[n] ||= { c, r }; return n; }, mats = { body: hex(p.color, .45), top: hex(p.top_color, .22) };
  for (const { mat: m, path, c, d, cap } of sideboardShells(o)) { /*cloth*/const made = o.cloth?.[m]; if (made) { MATS[m] ||= { c: made.color, r: .45 }; clothShell(m, path, lift + M(c), lift + M(d), cap); continue; } /*endCloth*/const mat = mats[m] || m, P = [], N = [], y0 = lift + M(c), y1 = lift + M(d), H = y1 - y0, put = (x, y, z, n) => { P.push(M(x), y, M(z)); N.push(...n); };
    const four = (a, u, v, na, nb) => { const e = a.map((q, k) => q + u[k]), f = e.map((q, k) => q + v[k]), g = a.map((q, k) => q + v[k]); for (const [q, n] of [[a, na], [e, nb], [f, nb], [a, na], [f, nb], [g, na]]) put(...q, n); };
    // flat pieces are panels, which take their light at many points. The round corners are parts, in rows of small pieces for the same reason
    if (cap !== 'only') { const rows = H > .1 ? 4 : 1;
      for (const [a, b, nx, nz, e, f, mx, mz] of path) { if (nx === mx && nz === mz) quad(mat, [M(a), y0, M(b)], [M(e - a), 0, M(f - b)], [0, H, 0]);
        else for (let k = 0; k < rows; k++) four([a, y0 + H * k / rows, b], [e - a, 0, f - b], [0, H / rows, 0], [nx, 0, nz], [mx, 0, mz]); }
      const [a, b] = path[0], e = path.at(-1)[4]; if (path[0][2] === -1 && path.at(-1)[6] === 1) quad(mat, [M(e), y0, M(b)], [M(a - e), 0, 0], [0, H, 0]); } // its back, when it goes all the way around
    if (cap) { const turned = path.filter(q => q[2] !== q[6] || q[3] !== q[7]), x = -path[0][0], z0 = path[0][1];
      const z1 = Math.max(...path.map(q => q[5])), R = turned.length ? z1 - path[0][5] : 0, rings = 4;
      for (const [y, up] of [[y1, 1], [y0, -1]]) { if (y < .02) continue;
        const flat = (u, v, s, w) => quad(mat, up > 0 ? [M(u), y, M(w)] : [M(u), y, M(s)], [M(v - u), 0, 0], [0, 0, up * M(s - w)]);
        flat(-x + R, x - R, z0, z1); if (R) { flat(-x, -x + R, z0, z1 - R); flat(x - R, x, z0, z1 - R); }
        for (const [a, b, , , e, f] of turned) { const cx = Math.sign(a + e) * (x - R), cz = z1 - R, on = (q, s, k) => [cx + (q - cx) * k / rings, y, cz + (s - cz) * k / rings];
          for (let k = 0; k < rings; k++) { const A = on(a, b, k), B = on(a, b, k + 1), C = on(e, f, k + 1), D = on(e, f, k), n = [0, up, 0]; for (const q of up > 0 ? [A, B, C, ...(k ? [A, C, D] : [])] : [A, C, B, ...(k ? [A, D, C] : [])]) put(...q, n); } } } }
    if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(mat, g); } }
  if (p.light) { const w = M(o.w) - 2 * Math.max(.06, M(p.radius) * .6), y = lift - .003; glow(-w / 2, w / 2, y, L / 2 - .09, L / 2 - .075); light(0, y - .006, L / 2 - .082, w, .015, 5 * w); } }; // a strip of light below it, near the front
/*endRound*/const four = (f) => { for (const a of [-1, 1]) for (const b of [-1, 1]) f(a, b); };

// ---------- walls: full-height faces, then the solid bits above and below each opening
/*curve*/// curved walls: straight pieces that are shaded as round. bowOf: the curve that the piece from a to b belongs to (mm), as curves.py finds it, with which face it is
const bowOf = (a, b) => { for (const w of PLAN.curves || []) { const near = [a, b].map(p => Math.hypot(p[0] - w.c[0], p[1] - w.c[1]) - w.r), size = Math.hypot(b[0] - a[0], b[1] - a[1]), x = (a[0] + b[0]) / 2 - w.c[0], y = (a[1] + b[1]) / 2 - w.c[1], far = Math.hypot(x, y), step = PI / 36;
  if (near.some(v => Math.abs(Math.abs(v) - w.t / 2) > 8 + w.r * .004) || near[0] * near[1] < 0 || size < .5 || size > (w.r + w.t) * step * 1.2 || Math.abs(x * (b[0] - a[0]) + y * (b[1] - a[1])) > .06 * size * far || (x * w.out[0] + y * w.out[1]) / far < Math.cos(w.half + step)) continue;
  const side = near[0] > 0 ? 1 : -1, n = p => { const l = Math.hypot(p[0] - w.c[0], p[1] - w.c[1]) || 1; return [side * (p[0] - w.c[0]) / l, 0, side * (p[1] - w.c[1]) / l]; }, turn = Math.atan2(w.out[1], w.out[0]), round = p => { const t = Math.atan2(p[1] - w.c[1], p[0] - w.c[0]) - turn; return M(w.r) * Math.atan2(Math.sin(t), Math.cos(t)); };
  return { w, side, n, s: round(a), way: Math.sign(round(b) - round(a)) }; } };
// a panel on it: its normals at both ends, and how far along the curve it starts, so that a pattern runs on
const bowed = (bow, a, b) => { panels.at(-1).bent = [bow.n(a), bow.n(b), bow.s * bow.way]; };
/*endCurve*/const skirt = (polys, y0, y1/*level*/, into = false/*endLevel*/) => { for (const poly of polys) for (const [k, ring] of poly.entries()) { let area = 0; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; area += p[0] * q[1] - q[0] * p[1]; });
  ring.forEach((p, i) => { let a = p, b = ring[(i + 1) % ring.length]; if ((area > 0) !== (k > 0)/*level*/ !== into/*endLevel*/) [a, b] = [b, a]; const len = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.ceil(len / 6000)); if (len < 1) return;/*curve*/ const bow = bowOf(a, b);/*endCurve*/
    for (let j = 0; j < n; j++) { const q = t => [M(a[0] + (b[0] - a[0]) * t), M(a[1] + (b[1] - a[1]) * t)], s = q(j / n), e = q((j + 1) / n); quad('wall', [s[0], y0, s[1]], [e[0] - s[0], 0, e[1] - s[1]], [0, y1 - y0, 0]);/*curve*/ if (bow) bowed(bow, a, b);/*endCurve*/ } }); } };
skirt(/*low*/PLAN.fullWalls || /*endLow*/PLAN.plan, 0, CEIL);
/*low*/for (const { height, polys } of PLAN.lowWalls || []) {
  skirt(polys, 0, M(height));
  for (const [outer, ...holes] of polys) {
    const ring = points => points.map(([x, d]) => new T.Vector2(M(x), -M(d)));
    const shape = new T.Shape(ring(outer));
    shape.holes = holes.map(h => new T.Path(ring(h)));
    part('wall', new T.ShapeGeometry(shape).rotateX(-PI / 2).translate(0, M(height), 0));
  }
}
/*endLow*//*level*/// a floor that lies higher or lower (floorlevels.py): the edges of the raised parts, the walls around the sunken ones, and the steps
for (const { h, polys } of PLAN.floorLevels || []) if (h > 0) skirt(polys, 0, M(h));
for (const { lo, hi, polys } of PLAN.wells || []) skirt(polys, M(lo), M(hi), true);
for (const { h, lo, polys } of PLAN.treads || []) skirt(polys, M(lo), M(h));
/*endLevel*/if (PLAN.slab) { cur = 'slab'; skirt(PLAN.slab.polys, -M(PLAN.slab.drop), 0); cur = 'base'; }
const fill = ([a, b, c, e], v, y0, y1, skip) => { if (y1 - y0 > .001) pan('wall', M(a), M(c), y0, y1, M(b), M(e), skip + (v ? 'ns' : 'ew')); };
for (const [x, d, w, l] of PLAN.columns) pan('col', M(x - w / 2 - 4), M(x + w / 2 + 4), 0/*level*/ + M(Math.min(0, ...(PLAN.wells || []).map(q => q.lo)))/*endLevel*/, CEIL, M(d - l / 2 - 4), M(d + l / 2 + 4), 't');
// draw along an opening: u runs along the wall, t across it
const along = ([a, b, c, e], v) => { const mid = M(v ? a + c : b + e) / 2, o = M(v ? b : a); return (f, u0, u1, y0, y1, t0, t1) => v ? f(mid + t0, mid + t1, y0, y1, o + u0, o + u1) : f(o + u0, o + u1, y0, y1, mid + t0, mid + t1); };
/*arch*/// the wall above a curved top, and the frame that follows it. put: along() of the opening
const curved = (r, v, arch, len, top) => { const mid = M(v ? r[0] + r[2] : r[1] + r[3]) / 2, o = M(v ? r[1] : r[0]), thick = M(v ? r[2] - r[0] : r[3] - r[1]) / 2, spring = top - M(arch.rise), line = cut => buildScene.arch(arch, len, cut).map(([u, y]) => [u, spring + y]);
  const lay = (mat, low, high, t, bare, lowest) => { const g = buildScene.band(T, low, high, -t, t, bare, lowest); if (v) g.rotateY(-PI / 2).translate(mid, 0, o); else g.translate(o, 0, mid); if (mat === 'glass') { g.applyMatrix4(mx); glass.push({ g: cur, geo: g }); } else part(mat, g); };
  return { spring, line, lay, wall: () => { const low = line(0), rows = 4; for (let j = 0; j < rows; j++) { const at = t => low.map(([u, y]) => [u, y + (top - y) * t]); lay('wall', at(j / rows), at((j + 1) / rows), thick, true, !j); } }, frame: (mat, wide, t) => lay(mat, line(wide), line(0), t) }; };
const ARCHED = []; // where they are on the plan, for the finishes on walls
/*endArch*//*form*/// a window with an outline of its own. The wall around it fills the rest of its rectangle, and its bars and glass run on into that. form: its corners in mm, along the wall and up from the sill
const FORMED = [], outlined = (r, v, form, lo, hi) => { const mid = M(v ? r[0] + r[2] : r[1] + r[3]) / 2, o = M(v ? r[1] : r[0]), len = M(v ? r[3] - r[1] : r[2] - r[0]), thick = M(v ? r[2] - r[0] : r[3] - r[1]) / 2, q = form.map(([u, z]) => [M(u), lo + M(z)]);
  const lay = (mat, f) => { const P = [], N = []; f((a, b, c, e, n) => { for (const p of [a, b, c, a, c, e]) { P.push(...p); N.push(...n); } }); const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); if (v) g.rotateY(-PI / 2).translate(mid, 0, o); else g.translate(o, 0, mid); part(mat, g); };
  const sides = (f, line, t, s) => line.forEach((a, i) => { const b = line[(i + 1) % line.length], l = Math.hypot(b[0] - a[0], b[1] - a[1]), n = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l, 0]; if (s && [0, len].some(u => Math.abs(a[0] - u) + Math.abs(b[0] - u) < .002) || s && [lo, hi].some(y => Math.abs(a[1] - y) + Math.abs(b[1] - y) < .002)) return; f([...a, t], [...b, t], [...b, -t], [...a, -t], n); }); // what looks into the opening. s: not where its rectangle ends, as the wall beside it is seen there
  return { wall: () => lay('wall', f => { for (const { p, q: e, low, high } of buildScene.cells(q, 0, len, lo, hi, .15).outside) for (let j = 0; j < 4; j++) { const y = (i, k) => low[i] + (high[i] - low[i]) * k / 4, [a, b, c, d] = [[p, y(0, j)], [e, y(1, j)], [e, y(1, j + 1)], [p, y(0, j + 1)]];
    f([...a, thick], [...b, thick], [...c, thick], [...d, thick], [0, 0, 1]); f([...b, -thick], [...a, -thick], [...d, -thick], [...c, -thick], [0, 0, -1]); } sides(f, q, thick, true); }),
  frame: (mat, wide, t) => lay(mat, f => { const r = buildScene.inset(q, wide); q.forEach((a, i) => { const k = (i + 1) % q.length, b = q[k], c = r[k], d = r[i]; f([...a, t], [...b, t], [...c, t], [...d, t], [0, 0, 1]); f([...b, -t], [...a, -t], [...d, -t], [...c, -t], [0, 0, -1]); }); sides(f, r, t); }) }; };
/*endForm*//*design*/// a pane of glass that is not clear, or that belongs to a designed window: seen from both sides, and light goes through it
MATS.frosted = { c: '#e8eeec', r: .6, clear: .78 }; /*rib*/MATS.ribbed = { c: '#cddbd6', r: .12, clear: .62 }; /*endRib*/MATS.tinted = { c: '#39464a', r: .15, clear: .55 };
const sheer = (look, put, u0, u1, y0, y1, t) => { if (!look || look === 'clear') { put(pane, u0, u1, y0, y1, t - .004, t + .004); return; }/*rib*/ if (look === 'ribbed') { put((x0, x1, y0, y1, z0, z1) => { const turned = z1 - z0 > x1 - x0, g = buildScene.ribs(T, turned ? z1 - z0 : x1 - x0, y1 - y0); if (turned) g.rotateY(-PI / 2); part(look, g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)); parts.at(-1).free = 1; }, u0, u1, y0, y1, t - .004, t + .004); return; }/*endRib*/ const n = panels.length; put((...p) => pan(look, ...p, p[1] - p[0] > p[5] - p[4] ? 'tbew' : 'tbns'), u0, u1, y0, y1, t - .004, t + .004); for (let i = n; i < panels.length; i++) panels[i].free = 1; };
const designed = (put, v, len, lo, hi, { us, zs, opens, wide, k, inward, frame, glass: look/*corner*/, ends/*endCorner*/ }, name) => { const w = M(wide) / 2, t = .03, side = -k * (inward ? -1 : 1), U = us.map(M), Z = zs.map(z => lo + M(z));
  MATS[name] = { c: frame || MATS.black.c, r: .5 }; const B = (...q) => put((...p) => bar(name, ...p), ...q);
  for (const [i, z] of Z.entries()) B(/*corner*/ends ? M(ends[0]) : /*endCorner*/0, /*corner*/ends ? M(ends[1]) : /*endCorner*/len, i ? z - w : z - w, z + w, -t, t);
  for (let j = 0; j + 1 < Z.length; j++) { const y1 = Z[j] - w, y0 = Z[j + 1] + w;
    for (const u of U) B(u - w, u + w, y0, y1, -t, t);
    for (let i = 0; i + 1 < U.length; i++) { const a = U[i] + w, b = U[i + 1] - w, does = opens[j][i];
      if (does === 'fixed') { sheer(look, put, a, b, y0, y1, 0); continue; }
      if (does === 'louvre') { const n = Math.max(1, Math.round((y1 - y0) / .09)), h = (y1 - y0) / n; for (let q = 0; q < n; q++) put((x0, x1, p0, p1, s0, s1) => { const x = (x0 + x1) / 2, z = (s0 + s1) / 2; box(name, x, (p0 + p1) / 2, z, v ? s1 - s0 : x1 - x0, .008, .085, v ? { rx: -.7 * k, ry: PI / 2 } : { rx: .7 * k }); }, a, b, y0 + q * h, y0 + (q + 1) * h, 0, 0); continue; }
      const slides = does.startsWith('slide'), f = Math.min(.045, (b - a) / 5, (y1 - y0) / 5), c = slides ? k * .022 : side * .012, d = slides ? .018 : .03; // the frame of the pane that moves
      B(a, b, y0, y0 + f, c - d, c + d); B(a, b, y1 - f, y1, c - d, c + d); B(a, a + f, y0 + f, y1 - f, c - d, c + d); B(b - f, b, y0 + f, y1 - f, c - d, c + d); sheer(look, put, a + f, b - f, y0 + f, y1 - f, c);
      const r = c + k * d, n = r + k * .028, m = Math.max(y0 + .1, Math.min(y1 - .16, (y0 + y1) / 2)), H = (u, y, l, tall) => put((...p) => bar('silver', ...p), u - (tall ? .009 : l), u + (tall ? .009 : l), y, y + (tall ? l * 2 : .018), Math.min(r, n), Math.max(r, n)); // its handle, on the inside
      if (does === 'top') H((a + b) / 2, y0 + f / 2 - .009, .06); else if (does === 'bottom') H((a + b) / 2, y1 - f / 2 - .009, .06); else H((does === 'left' || does === 'slide_left') ? b - f / 2 : a + f / 2, m, .06, 1); } } };
/*endDesign*/for (const { pose, at: r, z0, z1, glazed, v/*design*/, design/*endDesign*//*arch*/, arch/*endArch*//*hatch*/, hatch/*endHatch*//*form*/, form/*endForm*//*corner*/, wall: round/*endCorner*/ } of PLAN.windows) posed(pose, () => { const len = M(v ? r[3] - r[1] : r[2] - r[0]), lo = M(z0), hi = M(z1), put = along(r, v), k = .0225, b = (...q) => put((...p) => bar('black', ...p), ...q);
  /*corner*/if (round) { const [x0, z2, x1, z3] = round.map(M); for (const [y0, y1, skip] of [[0, lo, ''], [hi, CEIL, 't']]) if (y1 - y0 > .001) pan('wall', x0, x1, y0, y1, z2, z3, skip); } else { /*endCorner*/fill(r, v, 0, lo, ''); fill(r, v, hi, CEIL, 't');/*corner*/ }/*endCorner*//*whole*/ since = marks();/*endWhole*/
/*arch*/  if (arch) { const c = curved(r, v, arch, len, hi); c.wall();/*whole*/ since = marks();/*endWhole*/ ARCHED.push([pose, r, v, arch, z1]); const n = 'frame' + PLAN.windows.findIndex(w => w.at === r); if (design) MATS[n] = { c: design.frame || MATS.black.c, r: .5 }; /*hatch*/if (!hatch) /*endHatch*/c.frame(design ? n : 'black', design ? M(design.wide) : .045, design ? .03 : k); }
/*endArch*//*form*/  if (form) { const c = outlined(r, v, form, lo, hi), n = 'frame' + PLAN.windows.findIndex(w => w.at === r), own = design; c.wall();/*whole*/ since = marks();/*endWhole*/ FORMED.push([pose, r, v, form, z0, z1]);
    if (hatch) return; if (own) MATS[n] = { c: own.frame || MATS.black.c, r: .5 }; c.frame(own ? n : 'black', own ? M(own.wide) : .045, own ? .03 : k); if (!own) { put(pane, 0, len, lo, hi, -.004, .004);/*whole*/ whole(since);/*endWhole*/ return; } }
/*endForm*/  /*hatch*/if (hatch) return; /*endHatch*//*design*/if (design) { designed((f, ...q) => put(f, ...q), v, len, lo, hi, design, 'frame' + PLAN.windows.findIndex(w => w.design === design));/*whole*/ whole(since);/*endWhole*/ return; }
  /*endDesign*/const nx = glazed ? Math.max(1, Math.round(len / .6)) : Math.max(2, Math.round(len / (hi - lo > 1.8 ? .55 : .4))), ny = hi - lo > 1.9 ? (glazed ? 3 : 4) : hi - lo > 1 ? 3 : 1;
  for (let i = 0; i <= ny; i++) { const y = lo + (hi - lo - .045) * i / ny; b(0, len, y, y + .045, -k, k); } for (let i = 0; i <= nx; i++) { const u = (len - .045) * i / nx; b(u, u + .045, lo, hi, -k, k); }
  put((...p) => pane(...p), 0, len, lo, hi, -.004, .004);/*whole*/ whole(since);/*endWhole*/ });
for (const { pose, hole: r, v, frame: fr, leaves, double: dbl, lift/*level*/, base/*endLevel*//*+*/, screen/*-*//*design*/, height, look/*endDesign*//*arch*/, arch, slide/*endArch*//*doorLook*/, cloth, paint/*endDoorLook*//*relief*/, relief/*endRelief*//*trim*/, trim/*endTrim*//*doorParts*/, parts: more/*endDoorParts*/ } of PLAN.doors) posed(pose, () => /*level*/at(0, M(base || 0), 0, 0, () => /*endLevel*/{/*trim*/ const K = (trim?.w || 45) / 45, from = [panels.length, parts.length];/*endTrim*/ /*level*/const B0 = M(base || 0); /*endLevel*//*doorLook*/const had = [panels.length, parts.length];/*endDoorLook*//*design*/const DH = M(height || PLAN.doorH);/*endDesign*/const len = M(v ? r[3] - r[1] : r[2] - r[0]), put = along(r, v), f = M(fr), t = dbl ? .025 : M(v ? r[2] - r[0] : r[3] - r[1]) / 2 + .012, m = lift !== undefined ? 'steel' : /*doorLook*/cloth || paint ? 'door' : /*endDoorLook*/dbl/*+*/ || screen/*-*/ ? /*frame*/FRAME || /*endFrame*/'black' : 'door', b = (...q) => put((...p) => bar(m, ...p), ...q);
  /*+*/if (!screen) /*-*//*level*/{ /*endLevel*/fill(r, v, DH, CEIL/*level*/ - B0/*endLevel*/, 't');/*level*/ if (B0 > 0) fill(r, v, -B0, 0, ''); }/*endLevel*//*arch*/ if (!leaves.length && !arch) return; let bow; if (arch) { bow = curved(r, v, arch, len, DH); bow.wall(); ARCHED.push([pose, r, v, arch, DH * 1000/*level*/ + (base || 0)/*endLevel*/]); if (leaves.length) { bow.frame(m, f, t); b(0, f, 0, bow.spring, -t, t); b(len - f, len, 0, bow.spring, -t, t); } } else {/*endArch*/ b(0, f, 0, DH, -t, t); b(len - f, len, 0, DH, -t, t); b(0, len, DH - .045, DH, -t, t);/*arch*/ }/*endArch*/
  for (const { h: [x, d], open: o, shut: s, w: W, glass: gl } of leaves) { const n0 = panels.length, p0 = parts.length, g0 = glass.length, q = (f, u0, u1, t0, t1, y0, y1) => { const X = [x + o[0] * u0 + s[0] * t0, x + o[0] * u1 + s[0] * t1].map(M).sort((a, b) => a - b), Z = [d + o[1] * u0 + s[1] * t0, d + o[1] * u1 + s[1] * t1].map(M).sort((a, b) => a - b); f(X[0], X[1], y0, y1, Z[0], Z[1]); }, B = (n, ...a) => q((...p) => bar(n, ...p), ...a);
    /*arch*/if (arch && !slide) { const way = v3(o[0], 0, o[1]), out = v3(s[0], 0, s[1]), put = new T.Matrix4().makeBasis(way, v3(0, 1, 0), way.clone().cross(v3(0, 1, 0))).setPosition(M(x) + out.x * .022, 0, M(d) + out.z * .022);
      for (const { mat, geo } of buildScene.archLeaf(T, { shape: arch.shape, rise: arch.rise - fr }, M(W), len - 2 * f, DH - f, gl)) { geo.applyMatrix4(put); if (mat === 'glass'/*design*/ && !look/*endDesign*/) { geo.applyMatrix4(mx); glass.push({ g: cur, geo }); } else { part(mat === 'frame' ? /*frame*/FRAME || /*endFrame*/'black' : mat/*design*/ === 'glass' ? look : mat/*endDesign*/, geo); if (mat === 'glass') parts.at(-1).free = 1; } }
      /*doorParts*/if (!more?.handle) /*endDoorParts*/B(/*frame*/FRAME || /*endFrame*/'black', W - (gl ? 95 : 85), W - (gl ? 70 : 65), -45, 85, .8, 1.25); }
    else /*endArch*/if (gl) { /*design*/if (look) sheer(look, (f, u0, u1, y0, y1, t0, t1) => q(f, u0, u1, 16, 24, y0, y1), 45/*trim*/ * K/*endTrim*/, W - 45/*trim*/ * K/*endTrim*/, .08, DH - .11, 0); else /*endDesign*/q(pane, 5, W - 10, 16, 24, .06, DH - .06); B(/*frame*/FRAME || /*endFrame*/'black', 0, W, 0, 40, .01, .08); B(/*frame*/FRAME || /*endFrame*/'black', 0, W, 0, 40, DH - .11, DH - .05); B(/*frame*/FRAME || /*endFrame*/'black', 0, 45/*trim*/ * K/*endTrim*/, 0, 40, .08, DH - .11); B(/*frame*/FRAME || /*endFrame*/'black', W - 45/*trim*/ * K/*endTrim*/, W, 0, 40, .08, DH - .11); /*doorParts*/if (!more?.handle) /*endDoorParts*/B(/*frame*/FRAME || /*endFrame*/'black', W - 95, W - 70, -45, 85, .75, 1.35); }
    else { q((...p) => pan(lift !== undefined ? 'steel' : 'door', ...p), 0, W, 2, 42, .01, DH - .05); if (lift === undefined/*doorParts*/ && !more?.handle/*endDoorParts*/) B(/*frame*/FRAME || /*endFrame*/'black', W - 85, W - 65, -40, 84, .9, 1.2); }
    /*relief*/if (relief) { const way = v3(o[0], 0, o[1]), out = v3(s[0], 0, s[1]), put = new T.Matrix4().makeBasis(way, v3(0, 1, 0), way.clone().cross(v3(0, 1, 0))).setPosition(M(x) + out.x * .022, 0, M(d) + out.z * .022); for (const geo of buildScene.relief(T, relief, M(W), DH - (arch && !slide ? f : .05), arch && !slide && { shape: arch.shape, rise: arch.rise - fr }, len - 2 * f)) { geo.applyMatrix4(put); part('door', geo); } }
    /*endRelief*//*doorParts*/if (more) { const way = v3(o[0], 0, o[1]), out = v3(s[0], 0, s[1]), put = new T.Matrix4().makeBasis(way, v3(0, 1, 0), way.clone().cross(v3(0, 1, 0))).setPosition(M(x) + out.x * .022, 0, M(d) + out.z * .022);
      for (const { mat, geo } of buildScene.doorParts(T, more, leaves.find(q => q.h[0] === x && q.h[1] === d && q.open === o), DH, { slide, arch, frame: fr, wide: .045/*trim*/ * K/*endTrim*/ })) { geo.applyMatrix4(put); if (mat !== 'frame') MATS['handle ' + mat] = buildScene.metal(mat); part(mat === 'frame' ? /*frame*/FRAME || /*endFrame*/'black' : 'handle ' + mat, geo); } }
    /*endDoorParts*/for (let i = n0; i < panels.length; i++) panels[i].leaf = 1; for (let i = p0; i < parts.length; i++) parts[i].leaf = 1; for (let i = g0; i < glass.length; i++) glass[i].leaf = 1; }/*doorLook*/
  if (cloth || paint) { const n = `door ${cloth ? cloth.kind + ' ' + cloth.color : paint}`; MATS[n] ||= cloth ? { c: cloth.color, r: .55, cloth } : { c: paint, r: .5 }; [panels, parts].forEach((list, k) => { for (const p of list.slice(had[k])) if (p.mat === 'door') p.mat = n; }); } // the leaf and its frame, in wood, stone or a colour
/*endDoorLook*//*trim*/  if (trim?.c) { const n = 'trim ' + trim.c; MATS[n] ||= { c: trim.c, r: .45 }; [panels, parts].forEach((list, k) => { for (const p of list.slice(from[k])) if (['black', 'frame'].includes(p.mat)) p.mat = n; }); } // the frame of glass in its own colour
/*endTrim*/ }/*level*/)/*endLevel*/);
/*whole*/since = marks();
/*endWhole*//*curtains*/// ---------- curtains: cloth in folds on a rail, or a roller blind. cloths() in curtains.py has the same pieces for the drawing
if ((PLAN.curtains || []).length) MATS.sheer = { c: '#f6f3ec', two: 1, clear: .55 };
for (const [i, { pose, at: r, v, k, half, u0, u1, top, low, kind, drawn, color }] of (PLAN.curtains || []).entries()) posed(pose, () => {
  const mid = (v ? r[0] + r[2] : r[1] + r[3]) / 2, o = v ? r[1] : r[0], W = u1 - u0, spot = (u, off, y) => { const t = M(mid + k * (half + off)), s = M(o + u); return v ? v3(t, y, s) : v3(s, y, t); };
  const B = (mat, a, b, y0, y1, t0, t1, f = bar) => { const p = spot(a, t0, 0), q = spot(b, t1, 0); f(mat, Math.min(p.x, q.x), Math.max(p.x, q.x), M(y0), M(y1), Math.min(p.z, q.z), Math.max(p.z, q.z)); }, cloth = 'drape' + i;
  MATS[cloth] = { c: color || MATS.linen.c, two: 1 };
  if (kind === 'blind') { B(cloth, u0 + 15, u1 - 15, top - 62, top - 6, 6, 62); B(cloth, u0 + 15, u1 - 15, low, top - 30, 28, 31, pan); B('silver', u0 + 15, u1 - 15, low - 8, low + 14, 24, 35); for (const u of [u0, u1 - 15]) B('silver', u, u + 15, top - 68, top, 2, 66); return; }
  const list = []; if (kind !== 'drapes') list.push(['sheer', 60, kind === 'sheer' ? drawn : 1]); if (kind !== 'sheer') list.push([cloth, kind === 'both' ? 150 : 60, drawn]);
  for (const [mat, off, shut] of list) { const thin = mat === 'sheer', folds = Math.max(3, Math.round(W / 2 / (thin ? 90 : 120))), stack = Math.min(W / 2, Math.max(120, W * (thin ? .08 : .14))), wide = stack + shut * (W / 2 - stack), deep = thin ? 18 : 40 - 14 * shut, n = folds * 6, rows = 5;
    B('silver', u0, u1, top - 22, top, off - 11, off + 11);
    for (const a of [u0, u1 - wide]) { const P = [], N = [], w = i => 2 * PI * i / 6, near = j => .72 + .28 * j / rows; // the folds are a little deeper near the floor
      const p = (i, j) => spot(a + wide * i / n, off + deep * near(j) * Math.sin(w(i)), M(top - 20 - (top - 20 - low) * j / rows)), normal = (i, j) => { const s = -deep * near(j) * Math.cos(w(i)) * 2 * PI * folds / wide, q = v ? v3(k, 0, s) : v3(s, 0, k); return q.normalize(); };
      const turned = p(1, 0).sub(p(0, 0)).cross(p(0, 1).sub(p(0, 0))).dot(normal(0, 0)) < 0;
      for (let i = 0; i < n; i++) for (let j = 0; j < rows; j++) { const q = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j], [i + 1, j + 1], [i, j + 1]]; if (turned) q.reverse(); for (const c of q) { P.push(...p(...c).toArray()); N.push(...normal(...c).toArray()); } }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(P), 3)); g.setAttribute('normal', new T.BufferAttribute(new Float32Array(N), 3)); part(mat, g); if (thin) parts.at(-1).free = 1; } } });
/*endCurtains*/for (const { at: [a, b, c, e], sill, head } of PLAN.hoods) { const v = e - b > c - a, B = (...p) => bar('clad', ...p.map(M)); for (const z of [sill, head - 60]) B(a, c, z, z + 60, b, e); v ? (B(a, c, sill, head, b, b + 60), B(a, c, sill, head, e - 60, e)) : (B(a, a + 60, sill, head, b, e), B(c - 60, c, sill, head, b, e)); }/*whole*/ whole(since);/*endWhole*/
// glass partitions, floor to ceiling, with black frames. A partition given a thickness of 40 or more is a solid wall
for (const { pose, line: [a, b, c, e], v, segs, gaps, thick/*level*/, base = 0/*endLevel*/ } of PLAN.partitions) posed(pose, () => /*level*/at(0, M(base), 0, 0, () => /*endLevel*/{ const W = M(v ? a : b), put = (f, u0, u1, y0, y1, t) => v ? f(W - t, W + t, y0, y1, u0, u1) : f(u0, u1, y0, y1, W - t, W + t), B = (...q) => put((...p) => bar(/*frame*/FRAME || /*endFrame*/'black', ...p), ...q);
  if (thick >= 40) { for (const [p, q] of segs) put((...r) => pan('wall', ...r, 't'), M(p), M(q), 0, CEIL/*level*/ - M(base)/*endLevel*/, M(thick) / 2); return; }
  const unit = (u0, u1, y0) => { const n = Math.max(1, Math.round((u1 - u0) / 1.1)); B(u0, u1, y0, y0 + .05, .022); B(u0, u1, CEIL/*level*/ - M(base)/*endLevel*/ - .05, CEIL/*level*/ - M(base)/*endLevel*/, .022); for (let i = 0; i <= n; i++) { const u = u0 + (u1 - u0 - .04) * i / n; B(u, u + .04, y0 + .05, CEIL/*level*/ - M(base)/*endLevel*/ - .05, .02); } put(pane, u0, u1, y0 + .05, CEIL/*level*/ - M(base)/*endLevel*/ - .05, .004); };
  for (const [p, q] of segs) unit(M(p), M(q), 0); for (const [p, q] of gaps) unit(M(p), M(q), DH); }/*level*/)/*endLevel*/);

/*whole*/since = marks();
/*endWhole*//*rail*/// railings of balconies and terraces, in the frame colour: glass, upright bars, level rails, /*timber*/timber, /*endTimber*/a low wall, or a low wall with glass on it. Each straight piece runs along x from 0
for (const { type, height, path/*level*/, base = 0/*endLevel*/ } of PLAN.railings || []) { const h = M(height), m = /*frame*/FRAME || /*endFrame*/'black', low = type.startsWith('parapet'), top = type === 'parapet' ? h - .03 : Math.min(.6, h - .35);
  path.slice(1).forEach((q, i) => { const x0 = M(path[i][0]), z0 = M(path[i][1]), x1 = M(q[0]), z1 = M(q[1]), len = Math.hypot(x1 - x0, z1 - z0), more = i < path.length - 2;
    at(x0, 0/*level*/ + M(base)/*endLevel*/, z0, -Math.atan2(z1 - z0, x1 - x0), () => { const run = (k, y0, y1, t = k, mat = m) => bar(mat, i ? -k : 0, len + (more ? k : 0), y0, y1, -t, t);     // from corner to corner
      const posts = (gap, k) => { const n = Math.max(1, Math.ceil(len / gap)); for (let j = i ? 1 : 0; j <= n; j++) { const u = Math.min(Math.max(len * j / n, i ? 0 : k), more ? len : len - k); bar(m, u - k, u + k, 0, h - .02, -k, k); } };
      if (low) { pan('wall', i ? -.05 : 0, len + (more ? .05 : 0), 0, top, -.05, .05, 'b'); run(.065, top, top + .03, .065, 'white'); }
      if (type === 'glass') run(.03, 0, .1);
      if (type === 'glass' || type === 'parapet_glass') { const n = Math.max(1, Math.ceil(len / 1.5)), y0 = low ? top + .03 : .1; for (let j = 0; j < n; j++) pane(len * j / n + .01, len * (j + 1) / n - .01, y0, h - .03, -.006, .006); run(.025, h - .03, h); }
      if (type === 'bars') { posts(1.8, .02); run(.025, h - .04, h); run(.015, .08, .11); const n = Math.max(1, Math.round(len / .11)); for (let j = 1; j < n; j++) bar(m, len * j / n - .007, len * j / n + .007, .11, h - .04, -.007, .007); }
      if (type === 'rails') { posts(1.5, .0225); run(.03, h - .04, h); for (let j = 0; j < 5; j++) { const y = .12 + (h - .28) * j / 4; run(.008, y - .008, y + .008); } }/*timber*/
      if (type === 'timber') { const turn = q => i + q > 0 && i + q < path.length - 1 && len < .6, n = Math.max(1, Math.round(len / .3)); run(.045, h - .05, h, .045, 'rail'); run(.025, h * .72, h * .72 + .05, .025, 'rail'); run(.025, .1, .15, .025, 'rail');      // posts of a hand wide, and slimmer ones between them
        for (let j = i ? 1 : 0; j <= n; j++) { const end = j === 0 || j === n, k = end && !turn(j ? 1 : 0) ? .04 : .022, u = Math.min(Math.max(len * j / n, i ? 0 : k), more ? len : len - k); if (len > .25 || j === n || i % 2 === 0) bar('rail', u - k, u + k, 0, h - .05, -k, k); } }/*endTimber*/ }); }); }
/*endRail*/
/*whole*/whole(since);
/*endWhole*//*niche*/// ---------- niches: a recess in a wall that leaves the wall behind it. Each one is drawn along x with its open side at z = 0 and its back at z = -D, then turned to where it looks. cap: how high the walls are when they are cut
for (const { at: r, face, v, sill, head, shelves, thick, color, glass: clear, light: lit, lined, cap/*arch*/, arch/*endArch*/ } of PLAN.niches || []) { const W = M(v ? r[3] - r[1] : r[2] - r[0]) / 2, D = M(v ? r[2] - r[0] : r[3] - r[1]), lo = M(sill), hi = M(head), high = cap ? M(cap) : CEIL, back = { down: 'n', up: 's', right: 'w', left: 'e' }[face], n = 'niche ' + color, k = Math.min(.03, D / 4), t = M(thick), X = M(r[0] + r[2]) / 2, Z = M(r[1] + r[3]) / 2;
  MATS[n] ||= { c: color, r: .5 }; if (lined) MATS['niche ' + lined] ||= { c: lined, r: .5 }; fill(r, v, 0, lo, back); fill(r, v, hi, high, (cap ? '' : 't') + back); let wide = 2 * W - .04, crown = hi;
/*arch*/  if (arch) { const top = curved(r, v, arch, 2 * W, hi); top.wall(); if (lined) top.frame('niche ' + lined, .004, D / 2 - .0005); const [a, b, c, e] = r, s = { down: [a, e + 9, c, e + 11], up: [a, b - 11, c, b - 9], right: [c + 9, b, c + 11, e], left: [a - 11, b, a - 9, e] }[face]; ARCHED.push([null, s, v, arch, head]);      // only what is on the side where it opens is cut
    wide = .7 * W; const low = buildScene.arch(arch, 2 * W).filter(([u]) => Math.abs(u - W) <= wide / 2 + .02); crown = hi - M(arch.rise) + Math.min(...low.map(p => p[1])); }
/*endArch*/  at(face === 'right' ? M(r[2]) : face === 'left' ? M(r[0]) : X, 0, face === 'down' ? M(r[3]) : face === 'up' ? M(r[1]) : Z, { down: 0, right: PI / 2, up: PI, left: -PI / 2 }[face], () => {
    if (lined && !cap/*arch*/ && !arch/*endArch*/) pan('niche ' + lined, -W, W, hi - .003, hi, -D, -.0005, 'tnew'); const strip = (y, w) => { glow(-w / 2, w / 2, y - .006, -k - .012, -k); light(0, y - .012, -k - .006, w, .012, 5 * w); };
    if (lined && lo > 0) pan(n, -W, W, lo, lo + .012, -D, .002, 'bnew'); for (const z of shelves) { const y = M(z); if (clear) pane(-W + .001, W - .001, y - t, y, -D + .001, -.006); else pan(n, -W, W, y - t, y, -D, -.004, 'new'); }
    if (lit) strip(crown, wide); if (lit === 'shelves' && !clear) for (const z of shelves) strip(M(z) - t, 2 * W - .04); }); }
/*endNiche*/
/*wallFinish*/// ---------- finishes on walls: a thin layer on the face of a wall. Battens, reeds and frames of moulding stand out from it, and a glow lights the wall beside its two ends
for (const [i, f] of (PLAN.wallFinishes || []).entries()) { const mat = 'wf' + i, formed = mat + 'f', D = M(f.deep);
  MATS[mat] = { c: f.kind === 'slats' ? '#' + new T.Color(f.color).multiplyScalar(.4).getHexString() : f.color, r: f.rough }; MATS[formed] = { c: f.color, r: f.rough };
  /*curve*/const round = {}; // the pieces on one curve and at one height, from end to end
  for (const r of f.runs) { const bow = bowOf(r.slice(0, 2), r.slice(2, 4)); if (bow) (round[[PLAN.curves.indexOf(bow.w), bow.side, r[4], r[5]]] ||= []).push({ r, bow }); }
  for (const list of Object.values(round)) { list.sort((p, q) => p.bow.s * p.bow.way - q.bow.s * q.bow.way); const lines = []; for (const { r, bow } of list) { const last = lines.at(-1), a = r.slice(0, 2), b = r.slice(2, 4); if (last && Math.hypot(a[0] - last.at.at(-1)[0], a[1] - last.at.at(-1)[1]) < 2) last.at.push(b); else lines.push({ bow, at: [a, b] }); }
    for (const { bow, at: V } of lines) { const y0 = M(list[0].r[4]), y1 = M(list[0].r[5]), H = y1 - y0, top = y1 < CEIL - .01, S = [0]; V.slice(1).forEach((p, i) => S.push(S[i] + M(Math.hypot(p[0] - V[i][0], p[1] - V[i][1])))); const L = S.at(-1), P = [], N = [];
      const spot = (s, z, y) => { const i = Math.max(1, Math.min(S.length - 1, S.findIndex(q => q >= s - 1e-6))), t = Math.max(0, Math.min(1, (s - S[i - 1]) / (S[i] - S[i - 1]))), p = V[i - 1].map((v, k) => v + (V[i][k] - v) * t), n = bow.n(p); return [M(p[0]) + n[0] * z, y, M(p[1]) + n[2] * z]; };
      const face = (a, b, c, e) => { const n = v3(...b).sub(v3(...a)).cross(v3(...e).sub(v3(...a))).normalize().toArray(); for (const p of [a, b, c, a, c, e]) { P.push(...p); N.push(...n); } }, along = (p, q) => [p, ...S.filter(s => s > p + .002 && s < q - .002), q];
      const strip = (p, q, a, b, z0, z1) => { const x = along(p, q); x.slice(1).forEach((s, i) => { const r = x[i]; face(spot(r, z1, a), spot(s, z1, a), spot(s, z1, b), spot(r, z1, b)); face(spot(r, z1, b), spot(s, z1, b), spot(s, z0, b), spot(r, z0, b)); face(spot(r, z0, a), spot(s, z0, a), spot(s, z1, a), spot(r, z1, a)); }); face(spot(p, z0, a), spot(p, z1, a), spot(p, z1, b), spot(p, z0, b)); face(spot(q, z1, a), spot(q, z0, a), spot(q, z0, b), spot(q, z1, b)); };
      V.slice(1).forEach((p, i) => { const a = spot(S[i], D, y0), b = spot(S[i + 1], D, y0); quad(mat, a, [b[0] - a[0], 0, b[2] - a[2]], [0, H, 0]); bowed(bowOf(V[i], p) || bow, V[i], p); if (D >= .008) { if (top) face(spot(S[i], D, y1), spot(S[i + 1], D, y1), spot(S[i + 1], 0, y1), spot(S[i], 0, y1)); if (y0 > .02) face(spot(S[i], 0, y0), spot(S[i + 1], 0, y0), spot(S[i + 1], D, y0), spot(S[i], D, y0)); } });
      if (D >= .008) { face(spot(0, 0, y0), spot(0, D, y0), spot(0, D, y1), spot(0, 0, y1)); face(spot(L, D, y0), spot(L, 0, y0), spot(L, 0, y1), spot(L, D, y1)); }
      if (f.kind === 'slats' || f.kind === 'fluted') { const [least, wide, front, deep] = f.kind === 'slats' ? [.05, .03, .03, .02] : [.04, .04, .018, .009], many = Math.max(1, Math.round(L / least)), pitch = L / many, w = f.kind === 'slats' ? wide : pitch, slope = (w - front) / 2, n = Math.ceil(H / .6), h = H / n, z = D + deep; // as many as fit from end to end
        for (let k = 0; k < many; k++) { const x = k * pitch + (pitch - w) / 2, a = x + slope, b = a + front, c = x + w;
          for (let j = 0; j < n; j++) { const p = y0 + h * j, q = p + h; face(spot(a, z, p), spot(b, z, p), spot(b, z, q), spot(a, z, q)); face(spot(x, D, p), spot(a, z, p), spot(a, z, q), spot(x, D, q)); face(spot(b, z, p), spot(c, D, p), spot(c, D, q), spot(b, z, q)); }
          if (top) face(spot(a, z, y1), spot(b, z, y1), spot(b, D, y1), spot(a, D, y1)); } }
      if (f.kind === 'panels' && L > .3 && H > .3) { const n = Math.max(1, Math.round(L / .8)), w = L / n, m = .09, b = .028, z = D + .014, rows = y0 < .02 && H > 1.8 ? [[y0, .9 + m / 2], [.9 - m / 2, y1]] : [[y0, y1]];
        for (let k = 0; k < n; k++) for (const [a, c] of rows) { const l = k * w + m, r = (k + 1) * w - m, p = a + m, q = c - m; if (r - l < .12 || q - p < .12) continue; strip(l, r, p, p + b, D, z); strip(l, r, q - b, q, D, z); strip(l, l + b, p + b, q - b, D, z); strip(r - b, r, p + b, q - b, D, z); } }
      if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(D >= .008 && f.kind !== 'panels' && f.kind !== 'slats' && f.kind !== 'fluted' ? mat : formed, g); } } }
  /*endCurve*/for (const [x0, d0, x1, d1, lo, hi] of f.runs) { /*curve*/if (bowOf([x0, d0], [x1, d1])) continue; /*endCurve*/const L = M(Math.hypot(x1 - x0, d1 - d0)), tx = M(x1 - x0) / L, tz = M(d1 - d0) / L, y0 = M(lo), y1 = M(hi), H = y1 - y0, top = y1 < CEIL - .01, P = [], N = [];
    const face = (a, b, c, e) => { const n = v3(...b).sub(v3(...a)).cross(v3(...e).sub(v3(...a))).normalize().toArray(); for (const p of [a, b, c, a, c, e]) { P.push(...p); N.push(...n); } }; // four corners, so that neighbours share theirs exactly
    /*arch*/const bent = []; // openings with an arch in this piece of wall: the curve in its own directions, with the wall kept above it
    if (typeof ARCHED !== 'undefined') for (const [pose, r, v, arch, top] of ARCHED) { const [px, pd, turn] = pose || [0, 0, 0], c = Math.cos(turn * PI / 180), s = Math.sin(turn * PI / 180), mid = v ? (r[0] + r[2]) / 2 : (r[1] + r[3]) / 2, thick = M(v ? r[2] - r[0] : r[3] - r[1]);
      const q = (v ? [[mid, r[1]], [mid, r[3]]] : [[r[0], mid], [r[2], mid]]).map(([a, b]) => [M(px + a * c - b * s - x0), M(pd + a * s + b * c - d0)]), us = q.map(([a, b]) => a * tx + b * tz), off = q.map(([a, b]) => Math.abs(b * tx - a * tz)), a = Math.min(...us), b = Math.max(...us);
      if (Math.max(...off) > thick / 2 + .03 || Math.min(b, L) - Math.max(a, 0) < .01 || y1 <= M(top - arch.rise) + .001) continue;
      const line = buildScene.arch(arch, b - a).map(([u, y]) => [a + u, M(top - arch.rise) + y]), h = u => { const i = Math.max(1, line.findIndex(p => p[0] >= u - 1e-6)), [p, q] = [line[i - 1], line[i]]; return q[0] - p[0] < 1e-6 ? q[1] : p[1] + (q[1] - p[1]) * Math.min(1, Math.max(0, (u - p[0]) / (q[0] - p[0]))); };
      bent.push({ a, b, line, h }); }
    /*form*/const holes = []; // windows with an outline of their own in this piece of wall, and arches beside them, as corners in its own directions
    for (const [pose, r, v, form, z0, z1] of FORMED) { const [px, pd, turn] = pose || [0, 0, 0], c = Math.cos(turn * PI / 180), s = Math.sin(turn * PI / 180), mid = v ? (r[0] + r[2]) / 2 : (r[1] + r[3]) / 2, thick = M(v ? r[2] - r[0] : r[3] - r[1]);
      const q = (v ? [[mid, r[1]], [mid, r[3]]] : [[r[0], mid], [r[2], mid]]).map(([a, b]) => [M(px + a * c - b * s - x0), M(pd + a * s + b * c - d0)]), us = q.map(([a, b]) => a * tx + b * tz), off = q.map(([a, b]) => Math.abs(b * tx - a * tz)), a = Math.min(...us), b = Math.max(...us);
      if (Math.max(...off) > thick / 2 + .03 || Math.min(b, L) - Math.max(a, 0) < .01 || Math.min(y1, M(z1)) - Math.max(y0, M(z0)) < .001) continue; const way = us[1] > us[0] ? 1 : -1; holes.push({ a, b, form: form.map(([u, z]) => [us[0] + way * M(u), M(z0 + z)]) }); }
    if (holes.length) for (const { a, b, line } of bent.splice(0)) holes.push({ a, b, form: [[b, -1], ...[...line].reverse(), [a, -1]] }); holes.sort((p, q) => p.a - q.a);
    // A finish around holes: the base as cells that lie beside them, and its slats or reeds cut by the same cells. first: where the pieces are counted from, low and high: the ends of a board with round corners at u, turns: where its corners bend
    const carve = (first, pitch, wide, base, low, high, turns = []) => { const cells = [], stretch = (p, q) => { if (q - p > .0005) cells.push({ p, q, low: [y0, y0], high: [y1, y1] }); }; let end = 0;
      for (const { a, b, form } of holes) { stretch(end, a); cells.push(...buildScene.cells(form, Math.max(a, end, 0), Math.min(b, L), y0, y1, .15).outside); end = Math.min(b, L); } stretch(end, L);
      const made = !low ? cells : cells.flatMap(c => { const us = [c.p, ...turns.filter(u => u > c.p + 1e-5 && u < c.q - 1e-5), c.q].sort((p, q) => p - q), on = (l, u) => l[0] + (l[1] - l[0]) * (u - c.p) / (c.q - c.p);
        return us.slice(1).map((q, i) => { const p = us[i]; return { p, q, low: [p, q].map(u => Math.max(on(c.low, u), low(u))), high: [p, q].map(u => Math.min(on(c.high, u), high(u))) }; }).filter(c => { c.high = c.high.map((h, i) => Math.max(h, c.low[i])); return c.high[0] + c.high[1] - c.low[0] - c.low[1] > .0004; }); });
      const joined = (c, k) => made.some(o => { const j = 1 - k; return Math.abs((k ? o.p : o.q) - (k ? c.q : c.p)) < 1e-6 && o.low[j] < c.low[k] + 1e-4 && o.high[j] > c.high[k] - 1e-4; }); // whether the finish goes on beside this cell
      for (const c of made) for (let j = 0; j < 4; j++) { const at = k => [0, 1].map(i => [i ? c.q : c.p, c.low[i] + (c.high[i] - c.low[i]) * k / 4]); part(mat, buildScene.band(T, at(j), at(j + 1), 0, D, D < .008 || j < 3, !j)); }
      const [front, deep] = f.kind === 'slats' ? [.03, .02] : [.018, .009], slope = (wide - front) / 2; if (!pitch) return;
      for (const c of made) for (let x = first + Math.floor((c.p - first) / pitch) * pitch; x < c.q; x += pitch) { const from = Math.max(0, x), to = Math.min(L, x + wide), lo = Math.max(from, c.p), hi = Math.min(to, c.q); if (to - from < .004 || hi - lo < 1e-5) continue;
        const out = u => D + (slope > 1e-6 ? Math.max(base - D, deep * Math.min(1, Math.max(0, Math.min((u - x) / slope, (x + wide - u) / slope)))) : deep), Y = (u, k) => { const t = (u - c.p) / (c.q - c.p), l = c.low[0] + (c.low[1] - c.low[0]) * t, h = c.high[0] + (c.high[1] - c.high[0]) * t; return l + (h - l) * k; };
        const line = [...(lo > from + 1e-6 && joined(c, 0) ? [] : [[lo, base]]), ...[...new Set([lo, x + slope, x + slope + front, hi])].filter(u => u >= lo && u <= hi).map(u => [u, out(u)]), ...(hi < to - 1e-6 && joined(c, 1) ? [] : [[hi, base]])], n = Math.max(1, Math.ceil((Math.max(...c.high) - Math.min(...c.low)) / .6));
        line.slice(1).forEach(([v, q], i) => { const [u, p] = line[i]; if (Math.hypot(v - u, q - p) < 1e-5) return; for (let k = 0; k < n; k++) face([u, Y(u, k / n), p], [v, Y(v, k / n), q], [v, Y(v, (k + 1) / n), q], [u, Y(u, (k + 1) / n), p]); if (v - u < 1e-5) return;
          if (Math.max(...c.high) < CEIL - .01) face([u, Y(u, 1), p], [v, Y(v, 1), q], [v, Y(v, 1), base], [u, Y(u, 1), base]); if (Math.min(...c.low) > .02) face([u, Y(u, 0), base], [v, Y(v, 0), base], [v, Y(v, 0), q], [u, Y(u, 0), p]); }); } };
    /*endForm*/bent.sort((p, q) => p.a - q.a); const foot = (u, near) => { const q = bent.find(q => near > q.a && near < q.b); return q ? Math.min(y1, Math.max(y0, q.h(Math.min(q.b, Math.max(q.a, u))))) : y0; }; // where the finish starts at u
    /*endArch*//*board*/const span = f.board?.spans.map(([a, b, c, e, low, high, r, left, right]) => { const u = M(a - x0) * tx + M(b - d0) * tz, off = Math.abs(M(b - d0) * tx - M(a - x0) * tz); return { off, u, end: u + M(Math.hypot(c - a, e - b)), low: M(low), high: M(high), r: M(r), left, right }; }).find(s => s.off < .002 && s.u < .002 && s.end > L - .002);
    if (span) { at(M(x0), 0, M(d0), Math.atan2(-tz, tx), () => { // a board with round corners: columns between the curves at its top and its bottom, with a strip of metal along its free sides
      const { u: A, end: B, low, high, r } = span, [tl, tr, bl, br] = f.board.corners, m = 12, far = (u, left, right) => { const v = left && u < A + r ? A + r - u : right && u > B - r ? u - B + r : 0; return v ? r - Math.sqrt(Math.max(0, r * r - v * v)) : 0; };
      const over = u => Math.max(y0, Math.min(y1, high - far(u, tl, tr))), under = (u, near = u) => { let y = Math.max(y0, low + far(u, bl, br));/*arch*/ y = Math.max(y, foot(u, near));/*endArch*/ return Math.min(y1, y); };
      const turns = Array.from({ length: m + 1 }, (_, i) => r * Math.sin(i * PI / 2 / m)), us = [0, L, ...(tl || bl ? turns.map(v => A + r - v) : []), ...(tr || br ? turns.map(v => B - r + v) : [])];/*arch*/ for (const q of bent) us.push(...q.line.map(p => p[0]));/*endArch*/
      const x = [...new Set(us.filter(u => u >= 0 && u <= L).map(u => Math.round(u * 1e5) / 1e5))].sort((p, q) => p - q);
      /*form*/if (holes.length) { const reed = f.kind === 'fluted', least = reed ? .04 : .05, pitch = reed || f.kind === 'slats' ? (B - A) / Math.max(1, Math.round((B - A) / least)) : 0, wide = reed ? pitch : .03; carve(A + (pitch - wide) / 2, pitch, wide, D + (reed ? .0015 : 0), u => under(u), over, turns.length ? us : []); if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(formed, g); P.length = N.length = 0; } } else /*endForm*/x.slice(1).forEach((q, i) => { const p = x[i], mid = (p + q) / 2, h = [under(p, mid), under(q, mid), over(q), over(p)]; if (q - p < .0003 || h[2] + h[3] - h[0] - h[1] < .0004) return;
        quad(mat, [p, y0, D], [q - p, 0, 0], [0, H, 0]); if (h[0] > y0 || h[1] > y0 || h[2] < y1 || h[3] < y1) panels.at(-1).cut = [[0, (h[0] - y0) / H], [1, (h[1] - y0) / H], [1, (h[2] - y0) / H], [0, (h[3] - y0) / H]];
        if (Math.min(h[2], h[3]) < CEIL - .01) face([p, h[3], D], [q, h[2], D], [q, h[2], 0], [p, h[3], 0]); if (Math.max(h[0], h[1]) > .02) face([p, h[0], 0], [q, h[1], 0], [q, h[1], D], [p, h[0], D]); });
      /*form*/if (!holes.length) /*endForm*/for (const [u, k] of [[0, 1], [L, 0]]) { const a = under(u, Math.abs(u - .001)), b = over(u); if (b - a > .001) k ? face([u, a, 0], [u, a, D], [u, b, D], [u, b, 0]) : face([u, a, D], [u, a, 0], [u, b, 0], [u, b, D]); }
      if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(mat, g); P.length = N.length = 0; }
      const ribs = f.kind === 'slats' || f.kind === 'fluted', [least, wide, front, deep] = f.kind === 'slats' ? [.05, .03, .03, .02] : [.04, .04, .018, .009], Z = D + (ribs ? deep : 0) + .003;
      if (ribs/*form*/ && !holes.length/*endForm*/) { const W = B - A, many = Math.max(1, Math.round(W / least)), pitch = W / many, w = f.kind === 'slats' ? wide : pitch, slope = (w - front) / 2, n = Math.ceil(H / .6), z = D + deep, g = D + (f.kind === 'fluted' ? .0015 : 0); // the grooves stay clear of the board, which is dark behind them. As many as fit from end to end
        for (let k = 0; k < many; k++) { const x = A + k * pitch + (pitch - w) / 2, a = x + slope, b = a + front, c = x + w, mid = (x + c) / 2; if (x < -.001 || c > L + .001 || over(mid) - under(mid) < .002) continue;
          const Y = (u, j) => { const s = under(u, mid); return s + (Math.max(s, over(u)) - s) * j / n; };
          for (let j = 0; j < n; j++) { face([a, Y(a, j), z], [b, Y(b, j), z], [b, Y(b, j + 1), z], [a, Y(a, j + 1), z]); face([x, Y(x, j), g], [a, Y(a, j), z], [a, Y(a, j + 1), z], [x, Y(x, j + 1), g]); face([b, Y(b, j), z], [c, Y(c, j), g], [c, Y(c, j + 1), g], [b, Y(b, j + 1), z]); }
          if (over(mid) < CEIL - .01) face([a, Y(a, n), z], [b, Y(b, n), z], [c, Y(c, n), g], [x, Y(x, n), g]); if (under(mid, mid) > .02) face([x, Y(x, 0), g], [c, Y(c, 0), g], [b, Y(b, 0), z], [a, Y(a, 0), z]); }
        if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(formed, g); P.length = N.length = 0; } }
      if (f.board.edge) { const o = .001, w = .007, strip = (p, q, a, b) => { face([...p, Z], [...q, Z], [...b, Z], [...a, Z]); face([...a, Z], [...b, Z], [...b, D], [...a, D]); face([...q, Z], [...p, Z], [...p, 0], [...q, 0]); }; // p to q is the outside, a to b the inside, against the clock
        const line = (p, q, i) => strip(p, q, [p[0] + i[0] * (w + o), p[1] + i[1] * (w + o)], [q[0] + i[0] * (w + o), q[1] + i[1] * (w + o)]), R = v => v ? r : 0;
        const lo = Math.max(y0, low), hi = Math.min(y1, high), up = (a, b) => [Math.max(lo, a), Math.min(hi, b)], go = (a, b) => [Math.max(0, a), Math.min(L, b)];
        if (span.left && A > -.002) { const [a, b] = up(low + R(bl), high - R(tl)); if (b - a > .001) line([A - o, b], [A - o, a], [1, 0]); }
        if (span.right && B < L + .002) { const [a, b] = up(low + R(br), high - R(tr)); if (b - a > .001) line([B + o, a], [B + o, b], [-1, 0]); }
        if (high < CEIL - .01 && y1 > high - .002) { const [a, b] = go(A + R(tl), B - R(tr)); if (b - a > .001) line([b, high + o], [a, high + o], [0, -1]); }
        if (low > .01 && y0 < low + .002) { const [a, b] = go(A + R(bl), B - R(br)); if (b - a > .001) line([a, low - o], [b, low - o], [0, 1]); }
        for (const [on, cx, cy, from] of [[tr, B - r, high - r, 0], [tl, A + r, high - r, 1], [bl, A + r, low + r, 2], [br, B - r, low + r, 3]]) if (on) for (let i = 0; i < 2 * m; i++) { const at = (j, k) => { const t = (from + j / 2 / m) * PI / 2; return [cx + k * Math.cos(t), cy + k * Math.sin(t)]; }, [u, y] = at(i + .5, r - .003);
          if (u > -.002 && u < L + .002 && y > y0 - .002 && y < y1 + .002) strip(at(i, r + o), at(i + 1, r + o), at(i, r - w), at(i + 1, r - w)); }
        if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(f.board.edge, g); } } }); continue; }
    /*endBoard*//*form*/if (holes.length) { at(M(x0), 0, M(d0), Math.atan2(-tz, tx), () => { const [pitch, wide] = f.kind === 'slats' ? [.05, .03] : f.kind === 'fluted' ? [.04, .04] : [0, 0]; carve(-(M(x0) * tx + M(d0) * tz), pitch, wide, D); // counted from the corner of the plan, as below
      if (f.kind === 'panels' && L > .3 && H > .3) { const n = Math.max(1, Math.round(L / .8)), w = L / n, m = .09, b = .028, z = D + .014, rows = y0 < .02 && H > 1.8 ? [[y0, .9 + m / 2], [.9 - m / 2, y1]] : [[y0, y1]]; // a frame that the outline would cut is left out
        for (let k = 0; k < n; k++) for (const [a, c] of rows) { const l = k * w + m, r = (k + 1) * w - m, p = a + m, q = c - m; if (r - l < .12 || q - p < .12 || holes.some(o => Math.min(r, o.b) - Math.max(l, o.a) > 1e-4 && buildScene.cells(o.form, Math.max(l, o.a), Math.min(r, o.b), p, q).inside.length)) continue;
          bar(formed, l, r, p, p + b, D, z); bar(formed, l, r, q - b, q, D, z); bar(formed, l, l + b, p + b, q - b, D, z); bar(formed, r - b, r, p + b, q - b, D, z); } }
      if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(formed, g); P.length = N.length = 0; } }); continue; }
    /*endForm*/at(M(x0), 0, M(d0), Math.atan2(-tz, tx), () => { /*arch*/if (bent.length) { let u = 0; const flat = (p, q) => { if (q - p > .001) pan(mat, p - .0004, q + .0004, y0, y1, 0, D, 'n'); };
      for (const { a, b, line, h } of bent) { flat(u, a); const p = Math.max(a, 0), q = Math.min(b, L), low = [[p, h(p)], ...line.filter(([u]) => u > p + 1e-4 && u < q - 1e-4), [q, h(q)]].map(([u, y]) => [u, Math.min(y1, Math.max(y0, y))]), rows = 4;
        for (let j = 0; j < rows; j++) { const at = t => low.map(([u, y]) => [u, y + (y1 - y) * t]); part(mat, buildScene.band(T, at(j / rows), at((j + 1) / rows), 0, D, true, !j)); } u = q; } flat(u, L); } else {/*endArch*/quad(mat, [-.0004, y0, D], [L + .0008, 0, 0], [0, H, 0]); // the wall is behind z = 0 here, and the room in front. Neighbours overlap by a hair, so that no crack shows the wall
      if (D >= .008) { quad(mat, [0, y0, 0], [0, 0, D], [0, H, 0]); quad(mat, [L, y0, D], [0, 0, -D], [0, H, 0]); if (top) quad(mat, [0, y1, D], [L, 0, 0], [0, 0, -D]); if (y0 > .02) quad(mat, [0, y0, 0], [L, 0, 0], [0, 0, D]); }/*arch*/ }/*endArch*/
      if (f.kind === 'slats' || f.kind === 'fluted') { const [pitch, wide, front, deep] = f.kind === 'slats' ? [.05, .03, .03, .02] : [.04, .04, .018, .009], s0 = M(x0) * tx + M(d0) * tz, slope = (wide - front) / 2, n = Math.ceil(H / .6), h = H / n;
        for (let x = Math.ceil((s0 + .004) / pitch) * pitch - s0; x + wide <= L - .003; x += pitch) { const a = x + slope, b = a + front, c = wide === pitch ? x + pitch : x + wide, z = D + deep; // counted from the corner of the plan, so that the pieces of one wall line up
          /*arch*/if (bent.length) { const mid = (x + c) / 2, Y = (u, j) => { const f = foot(u, mid); return f + (y1 - f) * j / n; };
            for (let j = 0; j < n; j++) { face([a, Y(a, j), z], [b, Y(b, j), z], [b, Y(b, j + 1), z], [a, Y(a, j + 1), z]); face([x, Y(x, j), D], [a, Y(a, j), z], [a, Y(a, j + 1), z], [x, Y(x, j + 1), D]); face([b, Y(b, j), z], [c, Y(c, j), D], [c, Y(c, j + 1), D], [b, Y(b, j + 1), z]); }
            if (foot(mid, mid) > .02) { face([x, Y(x, 0), D], [c, Y(c, 0), D], [b, Y(b, 0), z], [a, Y(a, 0), z]); } }
          else /*endArch*/for (let j = 0; j < n; j++) { const p = y0 + h * j, q = y0 + h * (j + 1); face([a, p, z], [b, p, z], [b, q, z], [a, q, z]); face([x, p, D], [a, p, z], [a, q, z], [x, q, D]); face([b, p, z], [c, p, D], [c, q, D], [b, q, z]); }
          if (top) face([a, y1, z], [b, y1, z], [b, y1, D], [a, y1, D]); }
        /*cut*/{ const first = Math.ceil((s0 + .004) / pitch) * pitch - s0; let last = first; while (last + wide <= L - .003) last += pitch; // the pieces that the ends of the wall, a door or a window cut through
          for (const x of new Set([first - pitch, last])) { const a = x + slope, b = a + front, c = wide === pitch ? x + pitch : x + wide, z = D + deep, lo = Math.max(0, x), hi = Math.min(L, c); if (hi - lo < .004) continue;
            const rise = u => D + (slope ? deep * Math.min(1, Math.max(0, Math.min((u - x) / slope, (c - u) / slope))) : deep), line = [[lo, D], ...[lo, a, b, hi, ...(bent.length ? [1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => lo + (hi - lo) * i / 10) : [])].filter(u => u >= lo && u <= hi).sort((p, q) => p - q).map(u => [u, rise(u)]), [hi, D]];
            const mid = (lo + hi) / 2, Y = (u, j) => { const f = bent.length ? foot(u, mid) : y0; return f + (y1 - f) * j / n; }; if (y1 - Y(mid, 0) < .002) continue;
            line.slice(1).forEach(([v, q], i) => { const [u, p] = line[i]; if (Math.hypot(v - u, q - p) < 1e-5) return; for (let j = 0; j < n; j++) face([u, Y(u, j), p], [v, Y(v, j), q], [v, Y(v, j + 1), q], [u, Y(u, j + 1), p]);
              if (top && v - u > 1e-5) face([u, y1, p], [v, y1, q], [v, y1, D], [u, y1, D]); if (bent.length && Y(mid, 0) > y0 + .02 && v - u > 1e-5) face([u, Y(u, 0), D], [v, Y(v, 0), D], [v, Y(v, 0), q], [u, Y(u, 0), p]); }); } }/*endCut*/ }
      if (f.kind === 'panels' && L > .3 && H > .3) { const n = Math.max(1, Math.round(L / .8)), w = L / n, m = .09, b = .028, z = D + .014, rows = y0 < .02 && H > 1.8 ? [[y0, .9 + m / 2], [.9 - m / 2, y1]] : [[y0, y1]];
        for (let k = 0; k < n; k++) for (const [a, c] of rows) { const l = k * w + m, r = (k + 1) * w - m, p = a + m, q = c - m; if (r - l < .12 || q - p < .12/*arch*/ || bent.some(o => o.a < r && o.b > l && Array.from({ length: 9 }, (_, i) => l + (r - l) * i / 8).some(u => foot(u, u) > p))/*endArch*/) continue;
          bar(formed, l, r, p, p + b, D, z); bar(formed, l, r, q - b, q, D, z); bar(formed, l, l + b, p + b, q - b, D, z); bar(formed, r - b, r, p + b, q - b, D, z); } }
      if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(formed, g); } }); }
  for (const [x, d, lo, hi, ox, oz, nx, nz] of f.glow || []) { const y0 = M(lo) + .03, H = M(hi - lo) - .06, px = M(x), pz = M(d), w = D - .02, k = D - .008; // a strip of light up the end of the board and a line of it on the wall, shining on the wall beside the board
    quad('w', [px + ox * .002 + nx * .012, y0, pz + oz * .002 + nz * .012], [nx * w, 0, nz * w], [0, H, 0], lamps); quad('w', [px + ox * .003 + nx * .002, y0, pz + oz * .003 + nz * .002], [ox * .012, 0, oz * .012], [0, H, 0], lamps);
    lights.push({ g: cur, p: [px + ox * .01 + nx * k, y0 + H / 2, pz + oz * .01 + nz * k], w: H, l: .02, e: 5 * H, dir: [(ox - nx) * .7071, 0, (oz - nz) * .7071], ax: [0, 1, 0], c: WARM }); } }
/*endWallFinish*/
/*skirting*/// ---------- skirting: a board along the foot of the walls, with a profile, and mitres where two runs meet
for (const { style, color, deep, runs } of PLAN.skirting || []) { const mat = 'skirting ' + color, D = M(deep), P = [], N = []; MATS[mat] ||= { c: color, r: .45 };
  const list = runs.map(([x0, d0, x1, d1, lo, hi]) => { const L = Math.hypot(x1 - x0, d1 - d0), t = [(x1 - x0) / L, (d1 - d0) / L]; return { p: [x0, d0], q: [x1, d1], t, n: [-t[1], t[0]], lo, hi }; });
  for (const a of list) for (const b of list) { if (a === b || a.lo !== b.lo || a.next || b.back || Math.hypot(a.q[0] - b.p[0], a.q[1] - b.p[1]) > 90) continue; // b goes on where a ends: at a corner both run to where their walls meet
    const cross = a.t[0] * b.t[1] - a.t[1] * b.t[0], dot = a.t[0] * b.t[0] + a.t[1] * b.t[1], e = [b.p[0] - a.q[0], b.p[1] - a.q[1]]; if (dot < -.9) continue;
    if (Math.abs(cross) > .02) { const u = (e[0] * b.t[1] - e[1] * b.t[0]) / cross, c = [a.q[0] + a.t[0] * u, a.q[1] + a.t[1] * u]; if (Math.hypot(c[0] - a.q[0], c[1] - a.q[1]) > 90 || Math.hypot(c[0] - b.p[0], c[1] - b.p[1]) > 90) continue; a.q = c; b.p = [...c]; } else if (Math.hypot(...e) > 3) continue;
    a.next = b; b.back = a; }
  for (const { p, q, t, n, lo, hi, next, back } of list) { const H = M(hi - lo), y0 = M(lo), L = M((q[0] - p[0]) * t[0] + (q[1] - p[1]) * t[1]), o = p.map(M); if (L < .005) continue;
    const slant = r => r ? (r.n[0] * t[0] + r.n[1] * t[1]) / (1 + r.n[0] * n[0] + r.n[1] * n[1]) : 0, s0 = slant(back), s1 = slant(next); // how far the end moves along the wall for each step away from it
    const line = style === 'bevelled' ? [[D, 0], [D, H - Math.min(.02, H / 3)], [D * .4, H]] : style === 'rounded' ? [[D, 0], ...[0, 1, 2, 3, 4, 5].map(i => [D * Math.cos(i * PI / 10), H - D + D * Math.sin(i * PI / 10)])]
      : style === 'classic' ? [[D, 0], [D, H * .66], [D * .8, H * .68], [D * .8, H * .74], [D * .74, H * .82], [D * .52, H * .89], [D * .36, H * .94], [D * .36, H]] : [[D, 0], [D, H - .002], [D - .002, H]];
    line.push([0, H]); const spot = (u, s, [z, y]) => { const v = u + s * z; return [o[0] + t[0] * v + n[0] * z, y0 + y, o[1] + t[1] * v + n[1] * z]; };
    const tri = (...c) => { const m = v3(...c[1]).sub(v3(...c[0])).cross(v3(...c[2]).sub(v3(...c[0]))); if (m.length() < 1e-10) return; m.normalize(); for (const k of c) { P.push(...k); N.push(m.x, m.y, m.z); } };
    line.slice(1).forEach((b, i) => { const a = line[i], A = spot(0, s0, a), B = spot(L, s1, a), C = spot(L, s1, b), E = spot(0, s0, b); tri(A, B, C); tri(A, C, E);
      if (!back && b[1] > a[1]) { const f = spot(0, 0, [0, a[1]]), g = spot(0, 0, [0, b[1]]); tri(f, E, g); tri(f, A, E); } if (!next && b[1] > a[1]) { const f = spot(L, 0, [0, a[1]]), g = spot(L, 0, [0, b[1]]); tri(f, g, C); tri(f, C, B); } }); }
  if (P.length) { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(mat, g); } }
/*endSkirting*/
/*canopy*/// ---------- what hangs over the front of a shop. Each one is drawn along x with the wall at z = 0 and its front at z = R, then turned to where it looks
const FRONT = { down: 0, right: PI / 2, up: PI, left: -PI / 2 };
for (const { at: [a, b, c, e], face, kind, height, thick, drop, color, stripe } of PLAN.canopies || []) { const across = face === 'up' || face === 'down', W = M(across ? c - a : e - b) / 2, R = M(across ? e - b : c - a), H = M(height), t = M(thick), L = Math.hypot(R, M(drop)), lean = Math.atan2(M(drop), R), n = 'canopy ' + color, metal = /*frame*/FRAME || /*endFrame*/'black';
  MATS[n] ||= { c: color, r: .7 }; MATS[n + ' wood'] ||= { c: color, t: 'wood', r: .6 };
  at(across ? M(a + c) / 2 : M(face === 'right' ? a : c), 0, across ? M(face === 'down' ? b : e) : M(b + e) / 2, FRONT[face], () => { const old = mx;
    mx = old.clone().multiply(new T.Matrix4().makeTranslation(0, H, 0)).multiply(new T.Matrix4().makeRotationX(lean)).multiply(new T.Matrix4().makeTranslation(0, -H, 0));      // from here on y is H and up from its underside, and z goes along its slope
    if (kind === 'slab') pan(n, -W, W, H, H + t, 0, L);
    if (kind === 'slats') { const k = Math.min(.05, W / 4), many = Math.max(2, Math.ceil(L / .11)), ribs = Math.max(1, Math.ceil(2 * W / 1.4)), wood = n + ' wood';      // a frame, ribs from the wall to the front, and slats along the wall on top
      for (const z of [0, L - k]) bar(wood, -W, W, H, H + t, z, z + k); for (let i = 0; i <= ribs; i++) { const x = -W + (2 * W - k) * i / ribs; bar(wood, x, x + k, H, H + t * .65, k, L - k); }
      for (let i = 1; i < many; i++) { const z = L * i / many; if (z > k + .02 && z < L - k - .02) bar(wood, -W + (W > .3 ? .01 : 0), W - (W > .3 ? .01 : 0), H + t * .65, H + t, z - .0225, z + .0225); } }
    if (kind === 'shutter') { const wood = n + ' wood', many = Math.max(2, Math.round(2 * W / .16)), w = 2 * W / many, k = .02, rib = Math.min(.09, W / 3);      // boards with a gap of 4 mm on a frame, on hinges
      for (let i = 0; i < many; i++) pan(wood, -W + w * i + .002, -W + w * (i + 1) - .002, H + k, H + k + t, .01, L); for (const z of [.03, L - rib - .03]) bar(wood, -W + .02, W - .02, H, H + k, z, z + rib);
      for (const x of [-W * .7, W * .7]) bar(metal, x - .02, x + .02, H + k + t, H + k + t + .006, -.004, .16); }
    if (kind === 'awning') { const many = stripe ? Math.max(3, 2 * Math.round(W / .22) + 1) : Math.max(2, Math.round(2 * W / .22)), w = 2 * W / many, two = 'canopy ' + (stripe || color);      // an even number of stripes would end in two colours
      MATS[two] ||= { c: stripe || color, r: .7 }; for (let i = 0; i < many; i++) pan(i % 2 ? two : n, -W + w * i, -W + w * (i + 1), H, H + .006, 0, L, 'nsew');
      bar(metal, -W, W, H - .03, H - .002, L - .035, L - .008); for (const x of [-W + .02, W - .045]) bar(metal, x, x + .025, H - .03, H - .002, .01, L - .03);
      mx = old; const y = H - M(drop); for (let i = 0; i < many; i++) { const s = new T.Shape(), r = Math.min(w / 2, t * .4), x = -W + w * i; s.moveTo(x, y + .004); s.lineTo(x, y - t + r); s.quadraticCurveTo(x + w / 2, y - t - r * .55, x + w, y - t + r); s.lineTo(x + w, y + .004);      // its lower edge hangs in bows
        const g = new T.ExtrudeGeometry(s, { depth: .005, bevelEnabled: false, curveSegments: 8 }); g.translate(0, 0, R - .005); part(i % 2 ? two : n, g); } }
    mx = old; if (kind === 'shutter' || kind === 'awning') { const z = R * .72, y = H - M(drop) * .72 - (kind === 'awning' ? .02 : 0), low = Math.max(H - R * .55, y - R * .6, .3), far = Math.hypot(z, y - low); if (Math.abs(y - low) > .1) for (const x of [-W + .05, W - .05]) box(metal, x, (y + low) / 2, z / 2 + .01, .016, far, .016, { rx: Math.atan2(z, y - low) }); } }); }      // the two stays that hold it up
/*endCanopy*/
/*sign*/// ---------- signs in letters of their own, on the wall or on a board. lit: their faces glow, or they stand off the wall and light it from behind
for (const { text, at: [x, d], face, height, size, depth, weight, color, board, lit, w } of PLAN.signs || []) at(M(x), M(height), M(d), { down: 0, right: PI / 2, up: PI, left: -PI / 2 }[face], () => { const k = size / 1e6, n = 'sign ' + color, W = M(w), S = M(size), D = M(depth), from = (board ? .02 : 0) + (lit === 'behind' ? .04 : board ? 0 : .02); let u = -W / 2;
  MATS[n] ||= { c: color, r: .45 }; if (board) { const b = 'sign ' + board, e = S * .35; MATS[b] ||= { c: board, r: .45 }; pan(b, -W / 2 - e, W / 2 + e, -S * .4, S * 1.4, 0, .02); }
  for (const c of text) { const [wide, pieces] = PLAN.letters[weight][c], shapes = pieces.map(rings => { const line = r => { const out = []; for (let i = 0; i < r.length; i += 2) out.push(new T.Vector2(u + r[i] * k, r[i + 1] * k)); return out; }, s = new T.Shape(line(rings[0])); s.holes = rings.slice(1).map(r => new T.Path(line(r))); return s; });
    if (shapes.length) { const g = new T.ExtrudeGeometry(shapes, { depth: D, bevelEnabled: false }); g.translate(0, 0, from); part(n, g); if (lit === 'front') { const f = new T.ShapeGeometry(shapes); f.translate(0, 0, from + D + .001); part('lamp', f); }
      if (lit === 'behind') light(u + wide * k / 2, S / 2, from - .004, Math.max(wide * k * .7, S * .7), S * .7, 45 * S * S, [0, 0, -1]); }
    u += wide * k; }
  if (lit === 'front') light(0, S / 2, from + D + .02, Math.max(W, S), S, 9 * W * S, [0, 0, 1]);
  if (lit === 'behind') { const z = (board ? .02 : 0) + .003, r = Math.min(.35, S * .7), high = board ? S * .9 : S / 2 + r, far = board ? S * .35 : r + S / 4, X = W / 2, wash = (...p) => halos.push({ g: cur, p: p.map(([a, b]) => v3(a, b, z).applyMatrix4(mx).toArray()), c: WARM.map(v => v * .5) });      // without baked light: a glow that fades from the middle line of the letters, and around both ends
    for (const way of [1, -1]) { wash([-X, S / 2], [X, S / 2], [X, S / 2 + way * high], [-X, S / 2 + way * high]); for (const q of [1, -1]) for (let i = 0; i < 4; i++) { const p = j => [q * (X + far * Math.sin(PI * j / 8)), S / 2 + way * high * Math.cos(PI * j / 8)]; wash([q * X, S / 2], [q * X, S / 2], p(i), p(i + 1)); } } } });
/*endSign*/
// ---------- stairs to the next floor, and the railing around the opening they come up through
const RUN = { right: 0, up: PI / 2, left: PI, down: -PI / 2 };
const railing = (x0, z0, y0, x1, z1, y1, post = .018/*woodStair*/, wood/*endWoodStair*/) => { const len = Math.hypot(x1 - x0, z1 - z0), n = Math.max(1, Math.round(len / .13)), tilt = Math.atan2(y1 - y0, len); at(x0, 0, z0, -Math.atan2(z1 - z0, x1 - x0), () => {
  for (let i = 0; i <= n; i++) { const u = .02 + (len - .04) * i / n, y = y0 + (y1 - y0) * u / len, k = /*woodStair*/wood ? i % n ? .014 : .035 : /*endWoodStair*/i % n ? .007 : post; bar(/*woodStair*/wood || /*endWoodStair*/'black', u - k, u + k, y, y + .93, -k, k); } box(/*woodStair*/wood || /*endWoodStair*/'oakP', len / 2, (y0 + y1) / 2 + .95, 0, Math.hypot(len, y1 - y0) + .03, .045, .06, { rz: tilt }); }); };
/*woodStair*/const timber = c => { if (!c) return; const n = 'stair ' + c; MATS[n] ||= { c, r: .55 }; return n; }; // stairs of timber: steps between two sloped sides, open behind, and a railing of the same wood
/*endWoodStair*//*winder*/// a flat piece with straight sides, seen from above as a ring without hollows
const prism = (mat, ring, y0, y1) => { const P = [], N = [], c = [0, 1].map(j => ring.reduce((s, p) => s + p[j], 0) / ring.length), at3 = (p, y) => [M(p[0]), y, M(p[1])];
  const face = (q, m) => { const [u, v, w] = q, way = v3(...v).sub(v3(...u)).cross(v3(...w).sub(v3(...u))).dot(v3(...m)) > 0; for (const p of way ? q : [u, w, v]) { P.push(...p); N.push(...m); } };
  for (let i = 0; i < ring.length; i++) { const p = ring[i], q = ring[(i + 1) % ring.length], l = Math.hypot(q[0] - p[0], q[1] - p[1]); if (l < 1) continue;
    if (i && i < ring.length - 1) for (const [y, up] of [[y1, 1], [y0, -1]]) face([at3(ring[0], y), at3(p, y), at3(q, y)], [0, up, 0]);
    let n = [(q[1] - p[1]) / l, (p[0] - q[0]) / l]; if (n[0] * (p[0] - c[0]) + n[1] * (p[1] - c[1]) < 0) n = n.map(v => -v);
    face([at3(p, y0), at3(q, y0), at3(q, y1)], [n[0], 0, n[1]]); face([at3(p, y0), at3(q, y1), at3(p, y1)], [n[0], 0, n[1]]); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(mat, g); };
/*endWinder*//*whole*/since = marks();
/*endWhole*/for (const { flights, landings, rails, at: [a, b, c, e], rise, inside: open/*woodStair*/, color/*endWoodStair*//*winder*/, winders = []/*endWinder*/ } of PLAN.stairs) {/*woodStair*/ const wood = timber(color);/*endWoodStair*/
  for (const { rect: r, dir, h0, h1, n } of flights) { const [x0, z0, x1, z1] = r.map(M), flat = dir === 'right' || dir === 'left', L = flat ? x1 - x0 : z1 - z0, w = (flat ? z1 - z0 : x1 - x0) / 2, g = L / n, k = M(h1 - h0) / n;
    at((x0 + x1) / 2, 0, (z0 + z1) / 2, RUN[dir], () => { /*woodStair*/if (wood) { const rises = M(h1 - h0), y = M(h0) + rises / 2 - .02; for (let i = 0; i < n; i++) { const u = -L / 2 + i * g, t = M(h0) + (i + 1) * k; pan(wood, u - .02, u + g, t - .045, t, -w + .05, w - .05); } for (const z of [-w + .025, w - .025]) box(wood, 0, y, z, Math.hypot(L, rises), .28, .05, { rz: Math.atan2(rises, L) }); return; } /*endWoodStair*/for (let i = 0; i < n; i++) { const u = -L / 2 + i * g, y = M(h0) + (i + 1) * k; pan('wall', u, u + g, Math.max(0, y - k - .14), y - .035, -w, w, 't'); pan('oak', u - .02, u + g, y - .035, y, -w, w); } }); }
  for (const { rect: r, h } of landings) { const [x0, z0, x1, z1] = r.map(M); pan(/*woodStair*/wood || /*endWoodStair*/'wall', x0, x1, M(h) - .2, M(h) - .035, z0, z1, 't'); pan(/*woodStair*/wood || /*endWoodStair*/'oak', x0, x1, M(h) - .035, M(h), z0, z1); }
/*winder*/  for (const { ring, h } of winders) { const y = M(h), k = M(rise) / (flights.reduce((s, f) => s + f.n, 0) + winders.length); // steps that turn in a corner
    if (!wood) { prism('wall', ring, Math.max(0, y - k - .14), y - .035); prism('oak', ring, y - .035, y); continue; }
    prism(wood, ring, y - .045, y); // of timber: open behind, with a board along the outside
    ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length], l = M(Math.hypot(q[0] - p[0], q[1] - p[1])); if (l > .02 && [[0, a], [1, b], [0, c], [1, e]].some(([j, v]) => Math.abs(p[j] - v) < 1 && Math.abs(q[j] - v) < 1)) { const [mx, mz] = [0, 1].map(j => M((p[j] + q[j]) / 2)), u = M(a + c) / 2 - mx, v = M(b + e) / 2 - mz, flat = Math.abs(p[1] - q[1]) < 1; box(wood, mx + (flat ? 0 : Math.sign(u) * .025), y - .1, mz + (flat ? Math.sign(v) * .025 : 0), flat ? l : .05, .28, flat ? .05 : l); } }); }
/*endWinder*/  for (const r of rails) { const [x0, z0, y0, x1, z1, y1] = r.map(M); railing(x0, z0, y0, x1, z1, y1, flights.length ? .018 : .009/*woodStair*/, wood/*endWoodStair*/); }
  const w = M(c - a) * .8, l = M(e - b) * .8; cur = 'ceil'; if (!open) light(M(a + c) / 2, M(rise) + 2.2, M(b + e) / 2, w, l, 16 * w * l); cur = 'base'; } // what comes down from the floor above
// steps around a post: a slice of a ring for each step, and a wider one at the top
const slice = (mat, c, r0, r1, a, b, y0, y1) => { const n = Math.max(2, Math.ceil(Math.abs(b - a) / .14)), R = [r0, r0 + (r1 - r0) * .5, r1], P = [], N = [], p = (r, t, y) => [M(c[0]) + r * Math.cos(t), y, M(c[1]) + r * Math.sin(t)];
  const face = (q, m) => { const [u, v, w] = q, k = v3(...v).sub(v3(...u)).cross(v3(...w).sub(v3(...u))).dot(v3(...m[0])) > 0; for (const i of k ? [0, 1, 2, 0, 2, 3] : [0, 2, 1, 0, 3, 2]) { P.push(...q[i]); N.push(...(m[i] || m[0])); } };
  for (let i = 0; i < n; i++) { const s = a + (b - a) * i / n, t = a + (b - a) * (i + 1) / n; for (const j of [0, 1]) for (const [y, up] of [[y1, 1], [y0, -1]]) face([p(R[j], s, y), p(R[j + 1], s, y), p(R[j + 1], t, y), p(R[j], t, y)], [[0, up, 0]]);
    const f = [Math.cos(s), 0, Math.sin(s)], g = [Math.cos(t), 0, Math.sin(t)]; face([p(r1, s, y0), p(r1, t, y0), p(r1, t, y1), p(r1, s, y1)], [f, g, g, f]); }
  for (const [t, o] of [[a, a - b], [b, b - a]]) for (const j of [0, 1]) face([p(R[j], t, y0), p(R[j + 1], t, y0), p(R[j + 1], t, y1), p(R[j], t, y1)], [[-Math.sin(t) * Math.sign(o), 0, Math.cos(t) * Math.sign(o)]]);
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); part(mat, g); };
for (const { spiral: q, rise } of PLAN.stairs) if (q) { const D = PI / 180, H = M(rise), k = H / q.n, r0 = M(q.post), r1 = M(q.r), t = d => (q.start + q.way * d) * D, high = H + .98, m = Math.ceil(high / .4);
  for (let i = 0; i < q.n; i++) { const last = i === q.n - 1; slice('oak', q.c, r0 * .9, r1, t(q.step * (i - .5) - (i ? 1.5 : 0)), t(last ? q.sweep + q.last / 2 : q.step * (i + .5)), (i + 1) * k - .045, (i + 1) * k); }
  for (let i = 0; i < m; i++) box('black', M(q.c[0]), high * (i + .5) / m, M(q.c[1]), 2 * r0, high / m, 0, { cyl: 1, seg: 20 }); }
/*whole*/whole(since);
/*endWhole*/// the cabin of a lift, drawn on every floor it serves
for (const { inner, hole, door/*through*/, also/*endThrough*/ } of PLAN.lifts || []) { const [a, b, c, e] = inner.map(M), [p, q, r, s] = hole.map(M), H = Math.min(Math.max(2.25, DH + .12), CEIL - .06), k = .02, v = door === 'left' || door === 'right';
  pan('char', a, c, 0, .012, b, e, 'bnsew'); const side = { up: [a, c, b, b + k], down: [a, c, e - k, e], left: [a, a + k, b, e], right: [c - k, c, b, e] }, skip = { up: 'tbnew', down: 'tbsew', left: 'tbnsw', right: 'tbnse' };
  for (const n in side) { const [x0, x1, z0, z1] = side[n]; /*through*/if (n === also?.door) { const [p, q, r, s] = also.hole.map(M), o = n === 'left' || n === 'right'; for (const [u0, u1] of o ? [[b, q], [s, e]] : [[a, p], [r, c]]) if (u1 - u0 > .01) o ? pan('steel', x0, x1, 0, H, u0, u1, 'tb' + (n === 'left' ? 'w' : 'e')) : pan('steel', u0, u1, 0, H, z0, z1, 'tb' + (n === 'up' ? 'n' : 's')); continue; } /*endThrough*/if (n !== door) pan('white', x0, x1, 0, H, z0, z1, skip[n]); else for (const [u0, u1] of v ? [[b, q], [s, e]] : [[a, p], [r, c]]) if (u1 - u0 > .01) v ? pan('steel', x0, x1, 0, H, u0, u1, 'tbw'.replace('w', n === 'left' ? 'w' : 'e')) : pan('steel', u0, u1, 0, H, z0, z1, 'tb' + (n === 'up' ? 'n' : 's')); }
  const back = { up: 'down', down: 'up', left: 'right', right: 'left' }[door], [x0, x1, z0, z1] = side[back], mx0 = (x0 + x1) / 2, mz0 = (z0 + z1) / 2, sx = { left: 1, right: -1 }[back] || 0, sz = { up: 1, down: -1 }[back] || 0;
  /*through*/if (also?.door === back) v ? bar('black', a + .1, c - .1, .9, .94, e - .075, e - .045) : bar('black', c - .075, c - .045, .9, .94, b + .1, e - .1); else /*endThrough*/box('black', mx0 + sx * .06, .92, mz0 + sz * .06, v ? .03 : x1 - x0 - .2, .04, v ? z1 - z0 - .2 : .03); // hand rail, and the buttons beside the door
  const [bx, bz] = v ? [door === 'left' ? a + .25 : c - .25, /*through*/also?.door === 'up' ? e - .03 : /*endThrough*/b + .03] : [/*through*/also?.door === 'left' ? c - .03 : /*endThrough*/a + .03, door === 'up' ? b + .25 : e - .25]; box('black', bx, 1.15, bz, v ? .12 : .02, .4, v ? .02 : .12);
  cur = 'ceil'; pan('white', a, c, H, H + .03, b, e, 'tnsew'); glow((a + c) / 2 - .25, (a + c) / 2 + .25, H - .003, (b + e) / 2 - .25, (b + e) / 2 + .25); light((a + c) / 2, H - .02, (b + e) / 2, .5, .5, 14); cur = 'base'; }
// what rises above the walls in rooms with their own ceiling (ceilings.py), and the light that falls into rooms open to the floor above
cur = 'ceil';
for (const [x0, d0, x1, d1, ...h] of PLAN.rises || []) { const lo = Math.min(h[0], h[1]), H = Math.max(h[2], h[3]) - lo; quad('wall', [M(x0), M(lo), M(d0)], [M(x1 - x0), 0, M(d1 - d0)], [0, M(H), 0]);
  if (h[0] !== h[1] || h[2] !== h[3]) panels.at(-1).cut = [[0, (h[0] - lo) / H], [1, (h[1] - lo) / H], [1, (h[2] - lo) / H], [0, (h[3] - lo) / H]];/*vault*/ panels.at(-1).rise = 1;/*endVault*/ }
/*skyhole*/// openings in the ceiling: a frame on the roof around each, its bars and its glass. plane: how high its upper side is, as a + b x + c d. front: where the glass goes on down to a window
for (const [i, { ring, plane: [a, b, c], frame, rim, high, color, glass: look, front }] of (PLAN.skyholes || []).entries()) { const n = 'skyframe' + i, up = ([x, d], z) => [M(x), M(a) + b * M(x) + c * M(d) + z, M(d)], shape = r => r.map(([x, d]) => new T.Vector2(M(x), M(d))), l = Math.hypot(b, 1, c), top = [-b / l, 1 / l, -c / l]; MATS[n] = { c: color || MATS.black.c, r: .5 };
  const lay = f => { const P = [], N = []; f((p, q, r, n) => { const u = [0, 1, 2].map(k => q[k] - p[k]), v = [0, 1, 2].map(k => r[k] - p[k]), t = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; if (t[0] * n[0] + t[1] * n[1] + t[2] * n[2] < 0) [q, r] = [r, q]; P.push(...p, ...q, ...r); N.push(...n, ...n, ...n); }); const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); return g; };
  const flat = (tri, polys, z, s) => { for (const [outer, ...holes] of polys) { const all = [outer, ...holes].flat(); for (const f of T.ShapeUtils.triangulateShape(shape(outer), holes.map(shape))) tri(...f.map(i => up(all[i], z)), top.map(v => v * s)); } };
  const slab = (polys, lo, hi, inner = true) => lay(tri => { flat(tri, polys, hi, 1); flat(tri, polys, lo, -1); for (const poly of polys) for (const [k, r] of poly.entries()) { if (k && !inner) continue; const s = (r.reduce((t, p, i) => { const q = r[(i + 1) % r.length]; return t + p[0] * q[1] - q[0] * p[1]; }, 0) > 0) === !k ? 1 : -1; r.forEach((p, i) => { const q = r[(i + 1) % r.length], w = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, m = [(q[1] - p[1]) / w * s, 0, -(q[0] - p[0]) / w * s]; tri(up(p, lo), up(q, lo), up(q, hi), m); tri(up(p, lo), up(q, hi), up(p, hi), m); }); } });
  part(n, slab(rim, -M(high) - .02, .012, false)); // the shaft is on its inner side
   if (!frame) continue; part(n, slab(frame, -.05, .008));
  const panes = [lay(tri => flat(tri, [[ring]], -.02, 1))]; if (front) { const [p, q, foot] = front, L = Math.hypot(q[0] - p[0], q[1] - p[1]), w = M(L), t = [(q[0] - p[0]) / L, (q[1] - p[1]) / L], m = [t[1], 0, -t[0]], at = (u, k) => { const x = [p[0] + t[0] * u * 1000, p[1] + t[1] * u * 1000]; return k < 0 ? [M(x[0]), M(foot), M(x[1])] : up(x, -k); }; // upright glass from the window to the roof
    panes.push(lay(tri => { tri(at(0, -1), at(w, -1), at(w, .02), m); tri(at(0, -1), at(w, .02), at(0, .02), m); })); }
  for (const geo of panes) if (look) { part(look, geo); parts.at(-1).free = 1; } else glass.push({ g: cur, geo }); }
/*endSkyhole*/for (const { polys, top } of PLAN.open || []) for (const [ring] of polys) { const [x0, x1, z0, z1] = [0, 1].flatMap(k => [Math.min, Math.max].map(f => M(f(...ring.map(p => p[k]))))), w = (x1 - x0) * .7, l = (z1 - z0) * .7; light((x0 + x1) / 2, M(top) - .15, (z0 + z1) / 2, w, l, 10 * w * l); lights.at(-1).bake = 1; }
cur = 'base';
/*whole*/since = marks();
/*endWhole*/for (const { rails/*woodStair*/, color/*endWoodStair*/ } of PLAN.voids) for (const r of rails) { const [x0, z0, x1, z1] = r.map(M); railing(x0, z0, 0, x1, z1, 0/*woodStair*/, undefined, timber(color)/*endWoodStair*/); }/*whole*/ whole(since);/*endWhole*/

/*attic*/// Under a roof that starts lower than the walls, all that stands so far ends at the roof: walls, their finishes, columns and glass. What belongs to the ceiling was made to fit
if (PLAN.under) { const roofs = PLAN.under.map(({ polys, plane: [a, b, c] }) => ({ polys, a: M(a), b, c })), high = (k, x, z) => k.a + k.b * x + k.c * z;
  const within = (ring, x, z) => { let yes = false; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; if (p[1] > z !== q[1] > z && x < p[0] + (q[0] - p[0]) * (z - p[1]) / (q[1] - p[1])) yes = !yes; }); return yes; };
  const over = (x, z) => roofs.find(k => k.polys.some(([ring, ...holes]) => within(ring, x * 1000, z * 1000) && !holes.some(h => within(h, x * 1000, z * 1000))));
  const keep = (list, f) => list.flatMap((p, i) => { const next = list[(i + 1) % list.length], a = f(p), b = f(next), out = a <= 1e-6 ? [p] : []; if (a * b < -1e-12) out.push(p.map((v, k) => v + (next[k] - v) * a / (a - b))); return out; }); // the part of a shape where f is not above 0
  const stood = panels.splice(0); for (const p of stood) { if (p.g !== 'base') { panels.push(p); continue; } const [x, y, z] = p.o, [ux, uy, uz] = p.u, [vx, H, vz] = p.v;
    if (Math.abs(uy) > 1e-6 || Math.hypot(vx, vz) > 1e-6 || H < 1e-6) { const m = p.o.map((v, i) => v + (p.u[i] + p.v[i]) / 2), k = over(m[0], m[2]); if (!k || m[1] < high(k, m[0], m[2]) + .001) panels.push(p); continue; } // a flat one on top of something
    const stops = [0, 1]; roofs.forEach((k, i) => { for (const q of roofs.slice(i + 1)) { const f = t => high(k, x + ux * t, z + uz * t) - high(q, x + ux * t, z + uz * t), a = f(0), b = f(1); if (a * b < 0) stops.push(a / (a - b)); }
      const [a, b] = [0, 1].map(t => high(k, x + ux * t, z + uz * t) - y - H); if (a * b < 0) stops.push(a / (a - b)); }); // where the slope changes, and where it passes the top
    const at = stops.sort((a, b) => a - b).filter((t, i, all) => !i || t - all[i - 1] > 1e-4), bits = at.slice(1).map((t, i) => { const s = at[i], k = over(x + ux * (s + t) / 2, z + uz * (s + t) / 2), h = q => k ? (high(k, x + ux * q, z + uz * q) - y) / H : 1; return { s, t, k, a: h(s), b: h(t) }; });
    if (bits.every(q => q.a > .9999 && q.b > .9999)) { panels.push(p); continue; }
    for (const { s, t, a, b } of bits) { const w = t - s, top = Math.min(1, Math.max(a, b)); if (top < 1e-3) continue;
      const cut = keep(keep(keep(p.cut || [[0, 0], [1, 0], [1, 1], [0, 1]], q => s - q[0]), q => q[0] - t), q => q[1] - (a + (b - a) * (q[0] - s) / w)).map(q => [(q[0] - s) / w, q[1] / top]).filter((q, i, all) => { const n = all[(i + 1) % all.length]; return Math.hypot(q[0] - n[0], q[1] - n[1]) > 1e-5; });
      if (cut.length < 3) continue; const { cut: old, ...rest } = p, fours = []; for (let i = 1; i + 1 < cut.length; i += 2) fours.push([cut[0], cut[i], cut[i + 1], cut[i + 2] || cut[i + 1]]); // a panel has four corners
      const { bent } = p, mix = q => bent[0].map((n, i) => n + (bent[1][i] - n) * q), whole = cut.length === 4 && cut.every(q => q.every(v => v < 1e-5 || v > .99999));
      for (const four of fours) panels.push({ ...rest, o: [x + ux * s, y, z + uz * s], u: [ux * w, 0, uz * w], v: [0, H * top, 0], ...(whole ? {} : { cut: four }), ...(bent && { bent: [mix(s), mix(t), bent[2] + Math.hypot(ux, uz) * s] }) }); } }
  for (const list of [parts, glass]) for (const q of list) { if (q.g !== 'base') continue; const g = q.geo, names = Object.keys(g.attributes), A = names.map(n => g.attributes[n]), sizes = A.map(a => a.itemSize), P = names.indexOf('position'), out = names.map(() => []); let changed = false;
    const from = sizes.map((_, i) => sizes.slice(0, i).reduce((a, b) => a + b, 0)), X = from[P], all = A[0].count;
    for (let i = 0; i < all; i += 3) { let tri = [0, 1, 2].map(k => A.flatMap((a, n) => Array.from(a.array.slice((i + k) * sizes[n], (i + k + 1) * sizes[n])))); const mid = [0, 2].map(k => (tri[0][X + k] + tri[1][X + k] + tri[2][X + k]) / 3), k = over(...mid);
      if (k && tri.some(v => v[X + 1] > high(k, v[X], v[X + 2]) + 1e-5)) { tri = keep(tri, v => v[X + 1] - high(k, v[X], v[X + 2])); changed = true; }
      for (let j = 2; j < tri.length; j++) for (const v of [tri[0], tri[j - 1], tri[j]]) names.forEach((_, n) => out[n].push(...v.slice(from[n], from[n] + sizes[n]))); }
    if (changed) { q.geo = new T.BufferGeometry(); names.forEach((n, i) => q.geo.setAttribute(n, new T.BufferAttribute(new Float32Array(out[i]), sizes[i]))); } }
  for (const list of [parts, glass]) list.splice(0, list.length, ...list.filter(q => q.geo.attributes.position.count)); }
/*endAttic*/
// ---------- furniture: drawn around 0,0 in metres, w wide, l deep, front facing +z
const chair = () => { box('mesh', 0, .47, 0, .47, .065, .46, { r: .028 }); box('mesh', 0, .83, .23, .44, .52, .045, { r: .02, rx: .13 }); box('black', 0, .66, .275, .035, .4, .03, { rx: .1 }); box('silver', 0, .27, 0, .05, .34, 0, { cyl: 1, seg: 8 });
  for (let n = 0; n < 5; n++) { const s = n * 1.2566; box('silver', Math.sin(s) * .15, .09, Math.cos(s) * .15, .04, .03, .29, { ry: s }); box('black', Math.sin(s) * .3, .03, Math.cos(s) * .3, .05, .055, .05); } for (const s of [-1, 1]) { box('black', s * .27, .67, .03, .045, .03, .26); box('black', s * .27, .56, .06, .025, .2, .035); } };
// a wooden chair for homes: table option chairs: dining
const diningChair = () => { box('leather', 0, .455, 0, .44, .05, .43, { r: .022 }); box('oakP', 0, .42, 0, .43, .03, .42); for (const s of [-1, 1]) { box('oakP', s * .19, .21, -.18, .036, .42, .036); box('oakP', s * .19, .41, .2, .036, .82, .036, { rx: .06 }); }
  for (const y of [.62, .77]) box('oakP', 0, y, .2 + (y - .41) * .06, .4, .085, .022, { r: .01, rx: .06 }); };
const monitor = () => { box('silver', 0, .36, 0, .6, .38, .03); box('screen', 0, .375, .018, .57, .33, .006); box('silver', 0, .12, -.03, .06, .2, .02, { rx: .12 }); box('silver', 0, .008, -.02, .2, .012, .17); box('white', 0, .009, .23, .4, .014, .12); box('white', .28, .011, .23, .06, .02, .1, { r: .009 }); };
/*laptop*/// an open laptop, its screen tilted back: desk option computer: laptop
const laptop = () => at(0, 0, .12, 0, () => { box('silver', 0, .009, .04, .33, .018, .23, { r: .006 }); box('black', 0, .019, .01, .28, .002, .1); box('steel', 0, .019, .105, .11, .002, .065);
  const t = .28, up = (d, out) => [.018 + d * Math.cos(t) + out * Math.sin(t), -.075 - d * Math.sin(t) + out * Math.cos(t)], [y, z] = up(.11, 0), [sy, sz] = up(.112, .005); box('silver', 0, y, z, .33, .22, .008, { rx: -t }); box('screen', 0, sy, sz, .31, .195, .003, { rx: -t }); });
/*endLaptop*/const pens = () => { box('black', 0, .05, 0, .075, .1, 0, { cyl: 1, seg: 12 }); box('oakP', .012, .1, 0, .008, .17, .008, { rz: .1 }); box('leather', -.012, .1, .01, .008, .17, .008, { rz: -.13 }); };
/*taskLamp*/// a small glowing block, its underside and four sides: the bulb that shows under a shade
const bulb = (x, y, z, r, h) => { glow(x - r, x + r, y, z - r, z + r); for (const [a, b, u] of [[-r, -r, [2 * r, 0, 0]], [r, -r, [0, 0, 2 * r]], [r, r, [-2 * r, 0, 0]], [-r, r, [0, 0, -2 * r]]]) quad('w', [x + a, y, z + b], u, [0, h, 0], lamps); };
/*endTaskLamp*/const deskLamp = () => { box('black', 0, .01, 0, .16, .02, 0, { cyl: 1 }); box('black', 0, .18, .03, .018, .36, .018, { rx: .2 }); box('black', 0, .41, .12, .018, .26, .018, { rx: 1.1 }); box('black', 0, .42, .24, .06, .1, 0, { cyl: 1, b: .15 });/*taskLamp*/ bulb(0, .34, .24, .042, .04);/*endTaskLamp*/ };
const drawers = (x, z) => { pan('oak', x - .2, x + .2, .06, .62, z - .25, z + .25, ''); for (const s of [-1, 1]) for (const y of [.24, .43]) bar('black', x - .198, x + .198, y, y + .008, z + s * .2515 - .0015, z + s * .2515 + .0015); };
/*desk*/// three drawers under one end of a desk, in place of its legs there: desk option drawers: left or right
const pedestal = (x, l/*basics*/, up = 0/*endBasics*/) => { const z = l / 2 - .012; pan('black', x - .13, x + .13, 0, .03, -l / 2 + .04, z - .03, 'tb'); pan('oak', x - .15, x + .15, .03, .71/*basics*/ + up/*endBasics*/, -l / 2 + .01, z, 't');
  for (let i = 0; i < 3; i++) { const y = .03 + /*basics*/(1 + up / .68) * /*endBasics*/.68 * i / 3; if (i) bar('black', x - .148, x + .148, y - .002, y + .002, z, z + .0015); bar('black', x - .06, x + .06, y + .15, y + .162, z + .002, z + .016); } };
/*endDesk*/const legs = (x, z0, z1, h) => { for (const z of [z0, z1 - .048]) bar('black', x - .025, x + .025, 0, h, z, z + .048); bar('black', x - .025, x + .025, h - .05, h, z0, z1); bar('black', x - .025, x + .025, 0, .04, z0, z1); };
// is a point inside a ring, the building outline?
const within = (r, x, z) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [a, b] = r[i].map(M), [p, q] = r[j].map(M); if (b > z !== q > z && x < (p - a) * (z - b) / (q - b) + a) c = !c; } return c; }, inside = (x, z) => within(PLAN.outline, x, z);
const walls = PLAN.solid.map(r => r.map(M)), inWall = (x, z) => walls.some(r => x > r[0] - .02 && x < r[2] + .02 && z > r[1] - .02 && z < r[3] + .02) || PLAN.leans.some(r => within(r, x, z));
const plant = (e, y = 0, s = .34) => { box('pot', 0, y + s * e * .475, 0, s * e, s * e * .95, 0, { cyl: 1, b: s * e * .78, seg: 18 }); const n = e < .5 ? 10 : 24, inv = mx.clone(), p0 = v3();
  for (let i = 0; i < n; i++) { const L = (.62 + .45 * rnd()) * e * (e < .5 ? .75 : 1), W = .21 * e, b = .2 + .85 * rnd(), turn = i * 2.4 + rnd() * .4, P = [], mid = h => [0, L * (h * .95 - b * h * h * .55), L * b * h * h + L * .12 * h], wd = h => W * Math.sin(PI * Math.min(1, .12 + h * .88)) * .5, pt = (h, d) => { const q = mid(h); return [d * wd(h), q[1] + (d ? .012 * L : 0), q[2]]; };
    for (let h = 0; h < 4; h++) for (const u of [-1, 1]) { const q = [pt(h / 4, 0), pt(h / 4, u), pt((h + 1) / 4, u), pt((h + 1) / 4, 0)]; for (const k of u > 0 ? [0, 2, 1, 0, 3, 2] : [0, 1, 2, 0, 2, 3]) P.push(...q[k]); }
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(P.map((_, k) => [0, .92, .39][k % 3]), 3)); g.rotateY(turn);
    let k = 1; for (; k > .3; k *= .8) { let hit = false; for (let j = 0; j < P.length && !hit; j += 3) { p0.fromArray(g.attributes.position.array, j); p0.x *= k; p0.z *= k; p0.applyMatrix4(inv); hit = inWall(p0.x, p0.z) || !inside(p0.x, p0.z); } if (!hit) break; } if (k <= .3) continue;
    g.scale(k, (1 + k) / 2, k); g.translate(0, y + s * e * .9, 0); part(i % 3 ? 'leaf' : 'leaf2', g); } };
const sofaBits = (w, l, seats, f = 'fabric') => { box(f, 0, .22, 0, w, .2, l, { r: .04 }); box(f, 0, .52, -l / 2 + .11, w, .5, .2, { r: .07 }); for (const s of [-1, 1]) box(f, s * (w / 2 - .095), .37, 0, .19, .4, l, { r: .07 }); const k = (w - .4) / seats; for (let i = 0; i < seats; i++) box(f, -w / 2 + .2 + k * (i + .5), .4, .1, k - .01, .15, l - .24, { r: .05 }); four((a, b) => box('black', a * (w / 2 - .11), .06, b * (l / 2 - .08), .04, .12, .04)); };
const stool = () => { box('leather', 0, .68, 0, .32, .05, .34, { r: .02 }); four((a, b) => box('oakP', a * .13, .335, b * .14, .028, .67, .028, { rx: -b * .07, rz: a * .07 })); for (const s of [-1, 1]) box('black', s * .14, .28, 0, .015, .015, .3); };
const byWindow = (w, z) => [-.5, 0, .5].some(k => { const q = v3(k * w, 0, z).applyMatrix4(mx); return PLAN.windows.some(({ pose, at: [a, b, c, e], z1 }) => { const p = pose ? q.clone().sub(v3(M(pose[0]), 0, M(pose[1]))).applyAxisAngle(v3(0, 1, 0), pose[2] * PI / 180) : q; return z1 > 1100 && p.x > M(a) - .05 && p.x < M(c) + .05 && p.z > M(b) - .05 && p.z < M(e) + .05; }); }); // no mirror across a window
/*bath*/// ---------- bathrooms: ceramics with real curves
// A skin over rings that lie above one another. Each ring is [height, half width, how far it goes back, how far forward, and how square its
// back and its front are: 2 is an ellipse, 8 a square with round corners]. The last value moves it forward. One number closes the skin at that height.
const skinned = (mat, x, z, rings, n = 40) => { const P = [], I = [], S = [];
  const ring = ([y, rx, zb, zf, eb = 2, ef = eb, mid = 0], f = 1) => { S.push([P.length / 3, n]); for (let i = 0; i < n; i++) { const a = i / n * 2 * PI, c = Math.cos(a), s = Math.sin(a), e = 2 / (s < 0 ? eb : ef), k = (v, p) => Math.sign(v) * Math.abs(v) ** p; P.push(x + f * rx * k(c, e), y, z + mid + f * (s < 0 ? zb : zf) * k(s, e)); } };
  const flat = (r, last) => { for (const f of last ? [1, .55, 0] : [0, .55, 1]) f ? ring(r, f) : (S.push([P.length / 3, 1]), P.push(x, r[0], z + (r[6] || 0))); }; // a lid of its own corners, so that it is shaded flat
  rings.forEach((r, i) => typeof r !== 'number' ? ring(r) : flat([r, ...rings[i ? i - 1 : 1].slice(1)], i));
  for (let j = 0; j + 1 < S.length; j++) { const [p, u] = S[j], [q, v] = S[j + 1]; for (let i = 0; i < n; i++) { const k = (i + 1) % n; if (u > 1 && v > 1) I.push(p + i, q + i, q + k, p + i, q + k, p + k); else if (u > 1) I.push(p + i, q, p + k); else I.push(p, q + i, q + k); } }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setIndex(I); g.computeVertexNormals(); part(mat, g); };
// a block with round corners and soft edges at its top and bottom
const slab = (mat, x, y0, y1, z, w, l, e = 8, r = .008) => skinned(mat, x, z, [y0, ...[[0, r], [r * .3, r * .3], [r, 0]].map(([h, d]) => [y0 + h, w / 2 - d, l / 2 - d, l / 2 - d, e]), ...[[r, 0], [r * .3, r * .3], [0, r]].map(([h, d]) => [y1 - h, w / 2 - d, l / 2 - d, l / 2 - d, e]), y1]);
const pipe = (mat, points, d, n = 14) => part(mat, new T.TubeGeometry(new T.CatmullRomCurve3(points.map(p => v3(...p))), n, d / 2, 12));
const round = (mat, x, y, z, d, h, o = {}) => box(mat, x, y, z, d, h, 0, { cyl: 1, seg: 28, ...o });
// a mixer tap that stands at x, y, z and reaches forward, its lever on top
const mixer = (mat, x, y, z, h, far = .13) => { round(mat, x, y + .004, z, .05, .008); round(mat, x, y + h / 2, z, .034, h); round(mat, x, y + h + .009, z, .036, .014); box(mat, x, y + h + .022, z + .022, .014, .008, .075, { r: .003, rx: -.12 });
  pipe(mat, [[x, y + h * .72, z], [x, y + h * .8, z + far * .35], [x, y + h * .8, z + far * .75], [x, y + h * .66, z + far]], .02); };
/*vanity*/// a tall tap that stands at the right of a bowl. Its straight spout reaches to the left, over the bowl
const besideTap = (mat, x, y, z, h, far) => { const s = y + h * .8; round(mat, x, y + .003, z, .046, .006); round(mat, x, y + h / 2, z, .032, h); box(mat, x - far / 2, s, z, far, .018, .022, { r: .004 }); box(mat, x - far + .011, s - .02, z, .022, .04, .022, { r: .004 }); box(mat, x - .045, y + h - .014, z, .09, .008, .012, { r: .003 }); };
/*endVanity*//*tint*/// clear glass in a colour of its own: light goes through it
const tinted = o => { if (!o.tint) return; const n = 'tint ' + o.tint; MATS[n] ||= { c: o.tint, r: .06, clear: .55 }; return n; };
/*endTint*/// a bowl that stands on a worktop: an oval cup with a thin rim and its drain
const bowl = (x, y, z, rx, rz, h, metal/*tint*/, glassy/*endTint*/) => { const r = (k, f, m = 0) => [y + h * k, rx * f - m, rz * f - m, rz * f - m];
  skinned(/*tint*/glassy || /*endTint*/'china', x, z, [y, r(0, .5), r(.05, .57), r(.25, .75), r(.55, .91), r(.85, .985), r(.97, 1), r(1, 1, .004), r(1, 1, .009), r(.96, 1, .013), r(.8, .97, .014), r(.5, .87, .014), r(.27, .68, .014), r(.17, .42, .012), r(.15, .2), y + h * .15], 48);
  round(metal, x, y + h * .15 + .002, z, .042, .005); };
// a mirror on the wall behind, its glass r half as wide and top at y1. An arch is round from y1 - r up. The tour gives it a real reflection
const looking = (x, y0, y1, z, r, arch, frame) => { const s = arch ? y1 - r : y1, edge = (Q, d) => { Q.moveTo(x - r - d, y0 - d); Q.lineTo(x + r + d, y0 - d); Q.lineTo(x + r + d, arch ? s : s + d); arch ? Q.absarc(x, s, r + d, 0, PI, false) : Q.lineTo(x - r - d, s + d); Q.lineTo(x - r - d, y0 - d); return Q; }, ring = edge(new T.Shape(), .012); ring.holes.push(edge(new T.Path(), -.001));
  const g = new T.ExtrudeGeometry(ring, { depth: .024, bevelEnabled: false, curveSegments: 28 }); g.translate(0, 0, z); part(frame, g);
  const glass = new T.ShapeGeometry(edge(new T.Shape(), 0), 28); glass.translate(0, 0, z + .016); part('mirror', glass); mirrors.push({ g: cur, m: mx.toArray(), x, y0, y1, z: z + .0168, r, arch }); };
// a round light on the wall behind: a dish of metal with a dome of milk glass
const wallLight = (x, y, z, metal) => { round(metal, x, y, z + .011, .14, .022, { rx: PI / 2, b: .128 }); const g = new T.SphereGeometry(.052, 28, 10, 0, 2 * PI, 0, PI / 2); g.scale(1, .62, 1); g.rotateX(PI / 2); g.translate(x, y, z + .022); part('lamp', g);
  light(x, y, z + .062, .09, .09, 1.5, [0, 0, 1]); for (const s of [-1, 1]) light(x, y + s * .062, z + .036, .08, .03, .35, [0, s, .25]); };
const bottle = (x, y, z) => { round('amber', x, y + .058, z, .058, .116); round('amber', x, y + .124, z, .024, .016, { b: .054 }); round('black', x, y + .143, z, .02, .024); box('black', x + .012, y + .163, z, .046, .008, .012); round('paper', x, y + .058, z, .0592, .056); };
const towels = (x, y, z, w, l, n) => { for (let i = 0; i < n; i++) for (const s of [0, 1]) box('linen', x + (i % 2 ? .004 : 0), y + .017 + i * .064 + s * .031, z - s * .004, w, .031, l, { r: .0145 }); };
const reflects = (o, normal) => o.mirror || normal, twice = w => w >= 1.4 ? [-w / 4, w / 4] : [0];
// a floating vanity in wood: a drawer, an open shelf with a light over it, a bowl with a brass tap, a mirror, and from 1000 wide two round lights
const vanity = (w, l, o) => { const k = -l / 2, f = l / 2, lit = w >= 1 && o.wall_lights !== false, two = twice(w).length > 1, t = .02, W = w / 2;
  pan('oak', -W, W, .8, .835, k, f); pan('oak', -W, -W + t, .3, .8, k, f, 't'); pan('oak', W - t, W, .3, .8, k, f, 't'); pan('oak', -W, W, .27, .3, k, f); pan('oak', -W + t, W - t, .3, .8, k, k + .012, 'ntbew');
  const n = two ? 2 : 1, d = (w - 2 * t) / n; for (let i = 0; i < n; i++) pan('oak', -W + t + d * i + .002, -W + t + d * (i + 1) - .002, .53, .782, k, f - .004, 'n'); pan('black', -W + t, W - t, .53, .8, f - .03, f - .028, 'tbnew');
  glow(-W + .05, W - .05, .528, k + .03, k + .045); light(0, .52, k + .05, w - .1, .02, 1.6 * w, [0, -1, .3]);
  const X = lit && !two ? -.05 : 0; for (const x of twice(w)) { const c = x + X, rx = Math.min(.24, W * .62 / n), rz = Math.min(.185, l * .4); bowl(c, .835, .02, rx, rz, .13, 'brass'/*tint*/, tinted(o)/*endTint*/); two || w < .75 ? mixer('brass', c, .835, k + .05, .25, .15) : /*vanity*/besideTap('brass', c + rx + .045, .835, -.02, .3, .16)/*endVanity*/; if (!two && w >= .75) continue; }
  bottle(-W + .09, .835, k + .11); if (w >= .75) { towels(-W + .06 + .18, .3, k + .22, .34, .27, 2); towels(W - .28, .3, k + .22, .2, .2, 2); bottle(W - .11, .3, k + .2); }
  const m = reflects(o, 'arched'), R = /*vanity*/lit ? Math.min(.4, W - .15) : Math.min(.38, W - .06)/*endVanity*/, at0 = lit ? (two ? 0 : X - .04) : 0; if (m !== 'none' && !byWindow(2 * R, k)) looking(at0, 1.04, /*vanity*/2.27/*endVanity*/, k, two && m === 'square' ? W * .72 : R, m === 'arched', 'brass');
  if (lit) for (const y of [1.5, 1.78]) for (const s of two ? [-1, 1] : [1]) wallLight(two ? s * (W - .12) : Math.min(W - .085, at0 + R + .13), y, k, 'brass'); };
// a washbasin on a cabinet with two drawers that hangs on the wall. Narrow ones are one piece of china; from 750 wide a bowl stands on a worktop
const washbasin = (w, l, o) => { const k = -l / 2, f = l / 2, W = w / 2, wide = w >= .75, top = wide ? .82 : .85, low = .4;
  pan('oak', -W, W, low, wide ? .79 : .76, k, f - .02, wide ? '' : 't'); pan('black', -W + .01, W - .01, low + .01, wide ? .79 : .76, f - .02, f - .019, 'tbnew');
  const mid = (low + (wide ? .79 : .76)) / 2; for (const [a, b] of [[low, mid - .008], [mid + .008, (wide ? .79 : .76) - .012]]) pan('oak', -W, W, a, b, f - .018, f, 'n');
  if (wide) { pan('stone', -W, W, .79, top, k, f); for (const x of twice(w)) { bowl(x, top, .025, Math.min(.23, w * .3), Math.min(.18, l * .38), .125, 'silver'/*tint*/, tinted(o)/*endTint*/); mixer('silver', x, top, k + .05, .235, .14); } }
  else { const c = .035, b = Math.min(.13, l * .28), z = (b - c) / 2, a = W - c, d = l / 2 - (b + c) / 2, e = (y, q, sq) => [y, a - q, d - q, d - q, sq, sq, z];
    skinned('china', 0, 0, [[.755, W - .006, f - .006, f - .006, 14], [.757, W - .002, f - .002, f - .002, 14], [.763, W, f, f, 14], [top - .008, W, f, f, 14], [top - .002, W - .002, f - .002, f - .002, 14], [top, W - .008, f - .008, f - .008, 14], e(top, .004, 6), e(top, 0, 6), e(top - .004, .004, 6), e(top - .014, .008, 6), e(top - .06, .018, 5), e(top - .1, .04, 4), e(top - .118, .08, 3), [top - .124, .03, .03, .03, 2, 2, z]], 56); round('china', 0, top - .124, z, .066, .004); round('silver', 0, top - .12, z, .044, .005);
    mixer('silver', 0, top, k + b * .48, .15, Math.min(.12, l * .26)); round('silver', 0, top - .03, z - d + .0135, .022, .004, { rx: PI / 2 }); }
  const m = reflects(o, 'square'), r = Math.min(w * .46, wide ? w * .46 : .3, .75); if (m !== 'none' && !byWindow(2 * r, k)) m === 'arched' ? looking(0, 1.12, 2.08, k, Math.min(r, .38), 1, 'black') : looking(0, 1.12, 1.95, k, r, 0, 'black'); };
// a toilet with a closed skirt, its seat and lid down, and a cistern with two buttons
const toilet = (w, l) => { const k = -l / 2, f = l / 2, W = w / 2, deep = Math.min(.17, l * .3), nose = Math.min(W * 1.12, (l - deep) * .62), z = f - nose, back = z - k, seat = z - (k + deep) - .012;
  const e = (y, a, b) => [y, W * a, back - .004, nose - b, 7, 2.15]; skinned('china', 0, z, [e(0, .72, .085), e(.012, .72, .085), e(.1, .73, .082), e(.2, .78, .066), e(.29, .88, .034), e(.345, .955, .01), e(.375, .975, .004), e(.388, .97, .006), e(.394, .95, .014), .394], 48);
  const s = (y, d) => [y, W - d, seat - d, nose - d, 5, 2.15], flat = (a, b) => skinned('china', 0, z, [a, s(a, .012), s(a + .001, .006), s(a + .006, .001), s(b - .006, .001), s(b - .002, .005), s(b, .014), b], 48); flat(.398, .414); flat(.417, .439);
  for (const x of [-1, 1]) round('silver', x * W * .42, .42, k + deep + .02, .02, .07, { rz: PI / 2 });
  slab('china', 0, .39, .775, k + deep / 2, w * .94, deep - .012, 9, .012); slab('china', 0, .778, .803, k + deep / 2, w * .97, deep, 9, .008); round('silver', 0, .8045, k + deep / 2, .058, .005); box('black', 0, .8072, k + deep / 2, .0016, .0006, .054); };
/*endBath*//*tub*/// a bathtub that stands free: an oval shell that widens to its rim, and behind it a tap that stands on the floor. As ring() in tubs.py
const bathtub = (w, l, o) => { const back = .14, h = M(o.height || 580), z = back / 2, a = w / 2, b = (l - back) / 2, metal = { black: 'black', brass: 'brass' }[o.metal] || 'silver', e = 2.5;
  const r = (y, f, d = 0) => [y, a * f - d, b * f - d, b * f - d, e]; skinned(/*tint*/tinted(o) || /*endTint*/'china', 0, z, [0, r(0, .74), r(.012, .765), r(h * .2, .81), r(h * .5, .88), r(h * .8, .955), r(h - .03, .992), r(h - .01, 1), r(h - .002, 1, .006), r(h, 1, .016), r(h - .003, 1, .032), r(h - .014, 1, .042), r(h * .75, .94, .044), r(h * .5, .88, .046), r(h * .3, .8, .05), r(.13, .7, .055), r(.1, .55, .055), r(.09, .3), .09], 64);
  round(metal, 0, .092, z, .056, .006); const k = -l / 2 + .045, y = h + .3; round(metal, 0, .006, k, .09, .012); pipe(metal, [[0, .01, k], [0, y - .08, k], [0, y, k + .03], [0, y + .01, k + .1], [0, y - .01, k + .2], [0, y - .05, k + .215]], .03, 40);
  for (const s of [-1, 1]) round(metal, s * .045, h + .12, k, .034, .05, { rz: PI / 2 }); };
/*endTub*//*shower*/// a level floor with a drain, a rain head on an arm, a thermostat with a hand shower on its rail, a small shelf, and glass 2.05 high in a slim frame
const showerBits = (w, l, o) => { const k = -l / 2, f = l / 2, W = w / 2, m = o.metal, x = M(o.head || 0), H = 2.05, G = o.G, d = Math.min(.4, W - Math.abs(x) - .06), far = Math.min(.45, l / 2), T = .008;
    pan('stone', -W, W, 0, .012, k, f, 'b'); bar('steel', x - d, x + d, .012, .0135, k + .06, k + .11); bar('black', x - d + .006, x + d - .006, .0135, .0138, k + .082, k + .088);
    round(m, x, 2.2, k + .006, .06, .012, { rx: PI / 2 }); pipe(m, [[x, 2.2, k], [x, 2.2, k + far * .5], [x, 2.2, k + far - .03], [x, 2.185, k + far]], .022); round(m, x, 2.165, k + far, .036, .03); round(m, x, 2.145, k + far, .25, .012); round('black', x, 2.1385, k + far, .225, .001);
    box(m, x, 1.08, k + .055, .28, .042, .042, { r: .018 }); for (const s of [-1, 1]) { round(m, x + s * .075, 1.08, k + .018, .055, .036, { rx: PI / 2 }); round(m, x + s * .158, 1.08, k + .055, .048, .04, { rz: PI / 2 }); }
    const u = x + .24; round(m, u, 1.55, k + .05, .02, .75); for (const y of [1.19, 1.91]) round(m, u, y, k + .025, .026, .05, { rx: PI / 2 }); box(m, u, 1.76, k + .068, .034, .05, .04, { r: .008 }); pipe(m, [[u, 1.62, k + .085], [u, 1.74, k + .095], [u, 1.82, k + .13]], .022); round(m, u, 1.832, k + .142, .1, .02, { rx: -.95 + PI }); pipe(m, [[u, 1.62, k + .085], [u + .03, 1.2, k + .11], [u - .05, .82, k + .1], [x + .04, .9, k + .07], [x + .02, 1.06, k + .055]], .012, 36);
    if (x - .55 > -W + .02 || W - .3 > .5) { const a = Math.max(-W + .03, x - .55); if (a + .3 < x - .16) { bar(m, a, a + .3, 1.1, 1.108, k, k + .11); bottle(a + .08, 1.108, k + .055); bottle(a + .2, 1.108, k + .055); } }
    const sheet = (a, b, z) => { pane(a + .004, b - .004, .02, H, z - T / 2, z + T / 2); bar(m, a + .004, b - .004, H, H + .006, z - .006, z + .006); for (const e of [a + .001, b - .005]) bar(m, e, e + .004, .02, H, z - .006, z + .006); }, q = o.panel, c = o.door, z = f - .018;
    if (q) { const [a, b] = q.map(M); sheet(a, b, z); bar(m, a, b, .012, .024, z - .009, z + .009); for (const [e, s] of [[a, 1], [b, -1]]) if (Math.abs(e) > W - .001) bar(m, Math.min(e, e + s * .016), Math.max(e, e + s * .016), .012, H, z - .009, z + .009); /*steady*/if (!c) { const s = Math.abs(a) > Math.abs(b) - .001 && a < 0 && b < W - .001 ? 1 : -1, e = -s * W, r = Math.min((b - a) * .5, l * .5, .45); at(e + s * r / 2, 0, z - r / 2, -s * PI / 4, () => box(m, 0, H - .01, 0, r * Math.SQRT2 - .017, .016, .016)); } } // the bar at the top holds the glass to the wall it starts from, across the corner: the wall at the back can have a window
    if (c) { const [a, b] = c.map(M), e = M(o.hinge), s = e > 0 ? -1 : 1, g = e + s * (b - a - .07); sheet(a, b, z); for (const y of [.3, 1.75]) bar(m, Math.min(e, e + s * .035), Math.max(e, e + s * .035), y, y + .11, z - .011, z + .011); for (const t of [-1, 1]) { bar(m, g - .008, g + .008, .9, 1.25, z + t * .045 - .008, z + t * .045 + .008); for (const y of [.93, 1.21]) bar(m, g - .006, g + .006, y - .006, y + .006, Math.min(z, z + t * .04), Math.max(z, z + t * .04)); } }
    for (const s of [-1, 1]) if (G.includes(s < 0 ? 'left' : 'right')) { const e = s * (W - .018); pane(e - T / 2, e + T / 2, .02, H, k + .004, f - .03); bar(m, e - .006, e + .006, H, H + .006, k, f - .027); bar(m, e - .009, e + .009, .012, .024, k, f - .027); bar(m, e - .009, e + .009, .012, H, k, k + .016); } };
/*endShower*/const MAKE = {
  desk: (w, l, o) => { /*basics*/const up = o.height ? M(o.height) - .745 : 0; /*endBasics*//*desk*/const k = o.drawers === 'right' ? 1 : o.drawers === 'left' ? -1 : 0, c = -k * .15; /*endDesk*/pan('oak', -w / 2, w / 2, .71/*basics*/ + up/*endBasics*/, .745/*basics*/ + up/*endBasics*/, -l / 2, l / 2); for (const s of [-1, 1]) /*desk*/if (s === k) pedestal(s * (w / 2 - .15), l/*basics*/, up/*endBasics*/); else /*endDesk*/legs(s * (w / 2 - .045), -l / 2 + .013, l / 2 - .013, .71/*basics*/ + up/*endBasics*/); at(0/*desk*/ + c/*endDesk*/, .745/*basics*/ + up/*endBasics*/, -.1, 0, /*laptop*/o.computer === 'laptop' ? laptop : /*endLaptop*/monitor); if (w > 1.1) { at(w / 2 - .17, .745/*basics*/ + up/*endBasics*/, -l / 2 + .17, 0, pens); /*desk*/if (o.lamp !== false) /*endDesk*/at(-w / 2 + .2, .745/*basics*/ + up/*endBasics*/, -l / 2 + .2, .5, deskLamp); } at(.03/*desk*/ + c/*endDesk*/, 0, l / 2 + .28, (rnd() - .5) * .35, /*basics*/o.chairs === 'none' ? () => { } : o.chairs === 'dining' ? diningChair : /*endBasics*/chair); },
  bench: (w, l, o) => { const n = o.seats || Math.max(1, Math.round(w / 1.2)), k = w / n, h = l / 2; pan('oak', -w / 2 + .01, w / 2 - .01, .74, 1.1, -.012, .012, 'b'); for (const s of [-1, 1]) pan('oak', -w / 2, w / 2, .71, .742, s > 0 ? .003 : -h, s > 0 ? h : -.003);
    for (let i = 0; i <= n; i++) { const x = Math.min(Math.max(-w / 2 + i * k, -w / 2 + .025), w / 2 - .025); legs(x, -h + .012, h - .012, .71); }
    for (let i = 0; i < n; i++) for (const s of [1, -1]) at(-w / 2 + k * (i + .5), 0, s * h / 2, s > 0 ? 0 : PI, () => { at(0, .742, -.1, 0, monitor); at(0, 0, h / 2 + .25, (rnd() - .5) * .35, /*basics*/o.chairs === 'none' ? () => { } : o.chairs === 'dining' ? diningChair : /*endBasics*/chair); drawers(k / 2 - .26, 0); if ((i + (s > 0)) % 2) at(k / 2 - .2, .742, -.14, 0, pens); else if (o.plants !== false && i % 2 === (s > 0 ? 1 : 0)) at(-k / 2 + .18, 0, -.12, 0, () => plant(.3, .742, .4)); }); },
  divider: (w, l/*basics*/, o/*endBasics*/) => pan('oak', -w / 2, w / 2, 0, /*basics*/o.height ? M(o.height) : /*endBasics*/1.3, -l / 2, l / 2),
  sofa: (w, l/*basics*/, o/*endBasics*/) => { sofaBits(w, l, /*basics*/o.seats || /*endBasics*/Math.max(1, Math.round((w - .4) / .56))); box('leather', w / 2 - .39, .64, -l / 2 + .3, .42, .36, .13, { r: .05, rx: -.25 }); },
  coffee_table: (w, l/*basics*/, o/*endBasics*/) => {/*basics*/ const up = o.height ? M(o.height) - .4 : 0;/*endBasics*/ pan('oak', -w / 2, w / 2, .36/*basics*/ + up/*endBasics*/, .4/*basics*/ + up/*endBasics*/, -l / 2, l / 2); four((a, b) => box('black', a * (w / 2 - .035), .18/*basics*/ + up / 2/*endBasics*/, b * (l / 2 - .035), .03, .36/*basics*/ + up/*endBasics*/, .03)); },
  table: (w, l, o) => { /*basics*/const up = o.height ? M(o.height) - .75 : 0; /*endBasics*/const dine = o.chairs === 'dining', seat = dine ? diningChair : chair, n = o.seats || Math.max(1, Math.round(w / .85)); pan('oak', -w / 2, w / 2, .71/*basics*/ + up/*endBasics*/, .75/*basics*/ + up/*endBasics*/, -l / 2, l / 2); four((a, b) => box('black', a * (w / 2 - .33), .355/*basics*/ + up / 2/*endBasics*/, b * (l / 2 - .08), .055, .71/*basics*/ + up/*endBasics*/, .05)); box('black', 0, .675/*basics*/ + up/*endBasics*/, 0, w - .66, .07, .05); for (let i = 0; i < n; i++) for (const s of [-1, 1]) at(-w / 2 + w * (i + .5) / n, 0, s * (l / 2 + .27), s > 0 ? 0 : PI, () => at(0, 0, 0, (rnd() - .5) * (dine ? .12 : .35), seat)); if (o.ends) for (const s of [-1, 1]) at(s * (w / 2 + .2), 0, 0, s * PI / 2, seat); },
  rug: (w, l) => pan('rug', -w / 2, w / 2, .003, .012, -l / 2, l / 2),
  box: (w, l, o) => { const h = M(o.height || 750), y = M(o.above_floor || 0); pan(o.material || 'oak', -w / 2, w / 2, y, y + h, -l / 2, l / 2); },
/*bath*/  basin: (w, l, o) => o.design === 'vanity' ? vanity(w, l, o) : washbasin(w, l, o),
  wc: (w, l) => toilet(w, l),
/*endBath*/
/*tub*/  tub: (w, l, o) => bathtub(w, l, o),
/*endTub*//*shower*/  // a shower's glass and where you stand, in mm from its middle, as parts() in showers.py
  shower: (w, l, o) => { const mm = w * 1000, side = o.opening === 'left' ? -1 : 1, G = Array.isArray(o.glass) ? o.glass : [o.glass || 'front'], front = G.includes('front'), up = (a, b) => [a, b].sort((p, q) => p - q), edge = side * (mm / 2 - (mm > 800 ? 700 : mm));
    showerBits(w, l, { G, metal: { black: 'black', brass: 'brass' }[o.metal] || 'silver', hinge: side * mm / 2, ...(mm >= 1200 ? { head: -side * (mm / 2 - Math.min(500, mm * .32)), panel: front && up(-side * mm / 2, side * (mm / 2 - Math.min(700, Math.max(500, mm * .45)))) } : front && { door: up(edge, side * mm / 2), panel: mm > 800 && up(-side * mm / 2, edge) }) }); },
/*endShower*/  counter: (w, l) => { pan('oak', -w / 2, w / 2, .08, .84, -l / 2, l / 2 - .02); pan('stone', -w / 2, w / 2, .84, .88, -l / 2, l / 2); const n = Math.max(1, Math.round(w / .5)); for (let i = 1; i < n; i++) box('black', -w / 2 + w * i / n, .46, l / 2 - .019, .006, .74, .004); },
  kitchen: (w, l) => { const z = l / 2, u = -l / 2 + .355; pan('char', -w / 2, w / 2, 0, .87, -l / 2, z - .015); pan('stone', -w / 2, w / 2, .87, .91, -l / 2, z); pan('char', -w / 2, w / 2, 1.5, 2.3, -l / 2, u); const n = Math.max(1, Math.round(w / .5)); for (let i = 1; i < n; i++) { const x = -w / 2 + w * i / n; box('black', x, .47, z - .0125, .006, .78, .005); box('black', x, 1.905, u + .0025, .006, .77, .005); }
    box('black', 0, .807, z - .0125, w - .02, .015, .005); box('black', w * .25, .916, 0, .5, .008, .44); box('steel', -w * .2, .915, .02, .5, .01, .42); box('silver', -w * .2, 1.06, -l / 2 + .1, .025, .3, .025); box('silver', -w * .2, 1.2, -l / 2 + .18, .025, .02, .17); glow(-w / 2 + .03, w / 2 - .03, 1.498, u - .035, u - .01); light(0, 1.48, u - .05, w - .1, .04, w * .95); if (w > 1.8) at(-w / 2 + .2, 0, -.05, 0, () => plant(.3, .91, .4)); },
  fridge: (w, l) => { pan('char', -w / 2, w / 2, 0, 2.3, -l / 2, l / 2 - .02); for (const s of [-1, 1]) { const a = s < 0 ? -w / 2 + .01 : .006; pan('steel', a, a + w / 2 - .016, .05, 1.78, l / 2 - .02, l / 2 - .006, 'n'); box('black', s * .035, 1.05, l / 2 + .008, .016, .7, .026); } },
  cupboard: (w, l/*basics*/, o/*endBasics*/) => { pan('oak', -w / 2, w / 2, 0, /*basics*/o.height ? M(o.height) : /*endBasics*/2.1, -l / 2, l / 2); const n = Math.max(1, Math.round(w / .5)); for (let i = 1; i < n; i++) box('black', -w / 2 + w * i / n, /*basics*/o.height ? M(o.height) / 2 : /*endBasics*/1.05, l / 2 + .002, .006, /*basics*/o.height ? M(o.height) - .05 : /*endBasics*/2.05, .004); for (let i = 0; i < n; i++) box('black', -w / 2 + w * (i + (i % 2 ? .12 : .88)) / n, /*basics*/o.height < 1800 ? M(o.height) / 2 : /*endBasics*/1.05, l / 2 + .012, .014, .3, .02); },
/*locker*/  // a row of steel lockers on a plinth: a door about every 600 mm, with three slots for air near its top and a handle
  locker: (w, l, o) => { const h = M(o.height || 1800), z = l / 2, n = Math.max(1, Math.round(w / .6)), k = w / n; pan('locker', -w / 2, w / 2, .1, h, -z, z, 'b'); pan('black', -w / 2 + .02, w / 2 - .02, 0, .1, -z + .02, z - .03, 'tb');
    for (let i = 0; i < n; i++) { const x = -w / 2 + k * (i + .5); if (i) bar('black', x - k / 2 - .003, x - k / 2 + .003, .12, h - .02, z, z + .002); for (const y of [.13, .17, .21]) bar('black', x - k * .2, x + k * .2, h - y, h - y + .01, z, z + .002); bar(/*frame*/FRAME || /*endFrame*/'black', x + k * .34, x + k * .34 + .022, h * .5 - .1, h * .5 + .1, z, z + .03); } },
/*endLocker*/  cabinet: (w, l, o) => { pan('oak', -w / 2, w / 2, 0, .72, -l / 2, l / 2); const n = Math.max(1, Math.round(w / .5)); for (let i = 1; i < n; i++) box('black', -w / 2 + w * i / n, .375, l / 2 + .0015, .006, .65, .003); },
  bar: (w, l, o) => { pan('oak', -w / 2, w / 2, 1, 1.04, -l / 2, l / 2); pan('char', -w / 2 + .02, w / 2 - .02, 0, 1, -l / 2, l / 2 - .06, 't'); const n = o.seats ?? Math.max(1, Math.round(w / .48)); for (let i = 0; i < n; i++) at(-w / 2 + w * (i + .5) / n, 0, l / 2 + .26, PI / 2, stool); },
  shelf: (w, l/*rack*/, o/*endRack*/) => { /*rack*/const tall = o.height ? M(o.height) : 2.1, gaps = Math.max(1, Math.round((tall - .14) / .47)), rows = o.height ? Array.from({ length: gaps + 1 }, (_, i) => .1 + (tall - .14) * i / gaps) : 0; /*endRack*/for (const y of /*rack*/rows || /*endRack*/[.1, .58, 1.06, 1.54, 2.02]) pan('shelf', -w / 2, w / 2, y, y + .03, -l / 2, l / 2); const n = Math.max(1, Math.round(w)); for (let i = 0; i <= n; i++) for (const s of [0, 1]) { const x = -w / 2 + (w - .035) * i / n, z = -l / 2 + s * (l - .035); bar('black', x, x + .035, 0, /*rack*/o.height ? tall : /*endRack*/2.1, z, z + .035); }/*rack*/ // with a height: shelves about 470 mm apart, the top one just under the top/*endRack*/
    for (const y of /*rack*/rows ? rows.slice(0, -1).map(y => y + .03) : /*endRack*/[.13, .61, 1.09, 1.57]) for (let u = .08; u < w - .38;) { const k = .23 + rnd() * .15, h = .2 + rnd() * .14, m = rnd() > .25 ? 'box' : 'paper'; if (rnd() > .12) pan(m, -w / 2 + u, -w / 2 + u + k, y, y + h, -l / 2 + .05, l / 2 - .05, 'b'); u += k + .03 + rnd() * .06; } },
  bed: (w, l/*basics*/, o/*endBasics*/) => { pan('oak', -w / 2, w / 2, .06, .3, -l / 2, l / 2); /*basics*/if (o.headboard !== 0) /*endBasics*/pan('oak', -w / 2 - .03, w / 2 + .03, 0, /*basics*/o.headboard ? M(o.headboard) : /*endBasics*/1.05, -l / 2, -l / 2 + .05); pan('linen', -w / 2 + .02, w / 2 - .02, .3, .54, -l / 2 + .05, l / 2 - .02, 'b'); box('fabric', 0, .51, l * .17, w + .01, .14, l * .62, { r: .06 }); const n = /*basics*/o.pillows ?? (/*endBasics*/w > 1.2 ? 2 : 1/*basics*/)/*endBasics*/; for (let i = 0; i < n; i++) { const x = (i - (n - 1) / 2) * w / 2, k = Math.min(.65, w * .42 * (3 - n)); box('white', x, .6, -l / 2 + .3, k, .16, .4, { r: .07, rx: -.18 }); box('leather', x, .66, -l / 2 + .5, k * .7, .3, .12, { r: .05, rx: -.5 }); } },
/*sconce*/  // a light on a wall: a tube on an arm, with a thinner piece at its foot. Light leaves at both ends, and from a slit at its back
  wall_light: (w, l, o) => { const metal = { black: 'black', chrome: 'silver' }[o.metal] || 'brass', c = { neutral: [1, .93, .82], cool: [.9, .95, 1] }[o.tone] || WARM, s = o.shine || 'around', r = w / 2, z = l / 2 - r, k = -l / 2, y0 = M(o.above_floor ?? 1250), y1 = y0 + M(o.height || 650), foot = y0 + (y1 - y0) * .24, gap = z - r - k, e = r * .62;
    const tube = (q, a, b) => { const g = new T.CylinderGeometry(q, q, b - a, 28, Math.max(1, Math.round((b - a) / .1))); g.translate(0, (a + b) / 2, z); part(metal, g); };
    tube(r, foot, y1); tube(r * .8, y0, foot);
    for (const y of [y0 + (y1 - y0) * .42, y0 + (y1 - y0) * .82]) bar(metal, -r * .4, r * .4, y - .012, y + .012, k, z - r * .8); bar(metal, -r * .6, r * .6, y0 + (y1 - y0) * .36, y0 + (y1 - y0) * .88, k, k + .008);
    if (s !== 'down') { quad('w', [-e, y1 + .001, z + e], [2 * e, 0, 0], [0, 0, -2 * e], lamps); /*lightFile*/if (o.light_file) measured(o.light_file, o.light_turn, [0, y1 - .014, z], [2 * e, 2 * e], ['up'], [0, 0, 1], c); else /*endLightFile*/light(0, y1 + .006, z, 2 * e, 2 * e, 3.5, [0, 1, 0], c/*cone*/, o.beam/*endCone*/); }
    if (s !== 'up') { glow(-e * .8, e * .8, y0 - .001, z - e * .8, z + e * .8); /*lightFile*/if (o.light_file) measured(o.light_file, o.light_turn, [0, y0 - .006, z], [1.6 * e, 1.6 * e], ['down'], [0, 0, 1], c); else /*endLightFile*/light(0, y0 - .006, z, 1.6 * e, 1.6 * e, 3.5, [0, -1, 0], c/*cone*/, o.beam/*endCone*/); }
    if (s === 'around'/*lightFile*/ && !o.light_file/*endLightFile*/) { const h = (y1 - foot) * .8, y = (y1 + foot) / 2; light(0, y, z - r - .003, h, .02, 2.5, [0, 0, -1], c); lights[lights.length - 1].ax = v3(0, 1, 0).transformDirection(mx).toArray(); }
    // without baked light: a glow on the wall that fades from each end. A little off the wall, so a panel on it does not hide the glow
    const wash = (much, ...p) => halos.push({ g: cur, p: p.map(([x, y]) => v3(x, y, k + Math.min(.036, gap * .8)).applyMatrix4(mx).toArray()), c: c.map(v => v * much) }), far = Math.min(.55, CEIL - y1 - .01), low = Math.min(.55, y0 - .01);
    const /*cone*/lean = CONES[o.beam] ? Math.tan(cone(CONES[o.beam]) / 2) * .8 : 1, /*endCone*/fan = (y, by) => { for (let i = 1; i <= 7; i++) { const q = i / 7, up = by * (1 - .35 * q * q); wash(.3, [-r * q, y], [r * q, y], [(r + Math.abs(by) * .75/*cone*/ * lean/*endCone*/) * q, y + up], [-(r + Math.abs(by) * .75/*cone*/ * lean/*endCone*/) * q, y + up]); } }; // many thin ones, so no edge shows
    if (s !== 'down' && far > .05) fan(y1, far); if (s !== 'up' && low > .05) fan(y0, -low);
    if (s === 'around') for (const q of [-1, 1]) for (let i = 1; i <= 3; i++) wash(.25, [0, foot], [0, y1], [q * (r + .06 * i), y1 - .02 * i], [q * (r + .06 * i), foot + .02 * i]); },
/*endSconce*/  screen: w => { box('black', 0, 1.485, 0, w, .67, .05); box('screen', 0, 1.485, .027, w - .03, .64, .006); },
  plant: (w, l, o) => plant(o.size || w / .48, M(o.above_floor || 0), o.above_floor ? .4 : .34),
};
/*whole*/since = marks();
/*endWhole*/for (const i of PLAN.items) {/*fixture*/
  if (i.lampWatts) {
    // The GLB supplies the geometry. Emit just below its underside to avoid self-shadowing.
/*stands*/    // A lamp that stands on the floor or on a table emits under its bulb, lampAt above its foot.
/*endStands*/    cur = i.added ? 'style' : 'ceil';
    at(M(i.x), M(i.above_floor || 0)/*level*/ + M(i.lift || 0)/*endLevel*/, M(i.d), i.turn * PI / 2 - (i.angle || 0) * PI / 180,
      () => light(0, -.012/*stands*/ + M(i.lampAt || 0)/*endStands*/, 0, M(i.w) * .65, M(i.l) * .55, i.lampWatts));
    lights[lights.length - 1].fixture = true;
    continue;
  }
  /*endFixture*/ /*own*/const had = [panels.length, parts.length]; /*endOwn*/cur = i.added ? 'style' : 'base'; at(M(i.x), 0/*level*/ + M(i.lift || 0)/*endLevel*/, M(i.d), i.turn * PI / 2 - i.angle * PI / 180, () => /*parametric*//*round*/i.parametric?.fronts ? sideboard(i) : /*endRound*/i.parametric ? furnitureBoards(i).forEach(({mat,a,b,c,d,e,f}) =>
  bar(mat,M(a),M(b),M(c+(i.above_floor||0)),M(d+(i.above_floor||0)),M(e),M(f))) : /*endParametric*/MAKE[i.type](M(i.w), M(i.l), i));/*cloth*/ if (i.cloth) [panels, parts].forEach((list, k) => { for (const p of list.slice(had[k])) { const s = i.cloth[p.mat], n = s && `${p.mat} ${s.kind} ${s.color}`; if (s) { MATS[n] ||= { ...MATS[p.mat], c: s.color, cloth: s }; delete MATS[n].t; p.mat = n; } } });/*endCloth*//*own*/ if (i.colors) [panels, parts].forEach((list, k) => { for (const p of list.slice(had[k])) { const c = i.colors[p.mat], n = p.mat + ' ' + c; if (c) { MATS[n] ||= { ...MATS[p.mat], c }; p.mat = n; } } });/*endOwn*/ }/*whole*/ whole(since);/*endWhole*/

// ---------- ceiling fittings (assumed, see model.py). Shown when walking, they light the model in every view
cur = 'ceil'; let C = CEIL;
/*exposed*/// Services in the open under a ceiling without tiles (model.py EXPOSED): air ducts, pipes and cable trays, and an air
// conditioner that hangs down. Each runs along x from 0 to its length with its top `drop` under the ceiling, on rods. Long
// ones are made in short lengths, because a part keeps its light at its corners.
const hung = ({ line: [a, b, c, e] }, f) => { const v = a === c, L = M(v ? e - b : c - a); at(M(a), 0, M(b), v ? -PI / 2 : 0, () => f(L)); };
const lengths = (L, most, f) => { const n = Math.max(1, Math.ceil(L / most)); for (let i = 0; i < n; i++) f(L * i / n, L * (i + 1) / n, i + 1 < n); };
const tube = (mat, x0, x1, y, z, d, seg) => box(mat, (x0 + x1) / 2, y, z, d, x1 - x0, 0, { cyl: 1, seg, rz: PI / 2 });
const rods = (x, y, z) => { for (const s of z ? [-1, 1] : [0]) bar('steel', x - .004, x + .004, y, C, s * z - .004, s * z + .004); };
const hangers = (L, f) => { const n = Math.max(1, Math.round(L / 1.5)); for (let i = 0; i < n; i++) f(L * (i + .5) / n); };
// the whole unit of an air conditioner: air goes in through the grille in the middle of its face and out through the four slots around it
const cassette = drop => { const y1 = C - drop, y0 = y1 - .2; box('white', 0, (y0 + y1) / 2, 0, .95, .2, .95, { r: .02 }); box('steel', 0, y0 - .002, 0, .5, .008, .5);
  for (const s of [-1, 1]) { bar('black', -.33, .33, y0 - .003, y0 + .001, s * .375 - .022, s * .375 + .022); bar('black', s * .375 - .022, s * .375 + .022, y0 - .003, y0 + .001, -.33, .33); }
  if (drop > .005) four((p, q) => bar('steel', p * .38 - .005, p * .38 + .005, y1, C, q * .38 - .005, q * .38 + .005)); };
/*endExposed*//*led*/const TONE = { warm: WARM, neutral: [1, .93, .82], cool: [.9, .95, 1] };
// Where a hidden strip washes the ceiling while no light is worked out: a glow that fades from an edge. reach: how far it gets, less where a wall
// comes first. halo: from half h at z0, the way it goes, and how much its left and right ends grow (or shrink) on the way
const reach = (x, z0, h, way, most = 1.1) => { const mid = v3(x, 0, z0).applyMatrix4(mx), d = v3(0, 0, way).transformDirection(mx), wide = Math.abs(d.x) > .5; let far = most;
  for (const [a, b, p, q] of (PLAN.solid || []).map(r => r.map(M))) { const g = wide ? d.x > 0 ? a - mid.x : mid.x - p : d.z > 0 ? b - mid.z : mid.z - q, m = wide ? mid.z : mid.x, [from, to] = wide ? [b, q] : [a, p]; if (g > -.05 && g < far && from < m + h - .05 && to > m - h + .05) far = Math.max(0, g); }
  return far; };
const halo = (x, z0, h, way, far, c, l = 0, r = 0) => { if (far < .05) return; const P = (u, w) => v3(u, C - .003, w).applyMatrix4(mx).toArray(); halos.push({ g: cur, p: [P(x - h, z0), P(x + h, z0), P(x + h + r, z0 + way * far), P(x - h - l, z0 + way * far)], c }); };
/*endLed*/const FIT = {
  track: ({ line: [a, b, c, e]/*hung*/, drop/*endHung*//*otherEnd*/, flipped/*endOtherEnd*//*cone*/, beam/*endCone*//*lightFile*/, light_file, light_turn/*endLightFile*/ }) => { const v = a === c, L = M(v ? e - b : c - a); at(M(a), 0, M(b), v ? -PI / 2 : 0, () => { /*hung*/if (drop) { const top = C, n = Math.max(1, Math.ceil((L - .1) / 2)); C -= M(drop); for (let i = 0; i <= n; i++) { const x = .05 + (L - .1) * i / n; bar('black', x - .003, x + .003, C - .001, top, -.003, .003); } } /*endHung*/bar('black', 0, L, C - .035, C - .001, -.018, .018); const n = Math.max(1, Math.round(L / 1.9)); for (let i = 0; i < n; i++) { const x = (i + .5) / n * L; bar('black', x - .3, x + .3, C - .075, C - .035, -.024, .024); glow(x - .3, x + .3, C - .077, -.015, .015); /*lightFile*/if (light_file) measured(light_file, light_turn, [x, C - .09, 0], [.1, .05], ['down']); else /*endLightFile*/light(x, C - .09, 0, .6, .05, 15/*cone*/, undefined, undefined, beam/*endCone*/);
    /*otherEnd*/if (flipped) { if (x > .7) { box('black', x - .62, C - .1, 0, .06, .13, 0, { cyl: 1, rx: .45 }); box('black', x - .62, C - .04, 0, .015, .05, 0, { cyl: 1, seg: 6 }); } } else /*endOtherEnd*/if (x + .7 < L) { box('black', x + .62, C - .1, 0, .06, .13, 0, { cyl: 1, rx: .45 }); box('black', x + .62, C - .04, 0, .015, .05, 0, { cyl: 1, seg: 6 }); } } }); },
  pendant: ({ at: [x, d], length: L = 1200, height: h = 1950, v/*lightFile*/, light_file, light_turn/*endLightFile*/ }) => at(M(x), 0, M(d), v ? PI / 2 : 0, () => { const w = M(L) / 2, y = M(h); bar('black', -w, w, y, y + .07, -.025, .025); glow(-w + .005, w - .005, y - .002, -.02, .02); for (const s of [-1, 1]) bar('black', s * w * .7 - .003, s * w * .7 + .003, y + .07, C, -.003, .003); /*lightFile*/if (light_file) { measured(light_file, light_turn, [0, y - .02, 0], [2 * w, .05], ['down'], [0, 0, 1]); measured(light_file, light_turn, [0, y + .07, 0], [2 * w, .05], ['up'], [0, 0, 1]); } else /*endLightFile*/light(0, y - .02, 0, 2 * w, .05, 20); }),
  downlight: ({ at: [x, d]/*hung*/, surface/*endHung*//*cone*/, beam/*endCone*//*lightFile*/, light_file, light_turn/*endLightFile*/ }) => at(M(x), 0, M(d), 0, () => { /*hung*/if (surface) { const h = M(surface); box('white', 0, C - h / 2, 0, .11, h, 0, { cyl: 1, seg: 20 }); C -= h; } /*endHung*/glow(-.045, .045, C - .004, -.045, .045); /*lightFile*/if (light_file) measured(light_file, light_turn, [0, C - .02, 0], [.08, .08], ['down']); else /*endLightFile*/light(0, C - .02, 0, .1, .1, 14/*cone*/, undefined, undefined, beam/*endCone*/); }),
  aircon: ({ at: [x, d]/*exposed*/, drop/*endExposed*/ }) => at(M(x), 0, M(d), 0, () => { /*exposed*/if (drop !== undefined) return cassette(M(drop)); /*endExposed*/box('white', 0, C - .016, 0, .84, .03, .84, { r: .012 }); box('steel', 0, C - .034, 0, .5, .006, .5); }),
  panel: ({ at: [a, b, c, e] }) => { const [x0, z0, x1, z1] = [a, b, c, e].map(M), k = .04, y = C - .05; pan('oakD', x0, x1, C - .14, C - .02, z0, z1, 't'); glow(x0 - k, x0 - .005, C - .012, z0 - .03, z1, 'c'); glow(x1 + .005, x1 + k, C - .012, z0 - .03, z1, 'c'); glow(x0 - k, x1 + k, C - .012, z0 - k, z0 - .005, 'c');
    const zc = (z0 + z1) / 2, l = z1 - z0 - .1, w = x1 - x0 - .2; light(x0 - .02, y, zc, .05, l, 9 * l, [-1, -.1, 0]); light(x1 + .02, y, zc, .05, l, 9 * l, [1, -.1, 0]); light((x0 + x1) / 2, y, z0 - .02, w, .05, 8 * w, [0, -.1, -1]); },
  cove: ({ line: [a, b, c, e] }) => { const v = a === c, L = M(v ? e - b : c - a); at(M(a), 0, M(b), v ? -PI / 2 : 0, () => { glow(0, L, C - .02, -.012, .012, 'c'); light(L / 2, C - .05, 0, L - .1, .05, 5.6 * L); }); },
/*exposed*/  // an air duct: round, or with depth a box of width x depth. A joint every 1.2 m
  duct: ({ width, depth, drop, material: m = 'silver', ...f }) => hung(f, L => { const w = M(width), h = M(depth || width), y1 = C - M(drop), y0 = y1 - h, y = (y0 + y1) / 2;
    lengths(L, 1.2, (p, q, more) => { depth ? bar(m, p, q, y0, y1, -w / 2, w / 2) : tube(m, p, q, y, 0, w, 20); if (more) depth ? bar(m, q - .012, q + .012, y0 - .015, y1 + .015, -w / 2 - .015, w / 2 + .015) : tube(m, q - .015, q + .015, y, 0, w + .016, 20); });
    hangers(L, x => { if (depth) { bar('steel', x - .015, x + .015, y0 - .02, y0, -w / 2 - .03, w / 2 + .03); rods(x, y0 - .02, w / 2 + .022); } else { tube('steel', x - .012, x + .012, y, 0, w + .01, 20); rods(x, y, w / 2 + .009); } }); }),
  // a pipe in a clip on a rod
  pipe: ({ width, drop, material: m = 'white', ...f }) => hung(f, L => { const w = M(width), y = C - M(drop) - w / 2; lengths(L, 1.5, (p, q) => tube(m, p, q, y, 0, w, 12));
    hangers(L, x => { tube('steel', x - .01, x + .01, y, 0, w + .008, 12); rods(x, y, 0); }); }),
  // a cable tray like a ladder, so the cables on its rungs show from below. It hangs on a bar between two rods
  tray: ({ width, drop, material: m = 'silver', ...f }) => hung(f, L => { const w = M(width), y1 = C - M(drop), y0 = y1 - .05, k = Math.min(1, w / .3), n = Math.max(2, Math.round(L / .3));
    lengths(L, 1.5, (p, q) => { for (const s of [-1, 1]) bar(m, p, q, y0, y1, s * (w / 2 - .004) - .004, s * (w / 2 - .004) + .004);
      [[-.3, .022], [-.13, .016], [.07, .022], [.27, .016]].forEach(([z, d]) => tube('black', p, q, y0 + .012 + d * k / 2, z * w, d * k, 8)); });
    for (let i = 0; i < n; i++) { const x = L * (i + .5) / n; bar(m, x - .012, x + .012, y0, y0 + .012, -w / 2 + .008, w / 2 - .008); }
    hangers(L, x => { bar('steel', x - .012, x + .012, y0 - .02, y0, -w / 2 - .03, w / 2 + .03); rods(x, y0 - .02, w / 2 + .022); }); }),
/*endExposed*//*beam*/  // a beam under the ceiling, or a header over a glass wall: width x depth, its top `drop` under the ceiling. In short lengths, as a duct is
  beam: ({ width, depth, drop, material: m = 'white', ...f }) => hung(f, L => { const w = M(width), y1 = C - M(drop), y0 = y1 - M(depth || width); lengths(L, 1.2, (p, q) => bar(m, p, q, y0, y1, -w / 2, w / 2)); }),
/*endBeam*//*led*/  // a long body on wires that lights the ceiling, the floor or both. The strip lies in its top, out of sight from below
  floating: ({ width = 200, depth = 100, drop = 400, material: m = 'white', shine = 'up', tone, ...f }) => hung(f, L => { const w = M(width) / 2, y1 = C - M(drop), y0 = y1 - M(depth), c = TONE[tone] || WARM, n = Math.max(1, Math.round(L / 2.5));
    pan(m, 0, L, y0, y1, -w, w, shine === 'down' ? '' : 't');
    for (let i = 0; i <= n; i++) { const x = .06 + (L - .12) * i / n; for (const s of [-1, 1]) bar('steel', x - .0015, x + .0015, y1 - .02, C, s * w * .7 - .0015, s * w * .7 + .0015); }
    if (shine !== 'down') { quad('w', [.02, y1 - .012, w - .015], [L - .04, 0, 0], [0, 0, .03 - 2 * w], lamps); light(L / 2, y1 + .004, 0, L - .06, 2 * w - .04, 16 * L, [0, 1, 0], c); for (const s of [-1, 1]) halo(L / 2, 0, L / 2, s, reach(L / 2, 0, L / 2, s), c); }
    if (shine !== 'up') { glow(.03, L - .03, y0 - .002, -Math.min(w - .01, .04), Math.min(w - .01, .04)); light(L / 2, y0 - .006, 0, L - .06, Math.min(2 * w - .02, .08), 10 * L, [0, -1, 0], c); } }),
  // a lowered border around a raised middle, or a lowered panel. Its edge is a tray with a low lip, and the strip lies behind the lip.
  // The strip is not drawn, as nobody in the room can see it. Its light is
  // Each side is made on its own, with x along it and z away from the middle
  led_ceiling: ({ at: [a, b, c, e], width = 0, drop = 150, form, material: m = 'ceil', tone }) => { const out = form !== 'panel', W = out ? M(width) : 0, X = M(c - a) / 2 - W, Z = M(e - b) / 2 - W, y0 = C - M(drop), y1 = y0 + .02, lip = y0 + .05, T = .12, t = .012, s = out ? 1 : -1, col = TONE[tone] || WARM;
    at(M(a + c) / 2, 0, M(b + e) / 2, 0, () => { if (!out) pan(m, -X, X, y0, y1, -Z, Z, 'tnsew');
      const fars = [0, 1, 2, 3].map(k => { let far; const [H, D] = k % 2 ? [Z, X] : [X, Z]; at(0, 0, 0, k * PI / 2, () => { far = reach(0, D, H, -s, out ? Math.min(1.1, D) : 1.1); }); return far; });
      for (let k = 0; k < 4; k++) { const [H, D] = k % 2 ? [Z, X] : [X, Z], full = k % 2 ? 0 : 1, z = q => [D + s * q[0], D + s * q[1]].sort((p, q) => p - q), side = (o, i) => full ? H + s * o : H + s * i; // the two long sides take the corners
        at(0, 0, 0, k * PI / 2, () => {
          if (out) { const h = H + full * W; pan(m, -h, h, y0, y1, D, D + W, 'tnsew'); pan(m, -H - W, H + W, y0, C, D + W - .01, D + W, 'tbnew'); }
          else pan(m, -H, H, y0, lip, D - t, D, 'tbnew');
          if (out) pan(m, -H, H, y0, lip, D, D + t, 'tbsew');
          { const h = side(t, 0), [p, q] = z([0, t]); quad(m, [-h, lip, q], [2 * h, 0, 0], [0, 0, p - q]); }
          { const h = out ? side(T, t) : side(t, T), [p, q] = z([t, T]); quad(m, [-h, y1, q], [2 * h, 0, 0], [0, 0, p - q]); } // the tray that carries the strip
          { const h = H + s * T, v = D + s * T; quad(m, out ? [h, y1, v] : [-h, y1, v], [out ? -2 * h : 2 * h, 0, 0], [0, C - y1, 0]); }
          { const h = H + s * .05; light(0, y1 + .008, D + s * .06, 2 * h, .02, 11 * 2 * h, [0, .9, -s * .43], col); }
          const far = fars[k], end = j => out ? -Math.min(H, far) : Math.min(far, fars[(k + j) % 4]); halo(0, D, H, -s, far, col, end(3), end(1)); }); } }); },
/*endLed*/};
for (const f of PLAN.fittings) { C = f.top ? M(f.top) : CEIL; FIT[f.type](f); }/*bends*/
// Where two ducts or two pipes of one size end at the same point and turn, the corner is closed: a ball for round ones, a block for a box
{ const met = {}; for (const f of PLAN.fittings) if (f.type === 'duct' || f.type === 'pipe') for (const k of [0, 2]) { const [x, d] = f.line.slice(k), key = [f.type, x, d, f.width, f.depth, f.drop, f.top, f.material].join(), v = f.line[0] === f.line[2];
    if (key in met && met[key] !== v) { C = f.top ? M(f.top) : CEIL; const w = M(f.width), y1 = C - M(f.drop), m = f.material || (f.type === 'duct' ? 'silver' : 'white'), g = f.depth ? 0 : new T.SphereGeometry(w / 2, 20, 12);
      if (g) { g.translate(M(x), y1 - w / 2, M(d)); part(m, g); } else bar(m, M(x) - w / 2, M(x) + w / 2, y1 - M(f.depth), y1, M(d) - w / 2, M(d) + w / 2); } else met[key] = v; } }/*endBends*/

// ---------- light map layout: every panel gets a patch, long side across. Outer faces get fewer pixels
const SIZE = 2048;
/*vault*/// The wall under a curved ceiling is many narrow pieces side by side, on top of those around its windows and doors. All of one face share one patch, as light that is worked out for each alone shows where they meet
const runs = []; if (PLAN.tops?.some(q => q.bend)) { const end = p => p.o.map((v, i) => v + p.u[i]), near = (a, b) => Math.hypot(a[0] - b[0], a[2] - b[2]) < .002, same = (p, q) => Math.abs(p.u[0] * q.u[2] - p.u[2] * q.u[0]) < 1e-3 * Math.hypot(...p.u) * Math.hypot(...q.u) && p.u[0] * q.u[0] + p.u[2] * q.u[2] > 0;
  for (const p of panels.filter(p => p.rise)) { const run = runs.at(-1); if (run && near(end(run.at(-1)), p.o) && same(run.at(-1), p)) run.push(p); else runs.push([p]); }
  const along = (p, q) => ((q.o[0] - p.o[0]) * p.u[0] + (q.o[2] - p.o[2]) * p.u[2]) / Math.hypot(...p.u), wide = q => Math.hypot(...q.u), aside = (p, q) => Math.abs((q.o[0] - p.o[0]) * p.u[2] - (q.o[2] - p.o[2]) * p.u[0]) / wide(p);
  for (const run of runs) { const [p] = run; let from = 0, to = along(p, run.at(-1)) + wide(run.at(-1)); if (run.length > 1) for (let more = true; more;) { more = false; // from, to: how far the face reaches so far. Not past 20 m, which would make every patch coarser
      for (const q of panels) { if (q.mat !== p.mat || q.g !== 'base' && q.g !== p.g || q.v[0] || q.v[2] || q.v[1] <= 0 || run.includes(q) || runs.some(r => r.length > 1 && r.includes(q)) || !same(p, q) || aside(p, q) > .002) continue; const a = along(p, q), b = a + wide(q), lo = Math.min(from, a), hi = Math.max(to, b);
        if (a < to + .002 && b > from - .002 && hi - lo < 20) { run.push(q); from = lo; to = hi; more = true; } } } run.sort((q, r) => along(p, q) - along(p, r)); }
  for (let i = runs.length; i--;) if (runs[i].length < 2) runs.splice(i, 1);
  for (const run of runs) { const [p] = run, y = Math.min(...run.map(q => q.o[1])), top = Math.max(...run.map(q => q.o[1] + q.v[1])), last = end(run.reduce((a, q) => along(p, q) + wide(q) > along(p, a) + wide(a) ? q : a)); for (const q of run) panels.splice(panels.indexOf(q), 1);
    run.one = { g: p.g, mat: p.mat, o: [p.o[0], y, p.o[2]], u: [last[0] - p.o[0], 0, last[2] - p.o[2]], v: [0, top - y, 0] }; panels.push(run.one); } }
/*endVault*/const up = v3(), dn = v3(); for (const p of panels) { up.fromArray(p.u); dn.fromArray(p.v); const n = up.clone().cross(dn).normalize(); p.n = n.toArray(); p.len = [up.length(), dn.length()]; const m = [0, 2].map(i => p.o[i] + (p.u[i] + p.v[i]) / 2 + n.getComponent(i) * .03); p.k = p.mat === 'wall' && !inside(...m) ? .3 : 1; }
for (let den = 90; ; den *= .97) { const s = panels.map((p, i) => { let w = Math.max(3, Math.ceil(p.len[0] * den * p.k)), h = Math.max(3, Math.ceil(p.len[1] * den * p.k)), t = h > w; return t ? { i, w: h, h: w, t } : { i, w, h, t }; }).sort((a, b) => b.h - a.h || a.i - b.i); let x = 1, y = 1, row = 0, fits = true;
  for (const q of s) { if (x + q.w + 2 > SIZE) { x = 1; y += row + 2; row = 0; } if (q.w + 3 > SIZE) { fits = false; break; } q.x = x; q.y = y; x += q.w + 2; row = Math.max(row, q.h); }
  if (fits && y + row + 1 <= SIZE) { for (const q of s) panels[q.i].lm = [q.x, q.y, q.w, q.h, q.t ? 1 : 0]; break; } }
/*vault*/for (const run of runs) { const { one } = run, [x, y, w, h, t] = one.lm, long = one.len[0]; panels.splice(panels.indexOf(one), 1);
  for (const p of run) { p.n = one.n; p.k = one.k; p.len = [Math.hypot(...p.u), p.v[1]]; const i = [Math.hypot(p.o[0] - one.o[0], p.o[2] - one.o[2]) / long, (p.o[1] - one.o[1]) / one.len[1]], s = [p.len[0] / long, p.len[1] / one.len[1]]; if (t) { i.reverse(); s.reverse(); }
    p.lm = [x + (w - 1) * i[0], y + (h - 1) * i[1], (w - 1) * s[0] + 1, (h - 1) * s[1] + 1, t]; p.patch = one.lm; p.wallFace = one; p.from = [Math.hypot(p.o[0] - one.o[0], p.o[2] - one.o[2]), p.o[1] - one.o[1]]; panels.push(p); } }
/*endVault*/const span = Math.max(PLAN.X, PLAN.Y) / 1000 + .2; // floor and ceiling maps cover this square, starting 0.1 m outside the corner
return { MATS, panels, parts, lamps, glass, lights, /*led*/halos, /*endLed*//*bath*/mirrors, /*endBath*/SIZE, span };
}
/*arch*/// ---------- openings with a curved top. In metres: the curve as points [u, y] from side to side, above the straight sides. The point in the middle is the top. As height() in arches.py
buildScene.arch = ({ shape, rise }, wide, cut = 0) => { const n = 16, a = wide / 2 - cut, r = Math.max(.005, rise / 1000 - cut), half = [], PI = Math.PI;
  if (shape === 'pointed') { const R = (a * a + r * r) / (2 * a), end = Math.atan2(r, R - a); for (let i = 0; i <= n; i++) { const t = end * i / n; half.push([R - R * Math.cos(t), R * Math.sin(t)]); } }
  else if (shape === 'corners') { const c = Math.min(r, a); for (let i = 0; i < n; i++) { const t = PI / 2 * i / (n - 1); half.push([c - c * Math.cos(t), r * Math.sin(t)]); } half.push([a, r]); }
  else if (shape === 'shallow') { const R = (a * a + r * r) / (2 * r), all = Math.asin(Math.min(1, a / R)); for (let i = 0; i <= n; i++) { const t = all * (1 - i / n); half.push([a - R * Math.sin(t), R * Math.cos(t) - R + r]); } }
  else for (let i = 0; i <= n; i++) { const t = PI / 2 * i / n; half.push([a - a * Math.cos(t), r * Math.sin(t)]); }
  return [...half, ...half.slice(0, -1).reverse().map(([u, y]) => [2 * a - u, y])].map(([u, y]) => [u + cut, y]); };
// a board between two lines with as many points, low and high, t0 to t1 thick. Its long edges are smooth. bare: a layer on top of others: no upper edge and no ends, and a lower one only when it is the lowest
buildScene.band = (T, low, high, t0, t1, bare = false, lowest = true) => { const P = [], N = [], put = (p, n) => { P.push(...p); N.push(...n); }, four = (a, b, c, e, na, nb = na) => { put(a, na); put(b, nb); put(c, nb); put(a, na); put(c, nb); put(e, na); };
  const lean = (line, s) => line.map((_, i) => { const p = line[Math.max(0, i - 1)], q = line[Math.min(line.length - 1, i + 1)], x = q[0] - p[0], y = q[1] - p[1], l = Math.hypot(x, y) || 1; return [-y / l * s, x / l * s, 0]; }), under = lean(low, -1), over = lean(high, 1);
  for (let i = 0; i + 1 < low.length; i++) { const [a, b, c, e] = [low[i], low[i + 1], high[i + 1], high[i]]; const p = (q, t) => [...q, t];
    four(p(a, t1), p(b, t1), p(c, t1), p(e, t1), [0, 0, 1]); four(p(b, t0), p(a, t0), p(e, t0), p(c, t0), [0, 0, -1]); // front and back
    if (lowest) four(p(a, t0), p(b, t0), p(b, t1), p(a, t1), under[i], under[i + 1]); if (!bare) four(p(e, t1), p(c, t1), p(c, t0), p(e, t0), over[i], over[i + 1]); }
  if (!bare) for (const [i, s] of [[0, -1], [low.length - 1, 1]]) { const a = low[i], e = high[i]; if (Math.hypot(a[0] - e[0], a[1] - e[1]) < .001) continue; const [x, y] = s < 0 ? [t0, t1] : [t1, t0]; four([...a, x], [...a, y], [...e, y], [...e, x], [s, 0, 0]); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(P), 3)); g.setAttribute('normal', new T.BufferAttribute(new Float32Array(N), 3)); return g; };
// the leaf of a door under an arch, from its hinge at 0. wide: the opening it closes, which two leaves share. Its middle is at t = 0
buildScene.archLeaf = (T, arch, W, wide, high, glazed) => { const spring = high - arch.rise / 1000, gap = .008, take = cut => { const all = buildScene.arch(arch, wide, cut).map(([u, y]) => [u, spring + y]); return W < wide - .001 ? all.slice(0, (all.length + 1) / 2) : all; };
  const flat = (line, y) => line.map(([u]) => [u, y]), out = [], add = (mat, low, up, t) => out.push({ mat, geo: buildScene.band(T, low, up, -t, t) }), top = take(gap);
  if (!glazed) { add('door', flat(top, .01), top, .02); return out; }
  const inner = take(gap + .045), bars = (a, b, y0, y1) => add('frame', [[a, y0], [b, y0]], [[a, y1], [b, y1]], .02), last = inner.at(-1), first = inner[0];
  add('frame', inner, top, .02); bars(gap, W - (W < wide - .001 ? 0 : gap), .01, .08); bars(gap, gap + .045, .08, first[1]);
  if (W < wide - .001) bars(W - .045, W, .08, last[1]); else bars(W - gap - .045, W - gap, .08, first[1]);
  add('glass', flat(inner, .07), inner, .004); return out; };
/*endArch*//*form*/// ---------- openings with an outline of their own. Between two heights it is cut in columns that end where the outline turns: { p, q, low, high } from p to q, with the heights at both. inside: open, outside: wall
buildScene.cells = (form, x0, x1, y0, y1, most = Infinity) => { const E = form.map((a, i) => [a, form[(i + 1) % form.length]]).filter(([a, b]) => Math.abs(a[0] - b[0]) > 1e-6).map(([a, b]) => a[0] < b[0] ? [a, b] : [b, a]), y = ([a, b], x) => a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]), inside = [], outside = [];
  let xs = [x0, x1, ...form.map(p => p[0])]; for (const [a, b] of E) for (const h of [y0, y1]) if ((a[1] - h) * (b[1] - h) < 0) xs.push(a[0] + (b[0] - a[0]) * (h - a[1]) / (b[1] - a[1]));
  xs = xs.filter(x => x >= x0 && x <= x1).sort((p, q) => p - q).filter((x, i, all) => !i || x - all[i - 1] > 1e-6);
  xs.slice(1).forEach((end, i) => { const from = xs[i], n = Math.max(1, Math.ceil((end - from) / most - 1e-6)), over = E.filter(([a, b]) => a[0] <= from + 1e-6 && b[0] >= end - 1e-6);
    for (let k = 0; k < n; k++) { const p = from + (end - from) * k / n, q = from + (end - from) * (k + 1) / n, at = e => [p, q].map(x => Math.min(y1, Math.max(y0, y(e, x)))), lines = over.map(at).sort((a, b) => a[0] + a[1] - b[0] - b[1]); let low = [y0, y0];
      [...lines, [y1, y1]].forEach((high, j) => { if (high[0] + high[1] - low[0] - low[1] > 1e-6) (j % 2 ? inside : outside).push({ p, q, low, high }); low = high; }); } });
  return { inside, outside }; };
// the outline moved in by the width of the frame, as inset() in shapes.py
buildScene.inset = (q, by) => q.map(([x, y], i) => { const [a, b] = q[(i + q.length - 1) % q.length], [c, d] = q[(i + 1) % q.length], l = Math.hypot(x - a, y - b), m = Math.hypot(c - x, d - y), n = [-(y - b) / l, (x - a) / l], o = [-(d - y) / m, (c - x) / m], k = by / Math.max(.05, 1 + n[0] * o[0] + n[1] * o[1]); return [x + (n[0] + o[0]) * k, y + (n[1] + o[1]) * k]; });
/*endForm*//*relief*/// what is carved on both faces of a leaf of wood, from its hinge at 0, its middle at t = 0: a low panel, and a tall one that is round at its top or follows the arch of the door. Each is a moulding with a raised field in it
buildScene.relief = (T, kind, W, high, arch, wide) => { /*carve*/if (kind !== 'panels' && kind !== 'arch') return buildScene.carve(T, kind, W, arch ? high - arch.rise / 1000 : high);/*endCarve*/ const out = [], side = Math.min(.12, W * .16), low = .13, cross = high * .3;
  const tall = cut => { const a = side + cut, b = W - side - cut, y = cross + .05 + cut, line = [[a, y], [b, y]]; if (arch) { const spring = high - arch.rise / 1000, top = buildScene.arch(arch, wide, side + cut).map(([u, v]) => [u, spring + v]); let run = top.filter(([u]) => u <= b + 1e-6); if (run.length < top.length) { const p = run.at(-1), q = top[run.length]; if (b - p[0] > .002) run.push([b, p[1] + (q[1] - p[1]) * (b - p[0]) / (q[0] - p[0])]); } return [...line, ...run.reverse()]; }
    const y1 = high - side - cut; if (kind !== 'arch') return [...line, [b, y1], [a, y1]]; const r = (b - a) / 2; for (let i = 0; i <= 24; i++) { const t = Math.PI * i / 24; line.push([a + r + r * Math.cos(t), y1 - r + r * Math.sin(t)]); } return line; };
  const flat = cut => { const a = side + cut, b = W - side - cut; return [[a, low + cut], [b, low + cut], [b, cross - .05 - cut], [a, cross - .05 - cut]]; };
  const shape = (line, hole) => { const V = l => l.map(([x, y]) => new T.Vector2(x, y)), s = new T.Shape(V(line)); if (hole) s.holes.push(new T.Path(V(hole))); return s; };
  for (const of of [flat, tall]) for (const [s, t] of [[shape(of(0), of(.028)), .012], [shape(of(.075)), .008]]) for (const back of [0, 1]) { const g = new T.ExtrudeGeometry(s, { depth: t, bevelEnabled: false }); g.translate(0, 0, back ? -.02 - t : .02); out.push(g.index ? g.toNonIndexed() : g); }
  return out; };
/*carve*/// the other kinds, up to where an arch starts: frames, panels, boards and slats that stand a little in front of both faces
buildScene.carve = (T, kind, W, high) => { const out = [], add = g => { g = g.index ? g.toNonIndexed() : g; g.deleteAttribute('uv'); out.push(g); }, faces = [1, -1];
  const box = (x0, x1, y0, y1, deep, lean = 0) => { if (x1 - x0 < .004 || y1 - y0 < .004) return; for (const k of faces) { let g = new T.BoxGeometry(x1 - x0, y1 - y0, deep), p = g.attributes.position; if (lean) { for (let i = 0; i < p.count; i++) if (p.getY(i) > 0 && p.getZ(i) * k > 0) p.setZ(i, p.getZ(i) - k * lean); g = g.toNonIndexed(); g.computeVertexNormals(); } g.translate((x0 + x1) / 2, (y0 + y1) / 2, k * (.02 + deep / 2)); add(g); } };
  const plate = (ring, deep, hole) => { const V = l => l.map(q => new T.Vector2(...q)), s = new T.Shape(V(ring)); if (hole) s.holes.push(new T.Path(V(hole))); for (const k of faces) { const g = new T.ExtrudeGeometry(s, { depth: deep, bevelEnabled: false }); g.translate(0, 0, k > 0 ? .02 : -.02 - deep); add(g); } };
  const ring = (a, b, y0, y1, c) => [[a + c, y0 + c], [b - c, y0 + c], [b - c, y1 - c], [a + c, y1 - c]], field = (a, b, y0, y1) => { plate(ring(a, b, y0, y1, 0), .012, ring(a, b, y0, y1, .022)); plate(ring(a, b, y0, y1, .05), .007); };
  const side = Math.min(.11, W * .16), e = .003, foot = .2, top = high - e, mid = high * .43, rail = .1, stiles = deep => { box(e, side, e, top, deep); box(W - side, W - e, e, top, deep); for (const [y0, y1] of [[e, foot], [mid, mid + rail], [top - side, top]]) box(side, W - side, y0, y1, deep); };
  const boards = deep => { const n = Math.max(2, Math.round(W / .1)); for (let i = 0; i < n; i++) box(e + (W - 2 * e) * i / n + (i ? .003 : 0), e + (W - 2 * e) * (i + 1) / n - (i < n - 1 ? .003 : 0), e, top, deep); };
  if (kind === 'grooves') boards(.006);
  if (kind === 'shaker') stiles(.009);
  if (kind === 'three') { const y0 = .13, each = (high - side - y0 + .07) / 3; for (let i = 0; i < 3; i++) field(side, W - side, y0 + each * i, y0 + each * (i + 1) - .07); }
  if (kind === 'six') { const gap = .06, room = high - side - .15 - 2 * gap, c = W / 2; let y = .15; for (const share of [.36, .46, .18]) { for (const [a, b] of [[side, c - gap / 2], [c + gap / 2, W - side]]) field(a, b, y, y + room * share); y += room * share + gap; } }
  if (kind === 'louvred') { stiles(.012); for (const [y0, y1] of [[foot, mid], [mid + rail, top - side]]) { const n = Math.max(1, Math.round((y1 - y0) / .045)), h = (y1 - y0) / n; for (let i = 0; i < n; i++) box(side, W - side, y0 + h * i, y0 + h * (i + 1) - .004, .011, .009); } }
  if (kind === 'barn') { boards(.004); stiles(.018); const k = side * 1.15; for (const [y0, y1, flip] of [[foot, mid, 0], [mid + rail, top - side, 1]]) { const a = side, b = W - side, q = [[a, y0], [a + k, y0], [b, y1], [b - k, y1]]; plate(flip ? q.map(([x, y]) => [a + b - x, y]).reverse() : q, .015); } }
  return out; };
/*endCarve*//*endRelief*//*doorParts*/// what a leaf has beside its slab or its glass, in the same places as what is carved: bars and a solid part in the glass, and a handle on both sides.
// more: { bars, below, handle, metal }. A leaf that slides or folds has something flat to hold where it passes a wall or another leaf
buildScene.metal = name => { const [c, r, m] = { black: ['#1d1d1e', .4, .3], chrome: ['#c9cacb', .3, .6], brass: ['#c3a063', .28, .7] }[name]; return { c, r, m }; };
buildScene.doorParts = (T, more, leaf, high, { slide, arch, frame, wide }) => { const out = [], W = leaf.w / 1000, add = (mat, g) => { g = g.index ? g.toNonIndexed() : g; g.deleteAttribute('uv'); out.push({ mat, geo: g }); };
  const box = (mat, x0, x1, y0, y1, t0, t1) => add(mat, new T.BoxGeometry(x1 - x0, y1 - y0, t1 - t0).translate((x0 + x1) / 2, (y0 + y1) / 2, (t0 + t1) / 2)), rod = (r, long, way, x, y, t, r1 = r) => { const g = new T.CylinderGeometry(r1, r, long, 14); if (way === 't') g.rotateX(PI / 2); if (way === 'x') g.rotateZ(PI / 2); add(more.metal, g.translate(x, y, t)); }, PI = Math.PI;
  if (leaf.glass && (more.bars || more.below)) { const top = arch && !slide ? high - arch.rise / 1000 : high - .11, low = more.below ? more.below / 1000 : .08, [cols, rows] = more.bars || [1, 1], b = .009, y0 = more.below ? low + .02 : low;
    if (more.below) { box('frame', wide, W - wide, .07, low, -.014, .014); box('frame', wide, W - wide, low - .03, low + .02, -.02, .02); }
    for (let i = 1; i < cols; i++) { const x = wide + (W - 2 * wide) * i / cols; box('frame', x - b, x + b, y0, top, -.013, .013); } for (let i = 1; i < rows; i++) { const y = y0 + (top - y0) * i / rows; box('frame', wide, W - wide, y - b, y + b, -.013, .013); } if (arch && !slide && rows > 1) box('frame', wide, W - wide, top - b, top + b, -.013, .013); }
  if (!more.handle || more.handle === 'none' || leaf.stay || leaf.fold && !leaf.pair) return out;
  const x = W - (leaf.glass ? Math.max(.026, wide / 2) : .058), y = 1.02, front = Math.sign(leaf.open[0] * leaf.shut[1] - leaf.open[1] * leaf.shut[0]) || 1, metal = more.metal;
  for (const k of [1, -1]) { const t = d => k * (.02 + d), long = more.handle === 'pull' ? Math.min(1.2, high * .5) : .3, mid = more.handle === 'pull' ? 1.1 : y;
    if (leaf.fold || slide && !(slide === 'wall' && k === front && ['bar', 'pull'].includes(more.handle))) { box(metal, x - .018, x + .018, y - .08, y + .08, Math.min(t(0), t(.004)), Math.max(t(0), t(.004))); continue; }
    if (more.handle === 'bar' || more.handle === 'pull') { rod(.011, long, 'y', x, mid, t(.05)); for (const s of [-1, 1]) rod(.007, .05, 't', x, mid + s * (long / 2 - .04), t(.025)); continue; }
    rod(.025, .008, 't', x, y, t(.018)); rod(.01, .05, 't', x, y, t(.03));
    if (more.handle === 'lever') rod(.0095, .125, 'x', x - .052, y, t(.055)); else { const g = new T.SphereGeometry(.028, 16, 12); g.scale(1, 1, .8); add(metal, g.translate(x, y, t(.06))); } }
  return out; };
/*endDoorParts*//*rib*/// Ribbed glass, wide and high, around 0: upright ribs of about 25 mm on both sides, each rounded, so that light runs down them
buildScene.ribs = (T, wide, high) => { const P = [], N = [], many = Math.max(1, Math.round(wide / .025)), w = wide / many, cuts = 4;
  const at = (i, c) => { const s = 2 * c / cuts - 1, a = s * 1.35; return [-wide / 2 + (i + c / cuts) * w, .003 + .004 * (1 - s * s), Math.sin(a), Math.cos(a)]; };
  for (const side of [1, -1]) for (let i = 0; i < many; i++) for (let c = 0; c < cuts; c++) { const [a, b] = side > 0 ? [at(i, c), at(i, c + 1)] : [at(i, c + 1), at(i, c)]; for (const [q, y] of [[a, -1], [b, -1], [b, 1], [a, -1], [b, 1], [a, 1]]) { P.push(q[0], y * high / 2, side * q[1]); N.push(q[2], 0, side * q[3]); } }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3)); return g; };
/*endRib*//*vault*/
// A point of a strip of a curved ceiling, in metres: the slope of the curve there along x and z, and where the point would be if the ceiling lay flat
buildScene.round = ([u, v, s, t, a, b, l, m], x, z) => { const at = u * x + v * z, k = Math.min(1, Math.max(0, (at * 1000 - s) / (t - s))), g = a + (b - a) * k, far = (l + (m - l) * k) / 1000 - at; return { slope: [u * g, v * g], flat: [x + u * far, z + v * far] }; };
/*endVault*/if (typeof module !== 'undefined') module.exports = buildScene;
