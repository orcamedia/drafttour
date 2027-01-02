// In-place editing uses the same plan records in Walk, the cutaway and Decorate.
// A moving piece only enters the draft when the pointer is released.
let insideEdit=null;
function insideWall(at,normal){
  let best=null;
  for(const room of plan.rooms)for(const [a,b,n] of wfRoomLines(room)){
    const {l,along,off}=beside(at,a,b),gap=Math.hypot(off,Math.max(0,-along,along-l));
    if(gap>WALL_FINISH.near+50||best&&best.gap<=gap||dot(n,normal)<.6)continue;
    const line=[...a,...b].map(tenth);
    if(wallFinishRuns(Infinity,[{room:room.name,line}])[0].runs.length)best={room:room.name,line,gap};
  }
  return best;
}
function insideHit(e){
  if(!scene||walking&&!view)return;
  const ray=modelRay(e);
  for(const hit of ray.intersectObjects(scene.children)){
    const {material:m,visible}=hit.object;
    if(!visible||!m||m.transparent||m.transmission||!hit.face)continue;
    const p=hit.point,at=[p.x*1000,p.z*1000],key=m.userData.wallCover?'wall':m.userData.surface;
    if(key==='floor'){
      const room=plan.rooms.findLast(r=>inRoom(r,at));
      return {key,room:room?.name};
    }
    if(key==='ceil')return {key};
    if(key==='wall'){
      const n=hit.face.normal.clone().transformDirection(hit.object.matrixWorld);
      if(n.dot(ray.ray.direction)>0)n.negate();
      const side=insideWall(at,[n.x,n.z]);
      return side?{key,...side}:{key:'unavailable'};
    }
    const o=thingAround([...at,p.y*1000]);
    if(o?.key==='items'&&!isHeld('items'))return {key:'items',o,z:p.y*1000};
    return;
  }
}
function insideCoat(target,s){
  const {key,room,line}=target;
  if(key==='wall'){
    const list=plan.wall_finishes||[],i=list.findLastIndex(f=>f.room===room&&
      String(f.line)===String(line)&&!f.from&&!f.to&&!f.glow&&!wfIsBoard(f));
    const f={room,line,kind:s.kind==='custom'?'wallpaper':s.kind,color:s.color};
    if(s.kind==='custom')f.image=s.image;
    if(s.second)f.second=s.second;
    if(s.kind!=='paint'){f.scale=s.scale;f.rotation=s.rotation;}
    if(i>=0&&list[i].id)f.id=list[i].id;
    edit(()=>{if(i<0)(plan.wall_finishes??=[]).push(f);else list[i]=f;});
  }else if(key==='floor'&&room){
    const r=plan.rooms.find(r=>r.name===room);
    if(r)edit(()=>setRoomFloor(r,{...s}));
  }else edit(()=>{(plan.finishes??={})[key]={...s};});
}
function insideSamples(target){
  const {key,room}=target;
  if(key==='unavailable')return insideBar('Tap the inside face of a room wall.');
  const name=key==='ceil'?'Level ceiling':key==='wall'?'Wall · '+room:room?'Floor · '+room:'Level floor';
  insideBar(name);
  const tray=$('insideChoices');
  tray.hidden=false;
  for(const {name,s} of [...materialEntries('saved'),...materialEntries('catalog')]){
    if(key==='wall'&&!(WALL_FINISH.flat.includes(s.kind)||s.kind==='custom'&&s.image?.length<=2000000))continue;
    const card=sampleCard({name,s});
    card.draggable=false;
    card.ondragstart=null;
    card.setAttribute('aria-pressed','false');
    card.onclick=()=>{
      if(!insideEdit||insideEdit.floor!==floor)return;
      insideCoat(target,s);
      for(const c of tray.children)c.setAttribute('aria-pressed',String(c===card));
      $('insideTitle').textContent=name+' applied';
    };
    tray.append(card);
  }
}
// Align parallel edges and centres near the pointer. On either side of a
// neighbour, offer a gap. Between two pieces also offer equal clear space.
function insideSnap(box,walls,others,radius,gap){
  const delta=[0,0],labels=[];
  for(const k of [0,1]){
    const j=1-k,low=box[k],high=box[k+2],mid=(low+high)/2;
    let best=radius+.001,label='',left=-Infinity,right=Infinity;
    const offer=(d,text)=>{
      if(Math.abs(d)<best){best=Math.abs(d);delta[k]=d;label=text;}
    };
    for(const w of walls){
      if(w[j+2]<=box[j]||w[j]>=box[j+2])continue;
      offer(w[k+2]-low,'Wall');offer(w[k]-high,'Wall');
    }
    for(const b of others){
      const across=Math.max(box[j]-b[j+2],b[j]-box[j+2]);
      if(across>1500)continue;
      if(across<=0){
        if(b[k+2]<=low+radius)left=Math.max(left,b[k+2]);
        if(b[k]>=high-radius)right=Math.min(right,b[k]);
        offer(b[k+2]+gap-low,'Gap '+lengthText(gap));
        offer(b[k]-gap-high,'Gap '+lengthText(gap));
      }else{
        offer(b[k]-low,'Edge');offer(b[k+2]-high,'Edge');
        offer((b[k]+b[k+2])/2-mid,'Centre');
      }
    }
    if(right-left>=high-low&&Number.isFinite(right-left))offer((right+left)/2-mid,'Equal gaps');
    if(label)labels.push(label);
  }
  return {delta,label:[...new Set(labels)].join(' · ')};
}
function insideStart(o,hit,e){
  const z=walking?Math.min(hit.z,walkCamera(1).position.y*1000-200):hit.z;
  const at=modelLevel(e,z);
  if(!at||o.points)return;
  const obj=o.obj,free=obj.walk_through||obj.type==='rug'||obj.type==='decor'||hasTrunk(obj)||DATA.catalog[obj.model]?.hangs||DATA.catalog[obj.model]?.rests;
  const other=records().filter(q=>q.key==='items'&&q.i!==o.i&&!q.obj.walk_through&&q.obj.type!=='rug'&&!q.points);
  // Only straight, axis-aligned faces are magnetic. Slanted faces are
  // still checked for collisions using their actual polygon.
  const walls=wfWalls().filter(q=>q.ring.every(([x,y],i)=>{
    const [u,v]=q.ring[(i+1)%q.ring.length];
    return Math.abs(x-u)<.01||Math.abs(y-v)<.01;
  })).map(q=>bounds(q.ring));
  const shape=thingBox(o),base=shape.z0;
  return {o,z,at,base,height:shape.z1-base,free,walls,blocks:walkObstacles(free?'wall':true,obj),
    others:other.map(q=>bounds(pieceRing(q))),original:o.obj,
    now:{x:o.x+o.w/2,y:o.y+o.h/2,w:o.w,h:o.h,angle:obj.angle||0}};
}
function insideMove(d,e){
  const p=modelLevel(e,d.z);
  if(!p)return;
  const {o,now}=d,step=+$('snap').value||1;
  const [dx,dy]=p.map((v,i)=>Math.round((v-d.at[i])/step)*step);
  const box=slide(bounds(pieceRing(o)),dx,dy),snap=$('insideMagnet').checked&&!e.altKey?
    insideSnap(box,d.walls,d.others,100,Number($('insideGap').value)||0):{delta:[0,0],label:''};
  const check=(dx,dy)=>{
    const shape={...now,x:now.x+dx,y:now.y+dy};
    if(walking&&!d.free&&modelTouches(shape,[view.x-bodyRadius,view.y-bodyRadius,view.x+bodyRadius,view.y+bodyRadius]))return 'Leave room to stand.';
    return modelFit(shape,d.blocks,d.base,d.height,now);
  };
  let [sx,sy]=snap.delta,problem=check(dx+sx,dy+sy);
  if(problem&&(sx||sy)){sx=sy=0;snap.label='';problem=check(dx,dy);}
  $('insideTitle').textContent=problem||snap.label||'Moving '+o.name;
  d.offset=problem?null:[tenth(dx+sx),tenth(dy+sy)];
  d.next=problem?null:movedObject('items',d.original,tenth(dx+sx),tenth(dy+sy));
  if(!d.frame)d.frame=setTimeout(()=>{
    d.frame=0;
    if(insideEdit?.pointer?.move===d&&renderer&&!startingRenderer)renderModel();
  },80);
}
function insideDown(e){
  if(!insideEdit||insideEdit.pointer||e.button!==0||!scene||libraryOpen||walking&&!view)return false;
  const hit=insideHit(e),o=hit?.o;
  const move=o&&insideStart(o,hit,e);
  insideEdit.pointer={id:e.pointerId,x:e.clientX,y:e.clientY,hit,move};
  if(move)stopSteps();
  return !!move;
}
function insideMotion(e){
  const p=insideEdit?.pointer;
  if(!p||p.id!==e.pointerId)return false;
  if(Math.hypot(p.x-e.clientX,p.y-e.clientY)>5)p.moved=true;
  if(p.move&&p.moved)insideMove(p.move,e);
  return !!p.move;
}
function insideUp(e,cancel=false){
  const p=insideEdit?.pointer;
  if(!p||e&&p.id!==e.pointerId)return;
  insideEdit.pointer=null;
  const {move:d,hit}=p;
  if(d?.frame)clearTimeout(d.frame);
  if(cancel){if(d&&p.moved){insideBar();renderModel();}return;}
  if(p.moved&&!d)return;
  if(hit?.o){
    const o=hit.o;
    if(plan.items?.[o.i]!==o.obj||isHeld('items'))return;
    pick([o.id],o.id);
    const warning=p.moved&&!d.next&&$('insideTitle').textContent;
    if(p.moved&&d.next&&String(d.next.at)!==String(o.obj.at)){
      edit(()=>{
        if(DATA.catalog[o.obj.model]?.rests){
          const top=topAt([d.now.x+d.offset[0],d.now.y+d.offset[1]],o.i);
          if(top)d.next.above_floor=top;else delete d.next.above_floor;
        }
        plan.items[o.i]=d.next;
      });
    }else{
      if(p.moved)renderModel();
      refresh();
    }
    insidePiece();
    if(warning)$('insideTitle').textContent=warning;
  }else{
    pick([]);
    refresh();
    if(hit)insideSamples(hit);else insideBar();
  }
}
function insideBar(text='Tap a surface or drag furniture'){
  $('insideTitle').textContent=text;
  $('insideActions').hidden=true;
  $('insideChoices').hidden=true;
  $('insideChoices').replaceChildren();
  $('insideAdd').hidden=!!decorating||isHeld('items');
  $('insideUndo').disabled=!past.length||!!decorating&&decorating.prior.has(past.at(-1));
}
function insidePiece(){
  const o=current();
  if(!o||o.key!=='items'||isHeld('items'))return insideBar();
  insideBar(o.name);
  $('insideActions').hidden=false;
  $('insideFinish').hidden=!sameColours([o]).length;
  $('insideSwap').hidden=!canSwap([o]);
  $('insideSize').hidden=typeof o.obj.model!=='string'&&!o.obj.parametric&&!cabinetRun(o.obj);
}
function insideParts(){
  const o=current(),tray=$('insideChoices');
  if(o?.key!=='items')return;
  const parts=sameColours([o]);
  tray.replaceChildren();
  tray.hidden=false;
  for(const [part,name,colour] of parts){
    const label=document.createElement('label'),input=document.createElement('input');
    input.type='color';input.value=colour;
    input.onchange=()=>edit(()=>{(o.obj.colors??={})[part]=input.value;});
    label.append(name,input);
    if(coverable(o.obj,part)){
      const select=document.createElement('select');
      select.setAttribute('aria-label',name+' material');
      select.append(new Option('Original material',''));
      for(const [group,kinds] of COVERS){
        if(group!=='Fabric'&&CLOTH_PARTS.test(part))continue;
        for(const kind of kinds)select.append(new Option(DATA.photos[kind].name,kind));
      }
      select.value=o.obj.finishes?.[part]||'';
      select.onchange=()=>edit(()=>{
        const finishes=o.obj.finishes??={};
        if(select.value)finishes[part]=select.value;
        else delete finishes[part];
        if(!Object.keys(finishes).length)delete o.obj.finishes;
      });
      label.append(select);
    }
    tray.append(label);
  }
}
function insideMode(on,leaving=false){
  if(insideEdit)insideUp(null,true);
  if(on){
    if(libraryOpen)showFurniture(false);
    if(materialsOpen)showMaterials(false);
    if(lightingOpen)showLighting(false);
    if(checkOpen) showLayoutCheck(false);
    if(guidesOpen) showGuidelines(false);
    if(placing)togglePlacement(false);
    if(directTool){directTool=null;directUI();}
    if(layer!=='objects')chooseLayer('objects');
    if(decorating&&swap)endSwap();
    pick([]);
    insideEdit={floor};
    loadMaterials();
    insideBar();
  }else insideEdit=null;
  const dock=$('insideDock');
  if(decorating){
    $('decorUndo').hidden=$('decorUse').hidden=on;
    $('decorTray').hidden=$('decorPins').hidden=$('decorTools').hidden=on;
    $(on?'decorDialog':'stage').append(dock);
    if(!on&&!leaving)decorRoom(false);
  }
  dock.hidden=!on;
  $('stage').classList.toggle('insideWalk',on&&walking);
  for(const id of ['cutEdit','walkEdit','decorEdit'])$(id).setAttribute('aria-pressed',String(on));
  if(leaving)return;
  if(!decorating)refresh();
  if(!canvas.hidden)paint();
}
// Prefer the same gap on each copy and try the other sides if a wall
// or the viewer blocks the first position.
function insideDuplicate(o){
  const g=$('insideMagnet').checked?Number($('insideGap').value)||0:0;
  const [a,b,c,d]=bounds(pieceRing(o)),wide=c-a+g,deep=d-b+g;
  const free=o.obj.walk_through||o.obj.type==='rug'||DATA.catalog[o.obj.model]?.hangs||DATA.catalog[o.obj.model]?.rests;
  const blocks=walkObstacles(free?'wall':true),height=thingBox(o);
  if(walking&&view&&!free)blocks.push([view.x-bodyRadius,view.y-bodyRadius,view.x+bodyRadius,view.y+bodyRadius]);
  for(const [dx,dy] of [[wide,0],[0,deep],[-wide,0],[0,-deep]]){
    const at={x:o.x+o.w/2+dx,y:o.y+o.h/2+dy,w:o.w,h:o.h,angle:o.obj.angle||0};
    if(modelOutside(at)||blocks.some(block=>modelTouches(at,block)))continue;
    if(posedBox([at.x,at.y,at.angle],modelBox(at)).some(q=>ceilingOver(q)<height.z1))continue;
    edit(()=>pick(addCopies([{key:'items',obj:o.obj}],tenth(dx),tenth(dy))));
    return insidePiece();
  }
  $('insideTitle').textContent='No clear space beside this piece.';
}
function setupInsideEdit(){
  for(const id of ['cutEdit','walkEdit','decorEdit'])$(id).onclick=()=>insideMode(!insideEdit);
  $('insideClose').onclick=()=>insideMode(false);
  $('insideAdd').onclick=()=>showFurniture(true);
  $('insideUndo').onclick=()=>{
    if(decorating)$('decorUndo').click();else $('undo').click();
    if(insideEdit)insideBar();
  };
  $('insideFinish').onclick=insideParts;
  $('insideSwap').onclick=()=>{
    if(decorating){
      const id=selected;
      insideMode(false);decorSwap(id);
    }else{insideMode(false);startSwap();}
  };
  $('insideSize').onclick=()=>{
    const o=current();
    if(typeof o.obj.model==='string')configureModel(o);
    else if(o.obj.parametric)openParametric(o);
    else openCabinetry(o);
  };
  for(const [key,id] of [['Turn','rotate'],['Copy','duplicate'],['Delete','remove']]){
    $('inside'+key).onclick=()=>{
      const o=current();
      if(o?.key!=='items'||isHeld('items'))return;
      if(key==='Copy')return insideDuplicate(o);
      $(id)?.click();
      insidePiece();
    };
  }
  $('insideDock').onwheel=e=>e.stopPropagation();
  $('insideDock').onpointermove=e=>e.stopPropagation();
  window.addEventListener('blur',()=>insideUp(null,true));
}
