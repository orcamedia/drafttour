// The catalogue says what each model is: its plan symbol, its group, and whether it hangs or stands on other furniture.
Object.assign(DATA.library,DATA.custom);
// The studio's own library is listed here with its pictures. A model is fetched when it is first chosen, so the
// page stays small however many there are. A plan names one models/<id>.glb, and Studio keeps a copy in the project.
const studioModel=id=>'models/'+id+'.glb';
const studioEntry=(id,e)=>DATA.catalog[studioModel(id)]={type:e.type||'box',group:e.group||'Studio',name:e.name,size:e.size,studio:id,picture:e.picture,at:'/library/'+id};
for(const [id,e] of Object.entries(DATA.studio?.library||{})) studioEntry(id,e);
// A collection that was downloaded in the Library screen is kept once on this computer. A plan names its models
// collection/id, and nothing is copied into the project. at: where Studio has the model and its picture.
for(const [name,e] of Object.entries(DATA.studio?.collections||{})) DATA.catalog[name]={...e,at:'/collections/'+name};
async function studioLibrary(job){
  const response=await fetch('/library',{method:'POST',headers:{'X-Studio':DATA.studio.token,'Content-Type':'text/plain'},body:JSON.stringify(job)})
    .catch(()=>{throw Error('Studio is not running.');});
  if(!response.ok) throw Error(await response.text());
  return response.json();
}
const furnitureTypes=Object.fromEntries(Object.entries(DATA.catalog).map(([name,o])=>[name,o.type]));
const furnitureGroup=name=>DATA.catalog[name].group;
// Height of the underside in mm, as model.py does it, unless the plan gives above_floor.
// How wide, high and deep a model is on the plan, as model.py has it: the covers of a bed hang past that.
function planSize(name){
  const s=library[name].size, p=DATA.catalog[name]?.past;
  return p?[s[0]-2*p[0],s[1],s[2]-p[1]]:s;
}
function hangAt(obj,w,h){
  if(obj.type==='wall_light') return DATA.wallLights.usual.above_floor;
  const at=DATA.catalog[obj.model]?.hangs;
  if(at!=='ceiling') return at||0;
  const [a,tall,b]=planSize(obj.model);
  return (obj.at?ceilingOver(obj.at.length===2?obj.at:middle(obj.at)):M.ceil)-(obj.height||tall*Math.sqrt(w*h/a/b));
}
// Where the light of a lamp that stands leaves, in mm above its foot, as model.py does it.
function lampHeight(obj,w,h){
  const at=DATA.catalog[obj.model]?.lampAt;
  if(!at) return undefined;
  const [a,tall,b]=planSize(obj.model);
  return at*(obj.height?obj.height/tall:Math.sqrt(w*h/a/b));
}
// The top of whatever stands at this point, up to 1600 mm, so a vase lands on the table and not inside it, and a kettle on the worktop under the wall units.
function topAt([x,y],except=-1,only=-1){ // only: of this piece, and of nothing else
  const T=THREE;
  const items=sceneObjects(false).items.filter((o,i)=>i!==except&&(only<0||i===only)&&o.type!=='rug'&&!hangAt(o,o.w,o.l)&&Math.hypot(x-o.x,y-o.d)<=Math.hypot(o.w,o.l)/2);
  if(!items.length) return 0;
  const empty=Object.fromEntries(Object.keys(M).filter(k=>Array.isArray(M[k])&&k!=='outline').map(k=>[k,[]]));
  const built=buildScene(T,{...M,...empty,items:ownItems(items),slab:null}), parts=built.parts.map(p=>p.geo);
  for(const {o,u,v} of built.panels){ // flat sheets, such as table tops. Each looks one way, as its corners turn
    const corners=[[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]].flatMap(([i,j])=>o.map((p,k)=>p+u[k]*i+v[k]*j));
    parts.push(new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(corners,3)));
  }
  for(const {geo,matrix} of buildThings(T,{items,palette:M.palette},library)) parts.push(geo.clone().applyMatrix4(matrix));
  const ray=new T.Raycaster(new T.Vector3(x/1000,1.6,y/1000),new T.Vector3(0,-1,0)), skin=new T.MeshBasicMaterial({side:T.DoubleSide});
  // Under a wall unit the look down starts inside it and first meets its underside, which is no place to stand: the worktop below is.
  // So the first face that looks up counts.
  const hits=ray.intersectObjects(parts.map(g=>new T.Mesh(g,skin)));
  const hit=hits.find(h=>h.face.normal.y>0)||hits[0];
  for(const g of parts) g.dispose();
  return hit?Math.max(0,Math.round(hit.point.y*1000)):0;
}
let furnitureCategory='All',piece=null,libraryOpen=false;
const pieceLabel=name=>{
  const plain=name.replace(/^.*\//,'').replace(/\.glb$/i,''); // a model in the project's folder is named by its file
  return DATA.catalog[name]?.name||plain[0].toUpperCase()+plain.slice(1).replaceAll('_',' ');
};

// Render the actual packaged meshes once. Keep the plan symbol if 3D is unavailable.
const pendingCards=new Set();
let catalogRenderer,renderingCards=false;
const catalogObserver=typeof IntersectionObserver==='undefined'?null:new IntersectionObserver(entries=>{
  for(const {target,isIntersecting} of entries){
    if(isIntersecting)pendingCards.add(target);
    else pendingCards.delete(target);
  }
  if(pendingCards.size)renderCatalog();
},{rootMargin:'180px 0px'});

async function catalogThumbnail(gl,name){
  const T=THREE;
  const world=new T.Scene(), key=new T.DirectionalLight(0xfff6e9,2);
  key.position.set(3,5,4);
  world.add(key,new T.HemisphereLight(0xffffff,0xcad3df,2));
  const group=new T.Group();
  world.add(group);
  try{
    // a studio model that has no picture yet is fetched for this one drawing, and its picture is kept for every later page
    const shape=library[name]||await fetch(DATA.catalog[name].at+'.json').then(r=>r.ok?r.json():Promise.reject(Error('gone')));
    for(const {geo,p:own} of modelParts(T,shape)){
      const p=dyed(own,M.palette);
      const material=new T.MeshStandardMaterial({color:p.mean,side:T.DoubleSide,roughness:.8});
      group.add(new T.Mesh(geo,material));
      if(p.map){
        const map=await new T.TextureLoader().loadAsync(p.map);
        map.flipY=false;map.colorSpace=T.SRGBColorSpace;map.wrapS=map.wrapT=T.RepeatWrapping;
        material.map=map;material.color.set(p.c);material.alphaTest=p.holes||0;
      }
    }
    const camera=new T.OrthographicCamera(-1,1,1,-1,.01,30);
    const centre=new T.Box3().setFromObject(group).getCenter(new T.Vector3());
    camera.position.copy(centre).add(new T.Vector3(4,3,6));
    camera.lookAt(centre);camera.updateMatrixWorld();
    const box=new T.Box3().setFromObject(group).applyMatrix4(camera.matrixWorldInverse);
    const size=box.getSize(new T.Vector3()),half=Math.max(size.y,size.x*.75)*.54;
    camera.left=-half*4/3;camera.right=-camera.left;camera.top=half;camera.bottom=-half;
    camera.updateProjectionMatrix();
    drawWorld(gl,world,camera);
    return gl.domElement.toDataURL('image/webp',.87);
  }finally{
    world.remove(group);
    for(const mesh of group.children){
      mesh.geometry.dispose();mesh.material.map?.dispose();mesh.material.dispose();
    }
  }
}

async function renderCatalog(){
  if(renderingCards||catalogRenderer===null)return;
  renderingCards=true;

  try{
    const gl=catalogRenderer??=(await createRenderer(document.createElement('canvas'))).renderer;
    gl.setSize(320,240);
    while(pendingCards.size){
      const [card]=pendingCards;
      pendingCards.delete(card);
      if((!libraryOpen&&!decorating)||card.parentElement.hidden)continue;
      catalogObserver?.unobserve(card);
      const name=card.dataset.model;
      try{
        const image=new Image();
        image.alt='';image.draggable=false;image.src=await catalogThumbnail(gl,name);
        card.querySelector('.pieceArt').replaceChildren(image);
        const meta=DATA.catalog[name];
        if(meta?.studio&&!meta.picture){ // the library keeps it, so that the next page shows it without the model
          meta.picture=true;
          studioLibrary({do:'picture',id:meta.studio,data:image.src.slice(image.src.indexOf(',')+1)}).catch(()=>{meta.picture=false;});
        }
      }catch(error){console.warn('Preview unavailable',name,error);}
      if(pendingCards.size)await new Promise(resolve=>requestAnimationFrame(resolve));
    }
  }catch(error){
    catalogRenderer?.dispose();
    catalogRenderer=null;
    catalogObserver?.disconnect();
    pendingCards.clear();
    console.warn('Using plan symbols for furniture previews',error);
  }finally{renderingCards=false;}
}

// Imports have project-local names. Keep their history in this editor only.
function readShelf(key){
  try{
    const names=JSON.parse(localStorage.getItem('drafttour.furniture.'+key));
    if(Array.isArray(names))return [...new Set(names.filter(n=>typeof n==='string'&&Object.hasOwn(DATA.catalog,n)&&furnitureGroup(n)!=='Imported'))];
  }catch{} // Private browsing or local files may disable storage.
  return [];
}
function saveShelf(key,names){
  try{localStorage.setItem('drafttour.furniture.'+key,JSON.stringify(names.filter(n=>furnitureGroup(n)!=='Imported')));}catch{}
}
const favourites=new Set(readShelf('stars'));
let recentPieces=readShelf('recent').slice(0,20),shelf='All';

function resetCatalog(category='All'){
  shelf='All';
  furnitureCategory=category;
  $('catalogSearch').value=$('catalogStyle').value='';
  $('catalogFilters').value=category;
}
function filterFurniture(){
  const words=$('catalogSearch').value.trim().toLowerCase().split(/\s+/);
  const style=$('catalogStyle').value;
  let count=0;
  for(const tile of $('catalogList').children){
    const [card,star]=tile.children,name=card.dataset.model,meta=DATA.catalog[name];
    const index=recentPieces.indexOf(name);
    const heard=card.dataset.search+(TALK.now()==='en'?'':' '+[pieceLabel(name),meta.group,meta.style||''].map(t=>TALK.say(t)).join(' ').toLowerCase());   // in the language of the page too
    const matches=shelf==='All'||(shelf==='Originals'&&meta.source==='originals.cjs')||(shelf==='Studio'&&!!meta.studio)||(shelf==='Collections'&&!!meta.collection)||
      (shelf==='Recent'&&index>=0)||(shelf==='Favourites'&&favourites.has(name));
    tile.hidden=!matches||(furnitureCategory!=='All'&&furnitureCategory!==meta.group)||
      (!!style&&style!==meta.style)||!words.every(word=>heard.includes(word));
    tile.style.order=swap?String(swap.rank[name]??9999):shelf==='Recent'?String(index):'';
    star.setAttribute('aria-pressed',String(favourites.has(name)));
    if(!tile.hidden)count++;
  }
  $('catalogCount').textContent=count+(count===1?' model':' models');
  $('catalogEmpty').hidden=!!count;
  $('catalogEmpty').textContent=shelf==='Studio'&&!Object.values(DATA.catalog).some(meta=>meta.studio)?
      (DATA.studio.libraryError||'Your studio library is empty. Choose + Import and pick .glb models: every project can then use them. They are kept in '+DATA.studio.libraryFolder+'.'):
    shelf==='Favourites'&&!favourites.size?'Star a model to save it here.':
    shelf==='Recent'&&!recentPieces.length?'Models appear here after placement.':'No matches. Try clearing the filters.';
  for(const button of $('catalogShelves').children)button.setAttribute('aria-pressed',String(TALK.written(button)===shelf));
  $('catalogMore').classList.toggle('on',shelf!=='All'||furnitureCategory!=='All'||!!style);   // on a phone these are behind the button
}

function buildCatalog(names=Object.keys(furnitureTypes)){
  if(!$('catalogList').children.length){
    const styles=new Set(Object.values(DATA.catalog).map(meta=>meta.style).filter(Boolean));
    for(const style of [...styles].sort())$('catalogStyle').append(new Option(style,style));
  }
  for(const name of names){
    const meta=DATA.catalog[name];
    const card=document.createElement('button'),[w,h,d]=(library[name]?planSize(name):meta.size).map(Math.round);
    const tile=document.createElement('div'),star=document.createElement('button');
    tile.className='catalogTile';
    star.className='catalogStar';
    star.title='Favourite '+pieceLabel(name);
    star.setAttribute('aria-label',star.title);
    star.onclick=()=>{
      if(favourites.has(name))favourites.delete(name);
      else favourites.add(name);
      saveShelf('stars',[...favourites]);
      if(decorating){star.setAttribute('aria-pressed',String(favourites.has(name)));return decorFilter();}
      if(shelf==='Favourites'&&piece?.name===name)cancelPiece();
      filterFurniture();
    };
    card.dataset.model=name;
    const mount=meta.lampWatts&&meta.hangs?(meta.hangs==='ceiling'?'Ceiling':'Wall'):'';      // floor and table lamps stand
    card.dataset.search=[pieceLabel(name),meta.group,meta.style,mount].join(' ').toLowerCase();
    card.setAttribute('aria-pressed','false');
    card.title=pieceLabel(name)+' · '+w+' wide × '+d+' deep × '+h+' high (mm)'+
      (mount==='Wall'?' · Wall light, underside '+meta.hangs+' mm above floor':mount?' · Ceiling light':'');
    card.innerHTML=`<span class="pieceArt"><svg viewBox="-700 -700 1400 1400" aria-hidden="true"><path d="${shapes[furnitureTypes[name]]}" fill="none" stroke="#37546b" stroke-width="22"/></svg></span>
      <span class="pieceStyle">${escapeText(meta.style||meta.group)}</span><span class="pieceName">${escapeText(pieceLabel(name))}</span><small>${mount?mount+' · ':''}${w} × ${d} mm</small><span class="piecePrice" hidden></span>`;
    card.onpointerdown=e=>{
      if(e.button!==0||!e.isPrimary||drag||orbit) return;
      if(swap||decorating) return;                                          // a tap is enough: see onclick
      if(!library[name]) return loadPiece(name,card);
      choosePiece(name,card);
      piece.pointer=e.pointerId;
      piece.start=[e.clientX,e.clientY];
      card.setPointerCapture(e.pointerId);
    };
    card.onpointercancel=e=>{if(piece?.pointer===e.pointerId) cancelPiece();};
    card.onpointermove=e=>{
      if(piece?.pointer!==e.pointerId)return;
      if(Math.hypot(e.clientX-piece.start[0],e.clientY-piece.start[1])>5) piece.moved=true;
      if(piece.moved) previewPiece(e);
    };
    card.onpointerup=e=>{
      if(piece?.pointer!==e.pointerId)return;
      piece.pointer=null;
      if(piece.moved) dropPiece(e);
    };
    card.onlostpointercapture=e=>{if(piece?.pointer===e.pointerId) cancelPiece();};
    card.onclick=e=>{if(decorating)return decorSelect(name,card);if(swap) swapTo(name,card);else if(!e.detail) library[name]?choosePiece(name,card):loadPiece(name,card);};
    tile.append(card);
    tile.append(star);
    $('catalogList').append(tile);
    if(library[name]||!meta.picture) catalogObserver?.observe(card);
    else card.querySelector('.pieceArt').innerHTML='<img alt="" draggable="false" src="'+meta.at+'.webp">';
  }
  for(const label of [...new Set(Object.keys(furnitureTypes).map(furnitureGroup))].sort()){
    if(![...$('catalogFilters').children].some(o=>o.value===label))$('catalogFilters').append(new Option(label,label));
  }
  $('catalogFilters').value=furnitureCategory;
  filterFurniture();
}

function showFurniture(open){
  const swapped=!!swap;
  cancelPiece();
  libraryOpen=open;
  if(open){
    if(wallView) mode(false); // a piece is placed on the plan or in the model
    if(checkOpen) showLayoutCheck(false); // one panel at a time: a swap starts beside the plan, whatever is open here
    if(guidesOpen) showGuidelines(false);
    if(lightingOpen) showLighting(false);
    if(materialsOpen) showMaterials(false);
    if(floorsOpen) showLevels(false);
    if(layer!=='objects') chooseLayer('objects');
    tracing=false;firstPoint=null;
    if(placing) togglePlacement(false);
    if(!$('catalogList').children.length) buildCatalog();
    else filterFurniture();
    refresh();
  }
  $('properties').hidden=open;
  $('catalog').hidden=!open;
  $('browseFurniture').setAttribute('aria-expanded',String(open));
  if(!open) endSwap();
  panelTop();
  (open?$('closeCatalog'):swapped?$('stage'):launcher('browseFurniture')).focus({preventScroll:true});
}
const hideGhost=on=>$('pieceGhost').toggleAttribute('hidden',on); // an SVG has no .hidden
function cancelPiece(){
  if(!piece)return;
  if(piece.ghost){
    previewMesh(null);
    for(const mesh of piece.ghost.children){mesh.geometry.dispose();mesh.material.dispose();}
  }
  piece.card.setAttribute('aria-pressed','false');
  piece=null;
  hideGhost(true);
  $('catalogControls').hidden=true;
  studioPiece(null);
  $('hint').textContent=layerHint();
}
// A model of the studio library comes from Studio the first time it is chosen. It is then selected, to be placed with a tap.
async function loadPiece(name,card){
  if(card.getAttribute('aria-busy')) return;
  cancelPiece();
  card.setAttribute('aria-busy','true');
  $('hint').textContent='Loading '+pieceLabel(name)+'…';
  try{
    const response=await fetch(DATA.catalog[name].at+'.json');
    if(!response.ok) throw Error();
    library[name]=await response.json();
    if(libraryOpen&&!card.parentElement.hidden&&(!swap||swap.wanted===name)) choosePiece(name,card); // unless another was tapped meanwhile
  }catch{sayWrong(pieceLabel(name)+' could not be loaded from '+(DATA.catalog[name].studio?'the studio library':'its collection')+'. Reload the page to see what is in it now.');}
  finally{card.removeAttribute('aria-busy');}
}
function studioPiece(name){ // the name and group of the chosen model, for the studio's whole library
  const meta=name&&DATA.catalog[name],form=$('studioPiece');
  form.hidden=!meta?.studio;
  $('studioNote').textContent='';
  $('studioRemove').textContent='Remove';
  if(form.hidden) return;
  $('studioName').value=meta.name;
  $('studioGroup').value=meta.group;
  $('studioWidth').value=Math.round(meta.size[0]);
  $('studioGroups').replaceChildren(...[...new Set(Object.values(DATA.catalog).map(m=>m.group))].sort().map(g=>new Option(g)));
}
async function saveStudioPiece(){
  const name=piece?.name,meta=name&&DATA.catalog[name];
  if(!meta?.studio) return;
  try{
    const job={do:'edit',id:meta.studio,name:$('studioName').value,group:$('studioGroup').value},width=Number($('studioWidth').value);
    if(width&&width!==Math.round(meta.size[0])) job.width=width; // the real width, for a model that was drawn in other units
    const [w,h,d]=await changeStudioPiece(name,job);
    $('studioNote').textContent=job.width?'Saved. It is now '+w+' wide, '+d+' deep and '+h+' high (mm). Other projects that already use it keep their size.':'Saved for every project.';
  }catch(e){$('studioNote').textContent=e.message;}
}
async function changeStudioPiece(name,job){ // saves it for the whole library, and shows it here. Returns its size
  const meta=DATA.catalog[name],{entry}=await studioLibrary(job);
  const card=[...$('catalogList').children].map(tile=>tile.children[0]).find(c=>c.dataset.model===name),chosen=piece?.name===name;
  Object.assign(meta,{name:entry.name,group:entry.group,size:entry.size});
  if(job.width&&library[name]) library[name]=await fetch(meta.at+'.json').then(r=>r.ok?r.json():library[name]);
  const [w,h,d]=entry.size.map(Math.round);
  if(card){
    card.dataset.search=[entry.name,entry.group].join(' ').toLowerCase();
    card.querySelector('.pieceStyle').textContent=entry.group;
    card.querySelector('.pieceName').textContent=entry.name;
    card.querySelector('small').textContent=w+' × '+d+' mm';
    card.title=entry.name+' · '+w+' wide × '+d+' deep × '+h+' high (mm)';
  }
  if(![...$('catalogFilters').children].some(o=>o.value===entry.group)) $('catalogFilters').append(new Option(entry.group,entry.group));
  if(chosen){
    if(job.width&&card&&library[name]) choosePiece(name,card); // the piece that follows the pointer has the new size
    else studioPiece(name);
  }
  refresh();
  return [w,h,d];
}
function resizeStudioPiece(name,width){ // the answer to in which units it was drawn
  const meta=DATA.catalog[name];
  if(!meta) throw Error('This model is not in the studio library any more.');
  return changeStudioPiece(name,{do:'edit',id:meta.studio,name:meta.name,group:meta.group,width});
}
async function removeStudioPiece(){
  const name=piece?.name,meta=name&&DATA.catalog[name],button=$('studioRemove');
  if(!meta?.studio) return;
  const placed=yaml().includes(name);
  if(TALK.written(button)==='Remove'){ // asked twice, because it goes for every project
    button.textContent='Remove for all projects';
    $('studioNote').textContent=placed?'This plan keeps its own copy. Other projects keep the copy they saved.':'Projects that saved it keep their copy.';
    return;
  }
  try{
    await studioLibrary({do:'remove',id:meta.studio,placed});
    const tile=piece.card.parentElement;
    cancelPiece();
    tile.remove();
    favourites.delete(name);
    recentPieces=recentPieces.filter(n=>n!==name);
    delete DATA.catalog[name];
    delete furnitureTypes[name];
    filterFurniture();
    sayDone('Removed from the studio library');
  }catch(e){$('studioNote').textContent=e.message;}
}
function choosePiece(name,card){
  if(swap) return swapTo(name,card);
  cancelPiece();
  piece={name,card,turn:0,yard:gardenPlaces(),blocks:walkObstacles(DATA.catalog[name].hangs||DATA.catalog[name].rests?'wall':true)};
  card.setAttribute('aria-pressed','true');
  $('catalogControls').hidden=false;
  studioPiece(name);
  $('hint').textContent=pieceLabel(name)+' · Choose a floor position · R rotates · Esc cancels';
}

// Clip each polygon edge to the inside of the footprint. This catches thin
// walls and concave notches even if all four corners are on clear floor.
function crossesFootprint(ring,[x,y,b,d]){
  return ring.some(([u,v],i)=>{
    const [s,t]=ring[(i+1)%ring.length];
    let start=0,end=1;
    for(const [a,delta,lo,hi] of [[u,s-u,x,b],[v,t-v,y,d]]){
      if(!delta){if(a<=lo||a>=hi)return false;continue;}
      const p=(lo-a)/delta,q=(hi-a)/delta;
      start=Math.max(start,Math.min(p,q));end=Math.min(end,Math.max(p,q));
    }
    return start<end;
  });
}
const meetsBox=(q,b)=>Array.isArray(q[0])?insideRing(q,middle(b))||crossesFootprint(q,b):overlaps(b,q);
// In the garden a tree, a parasol or a pergola only needs room for its posts. Null where the piece is not in the garden
function inGardenSpot(at,box,w,h){
  const {name,turn,yard,blocks}=piece, {type,hangs}=DATA.catalog[name];
  if(!yard) return null;
  const posts=postsOf({model:name,face:faces[turn]},...at,w,h).map(ring=>bounds(ring)), feet=posts.length?posts:[box];
  if([...feet,...(posts.length&&type==='plant'?[]:[box])].some(b=>meetsBox(M.outline,b))) return null;
  if(hangs==='ceiling'||hangs&&edgeDistance(M.outline,at)>Math.min(w,h)/2+150) return false;      // what hangs needs a wall of the house
  return feet.every(b=>insideRing(yard.plot,middle(b))&&!crossesFootprint(yard.plot,b)&&boxRing(b).every(p=>yard.dry(...p))&&![...yard.taken,...blocks].some(q=>meetsBox(q,b)));
}
function piecePosition(x,y){
  const step=+$('snap').value||1;
  const at=[x,y].map(n=>Math.round(n/step)*step);
  const [width,height,depth]=planSize(piece.name).map(Math.round);
  const [w,h]=piece.turn%2?[depth,width]:[width,depth];
  const box=[at[0]-w/2,at[1]-h/2,at[0]+w/2,at[1]+h/2];
  const base=DATA.catalog[piece.name].rests?topAt(at):hangAt({model:piece.name,at},w,h);
  const garden=inGardenSpot(at,box,w,h);
  if(garden!==null) return {at,box,clear:garden,height,base,low:garden?gardenDrop({x:at[0],d:at[1]}):all.outside.drop??150};      // not down to the floor of a pool
  const clear=base>=0&&Math.floor(base+height)<=ceilingOver(at)+1&&insideRing(M.outline,at)&&!crossesFootprint(M.outline,box)&&
    !piece.blocks.some(q=>Array.isArray(q[0])?insideRing(q,at)||crossesFootprint(q,box):overlaps(box,q));
  return {at,box,clear,height,base,low:0};
}

function pieceTarget(e){
  const hit=node=>{
    const r=node.getBoundingClientRect();
    return e.clientX>=r.left&&e.clientX<r.right&&e.clientY>=r.top&&e.clientY<r.bottom;
  };
  if(!(insideEdit&&walking)&&drawing.style.display!=='none'&&hit(drawing)){
    const p=point(e);
    return {...piecePosition(p.x,p.y),project:([x,y])=>new DOMPoint(x,y).matrixTransform(drawing.getScreenCTM())};
  }
  if(canvas.hidden||!hit(canvas)||(walking&&!view))return null;
  const rect=canvas.getBoundingClientRect(),T=THREE,aspect=rect.width/rect.height;
  const camera=walking?walkCamera(aspect):cutawayCamera(aspect);
  camera.updateMatrixWorld();
  const ray=new T.Raycaster();
  ray.setFromCamera({x:2*(e.clientX-rect.left)/rect.width-1,y:1-2*(e.clientY-rect.top)/rect.height},camera);
  const p=ray.ray.intersectPlane(new T.Plane(new T.Vector3(0,1,0),0),new T.Vector3());
  if(!p)return null;
  const project=([x,y],z=0)=>{
    const q=new T.Vector3(x/1000,z/1000,y/1000).project(camera);
    return {x:rect.left+(1+q.x)*rect.width/2,y:rect.top+(1-q.y)*rect.height/2};
  };
  const spot=piecePosition(p.x*1000,p.z*1000);
  const ground=spot.low&&ray.ray.intersectPlane(new T.Plane(new T.Vector3(0,1,0),spot.low/1000),new T.Vector3());      // the garden lies lower than the floor
  return {...(ground?piecePosition(ground.x*1000,ground.z*1000):spot),project,volume:true};
}

// The temporary mesh belongs only to the preview, never to YAML or undo history.
function previewMesh(target){
  if(!target||!scene||canvas.hidden){
    if(piece.ghost?.parent){
      piece.ghost.removeFromParent();
      paint();
    }
    return;
  }
  if(!piece.ghost){
    piece.ghost=new THREE.Group();
    for(const {geo,p} of modelParts(THREE,library[piece.name])){
      const material=new THREE.MeshStandardMaterial({color:dyed(p,M.palette).mean,transparent:true,opacity:.68,side:THREE.DoubleSide});
      piece.ghost.add(new THREE.Mesh(geo,material));
    }
  }
  const group=piece.ghost;
  if(group.parent!==scene) scene.add(group);
  group.position.set(target.at[0]/1000,(target.base-target.low)/1000,target.at[1]/1000);
  group.rotation.y=piece.turn*Math.PI/2;
  for(const mesh of group.children) mesh.material.emissive.setHex(target.clear?0x003127:0x810d08);
  paint();
}

function previewPiece(e){
  const ghost=$('pieceGhost'),target=pieceTarget(e);
  piece.last={clientX:e.clientX,clientY:e.clientY};
  hideGhost(!target);
  previewMesh(target);
  if(!target)return;
  const {left,top}=$('stage').getBoundingClientRect();
  const corners=posedBox([0,0,0],target.box);
  const screen=(q,z)=>{
    const p=target.project(q,z);
    return [p.x-left,p.y-top].join(',');
  };
  const foot=target.base-target.low, base=corners.map(q=>screen(q,foot)), color=target.clear?'#00816e':'#c54426';
  let lines='';
  if(target.volume){
    const roof=corners.map(q=>screen(q,foot+target.height));
    lines='<polygon points="'+roof.join(' ')+'"/><path d="'+base.map((p,i)=>'M'+p+'L'+roof[i]).join('')+'"/>';
  }
  ghost.innerHTML=`<g fill="${color}" fill-opacity=".22" stroke="${color}" stroke-width="2">
    <polygon points="${base.join(' ')}"/>${lines}<path stroke-width="5" d="M${base[(2-piece.turn+4)%4]}L${base[(3-piece.turn+4)%4]}"/></g>`;
  $('hint').textContent=target.clear?pieceLabel(piece.name)+' · '+target.at.join(', ')+' mm · '+faces[piece.turn]+(DATA.catalog[piece.name].rests&&target.base?' · on top, at '+target.base+' mm':''):piece.yard?'Choose clear space inside the floor or in the garden':'Choose clear space inside the floor';
}
function turnPiece(){
  if(!piece)return;
  piece.turn=(piece.turn+1)%4;
  if(piece.last) previewPiece(piece.last);
  else $('hint').textContent=pieceLabel(piece.name)+' · Facing '+faces[piece.turn];
}
// Only what stands on something needs a height. A piece that hangs gets its own.
const standing=(name,base)=>!DATA.catalog[name].rests||!base?{}:{above_floor:base,...(furnitureTypes[name]==='decor'?{}:{walk_through:true})};
function addPiece(target){
  if(!target?.clear)return false;
  const {name,turn}=piece;
  showFurniture(false);
  edit(()=>{
    const list=plan.items??=[];
    selected='items-'+list.length;
    list.push({type:furnitureTypes[name],model:name,at:target.at,face:faces[turn],...standing(name,target.base)});
  });
  recentPieces=[name,...recentPieces.filter(n=>n!==name)].slice(0,20);
  saveShelf('recent',recentPieces);
  sayDone(pieceLabel(name)+' added · Rotate or adjust its position');
  return true;
}
function dropPiece(e){
  const target=pieceTarget(e);
  if(!addPiece(target)){
    if(!target) cancelPiece();
    else previewPiece(e);
  }
}

function setupFurniture(){
  $('importModel').onclick=()=>$('modelFiles').click();
  $('modelFiles').onchange=e=>{
    const files=[...e.target.files];
    e.target.value='';
    if(files.length) return importFurniture(files);
  };
  $('browseFurniture').onclick=()=>showFurniture(true);
  $('closeCatalog').onclick=()=>showFurniture(false);
  $('catalogSearch').oninput=()=>{cancelPiece();filterFurniture();};
  $('catalogFilters').onchange=()=>{cancelPiece();furnitureCategory=$('catalogFilters').value;filterFurniture();};
  $('catalogStyle').onchange=()=>{cancelPiece();filterFurniture();};
  $('catalogReset').onclick=()=>{cancelPiece();resetCatalog();filterFurniture();};
  // On a phone the shelves, the two lists and the count open under one button, so that the models come first
  let filtersOpen=false;
  $('catalogMore').onclick=()=>{
    filtersOpen=!filtersOpen;
    $('catalog').classList.toggle('more',filtersOpen);
    $('catalogMore').setAttribute('aria-expanded',String(filtersOpen));
  };
  // Beside the plan the list can be wide, with three columns or more. The choice is kept for the next visit
  let wideList=false;
  const widen=on=>{
    wideList=on;
    if(document.documentElement){if(on)document.documentElement.dataset.furniture='wide';else delete document.documentElement.dataset.furniture;}
    $('catalogWide').setAttribute('aria-pressed',String(on));
  };
  try{widen(localStorage.getItem('drafttour.furniture.wide')==='yes');}catch{}
  $('catalogWide').onclick=()=>{
    widen(!wideList);
    try{if(wideList)localStorage.setItem('drafttour.furniture.wide','yes');else localStorage.removeItem('drafttour.furniture.wide');}catch{}
    refresh();   // the plan has another width
  };
  for(const button of $('catalogShelves').children||[]){
    button.onclick=()=>{cancelPiece();shelf=TALK.written(button);filterFurniture();};
  }
  for(const button of $('catalogShelves').children||[]) if(TALK.written(button)==='Studio') button.hidden=!DATA.studio?.library;
    else if(TALK.written(button)==='Collections') button.hidden=!Object.values(DATA.catalog).some(meta=>meta.collection);
  if(DATA.studio?.library){ // Studio takes more kinds of model than the editor reads by itself, and the files they name
    $('modelFiles').accept=[...MODEL_KINDS,'bin','mtl','png','jpg','jpeg','webp','tga','bmp','tif','tiff'].map(k=>'.'+k).join(',');
    $('importModel').title='Add GLB, glTF, FBX, OBJ, STL, PLY or USD models to your studio library';
  }
  $('studioPiece').onsubmit=e=>{e.preventDefault();saveStudioPiece();};
  $('studioRemove').onclick=removeStudioPiece;
  $('turnPiece').onclick=turnPiece;
  $('cancelPiece').onclick=cancelPiece;
  $('stage').onpointermove=e=>{if(piece&&!piece.pointer) previewPiece(e);};
  $('stage').onpointerleave=()=>{
    if(!piece)return;
    hideGhost(true);
    piece.last=null;
    previewMesh(null);
  };
  window.addEventListener('blur',cancelPiece);
}
