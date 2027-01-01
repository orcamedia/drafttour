// What a room is to the drawing, the tour and the pictures, beyond its shape. On the Rooms layer a selected room
// shows one of these at a time, chosen in the sidebar: its shape, the name on the drawing, the stop of the tour, or
// the camera of its picture. Each has its own fields, and its own marks to drag on the plan.
let roomAspect='shape', roomMarkError='';
const ROOM_ASPECTS=[['shape','Shape'],['label','Label'],['tour','Tour'],['picture','Picture']];
const ROOM_MARKS=['pin','stand','look','cam','aim'];
const ROOM_LETTERS=220, CAMERA_HEIGHT=1250, CAMERA_HEIGHTS=[300,3000], CAMERA_LENSES=[12,50], ROOM_BRIGHT=[.3,3], MARK_INK='#a2470b';
const gapOf=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
// The name as the drawing writes it: in capitals unless the plan says otherwise, and not at all when the plan leaves it empty.
const drawnName=room=>room.label===undefined?String(room.name).toUpperCase():String(room.label||'');
const drawnLabel=(room,text=drawnName(room),height=room.label_height??ROOM_LETTERS)=>({text,at:nameSpot(room,text,height),height});
// Where a name stands: at the pin the plan gives, or in the middle of the room, moved to the nearest place clear of the furniture.
// roomnames.py does the same for the drawing. While something is dragged every name stays where it is.
const NAME_GRID=125, NAME_EDGE=60, NAME_CHAIRS=450, nameSpots=new Map();
// moved: also a name that the plan has pinned, for the editor's own names, which are larger than those of the drawing.
function nameSpot(room,text,tall,moved=false){
  const mid=roomCentre(room);
  if(room.pin&&!moved||!text) return mid;
  const key=floor+' '+room.name+' '+moved, was=nameSpots.get(key);
  if(was&&dragging()) return was.at;
  const wide=Math.max(tall,String(text).length*tall*.8)/2, high=tall*.8, rings=roomRings(room), [a,b,c,e]=bounds(rings.flat());
  const stuff=isHidden('items')?[]:records().filter(o=>o.key==='items'&&o.obj.type!=='rug').map(o=>{
    const more=['table','desk','bar'].includes(o.obj.type)?NAME_CHAIRS:0;return [pieceRing(o),more?pieceRing({...o,x:o.x-more,y:o.y-more,w:o.w+2*more,h:o.h+2*more}):null];});
  for(const s of [...plan.stairs||[],...(floor?planAt(floor-1).stairs||[]:[])]) if(s.at?.length===4) stuff.push([rectRing(s.at),null]);
  for(const door of allDoors().filter(o=>!o.slide)){ // what each leaf passes over
    const {pose,leaves}=doorGeometry(door);
    for(const {h,open,shut,w} of leaves) stuff.push([[h,...[0,1,2,3,4].map(i=>[0,1].map(k=>h[k]+w*(open[k]*Math.sin(Math.PI/8*i)+shut[k]*Math.cos(Math.PI/8*i))))].map(p=>pose?posed(pose,p):p),null]);
  }
  const near=stuff.filter(s=>{const [x,y,p,q]=bounds(s[1]||s[0]);return x<c&&p>a&&y<e&&q>b;}), version=JSON.stringify([text,mid,rings,near]);
  if(was?.version===version) return was.at;
  const words=([x,y])=>[x-wide,y-high,x+wide,y+high], inside=p=>{
    const q=words(p), y=p[1];
    for(let i=0;i<=8;i++) for(const v of [q[1],y,q[3]]) if(!rings.some(r=>insideRing(r,[q[0]+(q[2]-q[0])*i/8,v]))) return false;
    return true;
  };
  // first with the chairs around tables, then without, and in a tight room close to the letters
  const free=(p,chairs,edge=NAME_EDGE)=>{const [x,y,b,d]=words(p), k=edge?0:high*.3, q=rectRing([x-edge,y-edge+k,b+edge,d+edge-k]);return !near.some(([ring,round])=>ringsMeet(chairs&&round||ring,q));};
  let at=mid;
  if(!inside(mid)||!free(mid,true)){
    const steps=(p,lo,hi)=>{const out=[];for(let n=Math.ceil((lo-p)/NAME_GRID);p+n*NAME_GRID<=hi;n++) out.push(p+n*NAME_GRID);return out;}, down=steps(mid[1],b+high,e-high);
    const tries=[[...mid,0],...steps(mid[0],a+wide,c-wide).flatMap(x=>down.map(y=>[x,y,Math.hypot(x-mid[0],y-mid[1])]))].sort((p,q)=>p[2]-q[2]||p[1]-q[1]||p[0]-q[0]).filter(inside);
    at=(tries.find(p=>free(p,true))||tries.find(p=>free(p,false))||tries.find(p=>free(p,false,0)))?.slice(0,2)||mid;
  }
  nameSpots.set(key,{version,at});
  return at;
}
const rectRing=([x,y,b,d])=>[[x,y],[b,y],[b,d],[x,d]];
// Whether two shapes without hollows overlap: they do not when a line along a side of one has them apart
const ringsMeet=(p,q)=>[p,q].every(ring=>ring.every((a,i)=>{
  const b=ring[(i+1)%ring.length], n=[a[1]-b[1],b[0]-a[0]], [s,t]=[p,q].map(r=>r.map(c=>dot(c,n)));
  return Math.min(...s)<Math.max(...t)&&Math.min(...t)<Math.max(...s);
}));
// Where the tour stands in a room and a point that it faces. What the plan leaves out is chosen as the build chooses
// it: the middle of the room, facing the corner furthest away.
const tourStand=room=>room.stand||roomCentre(room);
function tourLook(room,at=tourStand(room)){
  return room.look||roomRings(room)[0].reduce((far,p)=>gapOf(p,at)>gapOf(far,at)?p:far);
}
// The rooms that the tour stops in, in its order: every room and then the garden and the pools, unless the plan lists them.
const tourNames=()=>[...(all.floors||[all]).flatMap(level=>level.rooms.map(r=>String(r.name))),...outsideNames()];
function tourStops(){
  const names=tourNames(), listed=(all.tour||[]).map(String).filter(n=>names.includes(n));
  return listed.length?listed:names;
}
// The lens the build chooses for the picture of a room: wide in a small room. The same sums as in render/view.py.
const lensFor=room=>17+7*Math.min(1,Math.max(0,(Math.sqrt(areaOf(room))-2.2)/1.8));
// A point as far ahead of the Walk view as a person looks into a room.
const aheadOf=({x,y,yaw})=>[Math.round(x+Math.sin(yaw)*2000),Math.round(y-Math.cos(yaw)*2000)];

// ---------- the settings. Each returns what is wrong, or nothing
function setStop(i,place){ // place: where in the tour, from 0, or -1 for a room that the tour passes by
  const name=String(plan.rooms[i].name), rest=tourStops().filter(n=>n!==name);
  if(place<0&&!rest.length) return 'The tour needs a room to stop in';
  const next=place<0?rest:[...rest.slice(0,place),name,...rest.slice(place)];
  if(all.tour||JSON.stringify(next)!==JSON.stringify(tourNames())) all.tour=next;
  return '';
}
function setBrightness(i,value){
  const {brightness,...rest}=plan.rooms[i];
  if(value!==null&&!(value>=ROOM_BRIGHT[0]&&value<=ROOM_BRIGHT[1])) return 'Use a brightness from '+ROOM_BRIGHT.join(' to ')+' · 1 is that of the other rooms';
  plan.rooms[i]=value===null||value===1?rest:{...rest,brightness:value};
  return '';
}
function setLetters(i,value){
  const {label_height,...rest}=plan.rooms[i];
  if(value!==null&&!(value>=NOTE_SIZES[0]&&value<=NOTE_SIZES[1])) return noteError;
  plan.rooms[i]=value===null||value===ROOM_LETTERS?rest:{...rest,label_height:value};
  return '';
}
function setCamera(i,key,value){ // height or lens. null: as the build chooses
  const {camera={},...rest}=plan.rooms[i], {[key]:had,...others}=camera, [low,high]=key==='lens'?CAMERA_LENSES:CAMERA_HEIGHTS;
  if(value!==null&&!(value>=low&&value<=high)) return key==='lens'?'Use a lens from '+low+' to '+high+' mm · A small number shows more of the room':'Use a camera height from '+low+' to '+high+' mm above the floor';
  const next=value===null?others:{...others,[key]:value};
  plan.rooms[i]=Object.keys(next).length?{...rest,camera:next}:rest;
  return '';
}
// The camera placed by hand, where the tour stands and facing what it faces, or left to the build again.
function ownCamera(i,own){
  const room=plan.rooms[i], {camera={},...rest}=room, {at,look,...others}=camera;
  const next=own?{...others,at:tourStand(room).map(Math.round),look:tourLook(room).map(Math.round)}:others;
  plan.rooms[i]=Object.keys(next).length?{...rest,camera:next}:rest;
}
// What the Walk view shows, kept for the tour or for a picture. kind: stand, camera or start.
function keepView(kind){
  if(!view) return 'Set a position on the plan first';
  const at=[Math.round(view.x),Math.round(view.y)], look=aheadOf(view), i=plan.rooms.findIndex(r=>inRoom(r,at));
  if(kind==='start'){
    if(floor) return 'The tour starts on '+models[0].title+' · Go there first';
    all.start={at,look};
    return '';
  }
  if(i<0) return 'Step into a room first';
  const room=plan.rooms[i];
  plan.rooms[i]=kind==='stand'?{...room,stand:at,look}:{...room,camera:{...room.camera,at,look}};
  return '';
}
// A room drawn by hand: a square on the floor that is on screen, to drag and to size. For a space that the walls do
// not close off, as a dining corner in a living room, where Find rooms has nothing to go by.
function addRoom(){
  const names=tourNames(), snap=v=>Math.round(v/50)*50, spots=[[cx,cy],middle(bounds(M.outline)),...plan.rooms.map(r=>roomCentre(r))];
  let n=plan.rooms.length+1;
  while(names.includes('Room '+n)) n++;
  for(const [x,y] of spots) for(const side of [2000,1000,500]){
    const box=[snap(x-side/2),snap(y-side/2),snap(x-side/2)+side,snap(y-side/2)+side];
    if(!withinOutline(box)) continue;
    plan.rooms.push({name:'Room '+n,rects:[box]});
    if(all.tour?.length) all.tour=[...all.tour,'Room '+n];
    selected='room-'+(plan.rooms.length-1)+'-0';
    roomAspect='shape';
    return '';
  }
  return 'No floor found for a new room · Bring the building into view first';
}
// A room taken off the plan. The tour passes it by and the finishes on its walls go with it. What stands in it stays.
function removeRoom(i){
  const name=String(plan.rooms[i].name);
  if(plan.rooms.length<2) return 'A floor keeps one room · Change this one, or add another first';
  plan.rooms.splice(i,1);
  if(all.tour){
    all.tour=all.tour.filter(t=>String(t)!==name);
    if(!all.tour.length) delete all.tour;
  }
  if(plan.wall_finishes) plan.wall_finishes=plan.wall_finishes.filter(f=>String(f.room)!==name);
  selected='';
  return '';
}
// The points that go with a room when all of it moves, besides where its name is and where the tour stands.
function carryView(room,dx,dy){
  const by=p=>[p[0]+dx,p[1]+dy], {at,look}=room.camera||{};
  return {...room,...(room.look?{look:by(room.look)}:{}),...(at||look?{camera:{...room.camera,...(at?{at:by(at)}:{}),...(look?{look:by(look)}:{})}}:{})};
}
// The camera of a picture under a change of the whole plan, as a room's other points are.
const movedCamera=(room,by)=>room.camera?.at||room.camera?.look?{camera:{...room.camera,...Object.fromEntries(['at','look'].filter(k=>room.camera[k]).map(k=>[k,by(room.camera[k])]))}}:{};

// ---------- a mark dragged on the plan. o is the room as it was when the drag began
function shiftRoomMark(o,handle,dx,dy){
  const room=o.room, to=p=>[Math.round(p[0]+dx),Math.round(p[1]+dy)], camera=room.camera||{};
  const refuse=text=>{roomMarkError=text;return false;}, done=text=>{if(drag) drag.hint=text;return true;};   // said when the drag ends
  roomMarkError='';
  if(!dx&&!dy){plan.rooms[o.i]=room;return done(roomHint());}
  if(handle==='pin'){
    const p=to(drawnLabel(room).at);
    if(!inRoom(room,p)) return refuse('The name stays inside its room');
    plan.rooms[o.i]={...room,pin:p};
    return done('The drawing writes the name here');
  }else if(handle==='stand'){
    const p=to(tourStand(room));
    if(!inRoom(room,p)) return refuse('The tour stops inside the room');
    if(room.look&&gapOf(p,room.look)<100) return refuse('Keep it apart from the point it faces');
    plan.rooms[o.i]={...room,stand:p};
    return done('The tour stops here in '+room.name);
  }else if(handle==='look'){
    const p=to(tourLook(room));
    if(gapOf(p,tourStand(room))<100) return refuse('Keep it apart from where the tour stands');
    plan.rooms[o.i]={...room,look:p};
    return done('The tour faces this point in '+room.name);
  }else if(handle==='cam'){
    const p=to(camera.at);
    if(!insideRing(M.outline,p)) return refuse('The camera stays inside the building');
    if(camera.look&&gapOf(p,camera.look)<100) return refuse('Keep it apart from the point it faces');
    plan.rooms[o.i]={...room,camera:{...camera,at:p}};
    return done('The picture of '+room.name+' is taken from here');
  }else{
    const p=to(camera.look);
    if(camera.at&&gapOf(p,camera.at)<100) return refuse('Keep it apart from the camera');
    plan.rooms[o.i]={...room,camera:{...camera,look:p}};
    return done('The camera of '+room.name+' faces this point');
  }
}
function roomHint(){
  const room=current()?.room;
  if(!room&&roomAspect!=='shape') return 'Select a room to set '+(roomAspect==='label'?'its name on the drawing':roomAspect==='tour'?'its stop in the tour':'the camera of its picture');
  return roomAspect==='label'?'Drag the name to where the drawing should write it':
    roomAspect==='tour'?'Drag the dot to where the tour stops, and the ring to what it faces':
    roomAspect==='picture'?(!(room.camera?.at||room.camera?.look)?'The camera of each picture is placed for you · Tick the box to place this one yourself':'Drag the square to where the camera stands, and the ring to what it faces'):
    'Drag a room or resize with the handles · Walls stay fixed';
}

// ---------- on the plan. Every room shows what the aspect is about, and the selected one can be dragged
function roomMarks(o,active,px){
  const room=o.room, color=active?MARK_INK:'#6b635a', see=active?1:.55;
  const grip=(key,shape,text)=>`<${shape} data-handle="${key}" fill="white" stroke="${MARK_INK}" stroke-width="${2*px}" style="cursor:move"><title>${text}</title></${shape.split(' ')[0]}>`;
  const ring=(key,[x,y],text)=>grip(key,`circle cx="${x}" cy="${y}" r="${6*px}"`,text);
  const ray=(p,q,dash)=>`<path d="M${p}L${q}" stroke="${color}" stroke-width="${1.5*px}" opacity="${see}"${dash?` stroke-dasharray="${5*px} ${4*px}"`:''} pointer-events="none"/>`;
  if(selected.startsWith('room-'+o.i+'-')?!active:o.j) return '';   // once for a room of several parts: with the part that is selected, or with the first
  if(roomAspect==='label'){
    const label=drawnLabel(room), [x,y,b,d]=noteBox(label);
    if(!label.text) return '';
    return noteInk(label,color)+(active?`<rect data-handle="pin" x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="#ffdf9933" stroke="${MARK_INK}" stroke-width="${1.5*px}" style="cursor:move"><title>The name on the drawing · Drag to move it</title></rect>`:'');
  }
  if(roomAspect==='tour'){
    const at=tourStand(room), to=tourLook(room,at), far=gapOf(at,to)||1, along=[(to[0]-at[0])/far,(to[1]-at[1])/far], n=tourStops().indexOf(String(room.name))+1;
    const short=[at[0]+along[0]*24*px,at[1]+along[1]*24*px];
    return ray(at,active?to:short,active)+
      `<circle ${active?'data-handle="stand" style="cursor:move"':'pointer-events="none"'} cx="${at[0]}" cy="${at[1]}" r="${9*px}" fill="${color}" opacity="${see}" stroke="white" stroke-width="${1.5*px}">${active?'<title>Where the tour stops · Drag to move it</title>':''}</circle>`+
      `<text x="${at[0]}" y="${at[1]}" text-anchor="middle" dominant-baseline="central" font-family="Arial,Helvetica,sans-serif" font-size="${11*px}" font-weight="700" fill="white" pointer-events="none">${n||'–'}</text>`+
      (active?ring('look',to,'What the tour faces here · Drag to move it'):'');
  }
  const {at,look,lens}=room.camera||{};
  if(!at&&!look) return '';
  let svg='';
  if(at&&look){                                              // what the lens takes in: 36 mm across, as on a full-frame camera
    const far=Math.max(1500,gapOf(at,look)), turn=Math.atan2(look[1]-at[1],look[0]-at[0]), half=Math.atan(18/(lens||lensFor(room)));
    const edge=a=>[at[0]+far*Math.cos(a),at[1]+far*Math.sin(a)];
    svg=`<polygon points="${at} ${edge(turn-half)} ${edge(turn+half)}" fill="${color}" opacity="${active ? .13 : .06}" pointer-events="none"/>`+ray(at,look,true);
  }
  if(at) svg+=active?grip('cam',`rect x="${at[0]-7*px}" y="${at[1]-7*px}" width="${14*px}" height="${14*px}"`,'Where the camera stands · Drag to move it'):
    `<rect x="${at[0]-5*px}" y="${at[1]-5*px}" width="${10*px}" height="${10*px}" fill="${color}" opacity="${see}" pointer-events="none"/>`;
  if(look&&active) svg+=ring('aim',look,'What the camera faces · Drag to move it');
  return svg;
}

// ---------- in the sidebar
const roomAspectRow=()=>'<div class="aspects" role="group" aria-label="What to set for this room">'+
  ROOM_ASPECTS.map(([key,text])=>'<button id="ra-'+key+'" aria-pressed="'+(key===roomAspect)+'">'+text+'</button>').join('')+'</div>';
function roomAspectFields(o){
  const room=o.room, number=(id,text,value,[low,high],step,usual)=>'<label>'+text+'<input type="number"'+(['r-letters','r-camHeight'].includes(id)?' data-mm':'')+' id="'+id+'" min="'+low+'" max="'+high+'" step="'+step+'" placeholder="'+usual+'" value="'+(value??'')+'"></label>';
  const tick=(id,text,on)=>'<label class="check aspectLine"><input type="checkbox" id="'+id+'"'+(on?' checked':'')+'>'+text+'</label>', note=text=>'<p class="aspectNote">'+text+'</p>';
  if(roomAspect==='label'){
    const shown=!!drawnName(room), tall=room.label_height??ROOM_LETTERS;
    return tick('r-labelOn','Name on the drawing',shown)+(shown?
      '<label>Written as<input id="r-label" maxlength="60" placeholder="'+escapeText(String(room.name).toUpperCase())+'" value="'+escapeText(room.label||'')+'"></label>'+
      number('r-letters','Height of the letters',room.label_height,NOTE_SIZES,10,ROOM_LETTERS)+
      note('Letters '+tenth(tall/75)+' mm tall on the sheet. Drag the name on the plan to move it.')+
      (room.pin?'<button id="r-pinBack">Back to the middle of the room</button>':''):
      note('The drawing and the sales plan leave this room without a name.'));
  }
  if(roomAspect==='tour'){
    const stops=tourStops(), at=stops.indexOf(String(room.name)), count=stops.length+(at<0?1:0);
    const option=(v,text)=>'<option value="'+v+'"'+(v===at?' selected':'')+'>'+text+'</option>';
    return '<label>Stop in the tour<select id="r-stop">'+Array.from({length:count},(_,k)=>option(k,(k+1)+' of '+count)).join('')+option(-1,'Not a stop')+'</select></label>'+
      number('r-bright','Brightness',room.brightness,ROOM_BRIGHT,.05,1)+
      note('The tour goes: '+stops.map(escapeText).join(', ')+'.')+
      note('1 is the brightness of the other rooms. A room that comes out dark may need 1.3.')+
      (room.stand||room.look?'<button id="r-stopBack">Choose where it stops for me</button>':'');
  }
  const camera=room.camera||{}, own=!!(camera.at||camera.look);
  return tick('r-camOwn','Place the camera myself',own)+
    '<div class="row">'+number('r-camHeight','Camera height',camera.height,CAMERA_HEIGHTS,50,CAMERA_HEIGHT)+number('r-lens','Lens',camera.lens,CAMERA_LENSES,1,Math.round(lensFor(room)))+'</div>'+
    note(own?'The shaded part is what the lens takes in. A small lens number shows more of the room.':'The camera of the picture stands where it shows the most of the room.')+
    note('Heights are above the floor. Lenses are in mm as on a full-frame camera. An empty field is chosen for you.');
}
function roomAspectPanel(o){
  $('fields').innerHTML=roomAspectRow()+roomAspectFields(o);
  syncMeasure(o);
  wireRoomAspect(o);
}
function wireRoomAspect(o){
  const room=()=>plan.rooms[o.i], called=()=>String(room().name);
  const change=(fn,said)=>{const before=snapshot(), error=fn();if(!error) remember(before);refresh();error?sayWrong(error):sayDone(said());};
  const typed=id=>$(id).value.trim()===''?null:$(id).valueAsNumber, drop=key=>{const {[key]:gone,...rest}=room();plan.rooms[o.i]=rest;};
  for(const [key] of ROOM_ASPECTS) $('ra-'+key).onclick=()=>{roomAspect=key;refresh();$('hint').textContent=layerHint();};
  if(roomAspect==='shape') $('r-delete').onclick=()=>{
    const name=called(), finishes=(plan.wall_finishes||[]).filter(f=>String(f.room)===name).length;
    change(()=>removeRoom(o.i),()=>name+' is removed'+(finishes?' with '+finishes+' wall finish'+(finishes>1?'es':''):'')+' · What stands in it stays');
  };
  if(roomAspect==='label'){
    $('r-labelOn').onchange=()=>change(()=>{
      if($('r-labelOn').checked) drop('label');
      else plan.rooms[o.i]={...room(),label:''};
    },()=>drawnName(room())?'The drawing writes '+drawnName(room()):called()+' has no name on the drawing');
    if(!drawnName(room())) return;
    $('r-label').onchange=()=>{
      const text=$('r-label').value.trim().replace(/\s+/g,' ');
      if(text===(room().label||'')) return refresh();
      change(()=>{
        if(text) plan.rooms[o.i]={...room(),label:text};
        else drop('label');
      },()=>'The drawing writes '+drawnName(room()));
    };
    $('r-letters').onchange=()=>change(()=>setLetters(o.i,typed('r-letters')),()=>'Letters '+tenth((room().label_height??ROOM_LETTERS)/75)+' mm tall on the sheet');
    if(room().pin) $('r-pinBack').onclick=()=>change(()=>drop('pin'),()=>'The name is in the middle of '+called()+' again');
  }else if(roomAspect==='tour'){
    $('r-stop').onchange=()=>change(()=>setStop(o.i,+$('r-stop').value),()=>{
      const at=tourStops().indexOf(called());
      return at<0?'The tour passes '+called()+' by':called()+' is stop '+(at+1)+' of '+tourStops().length;
    });
    $('r-bright').onchange=()=>change(()=>setBrightness(o.i,typed('r-bright')),()=>room().brightness?called()+' is shown '+(room().brightness>1?'brighter':'darker')+' · Walk shows it':called()+' is as bright as the other rooms');
    if(room().stand||room().look) $('r-stopBack').onclick=()=>change(()=>{drop('stand');drop('look');},()=>'The tour stops in the middle of '+called()+', facing its far corner');
  }else if(roomAspect==='picture'){
    $('r-camOwn').onchange=()=>change(()=>ownCamera(o.i,$('r-camOwn').checked),()=>room().camera?.at?'The camera stands where the tour stops · Drag it and the point it faces':'The camera of '+called()+' is placed for you');
    $('r-camHeight').onchange=()=>change(()=>setCamera(o.i,'height',typed('r-camHeight')),()=>'The camera is '+(room().camera?.height??CAMERA_HEIGHT)+' mm above the floor');
    $('r-lens').onchange=()=>change(()=>setCamera(o.i,'lens',typed('r-lens')),()=>room().camera?.lens?'A '+room().camera.lens+' mm lens':'The lens is chosen for the room');
  }
}
// In Walk: what is on screen becomes the stop of the tour, the picture of the room or the start of the tour.
function setupRoomViews(){
  $('addRoom').onclick=()=>{
    const before=snapshot(), error=addRoom();
    if(!error) remember(before);
    refresh();
    if(error) sayWrong(error);else $('hint').textContent='Drag '+current().room.name+' into place, size it with the handles and give it its name';
  };
  $('viewFor').replaceChildren(new Option('Use this view…',''),new Option('As the tour’s stop in this room','stand'),new Option('For the picture of this room','camera'),new Option('As the start of the tour','start'));
  $('viewFor').onchange=e=>{
    const kind=e.target.value, before=snapshot(), error=kind?keepView(kind):'', name=view&&roomAtView(view.x,view.y)?.name;
    e.target.value='';
    if(!kind) return;
    if(!error) remember(before);
    refresh();
    error?sayWrong(error):sayDone((kind==='start'?'The tour starts here, facing this way':kind==='stand'?'The tour stops here in '+name+', facing this way':'The picture of '+name+' is taken from here'));
    canvas.focus({preventScroll:true});
  };
}
