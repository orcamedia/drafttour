// One wall seen straight on, as on an elevation: the 3D model behind, and over it everything that can be picked up and moved to
// its height. Furniture, windows, doors, and the sockets and water points of the services. A place on the wall is [u, z]: how far
// along it from its left end as you look at it, and how high above the floor, in mm.
const WALL_VIEW={near:150,over:700,deep:3000,least:300,socket:86}; // how far from the wall something may stand, or rest on what stands there
const POINT_USUAL={outlet:300,switch:1100,board:1600,data:300,tap:1100,drain:500,valve:1000}; // where a point without a height is shown
let wallView=null,wallDrag=null,wallTimer=null,wallVersion='';      // wallView: {room, side, pan}, room and side as in drawnSides

// The walls of a room, left to right as you look at each: a is the left end, along the way to the right, into the way into the room,
// off how far the wall stands from the edge of the room.
function wallSides(room){
  const lines=wfRoomLines(room).filter(l=>!onCurve(l)).map(([p,q,n])=>{ // a curved wall is laid flat, see curvedSides
    const along=[n[1],-n[0]],back=dot([q[0]-p[0],q[1]-p[1]],along)<0;
    return {a:back?q:p,b:back?p:q,along,into:n};
  }), whole=[];
  for(const l of lines){                                   // a room in parts can have one wall in pieces
    const same=whole.find(w=>dot(w.along,l.along)>.9999&&(gapTo(w.b,l.a)<2||gapTo(l.b,w.a)<2));
    if(!same) whole.push(l);
    else if(gapTo(same.b,l.a)<2) same.b=l.b;
    else same.a=l.a;
  }
  const walls=wfWalls(),named={};
  const sides=whole.map(w=>{
    const seen=wfFaces(walls,w.a,w.b,w.into).filter(f=>!f[3]||f[3]>M.ceil/2),long=tenth(gapTo(w.a,w.b)),at={};
    for(const [u0,u1,off] of seen) at[off]=(at[off]||0)+u1-u0;
    const off=+(Object.entries(at).sort((p,q)=>q[1]-p[1])[0]?.[0]??0);
    return {...w,long,off,solid:!!seen.length};
  }).filter(w=>w.solid&&w.long>=WALL_VIEW.least);
  for(const w of sides){
    const k=[[0,1],[-1,0],[0,-1],[1,0]].findIndex(v=>dot(v,w.into)>.9999),name=k<0?'Wall at an angle':['Top wall','Right wall','Bottom wall','Left wall'][k];
    named[name]=(named[name]||0)+1;w.name=name+(named[name]>1?' '+named[name]:'');
  }
  return sides;
}
// Where the corners of a shape are, seen from the wall: from and to along it, and how far its back and its front are from it.
function wallReach(w,ring){
  if(w.flat){const at=ring.map(p=>w.flat(...p)), u=at.map(p=>p[0]), v=at.map(p=>p[1]);return [Math.min(...u),Math.max(...u),Math.min(...v),Math.max(...v)];}
  const at=ring.map(p=>[p[0]-w.a[0],p[1]-w.a[1]]),u=at.map(p=>dot(p,w.along)),v=at.map(p=>dot(p,w.into)-w.off);
  return [Math.min(...u),Math.max(...u),Math.min(...v),Math.max(...v)];
}
function pieceRing({x,y,w,h,obj}){
  const t=-(obj.angle||0)*Math.PI/180,mid=[x+w/2,y+h/2];
  // The plan turns clockwise with y down, which is the way SVG turns.
  return [[-w/2,-h/2],[w/2,-h/2],[w/2,h/2],[-w/2,h/2]].map(([a,b])=>[mid[0]+a*Math.cos(t)+b*Math.sin(t),mid[1]-a*Math.sin(t)+b*Math.cos(t)]);
}
// The lowest and the highest point of a piece as it is built, from its own underside, and whether above_floor lifts it.
const pieceHeights=new Map(), BUILDING=['plan','fullWalls','lowWalls','doors','windows','partitions','columns','solid','lifts','stairs','rises','skyholes','open','voids','leans','hoods','canopies','signs','niches','fittings','curves','curtains','railings','wallFinishes','skirting']; // left out: the piece alone is built
function pieceTall(item){
  const key=JSON.stringify({...item,x:0,d:0,above_floor:0});
  if(pieceHeights.has(key)) return pieceHeights.get(key);
  const T=THREE,empty=Object.fromEntries(BUILDING.map(k=>[k,[]]));
  const span=above_floor=>{
    const items=[{...item,above_floor}],built=buildScene(T,{...M,...empty,palette:all.palette||{},items:ownItems(items,[],M.doorH,all.palette),slab:null}),box=new T.Box3();
    for(const {geo} of built.parts){geo.computeBoundingBox();box.union(geo.boundingBox);geo.dispose();}
    for(const {o,u,v} of built.panels) for(const [i,j] of [[0,0],[1,0],[0,1],[1,1]]) box.expandByPoint(new T.Vector3(...o.map((p,k)=>p+u[k]*i+v[k]*j)));
    for(const {geo,matrix} of buildThings(T,{items,palette:M.palette},library)){const g=geo.clone().applyMatrix4(matrix);g.computeBoundingBox();box.union(g.boundingBox);g.dispose();}
    return box.isEmpty()?[0,0]:[box.min.y*1000,box.max.y*1000].map(Math.round);
  };
  const [z0,z1]=span(0),lifted=span(200),tall={z0,z1,lifts:Math.abs(lifted[0]-z0-200)<2&&Math.abs(lifted[1]-z1-200)<2};
  if(pieceHeights.size>400) pieceHeights.clear();
  pieceHeights.set(key,tall);
  return tall;
}
// True while something is held with the pointer, on the plan, in the model or on a wall. Nothing is saved or undone until it is let go.
const dragging=()=>!!(drag||wallDrag);
const wallRoom=()=>plan.rooms.find(r=>String(r.name)===wallView?.room);
const wallHigh=w=>w.flat?ceilingOver(w.middle):ceilingOver([0,1].map(k=>(w.a[k]+w.b[k])/2+w.into[k]*(w.off+30)));
// Everything on a wall: {id, key, i, name, u0, u1, z0, z1, front, up, across}. up and across say whether it can be moved that way.
function wallThings(w){
  const out=[],all=records(),built=sceneObjects(false).items,items=[];
  const inside=([u0,u1])=>Math.min(u1,w.long)-Math.max(u0,0)>Math.min(40,(u1-u0)/2);
  for(const o of all.filter(o=>o.key==='items'&&o.obj.type!=='rug')){
    const reach=wallReach(w,pieceRing(o));
    if(!inside(reach)||reach[2]<-60) continue;
    const item=built[o.i],tall=pieceTall(item),low=(tall.lifts?item.above_floor||0:0);
    items.push({id:o.id,key:o.key,i:o.i,o,name:o.name,u0:reach[0],u1:reach[1],back:reach[2],front:reach[3],z0:low+tall.z0,z1:low+tall.z1,foot:low,up:tall.lifts,across:true});
  }
  const on=items.filter(q=>q.back<=WALL_VIEW.near);
  for(const q of items) if(!on.includes(q)&&q.foot>0&&(q.back+q.front)/2<WALL_VIEW.over&&on.some(b=>q.u0<b.u1&&q.u1>b.u0&&q.back<b.front)) on.push(q); // a vase on the cabinet
  out.push(...on);
  for(const key of ['doors','windows']) (plan[key]||[]).forEach((obj,i)=>{
    const at=flat(obj),q=at?{at}:upright(obj),[u0,u1,v0,v1]=wallReach(w,wfRing(q.pose,q.at));
    if(v0>5||v1<-30||!inside([u0,u1])||v1-v0>u1-u0) return;
    const o=all.find(r=>r.id===key+'-'+i),[z0,z1]=key==='doors'?[0,obj.height??M.doorH]:windowHeights(obj);
    out.push({id:o.id,key,i,o,name:o.name,u0,u1,back:v0,front:0,z0,z1,up:key==='windows',across:true,edges:key==='doors'?['top']:['top','bottom']});
  });
  (plan.services||[]).forEach((obj,i)=>{
    if(!DATA.wallPoints.height[2].includes(obj.type)) return;
    const [u,,v]=wallReach(w,[obj.at]),half=WALL_VIEW.socket/2,wide=half*(obj.count||1),z=obj.height??POINT_USUAL[obj.type];
    if(v<-50||v>WALL_VIEW.near||u<0||u>w.long) return;
    out.push({id:'services-'+i,key:'services',i,obj,name:serviceTypes[obj.type][0]+' '+(i+1),u0:u-wide,u1:u+wide,back:v,front:v,z0:z-half,z1:z+half,middle:true,open:obj.height===undefined,up:true,across:true});
  });
  return out;
}

// How far into the room a wall is looked at: past the front of everything on it. A desk has its chair in front.
const wallDeep=things=>Math.min(WALL_VIEW.deep,Math.max(400,...things.map(t=>t.front+(t.o?.obj.type==='desk'?700:0)))+60);

// ---------- moving
const wallState=()=>{const room=wallRoom(),sides=room?drawnSides(room):[],w=sides[Math.min(wallView.side,sides.length-1)];return w&&{room,sides,w,high:wallHigh(w)};};
function wallNear(value,targets,radius){                   // the nearest line to take, as {by, at}
  let best=null;
  for(const [from,at] of targets){const by=at-from;if(Math.abs(by)<=radius&&(!best||Math.abs(by)<Math.abs(best.by))) best={by,at};}
  return best;
}
// Put a thing du along the wall and dz up, from where it was when it was picked up. Says why it cannot go there.
function wallPut(w,high,q,du,dz,before,edge){
  const plane=k=>w.along[k]*du,p=n=>+n.toFixed(3);
  if(q.key==='services'){
    const was=before.services[q.i];
    serviceList('services')[q.i]={...was,at:w.slide?w.slide(was.at,du).map(p):was.at.map((v,k)=>p(v+plane(k))),...(dz||was.height!==undefined?{height:Math.round((was.height??POINT_USUAL[was.type])+dz)}:{})};
    return '';
  }
  if(q.key==='windows'||q.key==='doors'){
    const was=before[q.key][q.i],now={...was};
    if(du){for(const k of ['at','line']) if(was[k]) now[k]=was[k].map((v,j)=>p(v+plane(j%2)));}
    if(dz){
      const least=Math.max(200,(typeof was.arch==='object'&&was.arch?.rise||was.rise||0)+100);
      if(q.key==='doors') now.height=Math.round(q.z1+dz);
      else{
        const sill=Math.round(q.z0+(edge==='top'?0:dz)),head=Math.round(q.z1+(edge==='bottom'?0:dz));
        if(sill<0||head>high||head-sill<least) return 'A window stays between the floor and the ceiling, and at least '+least+' mm high.';
        if(edge!=='top') now.sill=sill;
        if(edge!=='bottom') now.head=head;
      }
      const wrong=openingProblem(now,q.key);                // what the build would refuse
      if(wrong&&!openingProblem(was,q.key)) return wrong;
    }
    plan[q.key][q.i]=now;
    return '';
  }
  const was=before.items[q.i],now={...was,at:was.at.map((v,j)=>p(v+plane(j%2)))};
  if(w.slide&&du){                                         // along a curved wall it turns with the wall
    const mid=[q.o.x+q.o.w/2,q.o.y+q.o.h/2],to=w.slide(mid,du),turned=((was.angle||0)+w.bend(du)*180/Math.PI+540)%360-180;
    now.at=was.at.map((v,j)=>p(v+to[j%2]-mid[j%2]));
    if(Math.abs(turned)<.05) delete now.angle;else now.angle=tenth(turned);
  }
  if(dz) liftItem(now,q.foot+dz,q.o);
  plan.items[q.i]=now;
  return '';
}
// How high the underside of a piece is, kept in the plan only where it differs from where the piece would be anyway.
function liftItem(obj,low,o){
  const {above_floor,...rest}=obj,usual=hangAt(rest,o.w,o.h);
  if(Math.abs(low-usual)<.05) delete obj.above_floor;
  else obj.above_floor=tenth(Math.max(0,low));
}
// How low and how high a piece can be: its lower end and its upper end. A wall light and a piece made to size stay under
// the ceiling of the floor, also in a room that is higher, and a cabinet with a light under it needs a gap there.
function liftLimits(obj,high){
  const p=obj.parametric;
  return [p?.light&&furnitureKind(obj.type,p)==='sideboard'?40:0,p||obj.type==='wall_light'?Math.min(high,M.ceil):high];
}
function wallMove(du,dz,free){                             // free: no magnet
  const {q,w,high,things,before,riders,edge}=wallDrag,radius=free||!$('magnet').checked?0:10*wallDrag.px,step=+$('snap').value||1;
  const others=things.filter(t=>t.id!==q.id&&!riders.includes(t)),guides=[];
  if(edge) du=0;
  if(!q.up&&!edge) dz=0;
  // A small slip to the side keeps it straight up, and the other way round.
  if(radius&&Math.abs(du)<radius) du=0;
  if(radius&&Math.abs(dz)<radius) dz=0;
  if(du){
    const mids=[(q.u0+q.u1)/2,w.long/2],near=wallNear(du,[[q.u0+du,0],[q.u1+du,w.long],[mids[0]+du,mids[1]],
      ...others.flatMap(t=>[[q.u0+du,t.u0],[q.u0+du,t.u1],[q.u1+du,t.u0],[q.u1+du,t.u1],[mids[0]+du,(t.u0+t.u1)/2]])],radius);
    if(near){du+=near.by;guides.push(['u',near.at]);}
    else du=Math.round(du/step)*step;
    if(q.u1-q.u0<=w.long) du=Math.max(-q.u0,Math.min(w.long-q.u1,du));
    if(Math.abs(du)<.05) du=0;
  }
  if(dz){
    const [low,top]=[q.z0+dz,q.z1+dz],mid=(low+top)/2,ends=q.middle?[]:[...(edge==='top'?[]:[low]),...(edge==='bottom'?[]:[top])];
    const lines=[0,high,...others.filter(t=>!t.open).flatMap(t=>t.middle?[]:[t.z0,t.z1])];
    const near=wallNear(dz,[...ends.flatMap(e=>lines.map(l=>[e,l])),...(edge?[]:others.filter(t=>!t.open).map(t=>[mid,(t.z0+t.z1)/2]))],radius);
    if(near){dz+=near.by;guides.push(['z',near.at]);}
    else{const from=edge==='top'?q.z1:q.middle?(q.z0+q.z1)/2:q.z0;dz=Math.round((from+dz)/step)*step-from;}
    const [least,most]=q.key==='items'?liftLimits(q.o.obj,high):[0,high];
    if(!edge&&!q.middle) dz=Math.max(least-q.z0,Math.min(Math.max(0,most-q.z1),dz));
    if(q.middle) dz=Math.max(-mid+dz,Math.min(high-mid+dz,dz));
  }
  const error=wallPut(w,high,q,du,dz,before,edge);
  if(error){$('hint').textContent=error;return;}
  if(!edge) for(const r of riders) wallPut(w,high,r,du,dz,before);
  wallDrag.guides=guides;wallDrag.moved=!!(du||dz);
  $('hint').textContent=wallDrag.hint;
}
// What stands on a piece goes with it.
const wallRiders=(things,q)=>q.key!=='items'?[]:things.filter(t=>t!==q&&t.key==='items'&&t.up&&t.foot>0&&Math.abs(t.z0-q.z1)<=30&&(t.u0+t.u1)/2>q.u0&&(t.u0+t.u1)/2<q.u1&&(t.back+t.front)/2<q.front);
function wallSelect(id){
  const next=id.startsWith('services-')?'services':'objects';
  picked=[];
  if(layer!==next){layer=next;if(next==='services') $('serviceGroup').value='';}
  selected=id;
}
function wallPoint(e){
  const r=$('wallDrawing').getBoundingClientRect(),b=wallView.box;
  return [b.u+(e.clientX-r.left)*b.px,b.z-(e.clientY-r.top)*b.px];
}
function wallDown(e){
  if(wallDrag||e.button!==0||!wallView.box) return;
  const state=wallState();
  if(!state) return;
  if(serviceTool&&layer==='services') return wallPlace(e,state);
  const edge=e.target.dataset?.edge||'',id=edge?selected:e.target.closest?.('[data-id]')?.dataset.id||'';
  $('stage').focus({preventScroll:true});
  $('wallDrawing').setPointerCapture(e.pointerId);
  wallSelect(id);
  const things=wallThings(state.w),q=things.find(t=>t.id===id);
  wallDrag={pointer:e.pointerId,from:wallPoint(e),px:wallView.box.px,pan:wallView.pan.slice(),...state,things,q,edge,riders:q?wallRiders(things,q):[],state:snapshot(),guides:[],hint:q?q.name:wallHint};
  wallDrag.before=planIn(wallDrag.state);
  refresh();
}
function wallHover(e){
  if(!wallDrag||wallDrag.pointer!==e.pointerId) return;
  const p=wallPoint(e),du=p[0]-wallDrag.from[0],dz=p[1]-wallDrag.from[1];
  if(wallDrag.q){
    if(!wallDrag.moved&&Math.hypot(du,dz)<4*wallDrag.px) return;
    wallMove(du,dz,e.altKey);
    updateFields();
  }else{                                                   // the wall itself: pan, from where it is now
    wallView.pan=[wallView.pan[0]-du,wallView.pan[1]-dz];
  }
  draw();
}
function wallUp(cancel){
  if(!wallDrag) return;
  const {q,state,moved,pan}=wallDrag;
  wallDrag=null;
  if(!q){if(cancel) wallView.pan=pan;return draw();}
  if(cancel){all=state.all;plan=planIn(state);}
  else if(moved) remember(state);
  $('hint').textContent=wallHint;
  refresh();
}
// The arrow keys move what is selected by one step, and by 1 mm with Shift.
function wallKey(e){
  if(!wallView||document.querySelector('dialog[open]')) return;
  if(wallDrag){                                            // no other key does anything to what is held
    e.preventDefault();e.stopImmediatePropagation();
    if(e.key==='Escape') wallUp(true);
    return;
  }
  const way={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,1],ArrowDown:[0,-1]}[e.key];
  if(!way||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey) return;
  const state=wallState(),things=state?wallThings(state.w):[],q=things.find(t=>t.id===selected);
  e.preventDefault();e.stopImmediatePropagation();
  if(!q) return;
  if(way[1]&&!q.up){$('hint').textContent=q.key==='doors'?'Drag the top of a door to change its height':'This stands on the floor';return;}
  const step=e.shiftKey?1:+$('snap').value||1,before=snapshot(),by=way.map(n=>n*step),{w,high}=state;
  const [least,most]=q.key==='items'?liftLimits(q.o.obj,high):[0,high],low=q.middle?(q.z0+q.z1)/2:q.z0;
  // Only a step further out is refused: what is past an end already can come back.
  if(by[0]<0&&q.u0+by[0]<-.05||by[0]>0&&q.u1+by[0]>w.long+.05||by[1]<0&&low+by[1]<least-.05||by[1]>0&&q.z1+by[1]>most+.05){$('hint').textContent='It has reached the end of the wall';return;}
  let error='';
  for(const t of [q,...wallRiders(things,q)]) error||=wallPut(w,high,t,...by,planIn(before));
  if(error){$('hint').textContent=error;return;}
  remember(before);refresh();
}

// ---------- drawing
// A point of the services put on the wall, as high as it was tapped.
function wallPlace(e,{w,high}){
  const type=serviceTool.type,step=+$('snap').value||1,[u,z]=wallPoint(e).map(n=>Math.round(n/step)*step);
  if(u<0||u>w.long||z<0||z>high){$('servicePrompt').textContent='Tap a place on the wall';return;}
  serviceTool=null;
  edit(()=>{
    const list=serviceList('services');
    selected='services-'+list.length;
    list.push({type,at:(w.place?w.place(u,0):[0,1].map(k=>w.a[k]+w.along[k]*u+w.into[k]*w.off)).map(Math.round),height:z});
  });
}
const wallHint='Drag things up, down or along the wall · Drag the wall to move the view';
function wallFrame(w,high){                                  // what is in view: its upper left corner, and the mm in a pixel
  const svg=$('wallDrawing'),wide=svg.clientWidth||900,tall=svg.clientHeight||600,top=Math.min(64,tall*.16);
  const px=Math.max(w.long/Math.max(80,wide-130),high/Math.max(80,tall-top-70))/zoom,mid=[w.long/2+wallView.pan[0],high/2+wallView.pan[1]];
  return {u:mid[0]-wide*px/2,z:mid[1]+(tall+top-20)*px/2,px,wide:wide*px,tall:tall*px};
}
function wallInk(w,high,things){
  const {u,z,px,wide,tall}=wallView.box,q=things.find(t=>t.id===selected),out=[],Y=h=>-h;
  const text=(x,y,s,anchor='middle',turn='')=>`<text x="${x}" y="${y}" text-anchor="${anchor}" dominant-baseline="central" ${turn?`transform="rotate(-90 ${x} ${y})"`:''} font-family="Menlo,monospace" font-size="${12*px}" fill="#1d1b19" stroke="white" stroke-width="${4*px}" paint-order="stroke" pointer-events="none">${escapeText(s)}</text>`;
  // Paper around the wall, so that only the wall is seen of the model.
  out.push(`<path fill="#f3f0ea" fill-rule="evenodd" d="M${u} ${Y(z)}h${wide}v${tall}h${-wide}ZM0 ${Y(high)}h${w.long}V0H0Z"/><path d="M0 ${Y(high)}h${w.long}V0H0Z" fill="none" stroke="#1d1b19" stroke-width="${2*px}"/>`);
  out.push(text(w.long/2,28*px,lengthText(Math.round(w.long))),text(-26*px,Y(high/2),lengthText(Math.round(high)),'middle',true));
  const size=t=>(t.u1-t.u0)*(t.z1-t.z0);
  for(const t of things.slice().sort((a,b)=>size(b)-size(a))){             // the small ones over the large ones
    const held=t.key!=='services'&&isHeld(t.key),on=t===q,point=t.key==='services',color=on?'#96532c':point?serviceColors[serviceTypes[t.obj.type][1]]:'#6b635a';
    const grow=Math.max(0,(18*px-(t.u1-t.u0))/2),rise=Math.max(0,(18*px-(t.z1-t.z0))/2);                              // a finger has to find it
    const more=point?Math.max(0,16*px-(t.z1-t.z0))/2:0;                                                               // and an eye has to read it
    out.push(`<g data-id="${t.id}"${held?' pointer-events="none"':''} style="cursor:${held?'default':'grab'}"><title>${escapeText(t.name+(t.open?' · height not set':''))}</title>`+
      `<rect x="${t.u0-grow}" y="${Y(t.z1)-rise}" width="${t.u1-t.u0+2*grow}" height="${t.z1-t.z0+2*rise}" fill="transparent"/>`+
      `<rect class="wallThing" x="${t.u0-more}" y="${Y(t.z1)-more}" width="${t.u1-t.u0+2*more}" height="${t.z1-t.z0+2*more}" fill="${on?'#c97f4e33':point?'#ffffffd9':'transparent'}" stroke="${color}" stroke-width="${(on?2.5:point?1.5:1)*px}"${t.open?` stroke-dasharray="${4*px} ${3*px}"`:''}${on||point?'':' stroke-opacity=".35"'}/>`+
      (point?`<text x="${(t.u0+t.u1)/2}" y="${Y((t.z0+t.z1)/2)}" text-anchor="middle" dominant-baseline="central" font-family="Menlo,monospace" font-weight="700" font-size="${(t.z1-t.z0+2*more)*.55}" fill="${color}" pointer-events="none">${escapeText(serviceTypes[t.obj.type][3])}</text>`:'')+'</g>');
  }
  for(const [k,at] of wallDrag?.guides||[]) out.push(`<path pointer-events="none" stroke="#ac4c08" stroke-width="${1.5*px}" stroke-dasharray="${6*px} ${4*px}" d="${k==='u'?`M${at} ${Y(z)}v${tall}`:`M${u} ${Y(at)}h${wide}`}"/>`);
  if(q){
    // How far it is from the floor, from the ceiling and from what is beside it.
    const mid=(q.u0+q.u1)/2,level=(q.z0+q.z1)/2,beside=things.filter(t=>t!==q&&t.z0<q.z1&&t.z1>q.z0&&!wallRiders(things,q).includes(t));
    const left=Math.max(0,...beside.filter(t=>t.u1<=q.u0+1).map(t=>t.u1)),right=Math.min(w.long,...beside.filter(t=>t.u0>=q.u1-1).map(t=>t.u0)),low=q.middle?level:q.z0;
    const upright=(x,a,b)=>b-a>20?`<path pointer-events="none" stroke="#96532c" stroke-width="${px}" d="M${x} ${Y(a)}V${Y(b)}M${x-5*px} ${Y(a)}h${10*px}M${x-5*px} ${Y(b)}h${10*px}"/>`+text(x+7*px,Y((a+b)/2),lengthText(Math.round(b-a)),'start'):'';
    const across=(a,b,h)=>b-a>20?`<path pointer-events="none" stroke="#96532c" stroke-width="${px}" d="M${a} ${Y(h)}H${b}M${a} ${Y(h)-5*px}v${10*px}M${b} ${Y(h)-5*px}v${10*px}"/>`+text((a+b)/2,Y(h)-9*px,lengthText(Math.round(b-a))):'';
    out.push(upright(mid,0,low),upright(mid,q.z1,high),across(left,q.u0,level),across(q.u1,right,level));
    for(const edge of isLocked(q.key)?[]:q.edges||[]) out.push(`<rect data-edge="${edge}" x="${mid-16*px}" y="${Y(edge==='top'?q.z1:q.z0)-5*px}" width="${32*px}" height="${10*px}" rx="${4*px}" fill="white" stroke="#96532c" stroke-width="${2*px}" style="cursor:ns-resize"><title>${edge==='top'?'Drag its top':'Drag its sill'}</title></rect>`);
  }
  return out.join('');
}
function drawWall(){
  if(!wallRoom()) wallView=wallFirst()||wallView;             // another floor, or the room is gone
  const state=wallState(),svg=$('wallDrawing');
  wallChoices(state);
  if(!state){svg.innerHTML='';$('hint').textContent='No walls to look at in this room';return;}
  const {w,high}=state,things=wallThings(w);
  const b=wallView.box=wallFrame(w,high);
  svg.setAttribute('viewBox',[b.u,-b.z,b.wide,b.tall].join(' '));
  svg.innerHTML=wallInk(w,high,things);
  $('scale').textContent=Math.round(zoom*100)+'% · '+w.name;
  wallView.wall=w;wallView.deep=wallDeep(things);
  wallView.items=new Set(things.filter(t=>t.key==='items').map(t=>t.i));
  const version=JSON.stringify([floor,wallView.room,wallView.side,all.lighting,all.environment,all.palette,plan.finishes,plan.wall_finishes,plan.niches,plan.walls,plan.windows,plan.doors,plan.partitions,plan.fittings,plan.rooms,[...wallView.items].map(i=>plan.items[i])]);
  if(version===wallVersion) return paint();
  wallVersion=version;
  if(!wallTimer) wallTimer=setTimeout(()=>{wallTimer=null;if(wallView) renderModel();},wallDrag?90:0); // the outlines go at once, the model follows
  paint();
}
function wallCamera(){
  const {wall:w,box:b,deep}=wallView,mid=b.u+b.wide/2,z=b.z-b.tall/2,half=[b.wide/2000,b.tall/2000];
  const camera=new THREE.OrthographicCamera(-half[0],half[0],half[1],-half[1],0,deep/1000+1.5);
  const at=[0,1].map(k=>(w.a[k]+w.along[k]*mid+w.into[k]*(w.off+deep))/1000);
  camera.position.set(at[0],z/1000,at[1]);
  camera.lookAt(at[0]-w.into[0],z/1000,at[1]-w.into[1]);
  return camera;
}
function paintWall(){
  if(!renderer||!scene||!wallView?.box||!wallView.wall) return;
  const w=canvas.clientWidth,h=canvas.clientHeight,ratio=Math.min(2,devicePixelRatio);
  if(!w||!h) return;
  if(renderer.getPixelRatio()!==ratio) renderer.setPixelRatio(ratio);
  if(canvas.width!==Math.floor(w*ratio)||canvas.height!==Math.floor(h*ratio)) renderer.setSize(w,h,false);
  renderer.toneMappingExposure=.92*(all.lighting?.exposure??1)*(wallRoom()?.brightness||1);
  renderer.render(scene,wallCamera());
}

// ---------- which wall
function wallChoices(state){
  const rooms=plan.rooms.map(r=>String(r.name)),sides=(state?.sides||[]).map(s=>s.name+' · '+lengthText(Math.round(s.long))),key=JSON.stringify([rooms,sides]);
  if($('wallRoom').dataset.key!==key){
    $('wallRoom').dataset.key=key;
    $('wallRoom').replaceChildren(...rooms.map(name=>new Option(name,name)));
    $('wallSide').replaceChildren(...sides.map((s,i)=>new Option(s,i)));
  }
  $('wallRoom').value=wallView.room;
  $('wallSide').value=state?state.sides.indexOf(state.w):'';
  $('wallBefore').disabled=$('wallAfter').disabled=!state||state.sides.length<2;
}
// The wall to start with: the one nearest to what is selected, or else the longest of the room in the middle of the view.
function wallFirst(){
  const o=selected.startsWith('services-')?plan.services?.[+selected.split('-')[1]]:null,q=current()?.x!==undefined?current():null;
  const at=o?.at||q&&[q.x+q.w/2,q.y+q.h/2]||[cx,cy];
  const far=room=>Math.min(...wfRoomLines(room).map(([a,b])=>{const {l,along}=beside(at,a,b),t=Math.max(0,Math.min(1,along/l));return gapTo(at,a.map((v,k)=>v+(b[k]-v)*t));}));
  const rooms=plan.rooms.filter(r=>drawnSides(r).length),pointed=!!(o||q);
  const room=rooms.find(r=>inRoom(r,at))||rooms.map(r=>[far(r),r]).sort((a,b)=>a[0]-b[0])[0]?.[1];
  if(!room) return null;
  const sides=drawnSides(room),score=s=>{
    if(!pointed) return -s.long;
    const [u,,v]=wallReach(s,[at]);
    return Math.abs(v)+Math.max(0,-u,u-s.long);
  };
  return {room:String(room.name),side:sides.map((s,i)=>[score(s),i]).sort((a,b)=>a[0]-b[0])[0][1],pan:[0,0]};
}
function showWall(first=wallFirst()){
  if(!first){$('hint').textContent='Draw a room with walls first. Its walls can then be seen from the front.';return;}
  const keep=first.keep||selected;
  mode(false,false,first);
  if(keep){wallSelect(keep);refresh();}
}
function wallTurn(by){
  const {sides,w}=wallState();
  wallView.side=(sides.indexOf(w)+by+sides.length)%sides.length;
  wallView.pan=[0,0];zoom=1;wallSelect('');refresh();
}

// ---------- the height in the panel, in every view
function heightField(o){
  if(o.key!=='items'||o.obj.type==='wall_light'||o.obj.type==='rug'||o.obj.parametric) return '';
  const item=sceneObjects(false).items[o.i];
  return pieceTall(item).lifts?`<label>Above the floor<input type="number" data-mm id="aboveFloor" min="0" step="any" value="${tenth(item.above_floor||0)}"></label>`:'';
}
function wireHeight(){
  if(!$('aboveFloor')) return;
  $('aboveFloor').onchange=()=>{
    const o=current(),low=$('aboveFloor').valueAsNumber,item=sceneObjects(false).items[o.i],tall=pieceTall(item),high=ceilingOver([o.x+o.w/2,o.y+o.h/2]);
    if(!Number.isFinite(low)||low<0||low+tall.z1>high+1){
      $('aboveFloor').value=tenth(item.above_floor||0);$('hint').textContent='It must fit between the floor and the ceiling.';return;
    }
    edit(()=>{liftItem(current().obj,low,o);});
  };
}
function setupWallView(){
  const svg=$('wallDrawing');
  svg.onpointerdown=wallDown;svg.onpointermove=wallHover;
  svg.onpointercancel=()=>wallUp(true);svg.onlostpointercapture=()=>wallUp(false);
  svg.ondblclick=e=>{ // the dialog that belongs to it
    if(e.target.closest?.('[data-id]')) ($('cabEdit')||$('pfEdit')||$('configureModel'))?.click();
  };
  $('elevation').onclick=()=>{if(!wallView) showWall();};
  $('wallRoom').onchange=()=>{wallView.room=$('wallRoom').value;wallView.side=0;wallView.pan=[0,0];zoom=1;wallSelect('');refresh();};
  $('wallSide').onchange=()=>{wallView.side=+$('wallSide').value;wallView.pan=[0,0];zoom=1;wallSelect('');refresh();};
  $('wallBefore').onclick=()=>wallTurn(-1);
  $('wallAfter').onclick=()=>wallTurn(1);
  window.addEventListener('keydown',wallKey,true);
}
