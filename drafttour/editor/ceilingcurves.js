// Curved ceilings: a round vault, waves, and a flat ceiling that rounds down to the walls. The same sums as drafttour/ceilingcurves.py: keep the two alike.
const VAULTS={vault:'Round vault',waves:'Waves',coved:'Flat, with rounded edges'}, vaultStrips={vault:24,waves:16,coved:10}, vaultWaves=[1,12], vaultEdge=100, vaultBeyond=1000, vaultSteep=40;
const vaultUsual=(over,high,low)=>{const w=over[2]-over[0], d=over[3]-over[1];return {runs:w>=d?'across':'down',waves:3,edge:high===undefined?null:Math.min(high-low,Math.floor(Math.min(w,d)*.45))};};
function vaultProblem(o,over){                                      // what is wrong with a curve whose low and high are right, or nothing
  const n=o.waves??3, most=Math.min(over[2]-over[0],over[3]-over[1])/2, edge=o.edge??vaultUsual(over,o.high,o.low).edge;
  if(!Number.isInteger(n)||n<vaultWaves[0]||n>vaultWaves[1]) return `Use a whole number of waves, from ${vaultWaves[0]} to ${vaultWaves[1]}`;
  if(o.curve==='coved'&&!(edge>=vaultEdge&&edge<=most)) return `The rounded edge must be from ${vaultEdge} to ${Math.floor(most)} mm wide, half the width of the room`;
  return '';
}
function vaultProfile(o,wide,edge){                                 // from side to side as points [distance, height, slope]
  const low=o.low, rise=o.high-o.low, form=o.curve, n=vaultStrips[form]*(form==='waves'?o.waves??3:1), steps=Array.from({length:n+1},(_,i)=>i);
  if(form==='waves'){const turn=2*Math.PI/vaultStrips.waves;return steps.map(i=>[wide*i/n,low+rise*(1-Math.cos(turn*i))/2,rise*Math.PI*(o.waves??3)/wide*Math.sin(turn*i)]);}
  if(form==='vault'&&rise<wide/2){                                 // part of a circle
    const r=(wide**2/4+rise**2)/(2*rise), a=Math.asin(wide/2/r);
    return steps.map(i=>{const t=a*(2*i/n-1);return [wide/2+r*Math.sin(t),low+rise-r*(1-Math.cos(t)),-Math.tan(t)];});
  }
  const [across,turn]=form==='vault'?[wide/2,Math.PI]:[edge,Math.PI/2];   // half an oval, or a quarter
  return steps.map(i=>{
    const t=turn*i/n, s=Math.sin(t), g=s>1e-6?rise*Math.cos(t)/(across*s):Math.sign(Math.cos(t))*vaultSteep;
    return [across*(1-Math.cos(t)),low+rise*s,Math.max(-vaultSteep,Math.min(vaultSteep,g))];
  });
}
// The ceiling as [{ring, plane, bend}]. bend: the way it curves, from where to where, how steep it is there, and where that would be if it lay flat, for its picture.
// They reach past the room, where they stay low.
const vaultFlat=pts=>pts.reduce((out,p,i)=>[...out,i?out[i-1]+Math.hypot(p[0]-pts[i-1][0],p[1]-pts[i-1][1]):0],[]);
function vaultMade(o,over){
  const [x0,d0,x1,d1]=over, out=[], far=vaultBeyond, to=(v,n)=>+v.toFixed(n), level=(ring,h)=>out.push({ring,plane:[h,0,0]}), box=(a,b,c,e)=>[[a,b],[c,b],[c,e],[a,e]];
  const strip=(ring,k,s,start,[t,h,g],[u,j,f],laid)=>{                  // along k (0 x, 1 y), the way s, from its side at start
    const m=(j-h)/(u-t), a=h-s*m*(start+s*t);
    out.push({ring,plane:k?[a,0,s*m]:[a,s*m,0],bend:[...(k?[0,s]:[s,0]),to(s*(start+s*t),1),to(s*(start+s*u),1),to(g,4),to(f,4),...laid.map(v=>to(s*start+v,1))]});
  };
  if(o.curve==='coved'){
    const edge=o.edge??vaultUsual(over,o.high,o.low).edge, pts=vaultProfile(o,null,edge), long=vaultFlat(pts);
    pts.slice(1).forEach((q,i)=>{
      const p=pts[i], t=p[0], u=q[0], laid=[long[i],long[i+1]].map(v=>v+edge-long.at(-1));      // it goes on into the flat middle
      strip([[x0+t,d0+t],[x0+u,d0+u],[x0+u,d1-u],[x0+t,d1-t]],0,1,x0,p,q,laid);
      strip([[x1-t,d0+t],[x1-t,d1-t],[x1-u,d1-u],[x1-u,d0+u]],0,-1,x1,p,q,laid);
      strip([[x0+t,d0+t],[x1-t,d0+t],[x1-u,d0+u],[x0+u,d0+u]],1,1,d0,p,q,laid);
      strip([[x0+t,d1-t],[x0+u,d1-u],[x1-u,d1-u],[x1-t,d1-t]],1,-1,d1,p,q,laid);
    });
    if(x1-x0>2*edge&&d1-d0>2*edge) level(box(x0+edge,d0+edge,x1-edge,d1-edge),o.high),out.at(-1).bend=[1,0,x0+edge,x1-edge,0,0,x0+edge,x1-edge];      // drawn as one with its edges
    for(const r of [[x0-far,d0-far,x1+far,d0],[x0-far,d1,x1+far,d1+far],[x0-far,d0,x0,d1],[x1,d0,x1+far,d1]]) level(box(...r),o.low);
    return out;
  }
  const k=(o.runs??vaultUsual(over).runs)==='across'?1:0, [a,b,c,e]=k?[d0,d1,x0-far,x1+far]:[x0,x1,d0-far,d1+far], put=(s,t)=>k?box(c,s,e,t):box(s,c,t,e), pts=vaultProfile(o,b-a), long=vaultFlat(pts);
  pts.slice(1).forEach((q,i)=>strip(put(a+pts[i][0],a+q[0]),k,1,a,pts[i],q,[long[i],long[i+1]]));
  level(put(a-far,a),o.low);level(put(b,b+far),o.low);
  return out;
}
const vaultOver=room=>room.ceiling.over||bounds(roomRings(room).flat());
// The strips over a room as the pieces of its ceiling, or null for a room without a curve
function vaultOf(room){
  if(!room.ceiling?.curve) return null;
  return Object.assign(vaultMade(room.ceiling,vaultOver(room)).map(({ring,...k})=>({...k,shape:[[leftTurning(ring)]]})),{curved:true});
}
const roomRegion=room=>joinRegions(roomRings(room).map(q=>[[leftTurning(q)]]));
const vaultTops=({room,curved})=>{const region=roomRegion(room);return curved.map(({shape,...k})=>({...k,polys:regionRound(regionBig(sharedRegion(shape,region)))})).filter(k=>k.polys.length);};
// The upright faces on a floor with a curved ceiling, around every room with a ceiling of its own except those under the roof
function vaultFaces(plain,attics,level,ceil){
  const walls=(level.walls||[]).flatMap(obj=>wallRings({key:'walls',obj})).map(r=>[[leftTurning(r)]]);
  const own=plain.map(({room,planes,curved})=>{const region=roomRegion(room);return {region,pieces:curved||planes.map((p,k)=>({plane:p,shape:planes[1]?regionUnder(region,p,planes[1-k]):region}))};});
  return own.flatMap(r=>regionEdges(r.region).flatMap(([a,b])=>edgeFaces(a,b,r.pieces,[...own,...attics].filter(q=>q!==r),ceil,walls))).map(f=>f.map(tenth));
}
// Every strip of the curved ceilings of a floor as one shape, shaded as round, or null
function vaultMesh(tops){
  const P=[], N=[], F=[];
  for(const {polys,plane:[a,b,c],bend} of (tops||[]).filter(t=>t.bend)) for(const [outer,...holes] of polys){
    const ring=r=>r.map(([x,y])=>new THREE.Vector2(x/1000,y/1000)), edge=ring(outer), cuts=holes.map(ring), all=edge.concat(...cuts);
    for(const face of THREE.ShapeUtils.triangulateShape(edge,cuts)){
      const [p,q,r]=face.map(i=>all[i]), down=(q.x-p.x)*(r.y-p.y)-(q.y-p.y)*(r.x-p.x)>0;      // it faces the floor
      for(const {x,y} of down?[p,q,r]:[p,r,q]){const {slope:[u,v],flat}=buildScene.round(bend,x,y), l=Math.hypot(u,1,v);P.push(x,a/1000+b*x+c*y,y);N.push(u/l,-1/l,v/l);F.push(...flat);}
    }
  }
  if(!P.length) return null;
  const g=new THREE.BufferGeometry();
  for(const [name,list,n] of [['position',P,3],['normal',N,3],['flat',F,2],['uv',F,2]]) g.setAttribute(name,new THREE.Float32BufferAttribute(list,n));
  return g;
}
// ---------- settings of the selected room
// What a curve starts with: the height that the room had, and less of it for waves and edges, which are lower than a vault
function vaultStart(curve,room,low,high){
  const over=bounds(roomRings(room).flat()), {runs}=vaultUsual(over), rise=curve==='vault'?high-low:Math.min(high-low,300);
  return {low,high:low+rise,curve,...(curve==='coved'?{}:{runs}),...(curve==='waves'?{waves:3}:{})};
}
const vaultNote=o=>({vault:'vault',waves:(o.waves??3)+' waves',coved:'coved'})[o.curve];
function vaultFields(room,option,field){
  const o=room.ceiling, usual=vaultUsual(vaultOver(room),o.high,o.low);
  return (o.curve==='waves'?`<label>Waves<input type="number" id="c-waves" min="${vaultWaves[0]}" max="${vaultWaves[1]}" step="1" value="${o.waves??3}"></label>`:'')+
    (o.curve==='coved'?field('c-edge','Width of the rounded edge',o.edge??usual.edge):'<label>The curve runs<select id="c-runs">'+[['across','Left to right'],['down','Top to bottom']].map(([v,t])=>option(v,t,o.runs??usual.runs)).join('')+'</select></label>');
}
