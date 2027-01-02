// Editing in the 3D model: a click selects what is under the pointer, a drag of the selected thing moves it over the floor as a
// drag on the plan does, and the arrow above it lifts it. A wall has handles at its ends, see modelwalls.js. Several selected things move together. A drag of anything else turns the model.
let modelDrag=null,modelTimer=null;
const modelView=()=>!canvas.hidden&&!walking&&!wallView;
const MODEL_WALL=1050;                                     // the walls of the cutaway stop here, and its doors are gaps in them

// The box of a thing in the model: its corners on the plan and how high it reaches.
function thingBox(o){
  if(!o||!['items','doors','windows','walls','partitions'].includes(o.key)||o.x===undefined) return null;
  if(isWall(o.key)) return wallShape(o);
  if(o.key==='items'){
    const item=sceneObjects(false).items[o.i];
    if(o.obj.type==='rug') return {ring:pieceRing(o),z0:0,z1:15,up:false};
    const tall=pieceTall(item),low=tall.lifts?item.above_floor||0:0;
    const down=gardenDrop({type:o.obj.type,x:o.x+o.w/2,d:o.y+o.h/2});
    return {ring:pieceRing(o),z0:low+tall.z0-down,z1:low+tall.z1-down,foot:low,down,up:tall.lifts};
  }
  if(o.key==='doors'||o.key==='windows'){
    const at=flat(o.obj),q=at?{at}:upright(o.obj),[sill,head]=o.key==='doors'?[0,o.obj.height??M.doorH]:windowHeights(o.obj);
    return {ring:wfRing(q.pose,q.at),z0:sill,z1:o.key==='doors'?Math.min(head,MODEL_WALL):head,up:false};
  }
  return null;
}
function modelRay(e){
  const r=canvas.getBoundingClientRect(),camera=walking?walkCamera(r.width/r.height):cutawayCamera(r.width/r.height),ray=new THREE.Raycaster();
  camera.updateMatrixWorld();
  ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
  return ray;
}
// What is seen at the pointer. A window's pane is not drawn, so a press in it meets what is behind: a thing there is
// taken, and where there is only floor or wall, or nothing, the window is.
function modelAt(e){
  if(!scene) return null;
  const ray=modelRay(e);
  let end=null,solid=null;
  for(const hit of ray.intersectObjects(scene.children)){
    if(!hit.object.visible||hit.object.userData.garden) continue;
    const at=[hit.point.x*1000,hit.point.z*1000,hit.point.y*1000],o=thingAround(at);
    if(o) return {o,z:at[2]};
    if(!hit.object.material.transparent&&!hit.object.material.transmission){end=hit;solid=wallAround(at);break;}   // the glass of a table is part of it, other glass is looked through
  }
  const far=end?end.distance:Infinity,[pane]=[paneAt(ray.ray,far),glassAt(ray.ray,far)].filter(Boolean).sort((a,b)=>a.way-b.way);
  return pane||solid&&{o:solid,z:end.point.y*1000};
}
// The thing whose box holds this point of the model, the smallest where there are several.
function thingAround(at){
  const near=12;
  let best=null;
  for(const o of records()){
    const b=isHeld(o.key)||isWall(o.key)?null:thingBox(o);
    if(!b||at[2]<b.z0-near||at[2]>b.z1+near||at[2]<2&&o.obj.type!=='rug'&&o.key!=='doors') continue;       // the floor under a table is the floor
    const [p,q,,s]=b.ring,side=(to)=>{const v=[to[0]-p[0],to[1]-p[1]],l=Math.hypot(...v)||1,u=((at[0]-p[0])*v[0]+(at[1]-p[1])*v[1])/l;return u>-near&&u<l+near;};
    if(!side(q)||!side(s)) continue;
    const size=o.w*o.h*Math.max(1,b.z1-b.z0);
    if(!best||size<best.size) best={o,size};
  }
  return best&&best.o;
}
// The nearest window whose pane the ray goes through before it has gone far, in metres.
function paneAt(ray,far){
  let best=null;
  for(const o of isHeld('windows')?[]:records().filter(o=>o.key==='windows')){
    const {ring:[p,q,r,s],z0,z1}=thingBox(o),mid=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2];
    const [a,b]=Math.hypot(q[0]-p[0],q[1]-p[1])>Math.hypot(s[0]-p[0],s[1]-p[1])?[mid(p,s),mid(q,r)]:[mid(p,q),mid(s,r)];
    const v=[b[0]-a[0],b[1]-a[1]],l=Math.hypot(...v)||1;
    const flat=new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(-v[1]/l,0,v[0]/l),new THREE.Vector3(a[0]/1000,0,a[1]/1000));
    const to=ray.intersectPlane(flat,new THREE.Vector3());
    if(!to) continue;
    const u=((to.x*1000-a[0])*v[0]+(to.z*1000-a[1])*v[1])/l,z=to.y*1000,way=to.distanceTo(ray.origin);
    if(u>=0&&u<=l&&z>=z0&&z<=z1&&way<far&&(!best||way<best.way)) best={o,z,way};
  }
  return best;
}
// Where the ray meets the level z, in mm on the plan.
function modelLevel(e,z){
  const p=modelRay(e).ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0,1,0),-z/1000),new THREE.Vector3());
  return p&&[p.x*1000,p.z*1000];
}
const modelScale=()=>{ // mm in a pixel across the picture, and how much of a height is seen
  const h=canvas.clientHeight,camera=cutawayCamera(canvas.clientWidth/h),px=(camera.top-camera.bottom)*1000/h;
  return {px,up:Math.cos(Math.asin(1.5/Math.hypot(1,1.5)))};
};

// True when the press was for editing, false when it turns the model.
function modelDown(e){
  if(!modelView()||outsideOn()||piece||layer!=='objects'||e.button!==0) return false;
  if(directTool){                                          // a tap draws, a drag still turns the model
    const {clientX,clientY,altKey,shiftKey}=e;
    modelDrag={id:e.pointerId,from:[clientX,clientY],tap:{clientX,clientY,altKey,shiftKey},moved:false};
    return false;
  }
  const lift=!!e.target.closest?.('[data-lift]'),handle=e.target.dataset?.handle;
  const hit=lift||handle?null:modelAt(e),together=!!hit&&group().some(o=>o.id===hit.o.id); // one of several: they move as one
  if(together) selected=hit.o.id;
  const o=current(),mine=lift||handle||hit&&o&&hit.o.id===o.id;
  modelDrag={id:e.pointerId,from:[e.clientX,e.clientY],hit:hit?.o.id||'',mine,lift,z:handle?wallTop(o):hit?.z??0,moved:false};
  if(!mine||isLocked(o.key)) return false;
  modelDrag.at=lift?null:modelLevel(e,modelDrag.z);
  modelDrag.box=thingBox(o);
  modelDrag.high=ceilingOver([o.x+o.w/2,o.y+o.h/2]);
  drag={handle,id:e.pointerId,o,before:snapshot(),hint:TALK.written($('hint')),cx,cy,size:[X,Y]};
  if(together) drag.group=group();
  return true;
}
function modelMove(e){
  if(!modelDrag||modelDrag.id!==e.pointerId) return false;
  if(Math.hypot(e.clientX-modelDrag.from[0],e.clientY-modelDrag.from[1])>3) modelDrag.moved=true;
  if(!drag) return false;
  if(!modelDrag.moved) return true;
  const {o}=drag,step=+$('snap').value||1,scale=modelScale();
  if(modelDrag.lift){
    const {box,high}=modelDrag,by=(modelDrag.from[1]-e.clientY)*scale.px/scale.up;
    const tops=$('magnet').checked&&!e.altKey?records().filter(r=>r.id!==o.id&&r.key==='items').map(thingBox).filter(b=>b&&modelOver(b.ring,box.ring)).map(b=>b.z1+(b.down||0)):[];
    let low=Math.round((box.foot+by)/step)*step;
    const top=tops.find(t=>Math.abs(t-box.foot-by)<10*scale.px);
    if(top!==undefined) low=top;
    const [least,most]=liftLimits(o.obj,high);
    low=Math.max(least,Math.min(most-(box.z1+box.down-box.foot),low));
    liftItem(current().obj,low,o);
    drag.lifted=drag.moved=Math.abs(low-box.foot)>.05;
    $('hint').textContent=lengthText(Math.round(low))+' above the floor'+(top!==undefined&&low?' · on top':'');
  }else{
    const p=modelLevel(e,modelDrag.z);
    if(!p||!modelDrag.at) return true;
    const dx=Math.round((p[0]-modelDrag.at[0])/step)*step,dy=Math.round((p[1]-modelDrag.at[1])/step)*step,x=o.x+dx,y=o.y+dy;
    if(drag.group){
      shiftGroup(drag.group,()=>[dx,dy],planIn(drag.before));
      drag.moved=dx!==0||dy!==0;drag.dragged=true;
      return modelSoon();
    }
    const radius=$('magnet').checked&&!e.altKey&&(dx||dy)?snapRadius():0;
    if(drag.handle){
      if(!dx&&!dy&&!drag.moved) return true;
      const {error,guides}=reshape(o,drag.handle,dx,dy,planIn(drag.before),radius);
      if(!error) drag.moved=true;
      drag.guides=guides;
      const now=current(),long=now.points?.length===2?gapTo(...now.points):now.points?0:Math.max(now.w,now.h);
      $('hint').textContent=error||(long?lengthText(Math.round(long))+' long':drag.hint)+(guides[0]?' · Joined to '+standsIn(guides[0].wall):'');
      updateFields();
      return modelSoon();
    }
    const guides=drag.guides=moveOnPlan(o,x,y,planIn(drag.before),radius);
    if(guides.error){$('hint').textContent=guides.error;return true;}
    const now=current();
    drag.moved=now.x!==o.x||now.y!==o.y||now.w!==o.w||now.h!==o.h;
    $('hint').textContent=guides[0]?'Snapped to '+standsIn(guides[0].wall):drag.hint;
  }
  updateFields();
  return modelSoon();
}
function modelSoon(){ // the outline goes at once, the model follows
  modelInk();
  modelTimer??=setTimeout(()=>{modelTimer=null;if(modelView()) renderModel();},90);
  return true;
}
const modelOver=(a,b)=>{const p=bounds(a),q=bounds(b);return p[0]<q[2]&&p[2]>q[0]&&p[1]<q[3]&&p[3]>q[1];};
function modelUp(cancel=false){
  if(!modelDrag) return;
  const {moved,hit,tap}=modelDrag;
  modelDrag=null;
  clearTimeout(modelTimer);modelTimer=null;
  if(tap){
    if(!moved&&!cancel&&directTool&&modelView()) directPick(tap);
    return;
  }
  if(drag){
    const alone=drag.group&&!drag.dragged&&!cancel;        // a plain click on one of several selects it alone
    finishDrag(cancel);
    if(alone) modelSays();
    return;
  }
  if(moved||cancel||!modelView()||selected===hit&&!picked.length) return;
  picked=[];selected=hit;                                  // a click, not a turn of the model
  refresh();
  modelSays();
}
function modelSays(){
  const o=current();
  $('hint').textContent=o?o.name+' · Drag it to move it'+(thingBox(o)?.up?', drag the arrow to lift it':isWall(o.key)?', drag a handle to change its shape':''):modelHint;
}
const modelHint='Click a thing or a wall to select it · Drag to orbit · '+(globalThis.matchMedia?.('(pointer:coarse)').matches?'Two fingers to zoom and slide':'Drag with the right button to slide')+' · Doors shown as openings';

// The outline of what is selected, over the picture.
function modelInk(){
  const svg=$('modelInk'),shown=modelView()&&!outsideOn()&&layer==='objects'&&!libraryOpen,o=shown?current():null,b=o&&thingBox(o);
  const more=shown?group().filter(q=>q.id!==selected):[],boxes=[...more.map(thingBox),b].filter(Boolean);
  const drawn=shown&&!!directTool;
  svg.style.display=boxes.length||drawn?'':'none';
  if(!boxes.length&&!drawn) return;
  const w=canvas.clientWidth,h=canvas.clientHeight,camera=cutawayCamera(w/h);
  camera.updateMatrixWorld();
  const at=([x,y],z)=>{const q=new THREE.Vector3(x/1000,z/1000,y/1000).project(camera);return [(1+q.x)*w/2,(1-q.y)*h/2];};
  let marks='';
  if(b&&isWall(o.key)&&!more.length&&!drawn&&!isLocked(o.key)) marks=wallHandles(o,b.z1,at);
  if(b?.up&&!more.length&&!isLocked(o.key)){               // several keep their heights
    const top=b.ring.map(p=>at(p,b.z1)),mid=[0,1].map(k=>(b.ring[0][k]+b.ring[2][k])/2),[u,v]=at(mid,b.z1);
    const peak=Math.min(...top.map(p=>p[1]))-30;
    marks=`<path d="M${u} ${v}V${peak+11}" stroke-dasharray="3 3"/><g data-lift="1" style="cursor:ns-resize;pointer-events:all"><title>Drag up or down to change its height above the floor</title>
      <circle cx="${u}" cy="${peak}" r="11" fill="white"/><path d="M${u} ${peak-6}V${peak+6}M${u-3.5} ${peak-3}L${u} ${peak-6.5}L${u+3.5} ${peak-3}M${u-3.5} ${peak+3}L${u} ${peak+6.5}L${u+3.5} ${peak+3}"/></g>`;
    if(b.foot>0){
      const [s,t]=at(mid,0),foot=b.ring.map(p=>at(p,0));
      marks+=`<path d="M${foot.map(p=>p.join(' ')).join('L')}Z" stroke-dasharray="4 3" stroke-width="1"/><path d="M${s} ${t}L${at(mid,b.foot).join(' ')}" stroke-width="1"/><text x="${s+6}" y="${t+4}" stroke="white" stroke-width="4" paint-order="stroke" fill="#1d1b19" font-family="Menlo,monospace" font-size="12">${escapeText(lengthText(Math.round(b.foot)))}</text>`;
    }
  }
  const frame=({ring,outline=[ring],round,z0,z1})=>outline.map(ring=>{
    const low=ring.map(p=>at(p,z0)),top=ring.map(p=>at(p,z1)),n=ring.length;
    return `<path fill="#c97f4e" fill-opacity=".14" d="M${low.map(p=>p.join(' ')).join('L')}Z"/><path d="M${top.map(p=>p.join(' ')).join('L')}Z${low.map((p,i)=>round&&![0,n/2-1,n/2,n-1].includes(i)?'':'M'+p.join(' ')+'L'+top[i].join(' ')).join('')}"/>`;
  }).join('');
  svg.innerHTML=`<g fill="none" stroke="#96532c" stroke-width="1.75" stroke-linejoin="round">${boxes.map(frame).join('')}${marks}</g>`;
  if(drag?.guides?.length||drawn) svg.insertAdjacentHTML('beforeend',`<g transform="matrix(${floorMatrix(camera,w,h).join(' ')})">${snapGuides(drag?.guides||[])}<g id="modelDirect"></g></g><g id="modelDirectTop" transform="matrix(${floorMatrix(camera,w,h,MODEL_WALL).join(' ')})"></g>`);
  if(drawn) directPaint();
}
// The arrow keys follow the picture: which way on the plan is nearest to it from where the model is seen.
function modelWay([x,y]){
  if(!modelView()) return [x,y];
  const c=Math.cos(angle),s=Math.sin(angle),to=[x*c+y*s,-x*s+y*c];
  return Math.abs(to[0])>=Math.abs(to[1])?[Math.sign(to[0]),0]:[0,Math.sign(to[1])];
}
function setupModelEdit(){
  const svg=$('modelInk');
  svg.onpointerdown=e=>{
    if(!e.target.closest('[data-lift],[data-handle]')||drag) return;
    $('stage').focus({preventScroll:true});
    if(modelDown(e)) svg.setPointerCapture(e.pointerId);
  };
  svg.onpointermove=modelMove;
  svg.onpointercancel=()=>modelUp(true);
  svg.onlostpointercapture=()=>modelUp();
}
