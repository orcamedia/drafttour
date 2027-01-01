// Room boundaries are unions of rectangles. Dimension lines are separate
// annotations, with signed endpoint order and a positive measured length.
let layer='objects';
const dimAxis=d=>d.down?'down':'across';
const bounds=ring=>[0,1].map(k=>Math.min(...ring.map(p=>p[k]))).concat([0,1].map(k=>Math.max(...ring.map(p=>p[k]))));
const writtenRings=room=>room.shape?[room.shape]:room.rects.map(([x,y,b,d])=>[[x,y],[b,y],[b,d],[x,d]]);
const roomRings=room=>curvedRings(room,writtenRings(room)); // as it is, beside a curved wall
const inRoom=(room,p)=>curvesHere(room)?roomRings(room).some(r=>insideRing(r,p)):room.shape?insideRing(room.shape,p):room.rects.some(r=>inBox(r,p));
// A point inside the room for its name and for standing: the middle of its main part, or a place the build chose.
function roomCentre(room,pin=room.pin){
  if(pin) return pin;
  if(!room.shape) return middle(room.rects[0]);
  const mid=[0,1].map(k=>room.shape.reduce((n,p)=>n+p[k],0)/room.shape.length);
  return insideRing(room.shape,mid)?mid:M.rooms.find(r=>r.name===room.name)?.pin||mid;
}
const sections=()=>plan.rooms.flatMap((room,i)=>room.shape?[{id:'room-'+i+'-0',i,j:0,box:bounds(room.shape),room,shape:room.shape,name:room.name}]:room.rects.map((box,j)=>({
  id:'room-'+i+'-'+j, i,j,box,room,
  name:room.name+(room.rects.length>1?' · Part '+(j+1):'')
})));
const annotations=()=>(plan.dimensions||[]).map((dim,i)=>({
  id:'dim-'+i,i,dim,name:(dim.between?'Angled ':dim.down?'Vertical ':'Horizontal ')+(i+1)
}));
const entries=()=>layer==='structure'?structEntries():layer==='railings'?railingEntries():layer==='wallfinish'?wallFinishEntries():layer==='services'?serviceEntries():layer==='rooms'?sections():layer==='dimensions'?[...annotations(),...noteEntries()]:layer==='outline'?outlineParts():records();
const middle=([x,y,b,d])=>[(x+b)/2,(y+d)/2];
const inBox=([x,y,b,d],[u,v])=>x<=u&&u<=b&&y<=v&&v<=d;
const extent=(rects,k)=>Math.max(...rects.map(r=>r[k+2]))-Math.min(...rects.map(r=>r[k]));
const lengthOf=([a,b])=>Math.round(Math.abs(b-a)*1000)/1000;

// Sweep vertical strips to avoid counting the overlap of two parts twice.
function roomArea(rects){
  const xs=[...new Set(rects.flatMap(([x,,b])=>[x,b]))].sort((a,b)=>a-b);
  let area=0;
  for(let i=1;i<xs.length;i++){
    const strips=rects.filter(([x,,b])=>x<xs[i] && b>xs[i-1]).sort((a,b)=>a[1]-b[1]);
    let bottom=-Infinity;
    for(const [,y,,d] of strips){
      area+=(xs[i]-xs[i-1])*Math.max(0,d-Math.max(y,bottom));
      bottom=Math.max(bottom,d);
    }
  }
  return area/1e6;
}

function areaOf(room){
  if(curvesHere(room)){
    const rings=roomRings(room);
    return (rings.length>1?combineRings(rings,[]).map(([ring])=>ring):rings).reduce((n,ring)=>n+ringArea(ring),0)-shaftArea(room);
  }
  if(!room.shape) return roomArea(room.rects)-shaftArea(room);
  return Math.abs(room.shape.reduce((n,[a,b],i)=>{const [c,d]=room.shape[(i+1)%room.shape.length];return n+a*d-c*b;},0))/2e6-shaftArea(room);
}

// Its size labels follow the side they were measured on.
function shapedRoom(before,shape,whole=false){
  const n=shape.length;
  const room={...before,shape};
  if(room.size) room.size=room.size.map((s,k)=>{
    const sides=ring=>[extent([bounds(ring)],k),...ring.map((p,i)=>Math.hypot(...ring[(i+1)%n].map((v,j)=>v-p[j])))];
    const value=parseInt(String(s).replace('~',''),10), was=sides(before.shape), next=sides(shape);
    const pick=was.reduce((a,v,i)=>Math.abs(v-value)<Math.abs(was[a]-value)-.5?i:a,0);
    return Math.abs(was[pick]-next[pick])<.5?s:String(s).startsWith('~')?'~'+Math.round(next[pick]):Math.round(next[pick]);
  });
  for(const key of ['pin','stand']) if(room[key]){
    if(whole) room[key]=room[key].map((v,k)=>v+shape[0][k]-before.shape[0][k]);
    else if(!insideRing(shape,room[key])) room[key]=roomCentre(room,null);
  }
  return whole?carryView(room,shape[0][0]-before.shape[0][0],shape[0][1]-before.shape[0][1]):room;
}

// A room with walls at an angle: move all of it, or one corner.
function setShape(o,shape,whole){
  const onPlan=p=>insideRing(M.outline,p)||edgeDistance(M.outline,p)<1;
  const n=shape.length, side=([a,b],[c,d],[e,f])=>Math.sign((c-a)*(f-b)-(d-b)*(e-a));
  for(let i=0;i<n;i++){
    const a=shape[i],b=shape[(i+1)%n];
    if(!onPlan(a)||!onPlan([(a[0]+b[0])/2,(a[1]+b[1])/2])) return false;
    for(let j=i+2;j<n;j++){
      const c=shape[j],d=shape[(j+1)%n];
      if((j+1)%n!==i&&side(a,b,c)!==side(a,b,d)&&side(c,d,a)!==side(c,d,b)) return false;
    }
  }
  const room=shapedRoom(o.room,shape,whole);
  if(areaOf(room)<.01) return false;
  plan.rooms[o.i]=room;
  return true;
}

function updateRoom(before,rects){
  const room={...before,rects};
  if(before.size) room.size=before.size.map((s,k)=>{
    const main=extent([before.rects[0]],k);
    const whole=extent(before.rects,k);
    const value=parseInt(String(s).replace('~',''),10);
    const useMain=Math.abs(value-main)<=Math.abs(value-whole);
    const next=extent(useMain?[rects[0]]:rects,k);
    if(next===(useMain?main:whole)) return s;
    return String(s).startsWith('~')?'~'+Math.round(next):Math.round(next);
  });
  for(const key of ['pin','stand']){
    if(room[key]&&!rects.some(r=>inBox(r,room[key]))) room[key]=middle(rects[0]);
  }
  return room;
}

// Reject corners and cutouts outside the footprint, including a concave
// outline that enters the rectangle between otherwise valid corners.
function withinOutline([x,y,b,d]){
  if(x<0||y<0||b>X||d>Y||x>=b||y>=d) return false;
  const [u,v]=middle([x,y,b,d]);
  let inside=false;
  for(let i=0;i<M.outline.length;i++){
    const [a,c]=M.outline[i], [e,f]=M.outline[(i+1)%M.outline.length];
    if((c>v)!==(f>v)&&u<a+(e-a)*(v-c)/(f-c)) inside=!inside;
    let lo=0,hi=1;
    for(const [start,end,min,max] of [[a,e,x,b],[c,f,y,d]]){
      if(start===end){
        if(start<=min||start>=max) hi=0;
      }else{
        const t=(min-start)/(end-start),s=(max-start)/(end-start);
        lo=Math.max(lo,Math.min(t,s));hi=Math.min(hi,Math.max(t,s));
      }
    }
    if(lo<hi) return false;
  }
  return inside;
}
function setBox(o,box){
  if(!withinOutline(box)) return false;
  const rects=o.room.rects.slice();
  rects[o.j]=box;
  const room=updateRoom(o.room,rects);
  if(box[2]-box[0]===o.box[2]-o.box[0] && box[3]-box[1]===o.box[3]-o.box[1]){
    for(const key of ['pin','stand']){
      if(o.room[key]&&inBox(o.box,o.room[key])){
        room[key]=o.room[key].map((n,k)=>n+box[k]-o.box[k]);
      }
    }
    if(o.room.rects.length===1){plan.rooms[o.i]=carryView(room,box[0]-o.box[0],box[1]-o.box[1]);return true;}
  }
  plan.rooms[o.i]=room;
  return true;
}
// An angled dimension runs between two points and is drawn offset to its side.
function between(dim){
  const [a,b,c,d]=dim.between,length=Math.hypot(c-a,d-b)||1,along=[(c-a)/length,(d-b)/length],off=dim.offset??-750;
  const out=[-along[1],along[0]];
  return {length,along,out,off,ends:[[a,b],[c,d]],drawn:[[a,b],[c,d]].map(p=>p.map((v,k)=>v+out[k]*off))};
}
function setBetween(o,points,offset){
  const mm=Math.round(Math.hypot(points[2]-points[0],points[3]-points[1]));
  if(!mm) return false;
  plan.dimensions[o.i]={...o.dim,between:points,offset,mm};
  return true;
}
function setDimension(o,pair,line){
  const mm=lengthOf(pair);
  if(!mm) return false;
  plan.dimensions[o.i]={...o.dim,[dimAxis(o.dim)]:pair,line,mm};
  return true;
}
function shiftMeasure(o,handle,dx,dy){
  if(layer==='services')return shiftService(o,handle,dx,dy);
  if(layer==='wallfinish') return shiftWallFinish(o,handle,dx,dy);
  if(layer==='railings') return shiftRailing(o,handle,dx,dy);
  if(layer==='structure') return shiftStruct(o,handle,dx,dy);
  if(layer==='outline') return shiftOutline(o,dx,dy);
  if(o.room&&ROOM_MARKS.includes(handle)) return shiftRoomMark(o,handle,dx,dy);
  if(o.shape){
    const corner=/^c\d+$/.test(handle||'')?Number(handle.slice(1)):null;
    return setShape(o,o.shape.map((p,i)=>corner===null||corner===i?[p[0]+dx,p[1]+dy]:p),corner===null);
  }
  if(o.room){
    const [x,y,b,d]=o.box;
    return setBox(o,handle?[
      x+(handle.includes('w')?dx:0),y+(handle.includes('n')?dy:0),
      b+(handle.includes('e')?dx:0),d+(handle.includes('s')?dy:0)
    ]:slide(o.box,dx,dy));
  }
  if(o.note) return shiftNote(o,handle,dx,dy);
  if(o.dim.between){
    const points=o.dim.between.slice(),{out,off}=between(o.dim);
    if(!handle) return setBetween(o,points,Math.round(off+dot(out,[dx,dy])));
    points[Number(handle)*2]+=dx;points[Number(handle)*2+1]+=dy;
    return setBetween(o,points,off);
  }
  const dim=o.dim,pair=dim[dimAxis(dim)].slice();
  let line=dim.line;
  if(handle) pair[Number(handle)]+=dim.down?dy:dx;
  else line+=dim.down?dx:dy;
  return setDimension(o,pair,line);
}
function measureValues(o){
  if(layer==='services')return o.coords;
  if(layer==='wallfinish') return {line:o.obj.line};
  if(layer==='railings') return railingValues(o);
  if(layer==='structure') return {value:o.value};
  if(layer==='outline') return outlineValues(o);
  if(o.shape) return {left:o.box[0],top:o.box[1]};
  if(o.room){
    const [left,top,right,bottom]=o.box;
    return {left,top,width:right-left,depth:bottom-top};
  }
  if(o.note) return noteValues(o);
  if(o.dim.between){
    const [x1,y1,x2,y2]=o.dim.between;
    return {length:o.dim.mm,offset:between(o.dim).off,x1,y1,x2,y2};
  }
  const d=o.dim,[start,end]=d[dimAxis(d)];
  const [a,b]=dimensionAnchors(d),k=d.down?0:1;
  return {start,end,length:d.mm,line:d.line,from1:a[k],from2:b[k]};
}
function syncMeasure(o){
  if(layer==='services')return syncService(o);
  if(layer==='wallfinish') return syncWallFinish(o);
  if(layer==='railings') return syncRailing(o);
  if(layer==='structure') return syncStruct(o);
  const values=measureValues(o);
  $('selection').textContent=layer==='outline'?o.name+' · '+ringArea(plan.outline).toFixed(1)+' m² in all':o.room?Math.round(o.box[2]-o.box[0])+' × '+Math.round(o.box[3]-o.box[1])+' mm · '+areaOf(o.room).toFixed(2)+' m²':o.note?'Text note · Letters '+tenth((o.note.height||NOTE_HEIGHT)/75)+' mm tall on the sheet':rulerLength(values.length)+' · Edit in mm';
  for(const [key,value] of Object.entries(values)) if($('m-'+key)) $('m-'+key).value=value;
}
// The name of a room, the short one the tour shows where space is tight, and its floor.
function roomFields(room){
  const own=floorFinish(room), now=own?'own':room.floor||'', option=(v,text)=>'<option value="'+escapeText(v)+'"'+(v===now?' selected':'')+'>'+escapeText(text)+'</option>';
  return '<label>Name<input id="r-name" maxlength="60" value="'+escapeText(room.name)+'"></label>'+
    '<label>Short name<input id="r-short" maxlength="24" placeholder="Optional, for tight spaces" value="'+escapeText(room.short||'')+'"></label>'+
    '<label>Floor<select id="r-floor">'+option('','As the rest of this floor')+option('tile','Tiles')+(own?option('own','Its own: '+finishName(own)):now&&now!=='tile'?option(now,title(String(now))):'')+'</select></label>'+
    '<button id="r-finish">'+(own?'Change the finish of this floor':'Choose a finish for this floor')+'</button>';
}
// A room under a new name. The tour visits it under that name, and a short name or drawing label written for the
// old one goes: a label left empty to keep the name off the drawing stays. Returns what is wrong, or nothing.
function renameRoom(i,name){
  if(!name) return 'Give the room a name';
  if((all.floors||[all]).some((f,n)=>f.rooms.some((r,j)=>(n!==floor||j!==i)&&String(r.name)===name))||outsideNames().includes(name)) return 'Another room is called '+name+' · Each room needs its own name';
  renameRooms(new Map([[String(plan.rooms[i].name),name]]));
  return '';
}
// Apply all names together so exchanging two names also exchanges their references.
function renameRooms(names){
  const renamed=name=>names.get(String(name))??name;
  plan.rooms=plan.rooms.map(room=>{
    const name=renamed(room.name);
    if(name===room.name) return room;
    const {short,label,...rest}=room, next={...rest,name,...(label===undefined||label?{}:{label})};
    const at=roomCentre(room);
    if(String(roomCentre(next))!==String(at)) next.pin=at.map(Math.round);
    return next;
  });
  if(all.tour) all.tour=all.tour.map(renamed);
  if(plan.wall_finishes) plan.wall_finishes=plan.wall_finishes.map(f=>names.has(String(f.room))?{...f,room:renamed(f.room)}:f);
  return '';
}
function wireRoom(o){
  const text=id=>$(id).value.trim().replace(/\s+/g,' '), room=()=>plan.rooms[o.i];
  const change=(fn,said)=>{const before=snapshot(), error=fn();if(!error) remember(before);refresh();error?sayWrong(error):sayDone(said());};
  $('r-name').onchange=()=>{
    const {name,short,label}=room();
    if(text('r-name')===String(name)) return refresh();
    change(()=>renameRoom(o.i,text('r-name')),()=>'Renamed to '+room().name+(short||label?' · Its '+[short&&'short name',label&&'drawing label'].filter(Boolean).join(' and ')+' for the old name '+(short&&label?'are':'is')+' removed':''));
  };
  $('r-short').onchange=()=>change(()=>{
    const {short,...rest}=room();
    plan.rooms[o.i]=text('r-short')?{...room(),short:text('r-short')}:rest;
  },()=>room().short?room().name+' is '+room().short+' where space is tight':room().name+' has no short name');
  $('r-finish').onclick=()=>showMaterials(true,String(room().name));
  $('r-floor').onchange=()=>change(()=>{
    const {floor:had,...rest}=room(), kind=$('r-floor').value;
    plan.rooms[o.i]=kind?{...room(),floor:kind}:rest;
  },()=>room().floor==='tile'?room().name+' has tiles'+(plan.finishes?.floor?' · They show where this floor has no finish chosen in Materials':''):room().name+' has the floor of the rest');
}
function measureFields(o){
  if(layer==='services')return serviceFields(o);
  if(layer==='wallfinish') return wallFinishFields(o);
  if(layer==='railings') return railingFields(o);
  if(layer==='structure') return structFields(o);
  if(o.room&&roomAspect!=='shape') return roomAspectPanel(o);
  const input=k=>'<label>'+title(k)+'<input type="number" data-mm step="any" id="m-'+k+'"></label>';
  const keys=Object.keys(measureValues(o));
  $('fields').innerHTML=(o.room?roomAspectRow()+roomFields(o.room):o.note?noteFields(o):'')+'<div class="numbers">'+keys.map(input).join('')+'</div>'+
    (layer==='outline'?outlineButtons(o):o.shape?'<p>Drag a corner handle to change the shape.</p>':o.room?'<div class="row"><button id="extend">Add part</button>'+(o.room.rects.length>1?'<button id="remove">Remove part</button>':'')+'</div>':
      o.note?noteButtons(o):'<button id="remove">Delete dimension</button>')+(o.room?ceilingFields(o.room)+levelField(o.room)+'<button id="r-delete" class="aspectEnd">Delete room</button>':'');
  syncMeasure(o);
  for(const key of keys) $('m-'+key).onchange=()=>{
    const q=current(), values=measureValues(q), value=$('m-'+key).valueAsNumber;
    if(value===values[key]) return;
    if(layer==='outline'){
      editOutline(()=>{if(Number.isFinite(value)) return setOutlineValue(q,key,value);outlineError='Use a number';return false;});
      return;
    }
    const before=snapshot();
    values[key]=value;
    let ok=false;
    if(Number.isFinite(value)){
      if(q.shape) ok=setShape(q,q.shape.map(([x,y])=>[x+values.left-q.box[0],y+values.top-q.box[1]]),true);
      else if(q.room){
        const {left,top,width,depth}=values;
        ok=setBox(q,[left,top,left+width,top+depth]);
      }else if(q.note) ok=setNoteValues(q,values);
      else if(q.dim.between){
        const {ends:[[a,b]],along}=between(q.dim), tenth=v=>Math.round(v*10)/10;
        ok=values.length>0&&setBetween(q,key==='length'?[a,b,tenth(a+along[0]*value),tenth(b+along[1]*value)]:[values.x1,values.y1,values.x2,values.y2],values.offset);
      }else{
        const {start,end,length,line}=values;
        const stop=key==='length'?start+Math.sign(end-start)*length:end;
        const target=key.startsWith('from')?{...q,dim:{...q.dim,from:[values.from1,values.from2]}}:q;
        ok=length>0 && setDimension(target,[start,stop],line);
      }
    }
    if(ok) remember(before);
    if(ok) sayDone(q.name+' updated');else sayWrong(measureError(q));
    syncMeasure(current()); historyButtons(); draw();
  };
  if(layer==='outline') return wireOutline();
  if(o.note) return wireNote();
  if(o.room){wireRoom(o);wireCeiling(o);wireLevel(o);wireRoomAspect(o);}
  if(o.shape) return;
  if(o.room) $('extend').onclick=()=>edit(()=>{
    const q=current(),[x,y,b,d]=q.box;
    const extra=[x,y,x+Math.max(1,Math.round((b-x)/2)),y+Math.max(1,Math.round((d-y)/2))];
    selected='room-'+q.i+'-'+q.room.rects.length;
    plan.rooms[q.i]=updateRoom(q.room,[...q.room.rects,extra]);
    $('hint').textContent='Drag the new part into position';
  });
  if(o.dim) dimensionSets(o);
  if(!o.room || o.room.rects.length>1) $('remove').onclick=()=>edit(()=>{
    const q=current();
    if(q.room){
      plan.rooms[q.i]=updateRoom(q.room,q.room.rects.filter((_,j)=>j!==q.j));
      selected='room-'+q.i+'-0';
    }else{plan.dimensions.splice(q.i,1);selected='';}
  });
}
const measureError=o=>layer==='structure'?structWrong:layer==='railings'?railingHint:layer==='wallfinish'?wallFinishHint:layer==='services'?'Use distinct endpoints, straight light runs over 100 mm or panels over 200 × 100 mm. An LED ceiling needs 600 mm each way, and a raised middle of 400 mm inside its border':layer==='outline'?outlineError:o.room?(ROOM_MARKS.includes(drag?.handle)?roomMarkError:'Keep a positive rectangle inside the footprint'):o.note?noteError:'Use distinct endpoints and a positive length';
let dimPadding=0;
function fitDimensions(){
  dimPadding=span*.12;
  for(const note of plan.labels||[]){
    const [x,y,b,d]=noteBox(note), [u,v]=note.to||note.at;
    dimPadding=Math.max(dimPadding,span*.06+Math.max(-x,-y,b-X,d-Y,-u,-v,u-X,v-Y));
  }
  for(const dim of plan.dimensions||[]){
    if(dim.between){
      for(const [x,y] of between(dim).drawn) dimPadding=Math.max(dimPadding,span*.06+Math.max(-x,-y,x-X,y-Y));
      continue;
    }
    const [a,b]=dim[dimAxis(dim)],size=dim.down?Y:X,cross=dim.down?X:Y;
    dimPadding=Math.max(dimPadding,span*.06+Math.max(-a,-b,a-size,b-size,-dim.line,dim.line-cross));
  }
}
function chooseLayer(next){
  serviceTool=null;
  wallFinishTool=null;
  railTool=null;structTool=null;
  if(ruler)stopRuler();
  tracing=false;firstPoint=null;
  if(next==='dimensions') fitDimensions();
  if(next==='structure') fitStruct();
  layer=next;
  selected='';
  if(!walking) mode(false);
  else $('hint').textContent=layerHint();
  refresh();
}
function layerUI(){
  for(const k of ['objects','rooms','dimensions','outline','services','wallfinish','railings','structure']){
    $('layer-'+k).classList.toggle('active',layer===k);
    $('layer-'+k).setAttribute('aria-pressed',String(layer===k));
  }
  $('serviceTools').hidden=layer!=='services';
  $('finishTools').hidden=layer!=='wallfinish';
  if(layer==='wallfinish') wallFinishStatus();
  else wallFinishTool=null;
  $('railTools').hidden=layer!=='railings';
  if(layer==='railings') railStatus();
  else railTool=null;
  $('structTools').hidden=layer!=='structure';
  if(layer==='structure') structStatus();
  else structTool=null;
  if(layer==='services')serviceTools();
  else serviceTool=linking=null;
  $('tools').hidden=layer!=='objects';
  $('snapping').hidden=layer!=='objects';
  $('pickSeveral').hidden=layer!=='objects';
  showPaste();
  if(layer!=='objects'&&pickingSeveral) setSeveral(false);
  $('dimTools').hidden=layer!=='dimensions';
  $('roomTools').hidden=layer!=='rooms';
  if(layer!=='rooms') roomAspect='shape';
  $('findRooms').disabled=!plan.walls.length;
  $('outlineTools').hidden=layer!=='outline';
  $('heading').textContent=layer==='structure'?'Structure and surroundings':layer==='railings'?'Balconies and railings':layer==='wallfinish'?'Wall finishes':layer==='services'?'Building services':layer==='objects'?'Plan objects':layer==='rooms'?'Room boundaries':layer==='outline'?'Outer footprint':'Dimensions';
}
function layerHint(){
  if(layer==='services')return linking?linkPrompt():'Place points or draw routes · Select a symbol to edit';
  if(layer==='wallfinish') return 'Select a finish to change it · Drag its ends along the wall';
  if(layer==='railings') return 'Select a balcony or a railing to change it · Drag the ends of a railing you drew';
  if(layer==='structure') return 'Select a shape to change it · Drag it, or drag its handles';
  if(wallView) return wallHint;
  if(walking&&layer==='objects') return walkHint;
  if(modelView()) return modelHint;
  return layer==='outline'?'Drag an edge or a corner of the building':layer==='rooms'?roomHint():
    layer==='dimensions'?'Drag a line or a note to move it, or an endpoint to change a length':
    'Drag an object to move · '+(byFinger()?'Hold a finger still for its menu':'Shift-click to select several')+' · Drag empty space to pan';
}
const byFinger=()=>!!globalThis.matchMedia?.('(pointer:coarse)').matches;   // a phone or a tablet: there is no Shift and no right button
function addDimension(axis){
  edit(()=>{
    const list=plan.dimensions??=[];
    const across=axis==='across';
    const mid=Math.round(across?cx:cy), line=Math.round(across?cy:cx);
    const half=Math.max(1,Math.round((across?X:Y)/zoom/8));
    selected='dim-'+list.length;
    list.push({[axis]:[mid-half,mid+half],line,mm:half*2});
  });
}
function setupLayers(){
  for(const k of ['objects','rooms','dimensions','outline','services','wallfinish','railings','structure']) $('layer-'+k).onclick=()=>chooseLayer(k);
  $('across').onclick=()=>addDimension('across');
  $('down').onclick=()=>addDimension('down');
}

function measureOverlay(){
  if(layer==='objects') return '';
  const px=1/drawing.getScreenCTM().a;
  if(layer==='services')return serviceOverlay(px);
  if(layer==='wallfinish') return wallFinishOverlay(px);
  if(layer==='railings') return railingOverlay(px);
  if(layer==='structure') return structOverlay(px);
  if(layer==='outline') return outlineOverlay(px);
  const handle=(x,y,key,cursor)=>`<circle data-handle="${key}" cx="${x}" cy="${y}" r="${6*px}" fill="white" stroke="#96532c" stroke-width="${2*px}" style="cursor:${cursor}"/>`;
  const note=(x,y,s)=>`<text x="${x}" y="${y}" text-anchor="middle" font-family="Menlo,monospace" font-size="${12*px}" fill="#1d1b19" stroke="white" stroke-width="${4*px}" paint-order="stroke">${escapeText(s)}</text>`;
  return entries().sort((a,b)=>Number(a.id===selected)-Number(b.id===selected)).map(o=>{
    const active=o.id===selected, color=active?'#96532c':'#6b635a';
    let svg='';
    if(o.room){
      const [x,y,b,d]=o.box,[u,v]=o.shape?roomCentre(o.room):middle(o.box);
      const bent=curvesHere(o.room)&&roomRings(o.room)[o.j];
      svg=(o.shape||bent?`<polygon points="${(bent||o.shape).join(' ')}"`:`<rect x="${x}" y="${y}" width="${b-x}" height="${d-y}"`)+` stroke="${color}" stroke-width="${px*(active?3:1.5)}" fill="${color}" fill-opacity="${active ? .16 : .06}"/>`;
      if(roomAspect!=='shape') svg+=(active||roomAspect==='label'?'':note(u,v+24*px,o.name))+roomMarks(o,active,px); // the name, the tour or the camera in place of the sizes and the handles of the shape
      else svg+=note(u,v,o.name)+note(u,v+16*px,showLength(Math.round(b-x))+' × '+lengthText(Math.round(d-y)))+(ceilingNote(o.room)?note(u,v+32*px,ceilingNote(o.room)):'');
      if(!active||roomAspect!=='shape') return `<g data-id="${o.id}">${svg}</g>`;
      if(o.shape) o.shape.forEach(([i,j],k)=>{svg+=handle(i,j,'c'+k,'move');});
      else for(const [h,i,j,c] of [['n',u,y,'ns'],['s',u,d,'ns'],['e',b,v,'ew'],['w',x,v,'ew'],
        ['nw',x,y,'nwse'],['ne',b,y,'nesw'],['se',b,d,'nwse'],['sw',x,d,'nesw']]) svg+=handle(i,j,h,c+'-resize');
    }else if(o.note) svg=noteOverlay(o,active,px,handle);
    else if(o.dim.between){
      const {drawn:[p,q],ends:[r,s],along}=between(o.dim), tilt=Math.atan(along[1]/along[0])*180/Math.PI;
      svg=`<path d="M${r}L${p}M${s}L${q}" stroke="${color}" opacity=".45" stroke-width="${px}" pointer-events="none"/>
        <path d="M${p}L${q}" stroke="transparent" stroke-width="${16*px}"/>
        <path d="M${p}L${q}" stroke="${color}" stroke-width="${px*(active?3:1.5)}"${dimensionDash(o.dim,px)}/>`;
      svg+=`<g transform="translate(${(p[0]+q[0])/2} ${(p[1]+q[1])/2}) rotate(${tilt})">${note(0,-5*px,rulerLength(o.dim.mm)+dimensionMark(o.dim))}</g>`;
      for(const [k,[u,v]] of [p,q].entries()) svg+=active?handle(u,v,k,'move'):`<circle cx="${u}" cy="${v}" r="${3*px}" fill="${color}"/>`;
    }else{
      const dim=o.dim,[a,b]=dim[dimAxis(dim)],line=dim.line,all=bounds(M.outline),near=dim.down?0:1,edge=dim.from??all[line>all[near+2]?near+2:near];
      const from=Array.isArray(edge)?edge:[edge,edge];
      const pos=(u,v)=>dim.down?[v,u]:[u,v];
      const first=pos(a,line),last=pos(b,line);
      svg=`<path d="M${pos(a,from[0])}L${first}M${pos(b,from[1])}L${last}" stroke="${color}" opacity=".45" stroke-width="${px}" pointer-events="none"/>
        <path d="M${first}L${last}" stroke="transparent" stroke-width="${16*px}"/>
        <path d="M${first}L${last}" stroke="${color}" stroke-width="${px*(active?3:1.5)}"${dimensionDash(dim,px)}/>`;
      const [x,y]=pos((a+b)/2,line);
      svg+=`<g transform="translate(${x} ${y}) rotate(${dim.down?-90:0})">${note(0,-5*px,rulerLength(dim.mm)+dimensionMark(dim))}</g>`;
      for(const [k,[u,v]] of [first,last].entries()){
        svg+=active?handle(u,v,k,dim.down?'ns-resize':'ew-resize'):`<circle cx="${u}" cy="${v}" r="${3*px}" fill="${color}"/>`;
      }
    }
    if(active&&o.dim){
      const anchors=dimensionAnchors(o.dim);
      const lines=o.dim.between?between(o.dim).drawn:o.dim[dimAxis(o.dim)].map(v=>o.dim.down?[o.dim.line,v]:[v,o.dim.line]);
      anchors.forEach(([x,y],k)=>{
        if(gapTo([x,y],lines[k])<14*px)return;
        svg+=`<circle data-handle="anchor${k}" cx="${x}" cy="${y}" r="${7*px}" fill="#ffdf99" stroke="#995409" stroke-width="${2*px}" style="cursor:move"><title>Move measurement point ${k+1}</title></circle>`;
      });
    }
    return `<g data-id="${o.id}">${svg}</g>`;
  }).join('');
}
