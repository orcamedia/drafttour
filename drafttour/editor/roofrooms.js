// Rooms under a sloping roof: their ceiling is the roof, and a dormer or a roof window opens into the room below it. The same sums as in
// drafttour/ceilings.py and outside.py, so that a draft shows what the build will make.
const roofLining=30;                                                // the boards under a roof, which a ceiling that follows it has
const roofSlopedOver=o=>['gable','hip','shed'].includes(typeof o?.roof==='string'?o.roof:o?.roof?.type);
const planeHeight=(k,p)=>k[0]+k[1]*p[0]+k[2]*p[1];
// The part of a region where plane p is not above plane q
function regionUnder(region,p,q){
  const a=p[0]-q[0], b=p[1]-q[1], c=p[2]-q[2], n=Math.hypot(b,c), k=1e6;
  if(n<1e-9||!region.length) return a<=0?region:[];
  const x=-a*b/n**2, y=-a*c/n**2, u=b/n, v=c/n;                      // a point on the line where they meet, and the way up
  return sharedRegion(region,[[leftTurning([[x-v*k,y+u*k],[x+v*k,y-u*k],[x+(v-u)*k,y-(v+u)*k],[x-(v+u)*k,y+(u-v)*k]])]]);
}
const regionBig=region=>region.filter(q=>regionArea([q])>100);
// What the roof is over the top floor: its slopes from below, what opens in it, and the rooms that follow it. Null without such a roof
function atticMade(i,o=all.outside,doc=all){
  const level=doc.floors?.[i]||doc, m=models[i], rooms=level.rooms||[];
  if(i!==roofLevel(o,(doc.floors||[doc]).length)||!roofSlopedOver(o)||o.roof.eaves===undefined&&!rooms.some(r=>r.ceiling==='roof')) return null;
  const ceil=m?.ceil??level.ceiling??doc.ceiling??2700, shell=[[leftTurning(level.outline)]], skies=skiesOf(level,level.outline,ceil);
  let made;
  try{made=roofOver(o.roof,shell,skies.length?cutRegion(shell,skies.map(q=>[[leftTurning(q)]])):shell,ceil);}catch{return null;}
  if(!made) return null;
  const {slopes,lets}=made, lined=slopes.map(f=>({shape:f.shape,plane:[f.plane[0]-roofLining,f.plane[1],f.plane[2]]}));
  for(const q of lets.filter(q=>q.kind==='dormer')){                 // a dormer reaches back to where its ceiling meets the slope it stands on
    const f=lined.reduce((a,b)=>far(b)<far(a)?b:a);
    function far(k){return regionHas(k.shape,...q.spot)?0:regionGap(k.shape,q.spot);}
    q.pieces=q.pieces.map(k=>({shape:k.shape,plane:[k.plane[0]-roofLining,k.plane[1],k.plane[2]]})).map(k=>({plane:k.plane,shape:regionBig(regionUnder(sharedRegion(k.shape,f.shape),f.plane,k.plane))})).filter(k=>k.shape.length);
    q.hole=joinRegions(q.pieces.map(k=>k.shape));
    q.tiles=joinRegions(q.pieces.map(k=>regionUnder(k.shape,[f.plane[0]+q.thick,f.plane[1],f.plane[2]],[k.plane[0]+q.lid,k.plane[1],k.plane[2]])));
  }
  const walls=(level.walls||[]).flatMap(obj=>wallRings({key:'walls',obj})).map(r=>[[leftTurning(r)]]), taken=[], attics=[];
  rooms.forEach((room,n)=>{
    if(room.ceiling===undefined) return;
    const own=roomRings(room).map(r=>[[leftTurning(r)]]);
    if(room.ceiling==='roof'){
      const region=regionBig(cutRegion(joinRegions(own),[...walls,...taken])), inside=growRegion(region,-20);
      const here=lined.filter(f=>regionArea(sharedRegion(f.shape,region))>100);
      if(here.length){
        const open=lets.filter(q=>q.hole.length&&regionArea(q.hole)>1e4&&regionArea(cutRegion(q.hole,[inside]))<1);
        for(const q of open) q.open=true;
        const holes=open.map(q=>q.hole);
        attics.push({n,region,planes:here.map(f=>f.plane),lined,open,pieces:[...lined.map(f=>({plane:f.plane,shape:cutRegion(f.shape,holes)})).filter(f=>f.shape.length),...open.flatMap(q=>q.pieces)]});
      }
    }
    taken.push(...own);
  });
  return {slopes,lets,attics,walls,ceil};
}
// Where the roof over the floor below comes down too low to walk under it, on a deck beside it
function roofBeside(){
  const {slopes,rise}=roofBelow();return slopes.flatMap(f=>regionUnder(f.shape,f.plane,[rise+headRoom,0,0]).map(q=>q[0]));
}
function roofBelow(){                                              // the slopes over the floor below, what they cover, and how far this floor is above it
  const i=roofLevel(all.outside,models.length), none={slopes:[],covered:[],rise:0};
  if(floor!==i+1||!roofSlopedOver(all.outside)) return none;
  const m=models[i], shell=[[leftTurning(m.outline)]], skies=skiesOf(planAt(i),m.outline,m.ceil), covered=skies.length?cutRegion(shell,skies.map(q=>[[leftTurning(q)]])):shell;
  try{return {slopes:roofOver(all.outside.roof,shell,covered,m.ceil).slopes,covered,rise:M.y-m.y};}catch{return none;}
}
// The walls below that go on up under the roof, past a deck on this floor: no railing stands along them. As gable_walls() in outside.py
function gableSides(){
  const {slopes,covered,rise}=roofBelow(), R=DATA.railings, half=R.inset+10;
  return covered.flatMap(([outer])=>{const ring=leftTurning(outer);return ring.flatMap((a,i)=>{
    const b=ring[(i+1)%ring.length], l=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(l<R.short) return [];
    const u=[(b[0]-a[0])/l,(b[1]-a[1])/l], n=[-u[1],u[0]], p=[a[0]+n[0],a[1]+n[1]], q=[b[0]+n[0],b[1]+n[1]], at=t=>[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t];
    const high=Math.max(0,...slopes.flatMap(f=>lineIn(f.shape,p,q).flat().map(t=>planeAt(f.plane,at(t)))));
    return high>rise+R.height?[[[-1,1],[l+1,1],[l+1,-1],[-1,-1]].map(([s,o])=>{const t=s<0?-half:s>l?l+half:s;return [a[0]+u[0]*t+n[0]*half*o,a[1]+u[1]*t+n[1]*half*o];})]:[];
  });});
}
const atticSeen=new WeakMap();
// Kept by syncCeilings() for each floor, and read many times
const atticOf=i=>{const m=models[i];if(!atticSeen.has(m)) atticSeen.set(m,{value:atticMade(i)});return atticSeen.get(m).value;};
function syncAttic(i){
  const l=planAt(i), top=i===roofLevel(all.outside,models.length)&&roofSlopedOver(all.outside), key=top?JSON.stringify([all.outside.roof,l.outline,l.walls,l.rooms.map(r=>[r.ceiling,r.ceiling===undefined?0:roomRings(r)]),models[i].ceil]):'';
  if(atticSeen.get(models[i])?.key!==key) atticSeen.set(models[i],{key,value:top?atticMade(i):null});
  return key;
}
function roofRoom(room){                                             // what atticMade() found for a room that follows the roof
  const i=roofLevel(all.outside,models.length), n=(planAt(i).rooms||[]).indexOf(room);
  return n<0?null:atticOf(i)?.attics.find(r=>r.n===n)||null;
}
// The slope over a point: the piece it lies in, or the nearest one
function pieceAt(pieces,p){
  let best=pieces[0], least=Infinity;
  for(const k of pieces){const far=regionHas(k.shape,...p)?0:regionGap(k.shape,p);if(far<least){best=k;least=far;if(!far) break;}}
  return best.plane;
}
const lineTouches=(region,a,b)=>lineIn(region,a,b).length>0||regionGap(region,[(a[0]+b[0])/2,(a[1]+b[1])/2])<1||region.some(q=>q.some(r=>r.some(p=>segmentGap(p,a,b)<1)));
// Upright faces on the edge from a to b, with the ceiling given as pieces on its left, as faces() in ceilings.py
function edgeFaces(a,b,pieces,others,normal,walls){
  const long=gapTo(a,b), out=[], cuts=[0,1], put=t=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t], level=[normal,0,0];
  if(long<1) return out;
  const near=list=>list.filter(k=>lineTouches(k.shape,a,b)).map(k=>k.plane), beside=others.filter(q=>lineTouches(q.region,a,b)), planes=[...near(pieces),level,...beside.flatMap(q=>near(q.pieces))];
  const curved=pieces.curved||beside.some(q=>q.pieces.curved);        // it bends at the sides of its strips, which are found below
  if(!curved) planes.forEach((p,i)=>planes.slice(i+1).forEach(q=>{const [u,v]=[a,b].map(e=>planeHeight(p,e)-planeHeight(q,e));if(u*v<0) cuts.push(u/(u-v));}));
  const left=[-(b[1]-a[1])/long,(b[0]-a[0])/long];
  for(const side of [1,-1]) for(const q of side>0?pieces.map(k=>k.shape):[...beside.map(k=>k.region),...beside.flatMap(k=>k.pieces.map(s=>s.shape)),...(walls||[])]) for(const t of lineIn(q,...[a,b].map(p=>[p[0]+left[0]*side*.5,p[1]+left[1]*side*.5]))) cuts.push(...t);
  cuts.sort((s,t)=>s-t);
  const pair=(s,t)=>{const mid=put((s+t)/2), past=[mid[0]-left[0],mid[1]-left[1]], next=beside.find(k=>regionHas(k.region,...past));return {mid,past,next,mine:pieceAt(pieces,[mid[0]+left[0],mid[1]+left[1]]),other:next?pieceAt(next.pieces,past):level};};
  if(curved){                                                        // and where a strip passes the height of what is beside it
    for(const [i,t] of [...cuts].entries()){
      const s=cuts[i-1];if(!i||(t-s)*long<1) continue;
      const {mine,other}=pair(s,t), [v,w]=[s,t].map(k=>planeHeight(mine,put(k))-planeHeight(other,put(k)));
      if(v*w<0) cuts.push(s+(t-s)*v/(v-w));
    }
    cuts.sort((s,t)=>s-t);
  }
  for(let i=1;i<cuts.length;i++){
    const [s,t]=[cuts[i-1],cuts[i]];
    if((t-s)*long<1) continue;
    const p=put(s), q=put(t), {mid,past,next,mine,other}=pair(s,t);
    const [h0,h1,n0,n1]=[planeHeight(mine,p),planeHeight(mine,q),planeHeight(other,p),planeHeight(other,q)];
    if(h0+h1>n0+n1+2) out.push([...p,...q,n0,n1,h1,h0]);
    else if(h0+h1<n0+n1-2&&!next&&walls&&!walls.some(w=>regionHas(w,...past)||regionGap(w,mid)<=1)) out.push([...q,...p,h1,h0,n0,n1]);
  }
  return out;
}
const regionEdges=region=>region.flatMap(q=>q.flatMap(r=>r.map((a,i)=>[a,r[(i+1)%r.length]])));
// The upright faces of a room under the roof: up to what is beside it, up into its roof windows, and the sides and fronts of its dormers
function roofRoomFaces(r,others,made){
  const out=regionEdges(r.region).flatMap(([a,b])=>edgeFaces(a,b,r.pieces,others,made.ceil,made.walls));
  const slopes=[{region:cutRegion(r.region,r.open.map(q=>q.hole)),pieces:r.lined}];
  for(const q of r.open) for(const [a,b] of regionEdges(q.hole)){
    if(q.kind!=='dormer'){
      const k=pieceAt(r.lined,[(a[0]+b[0])/2,(a[1]+b[1])/2]), h=[a,b].map(p=>planeHeight(k,p)), top=roofLining+q.thick+q.up;
      out.push([...a,...b,h[0],h[1],h[1]+top,h[0]+top]);continue;
    }
    for(const f of edgeFaces(a,b,q.pieces,slopes,made.ceil,null)){
      const [x0,y0,x1,y1,...h]=f;
      if(Math.max(q.into([x0,y0]),q.into([x1,y1]))>q.front+1){out.push(f);continue;}
      const s=q.across([x0,y0]), e=q.across([x1,y1]), mix=t=>[x0+(x1-x0)*t,y0+(y1-y0)*t,h[0]+(h[1]-h[0])*t,h[3]+(h[2]-h[3])*t];      // the front, with its window
      const stops=[0,...[-q.half,q.half].map(v=>(v-s)/(e-s)).filter(t=>t>0&&t<1),1].sort((u,v)=>u-v);
      for(let i=1;i<stops.length;i++){
        const [xa,ya,la,ta]=mix(stops[i-1]), [xb,yb,lb,tb]=mix(stops[i]), glass=Math.abs(q.across([(xa+xb)/2,(ya+yb)/2]))<q.half;
        for(const g of glass?[[la,lb,q.sill,q.sill],[q.head,q.head,tb,ta]]:[[la,lb,tb,ta]]) if(Math.max(g[2]-g[1],g[3]-g[0])>2) out.push([xa,ya,xb,yb,...g]);
      }
    }
  }
  return out.map(f=>f.map(tenth));
}
const roofRoomTops=r=>r.pieces.map(k=>({polys:regionRound(regionBig(sharedRegion(k.shape,r.region))),plane:k.plane})).filter(k=>k.polys.length);
// The lowest point of the roof over a shape on the top floor, where it comes lower than the walls. Otherwise null
function roofDip(made,ring){
  if(!made) return null;
  let low=Infinity;
  for(const k of made.slopes) for(const q of sharedRegion(k.shape,[[leftTurning(ring)]])) for(const p of q[0]) low=Math.min(low,planeHeight(k.plane,p));
  return low<made.ceil-1?low:null;
}
const planeRound=([a,b,c])=>[+a.toFixed(2),+b.toFixed(7),+c.toFixed(7)];
const roofLow=(made,outline)=>roofDip(made,outline)===null?undefined:made.slopes.map(k=>({polys:regionRound(k.shape),plane:planeRound(k.plane)}));       // for viewer/scene.js, which ends the walls there
// What walls and columns end in under a roof that starts lower than they do, as wall_tops() in ceilings.py
function wallEnds(region,slopes,ceil){
  const level=[ceil,0,0], low=slopes.map(k=>({plane:k.plane,polys:regionBig(regionUnder(sharedRegion(k.polys,region),k.plane,level))})).filter(k=>k.polys.length), rest=regionBig(cutRegion(region,low.map(k=>k.polys)));
  return [...low,...(rest.length?[{polys:rest,plane:level}]:[])];
}
// The first thing on the top floor that the roof cuts through, in words
function roofCuts(o,doc=all){
  const levels=doc.floors||[doc], i=roofLevel(o,levels.length), level=levels[i], rooms=level.rooms||[], follows=rooms.find(r=>r.ceiling==='roof');
  if(!roofSlopedOver(o)) return follows?follows.name+' follows the roof. Choose a gable, hip or shed roof, or give the room another ceiling first':'';
  const made=atticMade(i,o,doc), ceil=models[i]?.ceil??made?.ceil;
  if(!made) return '';
  for(const r of rooms){
    if(['roof','sky',undefined].includes(r.ceiling)) continue;        // one without its own ceiling gets this one, see roofJoins()
    const planes=ceilingPlanes(r), least=planes.length?ceilingLeast(r,planes):ceil, low=Math.min(...roomRings(r).map(q=>roofDip(made,q)??Infinity));
    if(low<least-1) return r.name+': the roof comes down to '+Math.round(low)+' mm here, lower than its ceiling. Let it follow the roof, or raise the eaves';
  }
  for(const [word,list,top] of [['door',level.doors,q=>q.height??level.door_height??doc.door_height??2100],['window',level.windows,q=>q.head??(q.glazed?ceil-200:level.door_height??doc.door_height??2100)]]) for(const q of list||[]){
    if(!Array.isArray(q.at)||q.at.length!==4) continue;               // one at an angle is checked by the build
    const low=roofDip(made,boxRing(q.at));
    if(low!==null&&low<top(q)-1) return 'A '+word+' is '+top(q)+' mm high and the roof comes down to '+Math.round(low)+' mm there. Make it lower, or raise the eaves';
  }
  return '';
}
// Rooms without a ceiling of their own follow a roof that comes lower than theirs
function roofJoins(o,doc){
  const levels=doc.floors||[doc], i=roofLevel(o,levels.length), level=levels[i], made=roofSlopedOver(o)&&atticMade(i,o,doc);
  if(!made) return doc;
  const rooms=level.rooms.map(r=>r.ceiling===undefined&&roomRings(r).some(q=>roofDip(made,q)!==null)?{...r,ceiling:'roof'}:r);
  if(rooms.every((r,n)=>r===level.rooms[n])) return doc;
  return doc.floors?{...doc,floors:doc.floors.map((f,n)=>n===i?{...f,rooms}:f)}:{...doc,rooms};
}
// A stretch of wall in the 3D model under such a roof: its sides as triangles, and its tops for sheet()
function wallUnder(ring,slopes,high){
  const points=[], tops=wallEnds([[leftTurning(ring)]],slopes,high);
  for(const {polys,plane} of tops) for(const [a,b] of regionEdges(polys)){
    const [p,q,r,s]=[[a[0],0,a[1]],[a[0],planeHeight(plane,a),a[1]],[b[0],planeHeight(plane,b),b[1]],[b[0],0,b[1]]];
    points.push(...p,...q,...r,...p,...r,...s);
  }
  return {points:points.map(v=>v/1000),tops};
}
