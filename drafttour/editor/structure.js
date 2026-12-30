// Columns, surrounds of windows, cladding, and what lies around the building. Columns and surrounds stand in the 3D view and
// the tour too. Cladding and the surroundings are ink on the plan and the CAD sheet. The plan keeps them under columns,
// hoods, cladding and context.
let structTool=null, columnLast=[300,300];
const structTools={level:'Floor level',steps:'Steps',column:'Column',sky:'Ceiling opening',surround:'Window surround',canopy:'Canopy',sign:'Sign',niche:'Niche',cladding:'Cladding',lines:'Line',rects:'Rectangle',arcs:'Arc'};
const structWords={level:'Floor level',steps:'Steps',column:'Column',sky:'Ceiling opening',surround:'Surround',canopy:'Canopy',sign:'Sign',niche:'Niche',cladding:'Cladding',lines:'Line',rects:'Rectangle',arcs:'Arc'};
const columnSize=c=>c.length===3?[...c,c[2]]:c.slice();          // a size alone is a square
const floorColumns=()=>(plan.columns||[]).map(columnSize);
const floorSurrounds=()=>(plan.hoods||[]).map(o=>({at:o.at,sill:o.sill??250,head:o.head??2400}));
const columnBox=c=>{const [x,y,w,l]=columnSize(c);return [x-w/2,y-l/2,x+w/2,y+l/2];};
const boxOf=v=>Array.isArray(v)?v:v.text!==undefined?signBox(v):v.at;                          // a list has a method at, so ask what it is first
const structKeys={column:'columns',surround:'hoods',canopy:'canopies',sign:'signs',niche:'niches',sky:'ceiling_openings',cladding:'cladding',level:'levels',steps:'level_steps'};
const structList=kind=>kind==='level'?plan.levels:kind==='steps'?plan.level_steps:kind==='column'?plan.columns:kind==='surround'?plan.hoods:kind==='canopy'?plan.canopies:kind==='sign'?plan.signs:kind==='niche'?plan.niches:kind==='sky'?plan.ceiling_openings:kind==='cladding'?plan.cladding:plan.context?.[kind];
const structEntries=()=>Object.keys(structTools).flatMap(kind=>(structList(kind)||[]).map((value,i)=>({
  id:'st-'+kind+'-'+i,i,kind,struct:true,value,obj:value,name:structWords[kind]+' '+(i+1)+structSize(kind,value)})));
function structSize(kind,v){
  if(kind==='cladding') return '';
  if(kind==='sign') return ' · '+v.text;
  if(kind==='level'&&v.shape) return ' · '+levelText(v.level);
  if(kind==='lines') return ' · '+Math.round(gapTo(v.slice(0,2),v.slice(2)))+' mm';
  if(kind==='arcs') return ' · radius '+Math.round(v[2])+' mm';
  const [a,b,c,d]=kind==='column'?columnBox(v):boxOf(v);
  return (kind==='level'?' · '+levelText(v.level):'')+' · '+Math.round(c-a)+' × '+Math.round(d-b)+' mm';
}
function putStruct(kind,i,value){                                 // the list is made when it is the first
  const key=structKeys[kind], list=(structList(kind)||[]).slice();
  if(value===null) list.splice(i,1);else list[i]=keepWallId(list[i],value);
  if(key){if(list.length||!['level','steps','canopy','sign','niche'].includes(kind)) plan[key]=list;else delete plan[key];}else plan.context={...plan.context,[kind]:list};
}
const arcPoint=([x,y,r],angle)=>[x+r*Math.cos(angle*Math.PI/180),y-r*Math.sin(angle*Math.PI/180)]; // counter-clockwise, as in the CAD file
const arcAngle=([x,y],p)=>((Math.round(Math.atan2(y-p[1],p[0]-x)*180/Math.PI)%360)+360)%360;
function arcPath(v){
  const turn=((v[4]-v[3])%360+360)%360||360, [x,y]=arcPoint(v,v[3]);
  if(turn===360) return `M${x} ${y}A${v[2]} ${v[2]} 0 1 0 ${2*v[0]-x} ${2*v[1]-y}A${v[2]} ${v[2]} 0 1 0 ${x} ${y}`;
  return `M${x} ${y}A${v[2]} ${v[2]} 0 ${turn>180?1:0} 0 ${arcPoint(v,v[4]).join(' ')}`;
}
// Why a shape cannot be, or nothing.
function structProblem(kind,v,i){                                // i: its place in the list, when it is there already
  if(kind==='sky') return skyFault(v);
  if(kind==='niche') return nicheProblem(v,i,true);
  if(kind==='canopy'||kind==='sign') return shopProblem(kind,v);
  const numbers=kind==='level'?[v.level,...(v.at||v.shape.flat())]:kind==='steps'?v.at:kind==='surround'?[...v.at,v.sill??250,v.head??2400]:v.flat();
  if(!numbers.every(n=>Number.isFinite(n)&&Math.abs(n)<=200000)) return 'Use numbers within 200000 mm';
  if(kind==='column'){
    const [x,y,w,l]=columnSize(v), ring=plan.outline||M.outline;
    if(Math.min(w,l)<50||Math.max(w,l)>5000) return 'A column is from 50 to 5000 mm wide and deep';
    if(!insideRing(ring,[x,y])&&edgeDistance(ring,[x,y])>Math.max(w,l)) return 'Keep the column in the building or against its outside';
  }
  if(kind==='level'){
    if(!v.level) return 'Give a level that is not 0';
    const why=levelProblem(v.level), ring=plan.outline||M.outline;
    if(why) return why;
    if(v.shape&&!simpleRing(v.shape)) return 'Its sides cannot cross';
    if(v.at&&(v.at[2]-v.at[0]<300||v.at[3]-v.at[1]<300)) return 'A part of the floor is at least 300 mm wide and deep';
    if((v.shape||boxRing(v.at)).some(p=>!insideRing(ring,p)&&edgeDistance(ring,p)>1)) return 'Keep it inside the building';
  }
  if(kind==='steps'){const {why}=stepsIn(v.at,v.up);if(why) return why;}
  if(kind==='surround'){
    const [a,b,c,d]=v.at;
    if(Math.max(c-a,d-b)<200||Math.min(c-a,d-b)<20) return 'A surround is at least 200 mm long and 20 mm deep';
    if((v.sill??250)<0||(v.head??2400)-(v.sill??250)<200) return 'The top of a surround is at least 200 mm above its bottom, which is not below the floor';
  }
  if(kind==='cladding'&&!simpleRing(v)) return 'Cladding needs at least three corners, and its sides cannot cross';
  if(kind==='lines'&&gapTo(v.slice(0,2),v.slice(2))<10) return 'Keep the two ends apart';
  if(kind==='rects'&&(v[2]-v[0]<10||v[3]-v[1]<10)) return 'A rectangle is at least 10 mm wide and deep';
  if(kind==='arcs'&&v[2]<10) return 'The radius is at least 10 mm';
  return '';
}
let structWrong='', levelLast=-450;
function setStruct(o,value){
  structWrong=structProblem(o.kind,value,o.i);
  if(structWrong) return false;
  if(o.kind==='steps') value={...value,...stepsIn(value.at,value.up)};   // they turn where the other way is the one up
  putStruct(o.kind,o.i,value);
  if(o.kind==='level') levelLast=value.level;
  if(o.kind==='column') columnLast=columnSize(value).slice(2);
  return true;
}
const structBox=o=>o.kind==='column'?columnBox(o.value):boxOf(o.value);
const structRing=o=>o.kind==='cladding'?o.value:o.kind==='level'?o.value.shape:null;     // with corners of its own
function withBox(o,[a,b,c,d]){
  const box=[a,b,c,d].map(tenth);
  if(o.kind==='column') return [(a+c)/2,(b+d)/2,c-a,d-b].map(tenth);
  return ['surround','canopy','niche','sky','level','steps'].includes(o.kind)?{...o.value,at:box}:box;
}
function shiftStruct(o,handle,dx,dy){
  const by=p=>[tenth(p[0]+dx),tenth(p[1]+dy)], v=o.value;
  if(o.kind==='sign') return setStruct(o,{...v,at:by(v.at)});
  if(o.kind==='niche'&&handle==null) return setStruct(o,nicheSlid(v,dx,dy));
  const ring=structRing(o);
  if(ring){
    const put=r=>setStruct(o,o.kind==='level'?{...v,shape:r}:r);
    if(handle==null) return put(ring.map(by));
    const i=Number(handle.slice(1));
    if(handle[0]==='c') return put(ring.map((p,k)=>k===i?by(p):p));
    const mid=middle([...ring[i],...ring[(i+1)%ring.length]]);   // a dot between two corners becomes a corner
    return put([...ring.slice(0,i+1),by(mid),...ring.slice(i+1)]);
  }
  if(o.kind==='lines') return setStruct(o,[...(handle==='1'?v.slice(0,2):by(v)),...(handle==='0'?v.slice(2):by(v.slice(2)))]);
  if(o.kind==='arcs'){
    if(handle==null) return setStruct(o,[...by(v),...v.slice(2)]);
    if(handle==='r'){const p=arcPoint(v,arcMiddle(v));return setStruct(o,[v[0],v[1],tenth(gapTo(v,[p[0]+dx,p[1]+dy])),v[3],v[4]]);}
    const k=handle==='s'?3:4, p=arcPoint(v,v[k]), next=v.slice();
    next[k]=arcAngle(v,[p[0]+dx,p[1]+dy]);
    return setStruct(o,next);
  }
  const box=structBox(o), h=handle||'';
  return setStruct(o,withBox(o,handle==null?slide(box,dx,dy):[box[0]+(h.includes('w')?dx:0),box[1]+(h.includes('n')?dy:0),box[2]+(h.includes('e')?dx:0),box[3]+(h.includes('s')?dy:0)]));
}
const arcMiddle=v=>v[3]+(((v[4]-v[3])%360+360)%360||360)/2;

// ---------- the panel
function structValues(o){
  const v=o.value;
  if(o.kind==='canopy'||o.kind==='sign') return shopValues(o.kind,v);
  if(o.kind==='niche') return nicheValues(v);
  if(o.kind==='column'){const [x,y,w,l]=columnSize(v);return {x,y,width:w,depth:l};}
  if(o.kind==='surround'){const [a,b,c,d]=v.at;return {left:a,top:b,width:c-a,depth:d-b,bottom:v.sill??250,high:v.head??2400};}
  if(o.kind==='sky'){const [a,b,c,d]=v.at;return {left:a,top:b,width:c-a,depth:d-b};}
  if(o.kind==='level'&&v.shape) return {level:v.level};
  if(o.kind==='level'||o.kind==='steps'){const [a,b,c,d]=v.at;return {...(o.kind==='level'&&{level:v.level}),left:a,top:b,width:c-a,depth:d-b};}
  if(o.kind==='rects') return {left:v[0],top:v[1],width:v[2]-v[0],depth:v[3]-v[1]};
  if(o.kind==='lines') return {x:v[0],y:v[1],endX:v[2],endY:v[3]};
  if(o.kind==='arcs') return {x:v[0],y:v[1],radius:v[2],from:v[3],to:v[4]};
  return Object.fromEntries(v.flatMap(([x,y],i)=>[['x'+i,x],['y'+i,y]]));
}
function structFrom(o,q){
  if(o.kind==='canopy'||o.kind==='sign') return shopFrom(o.kind,o.value,q);
  if(o.kind==='niche') return nicheFrom(o.value,q);
  if(o.kind==='column') return [q.x,q.y,q.width,q.depth];
  if(o.kind==='surround') return {...o.value,at:[q.left,q.top,q.left+q.width,q.top+q.depth].map(tenth),sill:q.bottom,head:q.high};
  if(o.kind==='sky') return {...o.value,at:[q.left,q.top,q.left+q.width,q.top+q.depth].map(tenth)};
  if(o.kind==='level'&&o.value.shape) return {...o.value,level:tenth(q.level)};
  if(o.kind==='level'||o.kind==='steps') return {...o.value,...(o.kind==='level'&&{level:tenth(q.level)}),at:[q.left,q.top,q.left+q.width,q.top+q.depth].map(tenth)};
  if(o.kind==='rects') return [q.left,q.top,q.left+q.width,q.top+q.depth].map(tenth);
  if(o.kind==='cladding') return o.value.map((_,i)=>[q['x'+i],q['y'+i]]);
  return Object.values(q);
}
const structLabels={level:'Level, over the floor',x:'X',y:'Y',endX:'End X',endY:'End Y',bottom:'Bottom, from the floor',high:'Top, from the floor',under:'Under it, from the floor',thick:'Thickness',drop:'Lower at the front',letters:'Height of the letters',deep:'Depth',rise:'Rise of the curve',from:'From °',to:'To °'};
const structNotes={sky:'It goes through the ceiling and the roof over it, in the 3D view, the tour and the drawings.',
  level:'A part of the floor that lies higher, or lower with a minus. More than 200 mm needs steps. A door stands on the higher side.',
  steps:'They stand on the lower floor, with their high end against the higher one. Their number follows from the height.',
  column:'X and Y are the middle of the column.',surround:'A frame around a window, on the drawings, in the 3D view and in the tour. It does not cut the wall.',
  cladding:'Drag a corner, or a small dot to add one. Cladding is on the drawings only.',context:'What lies around the building is on the drawings only.'};
function syncStruct(o){
  const area=o.kind==='cladding'?' · '+ringArea(o.value).toFixed(2)+' m²':'';
  $('selection').textContent=o.name+area;
  for(const [k,v] of Object.entries(structValues(o))) if($('st-'+k)) $('st-'+k).value=tenth(v);
}
function structFields(o){
  const values=structValues(o), corners=o.kind==='cladding', shop=o.kind==='canopy'||o.kind==='sign', named=o.kind==='sign'?{...structLabels,high:'Bottom, from the floor'}:structLabels;
  const number=k=>'<label>'+(corners?(k[0]==='x'?'Corner '+(+k.slice(1)+1)+', X':'Y'):named[k]||title(k))+'<input id="st-'+k+'" type="number"'+(k==='from'||k==='to'?'':' data-mm')+' step="any"></label>';
  $('fields').innerHTML=(shop?shopFields(o.kind,o.value):o.kind==='niche'?nicheFields(o.value):'')+'<div class="serviceGrid">'+Object.keys(values).map(number).join('')+'</div>'+
    (o.kind==='steps'?'<label>They go up to the<select id="st-up">'+Object.entries(LEVEL_UPS).map(([k,t])=>'<option value="'+k+'"'+(k===o.value.up?' selected':'')+'>'+t+'</option>').join('')+'</select></label>':'')+
    (corners&&o.value.length>3?'<label>Take out a corner<select id="st-out"><option value="">Choose…</option>'+o.value.map((_,i)=>'<option value="'+i+'">Corner '+(i+1)+'</option>').join('')+'</select></label>':'')+
    (o.kind==='sky'?skyFields(o.obj):'')+'<p>'+(shop?shopNote(o.kind,o.value):o.kind==='niche'?nicheNote(o.value,o.i):structNotes[o.kind]||structNotes.context)+'</p><div class="row"><button id="st-copy">Duplicate</button><button id="remove">Delete</button></div>';
  syncStruct(o);
  if(o.kind==='sky') wireSky();
  const change=(value,said)=>{
    const before=snapshot(), now=current();
    if(!setStruct(now,value)){syncStruct(now);$('hint').textContent=structWrong;return;}
    remember(before);refresh();$('hint').textContent=said+(o.kind==='level'?levelHelp(value.level):'');
  };
  if(shop) wireShop(o.kind,change);
  if(o.kind==='niche') wireNiche(change);
  for(const k of Object.keys(values)) $('st-'+k).onchange=()=>{
    const now=current(), q=structValues(now), v=$('st-'+k).valueAsNumber;
    if(v===q[k]) return;
    change(structFrom(now,{...q,[k]:v}),structWords[o.kind]+' '+(o.i+1)+' updated');
  };
  if($('st-up')) $('st-up').onchange=()=>{
    const now=current(), up=$('st-up').value, made=stepsIn(now.value.at,up);
    if(made.up!==up){$('st-up').value=now.value.up;$('hint').textContent='The floor on that side is not higher'+(made.up?'':' · '+made.why);return;}
    change({...now.value,up},'Steps '+(o.i+1)+' updated');
  };
  if($('st-out')) $('st-out').onchange=()=>{if($('st-out').value!=='') change(current().value.filter((_,i)=>i!==+$('st-out').value),'Corner taken out');};
  $('st-copy').onclick=()=>{
    const now=current(), n=structList(o.kind).length, before=snapshot();
    // beside the first one, or on the other side of it where there is no room
    const [a,b,c,d]=['lines','arcs'].includes(o.kind)||structRing(now)?[0,0,250,0]:structBox(now), step=c-a+(o.kind==='column'?1000:200);
    const ways=[[step,0],[-step,0],[0,d-b+200],[0,b-d-200]];
    if(['left','right'].includes(now.value.face)) ways.reverse();       // along its wall
    for(const [dx,dy] of [...ways,[0,0]]) if(shiftStruct({...now,i:n},null,dx,dy)) break;
    if((structList(o.kind)?.length||0)===n){$('hint').textContent=structWrong;return;}       // no room for another one in this wall
    remember(before);selected='st-'+o.kind+'-'+n;refresh();
    $('hint').textContent='Drag the copy into place, or type where it goes';
  };
  $('remove').onclick=()=>{edit(()=>{putStruct(o.kind,o.i,null);selected='';});$('hint').textContent=structWords[o.kind]+' '+(o.i+1)+' is deleted';};
}
function structStatus(){
  const count=(kind,one,many)=>{const n=structList(kind)?.length||0;return n&&n+' '+(n>1?many:one);}, around=['lines','rects','arcs'].reduce((n,k)=>n+(structList(k)?.length||0),0);
  $('stCount').textContent=[count('level','part at its own level','parts at their own level'),count('steps','flight of steps','flights of steps'),count('column','column','columns'),count('sky','ceiling opening','ceiling openings'),count('surround','surround','surrounds'),count('canopy','canopy','canopies'),count('sign','sign','signs'),count('niche','niche','niches'),count('cladding','piece of cladding','pieces of cladding'),around&&around+' around the building'].filter(Boolean).join(' · ')||'Nothing here on this floor yet';
  for(const k in structTools) $('st-tool-'+k).setAttribute('aria-pressed',String(structTool?.type===k));
  const n=structTool?.points.length||0;
  $('stStop').hidden=!structTool;
  $('stFinish').hidden=!(structTool?.type==='cladding'&&n>2);
  $('stPrompt').textContent=!structTool?'Choose what to draw, or select something on the plan.':{
    level:n?'Tap the opposite corner':'Tap a corner of the part that lies higher or lower',steps:n?'Tap the opposite corner':'Tap a corner of the steps, on the lower floor',
    column:'Tap where the middle of the column goes',surround:'Tap a window. It gets a frame on the outside',canopy:'Tap a door, a window or an outer wall',sign:'Tap the outer wall where the middle of the sign goes',niche:'Tap the side of a wall where the niche opens, inside or outside',
    cladding:!n?'Tap the first corner':n<3?'Tap the next corner':'Tap the next corner, or the first one to finish',
    lines:n?'Tap the other end':'Tap where the line starts',rects:n?'Tap the opposite corner':'Tap a corner',sky:n?'Tap the opposite corner':'Tap a corner of the opening, in a room',
    arcs:['Tap the middle of the circle','Tap where the arc starts','Tap where it ends'][n]}[structTool.type];
}

// ---------- drawing
function structPoint(e){                                          // corners and edges of the plan draw a point to them, as with the ruler
  if(structTool.type!=='column') return rulerPoint(e,{...structTool,kind:'area'}).at;
  const p=point(e), step=+$('snap').value||1;
  return [p.x,p.y].map(v=>Math.round(v/step)*step);
}
function addStruct(kind,value){
  const said=structProblem(kind,value)||(kind==='sky'?skyProblem({i:plan.ceiling_openings?.length||0},value):'');
  if(said){$('stPrompt').textContent=said+'.';return;}
  const again=kind==='column', i=structList(kind)?.length||0;
  structTool=again?{...structTool,points:[],hover:null}:null;     // columns come in rows, so the tool stays
  edit(()=>{putStruct(kind,i,value);selected='st-'+kind+'-'+i;});
  $('hint').textContent=kind==='level'?'Type its level, higher or lower, or drag its sides'+levelHelp(value.level):again?'Tap for another column of the same size · Escape stops':structWords[kind]+' added · Drag it, or type its place';
}
function surroundFor([x,y]){                                      // around the window that was tapped, standing out from the wall
  const ring=plan.outline||M.outline;
  let best=null;
  for(const w of plan.windows||[]){
    const at=flat(w);
    const [a,b,c,d]=at||bounds([w.line.slice(0,2),w.line.slice(2)]), off=Math.hypot(Math.max(a-x,0,x-c),Math.max(b-y,0,y-d));
    if(off<=Math.max(150,snapRadius())&&(!best||off<best.off)) best={at,w,off};
  }
  if(!best) return 'Tap a window';
  if(!best.at) return 'This window stands at an angle, and a surround cannot';
  const [a,b,c,d]=best.at, [sill,head]=windowHeights(best.w), side=60, out=200, open=p=>!insideRing(ring,p), u=(a+c)/2, v=(b+d)/2;
  const at=vertical(best.at)?[open([a-100,v])?a-out:a,b-side,open([c+100,v])?c+out:c,d+side]:[a-side,open([u,b-100])?b-out:b,c+side,open([u,d+100])?d+out:d];
  return {at:at.map(tenth),sill:Math.max(0,sill-side),head:head+side};
}
function structPick(e){
  const {type,points}=structTool, at=structPoint(e), n=points.length;
  if(type==='column') return addStruct(type,[...at,...columnLast]);
  if(type==='surround'){
    const p=point(e), made=surroundFor([p.x,p.y]);
    if(typeof made==='string'){$('stPrompt').textContent=made+'.';return;}
    if((plan.hoods||[]).some(o=>overlaps(o.at,made.at))){$('stPrompt').textContent='This window has a surround already.';return;}
    return addStruct(type,made);
  }
  if(type==='canopy'||type==='sign'||type==='niche'){
    const p=point(e), made=({sign:signFor,niche:nicheFor,canopy:canopyFor}[type])([p.x,p.y]);
    if(typeof made==='string'){$('stPrompt').textContent=made+'.';return;}
    return addStruct(type,made);
  }
  if(type==='cladding'&&n>2&&gapTo(points[0],at)<=snapRadius()) return finishCladding();
  if(n&&gapTo(points.at(-1),at)<1) return;
  points.push(at);
  if(type==='lines'&&n===1) return addDrawn(points.flat());
  if(type==='rects'&&n===1) return addDrawn(bounds(points));
  if(type==='sky'&&n===1) return addDrawn({at:bounds(points).map(tenth)});
  if(type==='level'&&n===1) return addDrawn({at:bounds(points),level:levelLast});
  if(type==='steps'&&n===1){const box=bounds(points);return addDrawn({at:box,up:stepsIn(box).up});}
  if(type==='arcs'&&n===2) return addDrawn(arcThrough(points));
  structStatus();draw();
}
function addDrawn(value){
  const type=structTool.type;
  if(structProblem(type,value)||type==='sky'&&skyProblem({i:plan.ceiling_openings?.length||0},value)) structTool.points.pop();
  addStruct(type,value);
}
function arcThrough([c,p,q]){                                     // the shorter way around
  const s=arcAngle(c,p), t=arcAngle(c,q), r=tenth(gapTo(c,p));
  return [...c,r,...((t-s+360)%360>180?[t,s]:[s,t])];
}
function finishCladding(){if(structTool?.points.length>2) addStruct('cladding',structTool.points);}
function structHover(e){structTool.hover=structPoint(e);structPaint();}
function structPaint(){
  const ink=$('structInk');
  if(!ink||!structTool) return;
  const {type,points,hover}=structTool, onWall=['surround','canopy','sign','niche'].includes(type), px=1/drawing.getScreenCTM().a, all=hover?[...points,hover]:points;
  let shape='', said='';
  if(type==='column'&&hover){const [a,b,c,d]=columnBox([...hover,...columnLast]);shape=`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}"/>`;said=showLength(c-a)+' × '+lengthText(d-b);}
  else if(['rects','sky','level','steps'].includes(type)&&all.length===2){const [a,b,c,d]=bounds(all);shape=`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}"/>`;said=showLength(tenth(c-a))+' × '+lengthText(tenth(d-b));}
  else if(type==='arcs'&&all.length===3) shape=`<path fill="none" d="${arcPath(arcThrough(all))}"/>`;
  else if(all.length>1&&!onWall){shape=`<polyline fill="${type==='cladding'?'#96532c22':'none'}" points="${all.join(' ')}"/>`;said=lengthText(tenth(gapTo(all.at(-2),all.at(-1))));}
  const at=all.at(-1);
  ink.innerHTML=`<g fill="#96532c22" stroke="#96532c" stroke-width="${2*px}">${shape}${points.map(([x,y])=>`<circle cx="${x}" cy="${y}" r="${5*px}" fill="white"/>`).join('')}</g>`+
    (hover&&!onWall?`<path stroke="#ae4800" stroke-width="${2*px}" d="M${hover[0]-10*px} ${hover[1]}h${20*px}M${hover[0]} ${hover[1]-10*px}v${20*px}"/>`:'')+
    (said?`<text x="${at[0]}" y="${at[1]-16*px}" text-anchor="middle" font-family="Menlo,monospace" font-size="${13*px}" fill="#743f21" stroke="white" stroke-width="${4*px}" paint-order="stroke">${said}</text>`:'');
}

// ---------- on the plan
function structInk(){                                             // on every layer. The columns are in structureSymbols, with the stairs
  const {lines=[],rects=[],arcs=[]}=plan.context||{}, own=levelInk(), rect=([a,b,c,d])=>`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}"/>`;
  if(!lines.length&&!rects.length&&!arcs.length&&!plan.cladding?.length&&!plan.hoods?.length&&!plan.canopies?.length&&!plan.signs?.length) return own;
  return own+'<g pointer-events="none" fill="none"><g stroke="#8b99a3" stroke-width="12">'+lines.map(([a,b,c,d])=>`<path d="M${a} ${b}L${c} ${d}"/>`).join('')+rects.map(rect).join('')+arcs.map(v=>`<path d="${arcPath(v)}"/>`).join('')+'</g>'+
    (plan.cladding||[]).map(v=>`<polygon points="${v.join(' ')}" fill="#c9b79f" stroke="#7d6a52" stroke-width="10"/>`).join('')+
    (plan.hoods||[]).map(({at:[a,b,c,d]})=>`<g stroke="#4f4a45" stroke-width="12">${rect([a,b,c,d])}${c-a>120&&d-b>120?rect([a+50,b+50,c-50,d-50]):''}</g>`).join('')+shopInk()+'</g>';
}
function structOverlay(px){
  const dot=(p,key,cursor,small)=>`<circle data-handle="${key}" cx="${p[0]}" cy="${p[1]}" r="${(small?4:6)*px}" fill="${small?'#96532c':'white'}" stroke="#96532c" stroke-width="${2*px}" style="cursor:${cursor}"/>`;
  return structEntries().sort((a,b)=>Number(a.id===selected)-Number(b.id===selected)).map(o=>{
    const active=o.id===selected, color=active?'#96532c':'#6b635a', v=o.value, open=o.kind==='lines'||o.kind==='arcs';
    let d='', handles='';
    const ring=structRing(o);
    if(ring){
      d='M'+ring.map(p=>p.join(' ')).join('L')+'Z';
      if(active) handles=ring.map((p,i)=>dot(middle([...p,...ring[(i+1)%ring.length]]),'m'+i,'copy',true)).join('')+ring.map((p,i)=>dot(p,'c'+i,'move')).join('');
    }else if(o.kind==='lines'){
      d=`M${v[0]} ${v[1]}L${v[2]} ${v[3]}`;
      if(active) handles=dot(v.slice(0,2),'0','move')+dot(v.slice(2),'1','move');
    }else if(o.kind==='arcs'){
      d=arcPath(v);
      if(active) handles=dot(arcPoint(v,v[3]),'s','move')+dot(arcPoint(v,v[4]),'e','move')+dot(arcPoint(v,arcMiddle(v)),'r','move',true);
    }else{
      const [x,y,b,e]=structBox(o), u=(x+b)/2, w=(y+e)/2;
      d=`M${x} ${y}H${b}V${e}H${x}Z`;                               // what is small has fewer handles, so that it can still be dragged
      if(active&&o.kind!=='sign') handles=[['n',u,y,'ns'],['s',u,e,'ns'],['e',b,w,'ew'],['w',x,w,'ew'],['nw',x,y,'nwse'],['ne',b,y,'nesw'],['se',b,e,'nwse'],['sw',x,e,'nesw']]
        .filter(([h])=>{const wide=b-x>40*px, deep=e-y>40*px;return wide&&deep||(wide?'ew':deep?'ns':'se').includes(h)&&(wide||deep||h==='se');}).map(([h,i,j,c])=>dot([i,j],h,c+'-resize')).join('');
    }
    return `<g data-id="${o.id}"><title>${escapeText(showUnits(o.name))}</title><path d="${d}" fill="none" stroke="transparent" stroke-width="${16*px}"/><path d="${d}" fill="${open?'none':color}" fill-opacity="${active?.3:.12}" stroke="${color}" stroke-width="${(active?3:2)*px}"/>${handles}</g>`;
  }).join('');
}
function fitStruct(){                                             // so that what lies around the building is in the picture
  const points=structEntries().flatMap(({kind,value:v})=>kind==='cladding'?v:v.shape?v.shape:kind==='arcs'?[[v[0]-v[2],v[1]-v[2]],[v[0]+v[2],v[1]+v[2]]]:(q=>[q.slice(0,2),q.slice(2)])(kind==='column'?columnBox(v):boxOf(v)));
  dimPadding=Math.min(span*1.5,Math.max(span*.12,...points.map(([x,y])=>span*.06+Math.max(-x,-y,x-X,y-Y))));
}
function setupStructure(){
  for(const k in structTools) $('st-tool-'+k).onclick=()=>{structTool=structTool?.type===k?null:{type:k,points:[],...rulerTargets()};selected='';refresh();};
  $('stStop').onclick=()=>{structTool=null;refresh();};
  $('stFinish').onclick=finishCladding;
  $('st-opening').onclick=()=>startDirect('opening');             // it stands among the doors and windows
}
