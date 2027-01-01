// The menu of a right-click on the plan and in the 3D views (viewmenu.js), for what is under the pointer: the commands that also have keys, and the settings of a
// room, a wall, a door, a window or a lamp that are otherwise in a panel or on another layer.
const APPLE=/Mac|iPhone|iPad/.test(globalThis.navigator?.platform||'');
let menuAt=null, menuPress=null;                           // where on the plan, and the press itself
function closePlanMenu(focus=true){
  if($('planMenu').hidden) return;
  $('planMenu').hidden=true;
  if(decorating) focus=false;
  document.removeEventListener('pointerdown',menuAway,true);
  if(focus) $('stage').focus({preventScroll:true});
}
function menuAway(e){if(!$('planMenu').contains(e.target)) closePlanMenu(false);}

// ---------- what the commands do
function showField(id){                                    // a field of the panel at the side, ready to be used
  if(materialsOpen) showMaterials(false);
  foldDock(false);                                         // the fields of what is selected are in the inspector
  $(id)?.scrollIntoView({block:'center'});
  $(id)?.focus({preventScroll:true});
}
function roomField(i,id){                                  // of a room, on the layer for rooms
  if(layer!=='rooms') chooseLayer('rooms');
  roomAspect='shape';
  if(!selected.startsWith('room-'+i+'-')) selected='room-'+i+'-0';
  refresh();showField(id);
}
function roomSkirting(name){
  showMaterials(true);
  skirtingRoom=name;syncSkirting();
  $('skirting').open=true;
  $('skirting').scrollIntoView({block:'nearest'});
  $('skirtingStyle').focus({preventScroll:true});
}
function walkFrom([x,y]){
  mode(false,true);
  positionView({x,y});
}
function addInWall(kind,at){
  const fit=directFit(kind,at,directSizes[kind]), key=directList(kind), hold=holdOf(key);
  if(!fit) return;
  lockedKinds[hold]=hiddenKinds[hold]=false;               // what is added has to show
  edit(()=>{const list=plan[key]??=[];picked=[];selected=key+'-'+list.length;list.push(fit.obj);});
  sayDone(DIRECT[kind].name+' added · Drag it along the wall, or set its width in the panel');
}
// The side of a wall that is nearest to a place, as the wall view wants it
function sideAt(at){
  let best=null;
  for(const room of plan.rooms) drawnSides(room).forEach((s,side)=>{
    const [u,,v]=wallReach(s,[at]), gap=Math.abs(v)+Math.max(0,-u,u-s.long);
    if(!best||gap<best.gap) best={gap,room:String(room.name),side,pan:[0,0]};
  });
  return best&&best.gap<600?best:null;
}
function finishAt(at,press){                               // the finish that is on the wall there, or a new one
  let best=null;
  for(const {i,lines=[]} of wallFinishRuns()) for(const [a,b] of lines){
    const {l,along,off}=beside(at,a,b), gap=Math.hypot(off,Math.max(0,-along,along-l));
    if(gap<250&&(!best||gap<best.gap)) best={i,gap};
  }
  chooseLayer('wallfinish');
  if(best){selected='wf-'+best.i;refresh();return;}
  wallFinishTool={type:'wall'};wallFinishPick(press);
  refresh();
}
function duplicateService(o){
  const [x,y]=o.coords, d=[x+300<=X?300:-300,y+300<=Y?300:-300];
  edit(()=>{
    const list=serviceList(o.key), {id,...rest}=structuredClone(list[o.i]);
    selected=o.key+'-'+list.length;
    list.push({...rest,[o.field]:o.coords.map((v,i)=>v+d[i%2])});
  });
  sayDone('Duplicated · Drag the copy into place');
}
function addLamp(type,at){
  const step=+$('snap').value||1;
  edit(()=>{const list=serviceList('fittings');selected='fittings-'+list.length;list.push({type,at:at.map(v=>Math.round(v/step)*step)});});
}

// ---------- the rows: [what, text, key, off, act]. Without act it is a button of the page or one of the commands below. null: a line
function roomRows(at){
  const i=plan.rooms.findIndex(r=>inRoom(r,at)), room=plan.rooms[i];
  if(!room) return null;
  const outdoors=balconyOf(room)||openToSky(room);
  return {name:String(room.name),rows:[['roomName','Rename…','',false,()=>roomField(i,'r-name')],['roomFloor','Floor finish…','',false,()=>showMaterials(true,String(room.name))],
    ...(outdoors?[]:[['roomSkirting','Skirting…','',false,()=>roomSkirting(String(room.name))],['roomCeiling','Ceiling…','',false,()=>roomField(i,'c-kind')]]),
    ['walkHere','Walk from here','',false,()=>walkFrom(at)]]};
}
// Where the colours and materials of what is chosen are set: its fields in the panel, or the dialog of a cabinet. No row where there are none
function lookRow(){
  const text='Colour and material…', field=$('pieceColours')?.querySelector('input,select')?.id||['doorGlass','o-made','winFrame','wl-metal','tintKind'].find(id=>$(id));
  if(field) return [['look',text,'',false,()=>showField(field)]];
  if($('winDesign')) return [['look',text,'',false,()=>{showField('winDesign');sayDone('Choose My own design to set the colour of the frame and the glass');}]];
  const dialog=['cabEdit','pfEdit'].find(id=>$(id));
  return dialog?[[dialog,text,'']]:[];
}
function objectRows(cmd){
  const n=chosen().length, one=n===1?current():null, at=menuAt, press=menuPress, paste=copied?[['paste','Paste here',cmd('V')]]:[];
  const keep=[['duplicate','Duplicate',cmd('D')],['copy','Copy',cmd('C')],['cut','Cut',cmd('X')],...paste], gone=['remove','Delete'+(n>1?' '+countOf(n):''),'Del'];
  const turn=$('rotate')?[['rotate','Rotate','R']]:[], mirror=[['mirrorAcross','Mirror left to right','⇧H'],['mirrorDown','Mirror top to bottom','⇧V']];
  const front=()=>{const side=sideAt(at);return ['front','See from the front','',!side,()=>showWall(side)];};
  if(one?.key==='walls') return [['doorHere','Add a door here','',!directFit('door',at,directSizes.door),()=>addInWall('door',at)],['windowHere','Add a window here','',!directFit('window',at,directSizes.window),()=>addInWall('window',at)],
    ['wallFinish','Wall finish…','',false,()=>finishAt(at,press)],front(),null,...keep,gone];
  if(one?.key==='doors') return [...($('side')?[['side','Open to the other side','']]:[]),...($('end')?[['end','Hinge at the other end','']]:[]),...($('opens')?[['doorType','How it opens…','',false,()=>showField('opens')]]:[]),...lookRow(),front(),null,...keep,...turn,gone];
  if(one?.key==='windows') return [...lookRow(),front(),null,...keep,...mirror,gone];
  return [...keep,...turn,...lookRow(),...($('swapPiece')?[['swapPiece','Swap for another…','']]:[]),...mirror,gone];
}
function serviceRows(o){
  const what=serviceTypes[o.obj.type][0].toLowerCase();
  return [...($('lightFile')?[['lightPattern','Light pattern…','',false,()=>showField('lightFile')]]:[]),...($('lampSwitch')?[['lampSwitch','Which switch…','',false,()=>showField('lampSwitch')]]:[]),
    ...($('svcTurn')?[['svcTurn','Rotate','']]:[]),['serviceCopy','Duplicate','',false,()=>duplicateService(o)],['remove','Delete '+what,'']];
}
function menuRows(cmd){                                    // {name, rows} for what is under the pointer
  const fit=['fit','Fit plan','F'], room=roomRows(menuAt), at=menuAt;
  if(layer==='services'){
    const o=current();
    return o?{name:serviceTypes[o.obj.type][0],rows:serviceRows(o)}:{rows:[['downlightHere','Add a downlight here','',!room,()=>addLamp('downlight',at)],['pendantHere','Add a pendant here','',!room,()=>addLamp('pendant',at)],null,fit]};
  }
  if(layer==='rooms') return room?{name:room.name,rows:[...room.rows,null,['r-delete','Delete room','']]}:{rows:[['addRoom','Add a room',''],['findRooms','Find rooms…','',$('findRooms').disabled],null,fit]};
  if(chosen().length) return {rows:objectRows(cmd)};
  const all=models.length>1?'Mirror all floors':'Mirror the floor';
  return {name:room?.name,rows:[...(room?[...room.rows,null]:[]),['paste','Paste here',cmd('V'),!copied],['all','Select all',cmd('A'),!records().some(o=>!isHeld(o.key))],['floorAcross',all+' left to right',''],['floorDown',all+' top to bottom',''],fit]};
}
const planMenuOpens=()=>['objects','rooms','services'].includes(layer)&&!(ruler||tracing||placing||piece||libraryOpen||floorsOpen);
function planMenu(e){
  if(directTool){ // while drawing, a right-click ends the wall, as Enter does
    e.preventDefault();
    if(directTool.kind==='wall'&&directTool.points.length>1) finishWalls();
    else if(directTool.points.length){directTool.points=[];directTool.hover=null;directPaint();}
    return;
  }
  if(!planMenuOpens()||drag) return;
  e.preventDefault();
  if(serviceTool||linking) return $('serviceStop').click(); // and it puts down what was being added
  const id=e.target.closest('[data-id]')?.dataset.id||'', p=point(e);
  menuAt=[p.x,p.y];menuPress={clientX:e.clientX,clientY:e.clientY};
  if(layer==='rooms'){
    const i=plan.rooms.findIndex(r=>inRoom(r,menuAt));     // the part under the pointer
    selected=i<0?'':(sections().find(s=>s.i===i&&(s.shape||inBox(s.box,menuAt)))||{id:'room-'+i+'-0'}).id;
    roomAspect='shape';
  }else if(!id||!group().some(o=>o.id===id)){picked=[];selected=id;} // what is under the pointer, unless it is one of the group
  refresh();
  openMenu(e,menuRows(menuKey));
}
const menuKey=k=>(APPLE?'⌘':'Ctrl+')+k;
// The rows at the pointer. In Decorate the menu is part of its window, which covers everything else
function openMenu(e,{name,rows}){
  const menu=$('planMenu');
  (decorating?$('decorDialog'):document.body).append(menu);
  menu.innerHTML=(name?'<strong>'+escapeText(name)+'</strong>':'')+rows.map(row=>{
    if(!row) return '<hr>';
    const [what,text,key,off]=row;
    return '<button role="menuitem" data-do="'+what+'"'+(off?' disabled':'')+'><span>'+text+'</span><kbd>'+key+'</kbd></button>';
  }).join('');
  menu.hidden=false;
  const {width,height}=menu.getBoundingClientRect();
  menu.style.left=Math.max(4,Math.min(e.clientX,innerWidth-width-4))+'px';
  menu.style.top=Math.max(4,Math.min(e.clientY,innerHeight-height-4))+'px';
  const items=()=>[...menu.querySelectorAll('button:not(:disabled)')];
  for(const button of items()) button.onclick=()=>{
    const what=button.dataset.do, act=rows.find(row=>row?.[0]===what)[4];
    closePlanMenu();
    if(act) act();
    else if(what==='duplicate') duplicateChosen();
    else if(what==='copy') copyChosen();
    else if(what==='cut'){if(copyChosen()) $('remove')?.click();}
    else if(what==='paste'){pointerAt=menuAt;pasteCopied();}
    else if(what==='all') allOnFloor();
    else if(what==='floorAcross'||what==='floorDown') mirrorFloor(what==='floorDown'?1:0);
    else $(what)?.click(); // rotate, remove, fit and the like are the buttons of the page
  };
  menu.onkeydown=k=>{
    k.stopPropagation();
    const list=items(), at=list.indexOf(document.activeElement), step={ArrowDown:1,ArrowUp:-1}[k.key];
    if(k.key==='Escape'||k.key==='Tab'){k.preventDefault();closePlanMenu();}
    else if(step){k.preventDefault();list[(at+step+list.length)%list.length]?.focus();}
    else if(k.key==='Home'||k.key==='End'){k.preventDefault();list.at(k.key==='Home'?0:-1)?.focus();}
  };
  menu.oncontextmenu=k=>k.preventDefault();
  document.addEventListener('pointerdown',menuAway,true);
  items()[0]?.focus();
}
