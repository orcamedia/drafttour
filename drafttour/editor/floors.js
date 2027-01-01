// Floor changes replace the model array. History shares the unchanged geometry.
let floorsOpen=false;
const levelRise=(i)=>all.floors?.[i].height??models[i].ceil+300;
function rebuildLevels(levels,bases){
  let y=0;
  const result=[];
  levels.forEach((level,i)=>{
    const base=bases[i],rise=level.height??base.ceil+300;
    if(!Number.isFinite(rise)||rise<base.ceil+50||rise>=100000) throw Error('Floor height must be at least '+(base.ceil+50)+' mm and under 100,000 mm.');
    const stairs=(level.stairs||[]).map(s=>staircase(s,rise));
    const voids=(result[i-1]?.stairs||[]).map(s=>stairOpening(s));
    const surface=[level.outline,...voids.map(v=>v.ring)];
    const drop=i?y-result[i-1].y-result[i-1].ceil:0;
    const slab=!i?null:!base.shellUnion&&JSON.stringify(level.outline)!==JSON.stringify(levels[i-1].outline)?slabBetween(level.outline,levels[i-1].outline,voids,drop):{drop,over:base.slab?.over||[],polys:(base.shellUnion||[[level.outline]]).map(([outer,...holes])=>
      [outer,...holes,...voids.filter(v=>insideRing(outer,middle(bounds(v.ring)))).map(v=>v.ring)])};
    result.push({...base,title:level.name||'Floor '+(i+1),level:i,y,stairs,voids,slab,
      floor:[surface],roof:[[level.outline,...stairs.map(s=>s.hole)]]});
    y+=rise;
  });
  return result;
}
function commitLevels(doc,bases,index){
  const next=rebuildLevels(doc.floors,bases);
  remember();
  all=doc;models=next;floor=index;selected='';tracing=false;firstPoint=null;
  show();
}
// A room of the floor below that has no space for a floor over it: open to the sky, or with a ceiling that reaches too high.
function roomInTheWay(below,outline,rise){
  return below.rooms.find(r=>{
    const c=r.ceiling, top=typeof c==='number'?c:c?.high;
    return (c==='sky'||top>rise-50)&&roomRings(r).some(q=>ringArea(q)-combineRings([q],[outline]).reduce((sum,[p])=>sum+ringArea(p),0)>.01);
  });
}
function addLevel(copy){
  if(floor!==models.length-1) throw Error('Select the top floor first.');
  const doc={...all};
  if(!doc.floors){
    const ground={name:'Ground floor'};
    for(const key of DATA.floorKeys) if(!['name','ceiling','door_height'].includes(key)&&Object.hasOwn(doc,key)){
      ground[key]=doc[key];delete doc[key];
    }
    doc.floors=[ground];
  }
  const i=doc.floors.length,below=doc.floors[i-1];
  let name='Floor '+(i+1);
  for(let j=i+2;doc.floors.some(f=>f.name===name);j++) name='Floor '+j;
  const outline=structuredClone(below.outline);
  const level=copy?cloneFloor(below):{outline,walls:[],rooms:[{shape:structuredClone(outline),name:'Room'}]};
  delete level.stairs;delete level.lifts;
  const stops=roomInTheWay(below,outline,levelRise(i-1));
  if(stops) throw Error(stops.name+(stops.ceiling==='sky'?' is open to the sky, so no floor can lie over it. Give it a ceiling first.':' has a ceiling that would reach into the new floor. Make it lower first.'));
  level.name=name;
  doc.floors[i-1]={...below,rooms:below.rooms.map(r=>{if(r.ceiling!=='roof') return r;const {ceiling,...rest}=r;return rest;})};       // the roof is over the new floor now
  const taken=new Set(doc.floors.flatMap(f=>f.rooms.map(r=>r.name)));
  const called=new Map();
  for(const room of level.rooms){
    const was=String(room.name), label=name+' · '+was;
    room.name=label;
    delete room.photo; // it shows the room below
    for(let j=2;taken.has(room.name);j++) room.name=label+' '+j;
    taken.add(room.name);
    called.set(was,room.name);
  }
  level.wall_finishes?.forEach(f=>{f.room=called.get(String(f.room))??f.room;});
  doc.floors=[...doc.floors,level];
  if(doc.tour?.length) doc.tour=[...doc.tour,...level.rooms.map(r=>r.name)];
  const base=copy?M:{...newSheet(name,M.X,M.Y).model,outline,ceil:doc.ceiling??2700,doorH:doc.door_height??Math.min(2100,doc.ceiling??2700),palette:M.palette};
  commitLevels(doc,[...models,{...base,slab:null,shellUnion:null,start:null}],i);
  $('floorNote').textContent='Floor added. Switch to the floor below to add stairs.';
}
function removeLevel(){
  if(!floor||floor!==models.length-1) return;
  const levels=all.floors.slice(0,-1),last={...levels.at(-1)};
  delete last.stairs;delete last.lifts;
  last.rooms=last.rooms.map(r=>{if(r.ceiling!=='open') return r;const {ceiling,...rest}=r;return rest;}); // there is no floor above to be open to
  levels[levels.length-1]=last;
  levels.forEach((f,i)=>{if(f.lifts) levels[i]={...f,lifts:f.lifts.map(l=>({...l,...(l.floors>levels.length-i&&{floors:levels.length-i}),...(l.opens&&{opens:l.opens.slice(0,levels.length-i)})}))};});
  const doc={...all,floors:levels};
  if(doc.outside?.pools?.some(p=>p.floor>levels.length)){const {pools,...rest}=doc.outside, left=pools.filter(p=>!(p.floor>levels.length));doc.outside={...rest,...(left.length&&{pools:left})};} // the pools that stood on it go too
  if(doc.tour) doc.tour=doc.tour.filter(name=>!plan.rooms.some(r=>r.name===name));
  commitLevels(doc,models.slice(0,-1),floor-1);
}
function changeLevel(patch){
  const levels=all.floors.slice();
  levels[floor]={...plan,...patch};
  commitLevels({...all,floors:levels},models,floor);
}
function floorSettings(){
  const name=$('levelName').value.trim();
  if(!name||all.floors.some((f,i)=>i!==floor&&f.name===name)) throw Error('Choose a unique floor name.');
  changeLevel({name,height:Number($('levelHeight').value)});
}

// The sides of the doors, and for a lift with two of them which one opens on each floor it serves.
const doorSides=[['up','↑ Up'],['right','→ Right'],['down','↓ Down'],['left','← Left']];
let liftOpens=[];
function liftDoors(){
  const second=$('liftSecond').value,main=$('stairUp').value,lift=$('stairShape').value==='lift';
  $('secondField').hidden=!lift;$('liftOpens').hidden=!lift||!second;
  if(!lift||!second) return;
  const names=doorSides.filter(([side])=>[main,second].includes(side));
  $('liftOpens').replaceChildren(Object.assign(document.createElement('p'),{textContent:'Doors that open on each floor'}),
    ...models.slice(floor,Number($('liftTop').value)+1).map((m,i)=>{
      const label=document.createElement('label'),name=document.createElement('span'),select=document.createElement('select');
      name.textContent=m.title;
      select.replaceChildren(new Option('Both doors','both'),...names.map(([side,text])=>new Option(text,side)));
      select.value=[main,second].includes(liftOpens[i])?liftOpens[i]:'both';
      select.oninput=()=>{liftOpens[i]=select.value;stairPreview();};
      label.append(name,select);
      return label;
    }));
}
const stairFields=['stairX','stairY','stairW','stairD'];
function stairInput(){
  const [x,y,w,d]=stairFields.map(id=>Number($(id).value));
  const shape=$('stairShape').value, off=$('stairLeave').value;
  if(shape==='lift'){
    const top=Number($('liftTop').value),door=$('stairUp').value,second=$('liftSecond').value;
    const opens=Array.from({length:top-floor+1},(_,i)=>second&&[door,second].includes(liftOpens[i])?liftOpens[i]:'both');
    while(opens.at(-1)==='both') opens.pop();
    return {at:[x,y,x+w,y+d],door,...(second?{second_door:second}:{}),...(opens.length?{opens}:{}),...(top<models.length-1?{floors:top-floor+1}:{})};
  }
  return {at:[x,y,x+w,y+d],shape,up:$('stairUp').value,turn:$('stairTurn').value,...(shape==='spiral'&&off?{leave:off}:{}),
    ...(shape!=='spiral'&&$('stairTimber').checked?{color:$('stairColor').value}:{}),
    ...(cornered(shape)&&$('stairWinders').checked?{winders:true}:{}),
    ...(['l','three'].includes(shape)&&$('flightWidth').value?{width:Number($('flightWidth').value)}:{})};
}
const cornered=shape=>['l','u','three'].includes(shape); // stairs that turn in a corner
function stairPreview(){
  const lift=$('stairShape').value==='lift';
  $('turnField').hidden=lift||$('stairShape').value==='straight';
  $('turnStair').hidden=lift;$('servedField').hidden=!lift;$('upLabel').textContent=lift?'Door on the side':'Climb';
  $('widthField').hidden=!['l','three'].includes($('stairShape').value);$('windersField').hidden=!cornered($('stairShape').value);liftDoors();
  $('leaveField').hidden=$('stairShape').value!=='spiral';$('stairWoodRow').hidden=lift||$('stairShape').value==='spiral';
  try{
    if(lift){const l=liftShaft(stairInput(),floor,models.length);$('stairStats').textContent='Cabin '+(l.inner[2]-l.inner[0])+' × '+(l.inner[3]-l.inner[1])+' mm · '+(l.hi-l.lo+1)+' floors';draw();return;}
    const s=staircase(stairInput(),levelRise(floor));
    $('stairStats').textContent=(s.spiral?.n||s.flights.reduce((n,f)=>n+f.n,s.winders?.length||0))+' steps · '+Math.round(s.width)+' mm wide · '+Math.round(s.going)+' mm tread'+(s.going<(s.spiral?170:220)?' · Steep':'');
  }catch(e){$('stairStats').textContent=e.message;}
  draw();
}
// Stairs and lifts read from a drawing or a scan that were not placed yet. They are chosen as f0, f1, ...
function foundOn(i){
  const placed=[...(planAt(i).stairs||[]),...liftsOn(i)];
  return (models[i].found||[]).filter(({at})=>!placed.some(s=>overlaps(s.at,at)));
}
// Whole phrases, so that they can be translated
function foundWord(list){
  const lifts=list.filter(s=>s.shape==='lift').length, n=list.length-lifts, stairs=n>1?n+' staircases':'a staircase';
  if(!lifts) return stairs;
  if(!n) return lifts>1?lifts+' lifts':'a lift';
  return lifts>1?stairs+' and '+lifts+' lifts':stairs+' and a lift';
}
function foundStairs(){
  return foundOn(floor);
}
const liftChosen=()=>$('stairIndex').value[0]==='l'?Number($('stairIndex').value.slice(1)):-1;
const stairSlot=()=>$('stairIndex').value[0]==='l'?(plan.stairs||[]).length:$('stairIndex').value[0]==='f'?(plan.stairs||[]).length:Number($('stairIndex').value);
function chooseStair(index){
  const lift=String(index)[0]==='l'&&plan.lifts?.[String(index).slice(1)];
  if(lift){
    $('stairIndex').value=String(index);$('stairShape').value='lift';$('stairUp').value=lift.door;$('liftSecond').value=lift.second_door||'';liftOpens=[...(lift.opens||[])];$('liftTop').value=lift.floors?floor+lift.floors-1:models.length-1;
    const [x,y,b,d]=lift.at;
    stairFields.forEach((id,i)=>$(id).value=[x,y,b-x,d-y][i]);
    $('deleteStair').disabled=false;$('saveStair').textContent='Update lift';$('floorNote').textContent='';
    return stairPreview();
  }
  const placed=plan.stairs?.[index], read=String(index)[0]==='f'?foundStairs()[String(index).slice(1)]:null, s=placed||read;
  $('stairIndex').value=String(index);
  $('stairShape').value=s?.shape||'straight';
  $('stairUp').value=s?.up||s?.door||'up';if(s?.shape==='lift') $('liftTop').value=models.length-1;
  $('stairTurn').value=s?.turn||'right';$('stairWinders').checked=!!s?.winders;$('liftSecond').value='';liftOpens=[];
  $('flightWidth').value=s?.width??'';
  $('stairLeave').value=s?.leave||'';$('stairTimber').checked=!!s?.color;$('stairColor').value=s?.color||'#8a4a2b';
  const [x,y,b,d]=s?.at||[Math.round(X/2)-500,Math.round(Y/2)-2000,Math.round(X/2)+500,Math.round(Y/2)+2000];
  stairFields.forEach((id,i)=>$(id).value=[x,y,b-x,d-y][i]);
  $('deleteStair').disabled=!placed;
  $('saveStair').textContent=placed?'Update stairs':s?.shape==='lift'?'Add lift':'Add stairs';
  $('floorNote').textContent=read?.shape==='lift'?'Read from the drawing. '+(read.sure?'Check the size and the side of the door':'The drawing does not show the side of the door, so check it')+'. Then choose Add lift.':
    read?'Read from the scan. '+(read.sure?'Check the size and direction':'The scan does not show which way is up, so check the direction')+
    (read.note?', '+read.note:'')+'. Then choose Add stairs.':'';
  stairPreview();
}
function stairOverlay(){
  if(!floorsOpen||floor===models.length-1)return '';
  const handles=stairHandles();
  try{
    if($('stairShape').value==='lift'){
      const l=liftShaft(stairInput(),floor,models.length),[x,y,b,d]=l.at;
      return `<g pointer-events="none" stroke="#96532c" stroke-width="24"><rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="#c97f4e44"/><path fill="none" d="${liftCross(l.inner)}"/>${l.used.map(({hole,front})=>`<path stroke="white" stroke-width="60" d="M${hole[0]} ${hole[1]}L${hole[2]} ${hole[3]}"/><circle fill="white" r="95" cx="${front[0]}" cy="${front[1]}"/>`).join('')}</g>`+handles;
    }
    const s=staircase(stairInput(),levelRise(floor));
    return '<g pointer-events="none" stroke="#96532c" stroke-width="24"><polygon fill="#c97f4e44" points="'+s.hole.join(' ')+'"/><path fill="none" d="'+
      s.symbol.map(([x,y,b,d])=>'M'+x+' '+y+'L'+b+' '+d).join('')+'"/>'+
      [s.foot,s.head].map(p=>'<circle fill="white" r="95" cx="'+p[0]+'" cy="'+p[1]+'"/>').join('')+'</g>'+handles;
  }catch{return handles;}
}
// Drag the preview to place it, or one of its corners to change its size.
let stairHold=null;
function stairHandles(){
  const [x,y,b,d]=stairInput().at, px=1/drawing.getScreenCTM().a;
  return [x,y,b,d].every(Number.isFinite)?[['nw',x,y],['ne',b,y],['se',b,d],['sw',x,d]].map(([key,u,v])=>`<circle data-stair="${key}" cx="${u}" cy="${v}" r="${7*px}" fill="white" stroke="#96532c" stroke-width="${2*px}" style="cursor:${key==='nw'||key==='se'?'nwse':'nesw'}-resize"/>`).join(''):'';
}
function holdStair(e){
  const corner=e.target.dataset?.stair, p=point(e);
  stairHold={corner,p,at:stairInput().at};
  if(!corner) centreStair(p);
  drawing.setPointerCapture(e.pointerId);
}
function dragStair(e){
  const {corner,p,at}=stairHold, now=point(e);
  if(!corner) return centreStair(now);
  const step=Number($('snap').value)||1, by=[now.x-p.x,now.y-p.y].map(v=>Math.round(v/step)*step), [x,y,b,d]=at;
  const left=corner.includes('w')?Math.min(x+by[0],b-600):x, right=corner.includes('e')?Math.max(b+by[0],x+600):b;
  const top=corner.includes('n')?Math.min(y+by[1],d-600):y, bottom=corner.includes('s')?Math.max(d+by[1],y+600):d;
  [left,top,right-left,bottom-top].forEach((v,i)=>$(stairFields[i]).value=v);
  stairPreview();
}
function centreStair({x,y}){
  const step=Number($('snap').value)||1;
  for(const [i,v] of [x,y].entries()) $(stairFields[i]).value=Math.round((v-Number($(stairFields[i+2]).value)/2)/step)*step;
  stairPreview();
}
// Places you can walk to from a landing, with every door standing open as in the tour.
function reachFrom(at){
  const cell=100,nx=Math.ceil(X/cell),ny=Math.ceil(Y/cell),free=new Uint8Array(nx*ny),seen=new Uint8Array(nx*ny);
  const centre=k=>[(k%nx+.5)*cell,(Math.floor(k/nx)+.5)*cell];
  const leaves=(plan.doors||[]).flatMap(d=>{
    const {pose,leaves}=doorGeometry(d);
    return leaves.map(q=>[q.h,q.h.map((v,i)=>v+q.open[i]*q.w)].map(p=>pose?posed(pose,p):p));
  });
  const clear=p=>leaves.every(([a,b])=>{
    const {l,along}=beside(p,a,b),t=Math.max(0,Math.min(1,along/l));
    return Math.hypot(p[0]-a[0]-(b[0]-a[0])*t,p[1]-a[1]-(b[1]-a[1])*t)>=bodyRadius+20;
  });
  for(let k=0;k<free.length;k++){const p=centre(k);free[k]=Number(canStand(...p)&&clear(p));}
  const near=(p,most)=>{
    let best=-1,least=most;
    for(let k=0;k<free.length;k++) if(free[k]){const [x,y]=centre(k),d=Math.hypot(x-p[0],y-p[1]);if(d<least){least=d;best=k;}}
    return best;
  };
  const queue=[near(at,600)];
  if(queue[0]<0) return {room:()=>false,point:()=>false};
  seen[queue[0]]=1;
  for(const k of queue) for(const [j,inside] of [[k-1,k%nx],[k+1,k%nx<nx-1],[k-nx,k>=nx],[k+nx,k<nx*(ny-1)]])
    if(inside&&free[j]&&!seen[j]){seen[j]=1;queue.push(j);}
  return {room:r=>queue.some(k=>roomAtView(...centre(k))===r),point:p=>{const k=near(p,400);return k>=0&&!!seen[k];}};
}
function entrances(){ // the places just inside the outside doors
  return (plan.doors||[]).filter(d=>d.outside).flatMap(d=>{
    const {pose,v,at:[x,y,b,e]}={...doorGeometry(d),at:upright(d).at};
    return (v?[[x-300,(y+e)/2],[b+300,(y+e)/2]]:[[(x+b)/2,y-300],[(x+b)/2,e+300]])
      .map(p=>pose?posed(pose,p):p).filter(q=>insideRing(M.outline,q));
  });
}
function cutOff(landing,hole){ // what could be reached before the stairs were there, and no longer can
  const open=reachFrom(landing);
  obstacles=[...obstacles,hole];
  const now=reachFrom(landing);
  const room=plan.rooms.find(r=>open.room(r)&&!now.room(r));
  if(room) return room.name;
  if(entrances().some(q=>open.point(q)&&!now.point(q))) return 'an entrance';
}
function validateLanding(s,index){
  const saved={floor,plan,M,obstacles};
  try{
    for(const upper of [false,true]){
      floor=saved.floor+Number(upper);
      plan=all.floors[floor];
      const base=models[floor];
      M={...base,stairs:base.stairs.filter((_,i)=>upper||i!==index),voids:base.voids.filter((_,i)=>!upper||i!==index)};
      const where=upper?'upper':'lower';
      // Identical runs can stack in one stairwell on consecutive levels.
      // Keep their openings in the landing check below.
      const stacked=upper?models[floor].stairs:models[floor-1]?.stairs||[];
      const aligned=other=>other.spiral&&s.spiral?gapTo(other.spiral.c,s.spiral.c)<1&&other.spiral.r===s.spiral.r:other.line.length===s.line.length&&other.line.every(([x,y],i)=>x===s.line[i][0]&&y===s.line[i][1])&&other.width===s.width;
      const open=base.voids.filter(v=>v.open).map(v=>v.ring); // stairs may come up inside a room that is open to this floor
      const blocks=walkObstacles(true).filter(q=>!open.includes(q)&&!stacked.some((other,i)=>aligned(other)&&q===(upper?other.hole:base.voids[i].ring)));
      const square=q=>{const [x,y]=s.spiral.c,r=s.spiral.r;return q.map(([w,h])=>[x-r*w,y-r*h,x+r*w,y+r*h]);};
      const footprint=s.spiral?square([[.99,.1],[.9,.43],[.7,.7],[.43,.9],[.1,.99]]):s.hole.length===4?[s.at]:[...[...s.flights,...s.landings].map(part=>part.rect),...(s.winders?[bounds(s.winders.flatMap(q=>q.ring))]:[])];
      for(const rect of footprint){
        if(!withinOutline(rect)) throw Error('Stairs extend outside the '+where+' floor.');
        if(blocks.some(q=>Array.isArray(q[0])?crossesFootprint(q,rect)||insideRing(q,middle(rect)):overlaps(q,rect)))
          throw Error('Clear the stair footprint on the '+where+' floor.');
      }
      obstacles=walkObstacles();
      const landing=upper?s.head:s.foot;
      if(!canStand(...landing)) throw Error('Leave clear space at the '+where+' landing.');
      const cut=cutOff(landing,s.hole);
      if(cut) throw Error('These stairs block the way to '+cut+' on the '+where+' floor.');
    }
  }finally{({floor,plan,M,obstacles}=saved);}
}
function saveLift(remove){
  const lifts=[...(plan.lifts||[])],i=liftChosen()<0?lifts.length:liftChosen();
  if(remove) lifts.splice(i,1);
  else{
    const {width,id}=lifts[i]||{}, spec={...stairInput(),...(width?{width}:{}),...(id===undefined?{}:{id})};
    validateLift(liftShaft(spec,floor,models.length),i<lifts.length?{level:floor,i}:null);
    lifts[i]=spec;
  }
  changeLevel({lifts:lifts.length?lifts:undefined});
  if(!remove) chooseStair('l'+i);
  $('floorNote').textContent=remove?'Lift removed.':'The lift serves '+models.slice(floor,floor+(lifts[i].floors||models.length-floor)).map(m=>m.title).join(', ')+'.';
}
function saveStair(remove){
  if(liftChosen()>=0&&$('stairShape').value!=='lift'&&!remove) throw Error('To change a lift into stairs, remove it and add new stairs.');
  if(liftChosen()>=0||$('stairShape').value==='lift'&&!remove){
    if(liftChosen()<0&&plan.stairs?.[stairSlot()]) throw Error('To change stairs into a lift, choose New and add the lift, then remove the stairs.');
    return saveLift(remove);
  }
  const stairs=[...(plan.stairs||[])],i=stairSlot();
  if(remove) stairs.splice(i,1);
  else{
    const spec=stairInput();
    validateLanding(staircase(spec,levelRise(floor)),i);
    stairs[i]=stairs[i]?.id===undefined?spec:{...spec,id:stairs[i].id}; // the same stairs, changed
  }
  changeLevel({stairs});
  if(!remove) chooseStair(i);
  $('floorNote').textContent=remove?'Stairs removed.':'Connected to '+models[floor+1].title+'.';
}
const shapeWord=s=>s.shape==='three'?'Three flights':(s.shape||'straight').toUpperCase();
function syncLevels(){
  const top=floor===models.length-1;
  $('levelTitle').textContent=(M.title||'Ground floor')+' · '+(M.y||0)+' mm';
  $('addLevel').disabled=$('copyLevel').disabled=!top;
  $('removeLevel').hidden=!top||!floor;
  $('levelSettings').hidden=!all.floors;
  $('levelName').value=M.title;
  $('mirrorEveryRow').hidden=models.length<2;
  $('levelHeight').value=levelRise(floor);
  $('stairTools').hidden=top;
  $('addAndDraw').hidden=!top;
  $('floorNote').textContent=top?'Add a floor above this one, then connect them from here.'+(foundStairs().length?' The scan shows '+foundWord(foundStairs())+'.':''):'';
  if(!top){
    const stairs=plan.stairs||[], found=foundStairs();
    $('stairTarget').textContent='Stairs or lift to '+models[floor+1].title;
    $('stairIndex').replaceChildren(...stairs.map((s,i)=>new Option('Stair '+(i+1)+' · '+shapeWord(s),i)),...found.map((s,i)=>new Option('From the scan · '+shapeWord(s),'f'+i)),...(plan.lifts||[]).map((l,i)=>new Option('Lift '+(i+1),'l'+i)),new Option('New stairs or lift',stairs.length));
    $('liftTop').replaceChildren(...models.slice(floor+1).map((m,i)=>new Option(m.title,floor+1+i)));
    $('liftTop').value=models.length-1;
    chooseStair(stairs.length?0:found.length?'f0':plan.lifts?.length?'l0':0);
  }
}
function showLevels(open){
  floorsOpen=open;
  $('floorPanel').hidden=!open;$('properties').hidden=open;
  panelTop();
  $('hint').textContent=open?'Edit floors and staircases · Escape to close':layerHint();
  if(open){
    if(!canvas.hidden) mode(false);
    selected='';firstPoint=null;tracing=false;layer='objects';
    syncLevels();
  }
  refresh();
}
function setupLevels(){
  $('browseLevels').onclick=()=>showLevels(true);
  $('closeLevels').onclick=()=>showLevels(false);
  const action=fn=>()=>{try{fn();}catch(e){$('floorNote').textContent=e.message;}};
  $('addLevel').onclick=action(()=>addLevel(false));
  $('copyLevel').onclick=action(()=>addLevel(true));
  $('removeLevel').onclick=async()=>{if(await askFirst('Remove this floor and the stairs leading to it? Lifts then stop one floor lower.',{yes:'Remove the floor',danger:true})) action(removeLevel)();};
  $('saveLevel').onclick=action(floorSettings);
  $('stairIndex').onchange=e=>chooseStair(/^\d/.test(e.target.value)?Number(e.target.value):e.target.value);
  for(const id of [...stairFields,'stairUp','stairShape','stairTurn','stairLeave','liftTop','liftSecond','stairWinders','flightWidth','stairTimber','stairColor']) $(id).oninput=stairPreview;
  // Supply a usable footprint when changing layout, keeping its centre.
  $('stairShape').oninput=()=>{
    const [x,y,b,d]=stairInput().at,shape=$('stairShape').value,up=$('stairUp').value;
    if(liftChosen()<0&&!plan.stairs?.[stairSlot()]) $('saveStair').textContent=shape==='lift'?'Add lift':'Add stairs';
    const [w,l]={lift:[1800,1800],straight:[1000,4000],u:[2100,3400],three:[2900,2900],l:[3200,3200],spiral:[1700,1700]}[shape];
    $('stairW').value=unit[up][0]?l:w;
    $('stairD').value=unit[up][0]?w:l;
    centreStair({x:(x+b)/2,y:(y+d)/2});
  };
  $('turnStair').onclick=()=>{ // start at the other end
    if($('stairShape').value==='spiral'){
      const opposite={up:'down',down:'up',left:'right',right:'left'},{up,leave}=stairInput();
      $('stairUp').value=opposite[leave]||up;$('stairLeave').value=leave?opposite[up]:'';
      $('stairTurn').value=$('stairTurn').value==='right'?'left':'right';
      return stairPreview();
    }
    const s=reversedStair(stairInput());
    $('stairUp').value=s.up;$('stairTurn').value=s.turn;
    stairPreview();
  };
  $('saveStair').onclick=action(()=>saveStair(false));
  $('deleteStair').onclick=action(()=>saveStair(true));
}

// The editor renders one storey at a time. Cross at either landing, facing
// away from the opening on arrival. The exported viewer animates the climb.
function nearbyStair(){
  if(!view)return;
  const links=[...liftsOn().flatMap(l=>l.used.map(({front})=>({lift:l,front,to:nextStop(l)}))),...M.stairs.map(s=>({s,up:true})),...(models[floor-1]?.stairs||[]).map(s=>({s,up:false}))];
  for(const link of links){
    const [x,y]=link.lift?link.front:link.up?link.s.foot:link.s.head;
    link.distance=link.lift&&view.x>link.lift.inner[0]&&view.x<link.lift.inner[2]&&view.y>link.lift.inner[1]&&view.y<link.lift.inner[3]?0:Math.hypot(view.x-x,view.y-y);
  }
  return links.filter(l=>l.distance<950).sort((a,b)=>a.distance-b.distance)[0];
}
function crossLevel(){
  const link=nearbyStair();
  if(!link)return;
  if(link.lift){
    stopSteps();floor=link.to;selected='';show();syncFloor();
    const {front,inside}=liftAt(link.lift,floor);
    setView(front,front.map((v,i)=>2*v-inside[i]));
    return paintWalk();
  }
  const {s,up}=link,at=up?s.head:s.foot,end=up?s.line.at(-1):s.line[0];
  stopSteps();
  floor+=up?1:-1;selected='';show();
  syncFloor();
  setView(at,at.map((v,i)=>2*v-end[i]));
  paintWalk();
}
