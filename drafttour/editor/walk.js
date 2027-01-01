// Live navigation uses millimetres, with the same body radius as model.py.
// Recompute obstacles from the draft, never from the exported tour's old grid.
const walkHint='Drag to look · WASD or arrows on screen to walk';
let walking=false, placing=false, walkTimer, walkVersion='', obstacles=[], view=null;
let walkPlan='map', walkChoice='map', walkFolded=false;      // the plan while walking: a small map, beside the walk, or none. What was chosen. And whether Walk put the inspector away on a phone
const held=new Set(), touches=new Map();
const bodyRadius=190;

function doorGeometry(given){
  const screen=onGlass(given), door={...upright(given)}; // a door in a glass partition is a glass door
  if(screen||door.finish||door.color) door.glass??=glassDoor(given);
  const [x,y,b,d]=door.at;
  const open={up:[0,-1],down:[0,1],left:[-1,0],right:[1,0]}[door.swing];
  const panel=door.slide==='panel';
  const v=!!open[0], frame=door.passage?0:door.double||panel||door.fold?80:50, sign=open[0]+open[1];
  const start=v?y:x, end=v?d:b;
  const surface=(v?(sign>0?b:x):(sign>0?d:y))-sign*(door.inset||0);
  const sides=door.double?[true,false]:[['left','top'].includes(door.hinge)];
  if(door.passage) return {pose:door.pose||null,v,frame,screen,double:false,leaves:[],hole:[x,y,b,d],at:door.at};
  if(door.slide){
    const hole=v?[x,y-frame,b,d+frame]:[x-frame,y,b+frame,d];
    return {pose:door.pose||null,v,frame,screen,double:!!door.double||panel,hole,slide:door.slide,at:door.at,...slideDoor(door,v,open,sides)};
  }
  if(door.fold){
    const hole=v?[x,y-frame,b,d+frame]:[x-frame,y,b+frame,d];
    return {pose:door.pose||null,v,frame,screen,double:!!door.double,hole,fold:true,at:door.at,...foldDoor(door,v,open,sides)};
  }
  const leaves=sides.map(first=>{
    const at=first?start:end,n=first?1:-1;
    return {h:v?[surface,at]:[at,surface],open,shut:v?[0,n]:[n,0],
      w:(end-start)/sides.length,glass:door.glass??!!door.double};
  });
  return {pose:door.pose||null,v,frame,screen,double:!!door.double,leaves,hole:v?[x,y-frame,b,d+frame]:[x-frame,y,b+frame,d],at:door.at};
}
// Sliding doors: the same sums as drafttour/doors.py. Leaves are drawn open, block is the part that stays closed.
function slideDoor(door,v,s,firsts){
  const [x,y,r,f]=door.at, [a,b]=v?[y,f]:[x,r], [lo,hi]=v?[x,r]:[y,f];
  const mid=(lo+hi)/2, half=(hi-lo)/2, sign=s[0]+s[1], long=(b-a)/firsts.length;
  const pt=(u,t)=>v?[mid+sign*t,u]:[u,mid+sign*t];
  const rect=(u0,u1,t0,t1)=>{const p=pt(u0,t0),q=pt(u1,t1);return [Math.min(p[0],q[0]),Math.min(p[1],q[1]),Math.max(p[0],q[0]),Math.max(p[1],q[1])];};
  const leaves=[],arrow=[],block=[],ends=[];
  for(const first of firsts){
    const [u,n]=first?[a,1]:[b,-1];
    const leaf=(from,t,w,rest,stay=false)=>leaves.push({h:pt(from,t),open:v?[0,n]:[n,0],shut:s,w,glass:door.glass??(!!door.double||door.slide==='panel'),rest:pt(...rest),stay});
    let tail=.85*long,tip=.25*long;
    if(door.slide==='wall'){
      const w=long+(door.double?30:60);leaf(u-n*w,half+28,w,[u,half+28]);ends.push(u-n*w,u);
    }else if(door.slide==='pocket') leaf(u-n*(long-100),-22,long,[u,0]);
    else{
      const [each,tracks]=doorPanels(door,hi-lo),p=long/each,still=each-tracks+1,w=p+20,back=-22*tracks,gone=(still-1)*p;
      for(let i=0;i<still;i++) leaf(u+n*i*p,back,w,[u+n*i*p,back],true);
      for(let j=1;j<tracks;j++) leaf(u+n*(gone+60*j),back+44*j,w,[u+n*(still-1+j)*p,back+44*j]);
      block.push(rect(u,u+n*(gone+w+60*(tracks-1)),-half,half));
      tail=long*.95;tip=Math.min(still*p+60*tracks+10,long*.9);
    }
    const at=u+n*tip;
    arrow.push([...pt(u+n*tail,0),...pt(at,0)],[...pt(at,0),...pt(at+n*70,50)],[...pt(at,0),...pt(at+n*70,-50)]);
  }
  if(ends.length&&!door.double) ends.push(firsts[0]?b+60:a-60);
  return {leaves,arrow,block,rail:ends.length?rect(Math.min(...ends),Math.max(...ends),half+14,half+72):null};
}
function doorPanels(door,thick){ // on each side: how many panels, on how many tracks
  const each=(door.panels??(door.double?4:2))/(door.double?2:1);
  if(thick===undefined){const [a,b,c,d]=(flat(door)?{at:flat(door)}:upright(door)).at;thick=!door.line&&['left','right'].includes(door.swing)?c-a:d-b;}
  return [each,door.tracks??Math.min(each,Math.max(2,Math.min(3,Math.floor(thick/44))))];
}
function foldDoor(door,v,s,firsts){
  const [x,y,r,f]=door.at, [a,b]=v?[y,f]:[x,r], [lo,hi]=v?[x,r]:[y,f];
  const face=s[0]+s[1]>0?hi:lo, along=v?[0,1]:[1,0], leaves=[], span=(b-a)/firsts.length, wide=span/2;
  for(const first of firsts){
    const [u,n]=first?[a,1]:[b,-1], shut=[along[0]*n,along[1]*n], hinge=v?[face,u]:[u,face];
    leaves.push({h:hinge,open:s,shut,w:wide,glass:!!door.glass,fold:1,pair:0});
    leaves.push({h:[hinge[0]+s[0]*wide,hinge[1]+s[1]*wide],open:[-s[0],-s[1]],shut,w:wide,glass:!!door.glass,fold:-1,pair:1});
  }
  return {leaves,arrow:[],block:[],rail:null};
}
function walkObstacles(placement=false,except=null,out=false){ // 'wall': for a piece that hangs above the furniture. out: for the garden, with the outside doors open
  const {boxes,parts}=openWalls(placement?[]:allDoors().filter(d=>out||!d.outside).map(o=>({o})));
  for(const {pose,box} of parts) boxes.push(posedBox(pose,box)); // a box is four numbers, a ring is a list of points
  for(const door of plan.doors||[]) if(door.slide==='panel'&&(out||!door.outside)){
    const {pose,block}=doorGeometry(door);
    for(const b of block) boxes.push(pose?posedBox(pose,b):b);
  }
  for(const w of plan.windows||[]){const at=flat(w),q=upright(w);boxes.push(at||posedBox(q.pose,q.at));}
  for(const [x,y,w,h] of floorColumns()) boxes.push([x-w/2,y-h/2,x+w/2,y+h/2]);
  boxes.push(...railObstacles(),...(uneven()?.brinks||[]));
  for(const s of M.stairs) boxes.push(s.hole);
  for(const s of M.voids) boxes.push(s.ring);
  boxes.push(...lowPlaces(),...roofBeside());
  for(const p of all.outside?.pools||[]) if(p.floor===floor+1) boxes.push(poolEdge(p)?growRegion([[leftTurning(poolRing(p))]],poolEdge(p),!POOL_SHARP.includes(p.form||'rectangle'))[0][0]:poolRing(p));
  for(const {pose,v,line,segs,thick} of M.partitions){
    const t=1+thick/2;
    for(const [a,b] of segs){
      const box=v?[line[0]-t,a,line[0]+t,b]:[a,line[1]-t,b,line[1]+t];
      boxes.push(pose?posedBox(pose,box):box);
    }
  }
  for(const {key,obj,x,y,w,h} of records()){
    if(key==='items'&&obj!==except&&placement!=='wall'&&(placement||!obj.added)&&!obj.walk_through&&!['rug','decor','wall_light'].includes(obj.type)&&!hasTrunk(obj)&&!DATA.catalog[obj.model]?.hangs) boxes.push(obj.left||obj.right?cabinetFootprint(obj,x,y,w,h):obj.angle?posedBox([x+w/2,y+h/2,obj.angle],[-w/2,-h/2,w/2,h/2]):[x,y,x+w,y+h]);
    else if(key==='items'&&obj!==except&&!obj.walk_through&&!(obj.above_floor>0)) boxes.push(...postsOf(obj,x+w/2,y+h/2,w,h));
  }
  return boxes;
}
const hasTrunk=o=>o.type==='plant'&&!!DATA.catalog[o.model]?.posts; // a tree: one walks under its leaves
function postsOf(o,x,y,w,h){                                       // where a parasol, a pergola or a tree stands on the ground, as posts() in model.py
  const {posts,size}=DATA.catalog[o.model]||{};
  if(!posts) return [];
  const r=['down','right','up','left'].indexOf(o.face||'down'), [c,s]=[[1,0],[0,1],[-1,0],[0,-1]][r], kx=(r%2?h:w)/size[0], kz=(r%2?w:h)/size[2], a=(o.angle||0)*Math.PI/180;
  return posts.map(([u,v,wide])=>{
    const p=u*kx*c+v*kz*s, q=-u*kx*s+v*kz*c, m=[x+p*Math.cos(a)-q*Math.sin(a),y+p*Math.sin(a)+q*Math.cos(a)];
    return Array.from({length:16},(_,k)=>[m[0]+wide*Math.max(kx,kz)*Math.cos(k*Math.PI/8),m[1]+wide*Math.max(kx,kz)*Math.sin(k*Math.PI/8)]);
  });
}
function canStand(x,y){
  if(x<bodyRadius||y<bodyRadius||x>X-bodyRadius||y>Y-bodyRadius) return false;
  if(!insideRing(M.outline,[x,y])||edgeDistance(M.outline,[x,y])<bodyRadius) return false;
  return !obstacles.some(q=>{
    if(Array.isArray(q[0])) return insideRing(q,[x,y])||edgeDistance(q,[x,y])<bodyRadius;
    const [a,b,c,d]=q;
    return Math.max(a-x,0,x-c)**2+Math.max(b-y,0,y-d)**2<bodyRadius**2;
  });
}
// The garden is part of Walk: where one can stand there, and in the ground floor with its outside doors open, comes from the grid that a tour has
let yardKept=null;
const inYard=()=>walking&&!!view&&!floor&&!!all.outside&&!insideRing(M.outline,[view.x,view.y]);
function yardData(){
  if(floor||!all.outside) return null;
  const key=JSON.stringify([all.outside,all.floors?.map(f=>[f.outline,f.rooms])])+walkVersion;
  if(yardKept?.key!==key){
    let data=null;
    try{
      if(!outsideProblem(all.outside)){
        data=outsideData();
        const {nx,ny,runs}=data.grid, free=new Uint8Array(nx*ny);
        let at=0;runs.forEach((n,i)=>{if(i%2)free.fill(1,at,at+n);at+=n;});
        Object.assign(data,{free,height:gardenHeight(data)});
      }
    }catch(error){console.warn('The garden cannot be walked in.',error);}
    yardKept={key,data};
  }
  return yardKept.data;
}
function canStray(x,y){
  if(canStand(x,y)) return true;
  const data=yardData();
  if(!data) return false;
  const {cell,x0,y0,nx,ny}=data.grid, i=Math.floor((x-x0)/cell), j=Math.floor((y-y0)/cell);
  return i>=0&&j>=0&&i<nx&&j<ny&&!!data.free[j*nx+i];
}
const yardPlace=(x,y)=>yardData()?.places.filter(p=>insideRing(p.poly,[x,y])).sort((a,b)=>a.area-b.area)[0];
const roomAtView=(x,y)=>plan.rooms.find(r=>inRoom(r,[x,y]));
function freeSpot([x,y],room){
  const fits=(a,b)=>(!room||inRoom(room,[a,b]))&&canStand(a,b);
  if(fits(x,y)) return [x,y];
  let best=Infinity,spot=null;
  for(let b=50;b<Y;b+=100) for(let a=50;a<X;a+=100){
    const distance=(x-a)**2+(y-b)**2;
    if(distance<best&&fits(a,b)){best=distance;spot=[a,b];}
  }
  return spot;
}
function setView(at,look,room){
  const spot=!room&&canStray(...at)?at:freeSpot(at,room);
  if(!spot) return false;
  const [x,y]=spot;
  view={x,y,yaw:look?Math.atan2(look[0]-x,y-look[1]):view?.yaw??0,pitch:look?-.08:view?.pitch??-.08};
  return true;
}
function syncFloor(){
  obstacles=walkObstacles();
  const original=startOf(floor);
  const start=original??{at:models[floor-1]?.stairs[0]?.head||[X/2,Y/2]};
  if(!view) setView(start.at,start.look);
  else if(!canStray(view.x,view.y)){
    const at=[view.x,view.y], room=roomAtView(...at);
    if(!setView(at,null,room)&&!setView(at)) view=null;
  }
}
function walkCamera(aspect){
  const camera=new THREE.PerspectiveCamera(walkLens(all.environment,aspect,aspect<1?82:70),aspect,.025,Math.max(100,span/300));
  const yard=inYard()&&yardData();
  if(yard){camera.far=Math.max(camera.far,600);camera.updateProjectionMatrix();}
  camera.position.set(view.x/1000,yard?1.6+(yard.height(view.x,view.y)-yard.drop)/1000:Math.min(1.6+heightIn(uneven(),view.x,view.y)/1000,ceilingOver([view.x,view.y])/1000-.1),view.y/1000);
  camera.rotation.set(view.pitch,-view.yaw,0,'YXZ');
  return camera;
}
function moveView(forward,side,ms){
  if(!view) return;
  const c=Math.cos(view.yaw),s=Math.sin(view.yaw);
  const dist=ms*1.9/Math.max(1,Math.hypot(forward,side));
  const steps=Math.max(1,Math.ceil(dist/40));
  const dx=(forward*s+side*c)*dist/steps,dy=(-forward*c+side*s)*dist/steps;
  for(let i=0;i<steps;i++){
    if(canStray(view.x+dx,view.y)) view.x+=dx;
    if(canStray(view.x,view.y+dy)) view.y+=dy;
  }
  if(!floor&&!all.outside&&(plan.doors||[]).some(d=>d.outside&&edgeDistance(boxRing(upright(d).at),[view.x,view.y])<500)) $('hint').textContent='To walk out of the house, turn on Outside first, under Project';
}
function markView(){
  const mark=$('walker');
  if(!walking||!mark) return;
  const link=nearbyStair();
  $('crossLevel').hidden=!link;
  if(link) $('crossLevel').textContent=link.lift?'Take the lift to '+models[link.to].title:link.up?'Go upstairs ↑':'Go downstairs ↓';
  mark.setAttribute('visibility',view?'visible':'hidden');
  if(!view) return;
  if(walkPlan==='map'&&!mapGrows&&(!onMap()||mapGrown&&!offFloor())){   // walked off the map, into the garden, or back: the map is drawn again, and marks the view
    mapGrows=true;
    try{draw();}finally{mapGrows=false;}
    return;
  }
  mark.setAttribute('transform','translate('+view.x+' '+view.y+') rotate('+(view.yaw*180/Math.PI)+') scale('+(1/drawing.getScreenCTM().a)+')');
  $('location').textContent=roomAtView(view.x,view.y)?.name||(inYard()?yardPlace(view.x,view.y)?.name||outsideNames()[0]:'Doorway');
}
function paintWalk(){
  if(!walking) return;
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!view){
    $('location').textContent='No free floor';
    renderer?.clear();
    return;
  }
  markView();
  if(!renderer||!scene||!w||!h) return;
  if(scene.userData.yard!==undefined&&scene.userData.yard!==inYard()) return void renderModel(); // through an outside door: the other floors, the roof and the garden, or the rooms
  const shot=walkMovie.shot();
  const graphics=shot?previewGraphics.state():previewGraphics.size(w,h);
  const room=roomAtView(view.x,view.y),data=scene.userData,camera=walkCamera(shot?shot.width/shot.height:w/h);
  let target=.92*(all.lighting?.exposure??1)*(room?.brightness||1),again=false;
  if(data.meter){
    const now=performance.now(),dt=Math.max(.001,Math.min(.1,(now-(data.meterTime??now-16))/1000));
    data.meterTime=now;
    target*=data.meter(view.x,view.y,-view.yaw,view.pitch,previewLighting(planLighting(),nightPreview));
    if(Math.abs(target-renderer.toneMappingExposure)>.004){
      target=eyeAdapt(renderer.toneMappingExposure,target,dt);
      again=true;
    }
  }
  renderer.toneMappingExposure=target;
  if(data.probe){
    camera.coordinateSystem=renderer.coordinateSystem;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    if(!data.liveMirrors){
      data.eye=new THREE.PerspectiveCamera();
      data.liveMirrors=setupMirrors({T:THREE,rend:renderer,scene,cam:data.eye});
      for(const q of data.mirrorShapes)data.liveMirrors.add(scene,q);
    }
    data.eye.copy(camera);
    data.liveMirrors.rest();
    if(data.probe.draw(room?camera.position:null,room?.name,graphics.simple))again=true;
    data.liveMirrors.draw(true,graphics.simple||graphics.mode==='auto'&&w<700);
  }
  drawWorld(renderer,scene,camera);
  if(again&&!shot&&!data.nextPaint)data.nextPaint=requestAnimationFrame(()=>{
    data.nextPaint=0;
    if(scene?.userData===data&&walking&&!canvas.hidden)paintWalk();
  });
}
function updateWalk(){
  if(!walking) return;
  markView();
  const version=JSON.stringify([floor,all.outside,all.sun,all.lighting,all.environment,Object.keys(all.light_files||{}),all.palette,plan.finishes,plan.wall_finishes,all.skirting,plan.rooms.map(r=>r.skirting),plan.outline,plan.partitions,plan.levels,plan.level_steps,plan.rooms.map(r=>r.level),plan.walls,plan.columns,plan.hoods,plan.canopies,plan.signs,plan.niches,plan.ceiling_openings,plan.windows,plan.doors,plan.items,plan.fittings||automaticLights(),plan.rooms.map((r,i)=>[i,r]).filter(([,r])=>roomTiled(r)||floorFinish(r)||r.ceiling!==undefined).map(([i,r])=>[i,r.ceiling,floorFinish(r),roomRings(r)]),railingData(),M.voids.length,M.doorH]);
  if(walkVersion===version) return;
  walkVersion=version;
  jumpList();
  syncFloor();
  markView();
  // Throttle expensive scene generation during drags. Always use the latest draft.
  if(!walkTimer) walkTimer=setTimeout(()=>{
    walkTimer=null;
    if(walking) renderModel();
  },drag?100:0);
}
function positionView(p){
  if(!canStray(p.x,p.y)){
    $('hint').textContent='Choose clear floor away from walls and furniture';
    return;
  }
  setView([p.x,p.y]);
  togglePlacement(false);
  paintWalk();
}
// Walk has the whole stage. The plan is a small map in a corner, on which a click is a place to stand; beside the walk it is the plan to work on, as it
// always was; or it is away. A tool of the plan brings the plan beside the walk, as it needs the room.
const phoneSize=()=>!!window.matchMedia&&matchMedia('(max-width:750px),(max-width:950px) and (max-height:500px)').matches;
function walkPlanUI(){
  if(!walking) walkPlan=walkChoice;                           // a tool brought the plan beside the walk for that visit only
  const full=walking&&walkPlan!=='beside';
  $('stage').classList.toggle('mapPlan',walking&&walkPlan==='map');
  $('stage').classList.toggle('noPlan',walking&&walkPlan==='none');
  $('walkMap').hidden=!(walking&&walkPlan==='map');
  $('placeView').hidden=full;                                 // on the map every click is a place to stand
  $('walkPlan').value=walkPlan;
  // on a phone the inspector is under the stage: Walk takes its room, and gives it back with the plan
  if(full&&phoneSize()&&!$('dock').classList.contains('folded')){foldDock(true);walkFolded=true;}
  else if(!full&&walkFolded){foldDock(false);walkFolded=false;}
}
function setWalkPlan(kind,keep=true){
  walkPlan=['beside','none'].includes(kind)?kind:'map';
  if(keep){walkChoice=walkPlan;try{localStorage.setItem('drafttour-walk-plan',walkPlan);}catch{}}
  if(placing&&walkPlan!=='beside') togglePlacement(false);
  walkPlanUI();
  if(walking){draw();paint();}
}
// The map is the floor. In the garden it is the floor and the way to where the view is, and it is the floor again when the walk is back on it.
let mapGrows=false,mapGrown=false;
const offFloor=()=>!!view&&(view.x<0||view.y<0||view.x>X||view.y>Y);
function mapBox(pad){
  const far=1500,out=offFloor(),a=out?Math.min(0,view.x-far):0,b=out?Math.min(0,view.y-far):0,c=out?Math.max(X,view.x+far):X,d=out?Math.max(Y,view.y+far):Y;
  mapGrown=out;
  return [a-pad,b-pad,c-a+2*pad,d-b+2*pad];
}
function onMap(){                                             // is the place of the view on the map as it is drawn?
  const box=drawing.getAttribute?.('viewBox');
  if(!box) return true;                                       // the scripts alone, without a page
  const [x,y,w,h]=box.split(' ').map(Number);
  return !(view.x<x||view.y<y||view.x>x+w||view.y>y+h);
}
function arrived(){                                           // after a jump the map is as large as where the view is now asks for
  if(walkPlan==='map'&&(mapGrown||offFloor())) draw();
  paintWalk();
}
function standOnMap(e){
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(drawing.getScreenCTM().inverse()),at=[p.x,p.y],room=roomAtView(...at);
  if(room?setView(at,null,room):setView(at)) arrived();      // the free floor nearest to the click, in the room that was clicked
  else sayWrong('No clear standing space there');
  canvas.focus({preventScroll:true});
}
function togglePlacement(on){
  if(on&&libraryOpen)showFurniture(false);
  placing=on;
  $('placeView').classList.toggle('active',on);
  $('placeView').setAttribute('aria-pressed',String(on));
  drawing.style.cursor=on?'crosshair':'';
  $('hint').textContent=on?'Choose a clear spot on the floor plan':layerHint();
}
let frameId=0,lastStep=0;
function walkingFrame(now){
  frameId=0;
  if(!walking||insideEdit?.pointer?.move||(!held.size&&!touches.size)) return;
  const dt=Math.min(50,now-lastStep);lastStep=now;
  const keys=new Set([...held,...touches.values()]);
  const axis=(a,b)=>Number(keys.has(a))-Number(keys.has(b));
  moveView(axis('KeyW','KeyS'),axis('KeyD','KeyA'),dt);
  paintWalk();
  frameId=requestAnimationFrame(walkingFrame);
}
function startSteps(){
  if(frameId) return;
  lastStep=performance.now();
  frameId=requestAnimationFrame(walkingFrame);
}
function stopSteps(){
  held.clear();touches.clear();
  if(frameId) cancelAnimationFrame(frameId);
  frameId=0;
}
function newFloor(){ // another floor on screen: its rooms, and a fresh place to stand
  walkMovie.reset();
  view=null;
  jumpList();
}
function jumpList(){
  $('jump').replaceChildren(new Option('Go to room…',''),...plan.rooms.map((r,i)=>new Option(r.name,i)),...(floor?[]:outsideNames().map(name=>new Option(name,'out '+name))));
}
function setupWalk(){
  $('crossLevel').onclick=crossLevel;
  $('walk').onclick=()=>mode(false,true);
  $('placeView').onclick=()=>togglePlacement(!placing);
  try{walkPlan=localStorage.getItem('drafttour-walk-plan')||'map';}catch{}
  if(!['map','beside','none'].includes(walkPlan)) walkPlan='map';
  walkChoice=walkPlan;
  $('walkPlan').onchange=e=>{setWalkPlan(e.target.value);canvas.focus({preventScroll:true});};
  $('walkMap').onclick=standOnMap;
  $('walkMap').oncontextmenu=e=>e.preventDefault();
  $('rail').addEventListener?.('click',e=>{                   // before the tool itself
    if(walking&&walkPlan!=='beside'&&e.target.closest?.('.layers,#directTools,.measure')) setWalkPlan('beside',false);
  },true);
  setupRoomViews();
  newFloor();
  $('jump').onchange=e=>{
    const to=e.target.value, room=plan.rooms[to];
    e.target.value='';
    if(to.startsWith('out ')){
      const place=yardData()?.places.find(p=>p.name===to.slice(4));
      if(place&&setView(place.spot,place.look)){togglePlacement(false);arrived();}
      else sayWrong('No clear standing space there');
      return canvas.focus({preventScroll:true});
    }
    if(!room) return;
    if(setView(tourStand(room),tourLook(room),room)){
      togglePlacement(false);arrived();
    }else sayWrong('No clear standing space in '+room.name);
    canvas.focus({preventScroll:true});
  };
  window.addEventListener('keydown',e=>{
    if($('movieDialog').open||walkMovie.shot()?.guided||$('tourDialog').open||$('importDialog').open||!walking||e.ctrlKey||e.altKey||e.metaKey||['SELECT','INPUT'].includes(e.target.tagName)) return;
    if(e.key==='Escape'&&placing) togglePlacement(false);
    if(insideEdit?.pointer?.move||!['KeyW','KeyA','KeyS','KeyD'].includes(e.code)) return;
    e.preventDefault();held.add(e.code);startSteps();
  });
  window.addEventListener('keyup',e=>held.delete(e.code));
  window.addEventListener('blur',stopSteps);
  for(const key of ['KeyW','KeyA','KeyS','KeyD']){
    const button=$(key);
    button.onpointerdown=e=>{
      if(insideEdit?.pointer?.move)return;
      button.setPointerCapture(e.pointerId);
      touches.set(e.pointerId,key);startSteps();
    };
    button.onlostpointercapture=e=>touches.delete(e.pointerId);
  }
}

// Static meshes are already in world coordinates. Batch opaque triangles by
// finish so looking around does not require a draw call for every chair leg.
function batchSurfaces(scene){
  const batches=new Map();
  for(const mesh of scene.children){
    if(!mesh.isMesh||mesh.material.transparent||mesh.material.transmission) continue;
    if(!batches.has(mesh.material)) batches.set(mesh.material,[]);
    batches.get(mesh.material).push(mesh);
  }
  for(const [material,meshes] of batches){
    if(meshes.length<2) continue;
    const sources=meshes.map(m=>m.geometry.index?m.geometry.toNonIndexed():m.geometry);
    const count=sources.reduce((n,g)=>n+g.attributes.position.count,0);
    const merged=new THREE.BufferGeometry();
    for(const [attr,width] of [['position',3],['normal',3],...(material.userData.cloth?[['uv',2]]:[])]){
      const values=new Float32Array(count*width);
      let offset=0;
      for(const g of sources){
        const array=g.attributes[attr].array;
        values.set(array,offset);offset+=array.length;
      }
      merged.setAttribute(attr,new THREE.BufferAttribute(values,width));
    }
    scene.remove(...meshes);
    scene.add(new THREE.Mesh(merged,material));
  }
}
