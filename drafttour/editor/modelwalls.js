// Walls and partitions in the 3D model: where they stand in the picture, which one is at the pointer, the handles that change
// their shape, and drawing. Everything they do to the plan is what the same drag or tap does on the plan, see shape.js and direct.js.
const isWall=key=>key==='walls'||key==='partitions';
const wallTop=o=>o.key==='partitions'?M.ceil:Math.min(o.obj.height||M.ceil,MODEL_WALL);
// The ring around a stretch from p to q, as thick as t and longer by over at both ends
function stretchRing(p,q,t,over=0){
  const l=gapTo(p,q)||1, u=[(q[0]-p[0])/l,(q[1]-p[1])/l], at=(q,s,k)=>[q[0]+u[0]*over*s-u[1]*k*t/2,q[1]+u[1]*over*s+u[0]*k*t/2];
  return [at(p,-1,-1),at(q,1,-1),at(q,1,1),at(p,-1,1)];
}
const boxRing=([x,y,b,d])=>[[x,y],[b,y],[b,d],[x,d]];
const partitionThick=o=>Math.max(50,o.thickness||0);
// A wall as rings on the plan, one for each straight stretch
function wallRings({key,obj}){
  if(key==='partitions') return [stretchRing(obj.line.slice(0,2),obj.line.slice(2),partitionThick(obj))];
  if(!obj.path) return [boxRing(obj)];
  const t=obj.thickness||100;
  return pieces(obj).map(([p,q])=>stretchRing(p,q,t,isCurve(obj)?0:t/2));
}
function wallShape(o){
  const rings=wallRings(o), curve=o.key==='walls'&&isCurve(o.obj);
  // a curve is outlined as one ring, along one side and back along the other
  return {ring:rings[0],rings,outline:curve?[[...rings.flatMap(r=>[r[0],r[1]]),...rings.toReversed().flatMap(r=>[r[2],r[3]])]]:rings,round:curve,z0:0,z1:wallTop(o),up:false};
}
// The wall or partition that has this point of the picture on it. Paint, boards and skirtings stand a little in front of it.
function wallAround(at){
  let best=null;
  for(const o of records()){
    if(!isWall(o.key)||isHeld(o.key)||at[2]<2||at[2]>wallTop(o)+12) continue;
    for(const ring of wallRings(o)){
      const far=insideRing(ring,at)?0:Math.min(...ring.map((p,i)=>{const q=ring[(i+1)%4],{l,along}=beside(at,p,q),t=Math.max(0,Math.min(1,along/l));return gapTo(at,[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t]);}));
      if(far<=40&&(!best||far<best.far)) best={o,far};
    }
  }
  return best&&best.o;
}
// Where a ray goes into a box that stands at pose, from the floor to top, in mm. Nothing when it misses.
function boxHit(ray,[x,y,turn],[a,b,c,d],top){
  const w=turn*Math.PI/180, cos=Math.cos(w), sin=Math.sin(w), into=(u,v)=>[u*cos+v*sin,v*cos-u*sin];
  const from=[...into(ray.origin.x*1000-x,ray.origin.z*1000-y),ray.origin.y*1000], way=[...into(ray.direction.x,ray.direction.z),ray.direction.y];
  let near=0, far=Infinity;
  for(const [k,low,high] of [[0,a,c],[1,b,d],[2,0,top]]){
    if(Math.abs(way[k])<1e-9){if(from[k]<low||from[k]>high) return null;continue;}
    const [s,t]=[(low-from[k])/way[k],(high-from[k])/way[k]].sort((p,q)=>p-q);
    near=Math.max(near,s);far=Math.min(far,t);
  }
  if(near>far) return null;
  const p=ray.at(near/1000,new THREE.Vector3());
  return {far:near/1000,at:[p.x*1000,p.z*1000,p.y*1000]};
}
function partitionHit(ray,o){
  const {pose,line:[x,y],v,segs}=partitionModel(o), t=partitionThick(o)/2;
  return segs.map(([s,e])=>boxHit(ray,pose||[0,0,0],v?[x-t,s,x+t,e]:[s,y-t,e,y+t],M.ceil)).filter(Boolean).sort((a,b)=>a.far-b.far)[0];
}
// The glass of a partition is not drawn in the model either: like a window it is taken where nothing nearer is
function glassAt(ray,far){
  let best=null;
  if(!isHeld('partitions')) for(const o of records()) if(o.key==='partitions'){
    const hit=partitionHit(ray,o.obj);
    if(hit&&hit.far<far&&(!best||hit.far<best.way)) best={o,z:hit.at[2],way:hit.far};
  }
  return best;
}
// The place on the plan that a tool points at: on the wall that is seen there, or else on the floor, through the furniture
function modelPoint(e){
  const ray=modelRay(e).ray, {boxes,parts}=openWalls([...allDoors(),...(plan.windows||[])].map(o=>({o}))), hits=[];
  for(const box of boxes) hits.push(boxHit(ray,[0,0,0],box,MODEL_WALL));
  for(const {pose,box,height} of parts) hits.push(boxHit(ray,pose,box,Math.min(height??M.ceil,MODEL_WALL)));
  if(directTool?.kind==='door') for(const o of plan.partitions||[]) hits.push(partitionHit(ray,o));
  const hit=hits.filter(Boolean).sort((a,b)=>a.far-b.far)[0], [x,y]=hit?hit.at:modelLevel(e,0)||[cx,cy];
  return {x,y};
}
// The floor of the model in the picture: what is drawn with this in front of it, in mm on the plan, lies on the floor.
function floorMatrix(camera,w,h,z=0){
  const at=(x,y)=>{const q=new THREE.Vector3(x/1000,z/1000,y/1000).project(camera);return [(1+q.x)*w/2,(1-q.y)*h/2];}, o=at(0,0), x=at(1000,0), y=at(0,1000);
  return [(x[0]-o[0])/1000,(x[1]-o[1])/1000,(y[0]-o[0])/1000,(y[1]-o[1])/1000,...o];
}
// The handles of the selected wall stand on its top, where nothing hides them.
function wallHandles(o,z,at){
  return handlesOf(o).map(([key,x,y])=>{
    const [u,v]=at([x,y],z), gap=key[0]==='g';
    return `<circle data-handle="${key}" cx="${u}" cy="${v}" r="${gap?6:8}" fill="${gap?'#f0e4db':'white'}" style="cursor:move;pointer-events:all"/>`;
  }).join('');
}
