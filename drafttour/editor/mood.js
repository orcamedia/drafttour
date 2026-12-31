// Mood boards are portable documents. Never attach their pictures or private
// project data to the plan, the client packet or a generated walkthrough.
const moodLimit=24;
function moodPalette(theme){
  const {finishes,palette}=theme;
  return [['Walls',finishes.wall.color],['Floor',finishes.floor.color],['Wood',palette.oak],['Fabric',palette.fabric]]
    .map(([label,color])=>({label:TALK.sense(label,'surface'),color}));
}
function moodRoom(room){
  const paint=plan.wall_finishes?.findLast(f=>f.room===room.name&&!f.line&&!f.from&&!f.to);
  const base=collectionTheme('birch');
  const items=records().filter(o=>o.key==='items'&&inRoom(room,[o.x+o.w/2,o.y+o.h/2]));
  const part=key=>items.find(o=>o.obj.colors?.[key])?.obj.colors[key]||all.palette?.[key]||M.palette?.[key]||base.palette[key];
  return moodPalette({finishes:{wall:paint?.color?paint:plan.finishes?.wall||base.finishes.wall,
    floor:floorFinish(room)||plan.finishes?.floor||base.finishes.floor},palette:{oak:part('oak'),fabric:part('fabric')}});
}
const moodHex=value=>typeof value==='string'&&/^#[0-9a-f]{6}$/i.test(value);
function moodValidate(board){
  const text=(v,n)=>typeof v==='string'&&v.length<=n;
  const error=()=>{throw Error('Choose a valid DraftTour mood board.');};
  if(!board||!text(board.title,90)||!text(board.note,600)||!Array.isArray(board.tiles)||board.tiles.length>moodLimit)error();
  let size=0;
  const tiles=board.tiles.map(tile=>{
    if(!tile||!text(tile.label,100))error();
    const {label,color,image}=tile;
    if(moodHex(color))return {label,color};
    if(!text(image,4000000)||!/^data:image\/(png|webp|jpeg);base64,[a-z0-9+/]+=*$/i.test(image))error();
    size+=image.length;
    return {label,image,cover:!!tile.cover};
  });
  if(size>20000000)throw Error('This board is full. Remove a picture or use smaller photos.');
  return {title:board.title,note:board.note,tiles};
}
function moodTile(tile,index){
  const picture=tile.color?'<div style="background:'+tile.color+'"></div>':
    '<img data-mood="'+index+'" src="'+tile.image+'" alt="" class="'+(tile.cover?'photo':'piece')+'">';
  return '<figure>'+picture+'<figcaption translate="no" dir="auto">'+escapeText(tile.label)+(tile.color?'<small>'+tile.color.toUpperCase()+'</small>':'')+'</figcaption></figure>';
}
function moodPage(value){
  const board=moodValidate(value),title=escapeText(board.title||TALK.say('Mood board'));
  const data=JSON.stringify(board,(key,v)=>key==='image'?true:v).replaceAll('<','\\u003c');
  return `<!doctype html><html lang="${escapeText(TALK.now())}" dir="${TALK.right()?'rtl':'ltr'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>${title}</title><style>
*{box-sizing:border-box}body{max-width:1100px;margin:auto;padding:5vw 4vw;color:#233830;background:#faf8f3;font:16px/1.5 system-ui;overflow-wrap:anywhere}
header{border-top:2px solid;padding:14px 0 28px}h1{font:normal clamp(32px,6vw,72px)/1.06 Georgia,serif;margin:12px 0;letter-spacing:-.035em}
p{max-width:65ch;white-space:pre-wrap;margin:0}small{display:block;font-size:11px;letter-spacing:.13em;color:#5b6458}
main{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px 12px;grid-auto-flow:row}
figure{margin:0;break-inside:avoid}figure:has(.photo){grid-column:span 2}
img,figure div{display:block;width:100%;aspect-ratio:4/3;background:#efede7;object-fit:contain}
.photo{object-fit:cover;aspect-ratio:8/3}figcaption{font-size:14px;padding-top:7px}
@media(max-width:620px){main{grid-template-columns:repeat(2,minmax(0,1fr))}.photo{aspect-ratio:3/2}}
@media print{body{padding:0;print-color-adjust:exact;-webkit-print-color-adjust:exact}main{grid-template-columns:repeat(4,minmax(0,1fr))}}
</style><header><small>${escapeText(TALK.say('Design'))} / ${escapeText(TALK.say('Mood board'))}</small><h1 dir="auto">${title}</h1><p dir="auto">${escapeText(board.note)}</p></header>
<main>${board.tiles.map(moodTile).join('')}</main>
<script type="application/json" id="drafttour-mood-v1">${data}<\/script></html>`;
}
function moodRead(html){
  // Read only the data block and raster image strings. Never load an imported document.
  const data=html.match(/<script type="application\/json" id="drafttour-mood-v1">([^<]+)<\/script>/);
  if(!data)throw Error('Open an HTML file saved by Mood boards.');
  const board=JSON.parse(data[1]);
  const images=new Map([...html.matchAll(/<img data-mood="(\d+)" src="([^"]+)"/g)].map(m=>[+m[1],m[2]]));
  board.tiles.forEach((tile,i)=>{if(tile.image===true)tile.image=images.get(i);});
  return moodValidate(board);
}
function setupMood(){
  const dialog=$('moodDialog'),list=$('moodList'),grid=$('moodGrid'),status=$('moodStatus');
  const boards=[];
  let active,selected=-1,busy=false,materials=[],renderer;
  const choice=(id,options)=>$(id).replaceChildren(...options.map(([name,value])=>new Option(name,value)));
  function menus(){
    list.replaceChildren(...boards.map((b,i)=>Object.assign(new Option(b.title||TALK.say('Untitled'),i),{translate:false,dir:'auto'})));
    list.value=String(boards.indexOf(active));
  }
  function select(index){
    selected=index;
    const tile=active.tiles[index];
    $('moodEdit').hidden=!tile;
    if(tile){
      $('moodCaption').value=tile.label;
      $('moodTint').hidden=!tile.color;
      $('moodExtract').hidden=!tile.cover;
      if(tile.color)$('moodTint').value=tile.color;
      $('moodPrev').disabled=index===0;
      $('moodNext').disabled=index===active.tiles.length-1;
    }
    for(const [i,button] of Array.from(grid.children).entries())button.setAttribute('aria-pressed',String(i===index));
  }
  function draw(index=0){
    $('moodTitle').value=active.title;
    $('moodNote').value=active.note;
    grid.innerHTML=active.tiles.map((tile,i)=>'<button type="button" data-card="'+i+'" draggable="true">'+moodTile(tile,i)+'</button>').join('');
    $('moodEmpty').hidden=!!active.tiles.length;
    $('moodSave').disabled=!active.tiles.length;
    select(Math.min(index,active.tiles.length-1));
    menus();
  }
  function open(board){
    active=board;
    status.textContent='';
    draw();
  }
  function create(board){
    const next=moodValidate(board);
    boards.push(next);
    open(next);
  }
  function add(tiles){
    if(active.tiles.length+tiles.length>moodLimit)throw Error('Use up to 24 samples per board.');
    const next=moodValidate({...active,tiles:active.tiles.concat(tiles)});
    const first=active.tiles.length;
    active.tiles=next.tiles;
    draw(first);
    grid.children[first]?.scrollIntoView?.({block:'nearest'});
  }
  function move(from,to){
    const tiles=active.tiles;
    if(!tiles[from]||!tiles[to]||from===to)return;
    tiles.splice(to,0,tiles.splice(from,1)[0]);
    draw(to);
    grid.children[to]?.focus();
  }
  async function run(fn){
    if(busy)return;
    busy=true;status.textContent='Preparing…';$('moodControls').disabled=true;
    try{await fn();status.textContent='';}
    catch(e){status.textContent=e.message;}
    finally{busy=false;$('moodControls').disabled=false;}
  }
  function sources(){
    materials=['project','saved','catalog'].flatMap(group=>materialEntries(group).map(entry=>({...entry,group})));
    choice('moodFinish',materials.map(({group,name},i)=>[title(group)+' · '+name,i]));
    const used=new Set((plan.items||[]).map(o=>o.model));
    const rank=k=>used.has(k)?0:favourites.has(k)?1:2;
    const names=Object.keys(furnitureTypes).filter(k=>library[k]?.prims?.length)
      .sort((a,b)=>rank(a)-rank(b)||pieceLabel(a).localeCompare(pieceLabel(b)));
    choice('moodModel',names.map(k=>[(rank(k)===0?'In plan · ':rank(k)===1?'★ ':'')+pieceLabel(k),k]));
    $('moodAddModel').disabled=!names.length;
  }
  function show(seed){
    if(dragging()||dialog.open)return;
    if(walking)stopSteps();
    if(seed)create(seed);
    else if(!active)create({title:TALK.say('Board 1'),note:'',tiles:[]});
    else open(active);
    choice('moodSource',[...plan.rooms.map((r,i)=>['Room · '+r.name,'room-'+i]),...Object.keys(roomCollections).map(k=>[collectionTitle(k),k])]);
    sources();
    loadMaterials().then(()=>{if(dialog.open&&$('moodFinish')!==document.activeElement)sources();});
    dialog.showModal();
  }
  $('openMood').onclick=()=>show();
  $('moodFromStyle').onclick=()=>show($('moodFromStyle').seed);
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.oncancel=e=>{if(busy)e.preventDefault();};
  dialog.onclose=()=>{renderer?.dispose();renderer=null;};
  $('moodDone').onclick=()=>dialog.close();
  list.onchange=()=>open(boards[+list.value]);
  $('moodNew').onclick=()=>create({title:TALK.say('Board '+(boards.length+1)),note:'',tiles:[]});
  $('moodTitle').oninput=e=>{active.title=e.target.value;menus();};
  $('moodNote').oninput=e=>active.note=e.target.value;
  $('moodCaption').oninput=e=>{
    const tile=active.tiles[selected];
    tile.label=e.target.value;
    grid.children[selected].innerHTML=moodTile(tile,selected);
  };
  $('moodTint').oninput=e=>{
    const tile=active.tiles[selected];
    tile.color=e.target.value;
    grid.children[selected].innerHTML=moodTile(tile,selected);
  };
  $('moodExtract').onclick=()=>run(async()=>{
    const photo=new Image();
    photo.src=active.tiles[selected].image;
    await photo.decode();
    const sample=document.createElement('canvas');
    sample.width=sample.height=72;
    const g=sample.getContext('2d');
    g.drawImage(photo,0,0,72,72);
    const colors=photoPalette(g.getImageData(0,0,72,72).data,72,72,Object.keys(roomCollections));
    add(photoRoles.map(role=>({label:TALK.say(title(role)),color:colors[role]})));
  });
  $('moodPrev').onclick=()=>move(selected,selected-1);
  $('moodNext').onclick=()=>move(selected,selected+1);
  $('moodDelete').onclick=()=>{active.tiles.splice(selected,1);draw(selected);};
  const index=e=>Number(e.target.closest('[data-card]')?.dataset.card);
  grid.onclick=e=>{if(active.tiles[index(e)])select(index(e));};
  let dragged;
  grid.ondragstart=e=>{dragged=index(e);e.dataTransfer.setData('text/plain',String(dragged));};
  grid.ondragend=()=>{dragged=null;};
  grid.ondragover=e=>e.preventDefault();
  grid.ondrop=e=>{
    e.preventDefault();
    if(e.dataTransfer.files.length)photos([...e.dataTransfer.files]);
    else if(dragged!=null)move(dragged,index(e));
  };
  $('moodAddPalette').onclick=()=>run(()=>{
    const key=$('moodSource').value;
    add(key.startsWith('room-')?moodRoom(plan.rooms[+key.slice(5)]):moodPalette(collectionTheme(key)));
  });
  $('moodAddColor').onclick=()=>run(()=>add([{label:TALK.say('Accent'),color:$('moodColor').value}]));
  $('moodAddFinish').onclick=()=>run(async()=>{
    const {name,s}=materials[+$('moodFinish').value];
    const sample=document.createElement('canvas');
    await drawFinishSample(sample,s);
    add([{label:name,image:sample.toDataURL('image/png')}]);
  });
  $('moodAddModel').onclick=()=>run(async()=>{
    const name=$('moodModel').value;
    renderer??=(await createRenderer(document.createElement('canvas'))).renderer;
    renderer.setSize(560,420);
    add([{label:TALK.say(pieceLabel(name)),image:await catalogThumbnail(renderer,name)}]);
  });
  const photos=files=>run(async()=>{
    if(files.length+active.tiles.length>moodLimit)throw Error('Use up to 24 samples per board.');
    const tiles=[];
    for(const file of files){
      if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>16*1024*1024)throw Error('Choose JPEG, PNG or WebP up to 16 MB each.');
      tiles.push({label:TALK.say('Inspiration'),image:await smallPicture(file,1440,'image/jpeg'),cover:true});
    }
    if(tiles.length)add(tiles);
  });
  $('moodAddPhoto').onclick=()=>$('moodPhotos').click();
  $('moodPhotos').onchange=e=>{const files=[...e.target.files];e.target.value='';return photos(files);};
  $('moodOpen').onclick=()=>$('moodFile').click();
  $('moodFile').onchange=e=>run(async()=>{
    const file=e.target.files[0];e.target.value='';
    if(!file)return;
    if(file.size>22000000)throw Error('Board file too large.');
    create(moodRead(await file.text()));
  });
  $('moodSave').onclick=()=>{
    const a=document.createElement('a');
    a.download=(active.title.replace(/[^a-z0-9]+/gi,'-').slice(0,64)||'design')+'-mood.html';
    a.href=URL.createObjectURL(new Blob([moodPage(active)],{type:'text/html;charset=utf-8'}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    status.textContent='Open the downloaded HTML to view or print. Use Open board to edit it again.';
  };
}
