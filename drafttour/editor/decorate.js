// A room at a time. The view borrows the existing cutaway and catalogue.
// Pins are suggestions only. No placeholder objects go into the plan.
let decorating=null;
const decorTypes={bed:'Beds',sofa:'Sofas',chair:'Chairs',coffee_table:'Tables',cabinet:'Cabinets',
  cupboard:'Wardrobes',bench:'Benches',shelf:'Shelves',plant:'Plants',kitchen:'Kitchen',basin:'Basins',fridge:'Fridges',box:'Other',decor:'Decor'};
function decorModels(type){
  return Object.keys(furnitureTypes).filter(name=>{
    const meta=DATA.catalog[name];
    return library[name]&&(!type||meta.type===type)&&!meta.hangs&&!meta.rests;
  });
}
function decorLabel(item){
  return typeof item.model==='string'?pieceLabel(item.model):title(item.type);
}
function decorItems(room){
  return records().filter(o=>o.key==='items'&&inRoom(room,[o.x+o.w/2,o.y+o.h/2])&&canSwap([o]));
}
// A larger bed keeps its head against the same wall. A table stays centred.
function decorFit(room,slot,name,blocks){
  const {at,face,type}=slot.item,[w,h,d]=planSize(name).map(Math.round);
  const [fx,fy]=unit[face],shift=['bed','sofa','cupboard','cabinet','kitchen','shelf'].includes(type)?
    (d-Math.round(planSize(slot.item.model)[2]))/2:0;
  const x=at[0]+fx*shift,y=at[1]+fy*shift,rx=(fx?d:w)/2,ry=(fy?d:w)/2;
  const box=[x-rx,y-ry,x+rx,y+ry],centre=[x,y];
  const within=ring=>insideRing(ring,centre)&&!crossesFootprint(ring,box);
  if(!within(M.outline)||!roomRings(room).some(within))return null;
  if([centre,...posedBox([0,0,0],box)].some(p=>h>ceilingOver(p)))return null;
  if(blocks.some(q=>Array.isArray(q[0])?insideRing(q,centre)||crossesFootprint(q,box):overlaps(box,q)))return null;
  return {box,item:{type:furnitureTypes[name],model:name,at:centre,face}};
}
function decorSuggestions(room,use){
  const groups=use==='Bathroom'?decorModels('basin').slice(0,2).map(name=>[[name,0,0,0,true]]):
    use==='General'?[[['leafy_plant',0,0,0,true]]]:furnishingGroups(use,room);
  const existing=decorItems(room);
  // Complete an existing group before proposing another bed, sofa or dining table.
  const blocks=furnishingBlocks(room);
  for(const o of existing){
    let group=groups.find(g=>g[0][0]===o.obj.model);
    if(!group&&use==='Bedroom'&&o.obj.type==='bed'){
      const side=(['left','right'].includes(o.obj.face)?o.h:o.w)/2+350;
      group=[[],['nightstand',-side,-650],['nightstand',side,-650]];
    }
    if(!group&&use==='Lounge'&&o.obj.type==='sofa')group=groups[0];
    if(!group||o.obj.angle)continue;
    const turn=faces.indexOf(o.obj.face||'down'),[fx,fy]=unit[faces[turn]],result=[];
    for(const [model,u,v,r=0] of group.slice(1)){
      const at=[o.x+o.w/2+fy*u+fx*v,o.y+o.h/2-fx*u+fy*v].map(Math.round);
      const piece=decorFit(room,{item:{model,type:furnitureTypes[model],at,face:faces[(turn+r)%4]}},model,blocks);
      if(piece)result.push(piece);
    }
    return result.length?[result]:[];
  }
  const sets=furnishingOptions(room,use,groups);
  if(sets.length||!groups.some(g=>g.length>1))return sets;
  return furnishingOptions(room,use,groups.map(g=>[g[0]]));
}
function decorCamera(aspect){
  const [x,y,b,d]=decorating.bounds,wide=(b-x)/1000,deep=(d-y)/1000;
  const c=Math.abs(Math.cos(angle)),s=Math.abs(Math.sin(angle));
  const r=.59*Math.max((wide*c+deep*s)/aspect,(deep*c+wide*s)*.84+1.1)/zoom;
  const eye=new THREE.OrthographicCamera(-r*aspect,r*aspect,r,-r,.01,span/100);
  const dist=span/500,[i,j]=viewCentre().map(v=>v/1000);
  eye.position.set(i+dist*Math.sin(angle),dist*1.5+.5,j+dist*Math.cos(angle));
  eye.lookAt(i,.5,j);
  return eye;
}
// Pins that would cover each other move a little aside, so that each piece keeps its button.
const decorAside=[[0,0],...[12,24,36,48].flatMap(r=>[0,1,2,3,4,5,6,7].map(k=>[r*Math.cos(k*Math.PI/4),r*Math.sin(k*Math.PI/4)]))];
function decorProject(camera){
  camera.updateMatrixWorld();
  const w=canvas.clientWidth,h=canvas.clientHeight,occupied=[];
  for(const {button,at,z} of decorating.pins){
    const p=new THREE.Vector3(at[0]/1000,z/1000,at[1]/1000).project(camera);
    const spots=decorAside.map(([u,v])=>[Math.max(23,Math.min(w-23,(1+p.x)*w/2+u)),Math.max(23,Math.min(h-23,(1-p.y)*h/2+v))]);
    const free=spots.find(([x,y])=>occupied.every(([u,v])=>Math.hypot(u-x,v-y)>=43)),[x,y]=free||spots[0];
    button.hidden=Math.max(Math.abs(p.x),Math.abs(p.y))>1||!free;
    if(!button.hidden)occupied.push([x,y]);
    button.style.left=x+'px';
    button.style.top=y+'px';
  }
}
function decorPin(at,z,label,action,kind){
  const button=document.createElement('button');
  button.className='decorPin '+kind;
  button.textContent=kind==='add'?'＋':'⇄';
  button.title=label;
  if(kind==='add')button.setAttribute('data-label',label.slice(4));
  button.setAttribute('aria-label',label);
  button.onclick=action;
  $('decorPins').append(button);
  decorating.pins.push({at,z,button});
}
function decorPins(){
  const state=decorating;
  state.pins=[];
  $('decorPins').replaceChildren();
  for(const slot of state.layouts[state.index]||[]){
    decorPin(slot.item.at,320,'Add '+decorLabel(slot.item),()=>decorChoose(slot),'add');
  }
  const items=decorItems(state.room);
  $('decorExisting').replaceChildren(new Option('Swap furniture…',''),...items.map(o=>new Option(o.name,o.id)));
  $('decorExisting').disabled=!items.length;
  for(const o of items){
    const id=o.id;
    decorPin([o.x+o.w/2,o.y+o.h/2],thingBox(o)?.z1||400,'Swap '+o.name,()=>decorSwap(id),'replace');
  }
  $('decorStyle').disabled=!!swap;
  $('decorNext').disabled=!!swap||state.layouts.length<2;
  $('decorUndo').disabled=!past.length||state.prior.has(past.at(-1));
  decorProject(decorCamera(canvas.clientWidth/(canvas.clientHeight||1)||1));
}
function decorFilter(){
  const state=decorating,query=$('decorSearch').value.trim().toLowerCase();
  let count=0;
  for(const tile of $('catalogList').children){
    const card=tile.children[0],name=card.dataset.model;
    tile.hidden=!state.models.has(name)||!card.dataset.search.includes(query)||($('decorStars').checked&&!favourites.has(name));
    if(!tile.hidden)count++;
    tile.style.order=swap?String(swap.rank[name]??9999):name===state.slot?.item.model?'-1':'';
  }
  $('decorEmpty').hidden=!!count;
  $('catalogList').scrollLeft=0;$('decorTray').scrollTop=0;   // a row under the room, or a column beside it
}
function decorChoose(slot=null){
  if(swap)endSwap();
  const state=decorating;
  state.slot=slot;
  const type=slot?.item.type||$('decorType').value;
  $('decorType').value=type;
  $('decorStyle').disabled=false;
  $('decorNext').disabled=state.layouts.length<2;
  $('decorSearch').value='';
  $('decorRevert').hidden=$('decorKeep').hidden=true;
  $('decorExisting').value='';
  const blocks=furnishingBlocks(state.room);
  state.models=new Set(decorModels(type).filter(name=>!slot||decorFit(state.room,slot,name,blocks)));
  $('decorNote').textContent=slot?'Add '+decorLabel(slot.item)+' · Tap a model to place it here':'Tap a model for automatic placement or tap furniture to swap it.';
  for(const pin of state.pins)pin.button.setAttribute('aria-pressed',String(pin.at===slot?.item.at));
  decorFilter();
}
function decorRefresh(){
  const state=decorating;
  state.layouts=decorSuggestions(state.room,$('decorUse').value);
  state.index=0;
  decorPins();
  const first=state.layouts[0]?.[0];
  if(!first)$('decorType').value='';
  decorChoose(first);
}
function decorSwap(id){
  const o=decorItems(decorating.room).find(q=>q.id===id);
  if(!o)return;
  if(swap?.ids[0]===id)return;
  if(swap)endSwap();
  pick([id],id);
  startSwap();
  if(!swap)return;
  decorating.slot=null;
  decorating.models=new Set(Object.keys(furnitureTypes).filter(name=>library[name]&&
    (furnitureTypes[name]===o.obj.type||SWAP_GROUPS[o.obj.type]===furnitureGroup(name))&&
    !!DATA.catalog[name].hangs===!!DATA.catalog[o.obj.model]?.hangs&&
    !!DATA.catalog[name].rests===!!DATA.catalog[o.obj.model]?.rests));
  $('decorType').value=SWAP_GROUPS[o.obj.type]?'coffee_table':o.obj.type;
  $('decorStyle').disabled=true;
  $('decorNext').disabled=true;
  $('decorSearch').value='';
  $('decorExisting').value=id;
  $('decorRevert').hidden=$('decorKeep').hidden=false;
  $('decorNote').textContent='Swap '+o.name+' · Try several, then keep your favourite.';
  for(const pin of decorating.pins)pin.button.setAttribute('aria-pressed','false');
  decorFilter();
  swapCards();
}
function decorSelect(name,card){
  const state=decorating;
  if(!state||!state.models.has(name)||isHeld('items'))return;
  if(swap){
    swapTo(name,card);
    decorPins();
    $('decorExisting').value=selected;
    $('decorNote').textContent=$('swapNote').textContent;
    return;
  }
  const {room,slot}=state;
  const spot=slot||furnishingOptions(room,furnitureTypes[name]==='coffee_table'?'Dining':'',[[[name,0,0,0,true]]],1)[0]?.[0];
  const choice=spot&&decorFit(room,spot,name,furnishingBlocks(room));
  if(!choice||(slot&&!furnishingRoutes()([choice]))){
    $('decorNote').textContent='No clear spot with a walking route. Try a smaller model or another layout.';
    return;
  }
  edit(()=>{
    const items=plan.items??=[];
    selected='items-'+items.length;
    items.push(choice.item);
  });
  recentPieces=[name,...recentPieces.filter(n=>n!==name)].slice(0,20);
  saveShelf('recent',recentPieces);
  decorRefresh();
  $('decorNote').textContent=pieceLabel(name)+' added. Tap ⇄ to swap it or ＋ to add another piece.';
}
function decorRoom(refit=true){
  if(swap)endSwap();
  const state=decorating;
  const room=state.room=plan.rooms[Number($('decorRoom').value)];
  state.bounds=bounds(roomRings(room).flat());
  if(refit){
    zoom=1;viewShift=[0,0];
    $('decorUse').value=WET_ROOMS.test(room.name)?'Bathroom':inferUse(room.name)||'General';
  }
  pick([]);
  decorRefresh();
  paint();
}
function enterDecorate(){
  if(decorating||drag||orbit)return;
  if(!plan.rooms.length||isHeld('items')){
    sayWrong(!plan.rooms.length?'Draw a room or use Find rooms first.':'Show and unlock Furniture before decorating.');
    return;
  }
  if(insideEdit)insideMode(false,true);
  const roomIndex=current()?.room?current().i:0;
  if(libraryOpen)showFurniture(false);
  if(lightingOpen)showLighting(false);
  if(materialsOpen)showMaterials(false);
  if(checkOpen) showLayoutCheck(false);
  if(guidesOpen) showGuidelines(false);
  if(!$('catalogList').children.length)buildCatalog();
  const state={zoom,angle,fromOutside,preview:modelView(),walk:walking,wall:wallView,
    prior:new Set(past),pins:[],layouts:[],models:new Set()};
  $('decorRoom').replaceChildren(...plan.rooms.map((room,i)=>new Option(room.name,i)));
  $('decorRoom').value=String(roomIndex);
  $('decorUse').replaceChildren(...['General',...Object.keys(roomUses),'Bathroom'].map(use=>new Option(use,use)));
  $('decorType').replaceChildren(new Option('All furniture',''),...Object.entries(decorTypes).filter(([type])=>decorModels(type).length).map(([type,text])=>new Option(text,type)));
  $('decorStars').checked=false;
  $('decorScene').prepend(canvas);
  $('decorTray').append($('catalogList'));
  $('decorDialog').showModal();
  decorating=state;
  fromOutside=false;
  angle=-.32;
  state.bounds=bounds(roomRings(plan.rooms[roomIndex]).flat());
  pick([]);
  mode(true);
  if(!decorating)return;
  decorRoom();
  if(typeof ResizeObserver!=='undefined'){
    state.resize=new ResizeObserver(()=>{if(decorating===state)paint();});
    state.resize.observe($('decorScene'));
  }
}
function leaveDecorate(){
  const state=decorating;
  if(!state)return;
  if(swap)endSwap();
  if(insideEdit)insideMode(false,true);
  state.resize?.disconnect();
  decorating=null;
  orbit=null;
  $('modelInk').before(canvas);
  $('catalogEmpty').before($('catalogList'));
  $('decorDialog').close();
  filterFurniture();
  ({angle,zoom,fromOutside}=state);
  mode(state.preview,state.walk,state.wall);
  $('decorate').focus();
}
function setupDecorate(){
  $('decorate').onclick=enterDecorate;
  $('decorStyle').onclick=openRoomStyling;
  $('decorDone').onclick=leaveDecorate;
  $('decorDialog').oncancel=e=>{
    e.preventDefault();
    if(insideEdit)insideMode(false);
    else if(swap)$('decorRevert').click();
    else leaveDecorate();
  };
  $('decorDialog').onkeydown=e=>{
    e.stopPropagation();
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&e.target!==$('decorSearch')){
      e.preventDefault();$('decorUndo').click();
    }
  };
  $('decorRoom').onchange=()=>{if(insideEdit)insideMode(false);decorRoom();};
  $('decorUse').onchange=()=>{if(insideEdit)insideMode(false);decorRoom(false);};
  $('decorExisting').onchange=()=>{if($('decorExisting').value)decorSwap($('decorExisting').value);else decorRoom(false);};
  $('decorType').onchange=()=>decorChoose();
  $('decorSearch').oninput=$('decorStars').onchange=decorFilter;
  $('decorKeep').onclick=()=>decorRoom(false);
  $('decorRevert').onclick=()=>{
    if(!swap)return;
    swapUndo();swapRefresh();decorRoom(false);
  };
  $('decorUndo').onclick=()=>{
    if(!past.length||decorating.prior.has(past.at(-1)))return;
    if(swap)endSwap();
    restore(past,future);
    decorRoom(false);
  };
  $('decorNext').onclick=()=>{
    const state=decorating;
    state.index=(state.index+1)%state.layouts.length;
    decorPins();
    decorChoose(state.layouts[state.index][0]);
  };
  $('decorFit').onclick=()=>{zoom=1;viewShift=[0,0];angle=-.32;paint();};
  $('decorScene').onwheel=wheelZoom;
}
