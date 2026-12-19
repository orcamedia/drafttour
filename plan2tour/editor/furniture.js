// A model determines the physical dimensions. Its type is the plan symbol.
const furnitureTypes={
  armchair:'chair',lounge_chair:'chair',dining_chair:'chair',ottoman:'box',
  round_coffee_table:'coffee_table',stone_coffee_table:'coffee_table',side_table:'coffee_table',
  sideboard:'cabinet',drawer_shelf:'shelf',steel_shelf:'shelf',cube_shelf:'shelf',small_plant:'plant',
  sofa_2:'sofa',sofa_3:'sofa',corner_sofa:'sofa',bar_stool:'chair',double_bed:'bed',single_bed:'bed',nightstand:'cabinet',wardrobe:'cupboard',
  base_unit:'kitchen',drawer_unit:'kitchen',sink_unit:'kitchen',oven_unit:'kitchen',dishwasher:'kitchen',washing_machine:'kitchen',
  tall_unit:'kitchen',tall_oven:'kitchen',fridge:'fridge',wall_unit:'box',cooker_hood:'box'
};
const hung={wall_unit:1500,cooker_hood:1500}; // fixed to the wall at this height, above the units
const furnitureGroup=name=>hung[name]?'Kitchen':({chair:'Seating',sofa:'Seating',box:'Seating',bed:'Beds',coffee_table:'Tables',plant:'Plants',kitchen:'Kitchen',fridge:'Kitchen'})[furnitureTypes[name]]||'Storage';
let furnitureCategory='All',piece=null,libraryOpen=false;
const pieceLabel=name=>name[0].toUpperCase()+name.slice(1).replaceAll('_',' ');

// Render the actual packaged meshes once. Keep the plan symbol if WebGL is unavailable.
async function renderCatalog(cards){
  const T=THREE;
  let gl;
  try{
    gl=new T.WebGLRenderer({alpha:true,antialias:true});
    gl.setSize(320,240);
    const world=new T.Scene(), key=new T.DirectionalLight(0xfff6e9,2);
    key.position.set(3,5,4);
    world.add(key,new T.HemisphereLight(0xffffff,0xcad3df,2));
    for(const [name,card] of cards){
      const group=new T.Group();
      world.add(group);
      try{
        for(const {geo,p:own} of modelParts(T,library[name])){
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
        gl.render(world,camera);
        const image=new Image();
        image.alt='';image.draggable=false;image.src=gl.domElement.toDataURL();
        card.querySelector('.pieceArt').replaceChildren(image);
      }finally{
        world.remove(group);
        for(const mesh of group.children){
          mesh.geometry.dispose();mesh.material.map?.dispose();mesh.material.dispose();
        }
      }
    }
  }catch(error){console.warn('Using plan symbols for furniture previews',error);}
  finally{gl?.dispose();}
}

function filterFurniture(){
  const query=$('catalogSearch').value.trim().toLowerCase();
  let count=0;
  for(const card of $('catalogList').children){
    const name=card.dataset.model;
    card.hidden=(furnitureCategory!=='All'&&furnitureCategory!==furnitureGroup(name))||
      !pieceLabel(name).toLowerCase().includes(query);
    if(!card.hidden) count++;
  }
  $('catalogEmpty').hidden=!!count;
  for(const button of $('catalogFilters').children){
    const on=button.textContent===furnitureCategory;
    button.classList.toggle('active',on);
    button.setAttribute('aria-pressed',String(on));
  }
}

function buildCatalog(){
  const cards=[];
  for(const name of Object.keys(furnitureTypes)){
    const card=document.createElement('button'),[w,h,d]=library[name].size.map(Math.round);
    card.dataset.model=name;
    card.setAttribute('aria-pressed','false');
    card.title=pieceLabel(name)+' · '+w+' wide × '+d+' deep × '+h+' high (mm)';
    card.innerHTML=`<span class="pieceArt"><svg viewBox="-700 -700 1400 1400" aria-hidden="true"><path d="${shapes[furnitureTypes[name]]}" fill="none" stroke="#37546b" stroke-width="22"/></svg></span>
      ${pieceLabel(name)}<small>${w} × ${d} mm</small>`;
    card.onpointerdown=e=>{
      if(e.button!==0||!e.isPrimary||drag||orbit) return;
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
    card.onclick=e=>{if(!e.detail) choosePiece(name,card);};
    $('catalogList').append(card);
    cards.push([name,card]);
  }
  for(const label of ['All',...new Set(Object.keys(furnitureTypes).map(furnitureGroup))]){
    const button=document.createElement('button');
    button.textContent=label;
    button.onclick=()=>{cancelPiece();furnitureCategory=label;filterFurniture();};
    $('catalogFilters').append(button);
  }
  filterFurniture();
  renderCatalog(cards);
}

function showFurniture(open){
  cancelPiece();
  libraryOpen=open;
  if(open){
    if(layer!=='objects') chooseLayer('objects');
    tracing=false;firstPoint=null;
    if(placing) togglePlacement(false);
    if(!$('catalogList').children.length) buildCatalog();
    refresh();
  }
  $('properties').hidden=open;
  $('catalog').hidden=!open;
  $('browseFurniture').setAttribute('aria-expanded',String(open));
  $('inspector').scrollTop=0;
  (open?$('closeCatalog'):$('browseFurniture')).focus({preventScroll:true});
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
  $('hint').textContent=layerHint();
}
function choosePiece(name,card){
  cancelPiece();
  piece={name,card,turn:0,blocks:walkObstacles(hung[name]?'wall':true)};
  card.setAttribute('aria-pressed','true');
  $('catalogControls').hidden=false;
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
function piecePosition(x,y){
  const step=+$('snap').value||1;
  const at=[x,y].map(n=>Math.round(n/step)*step);
  const [width,height,depth]=library[piece.name].size.map(Math.round);
  const [w,h]=piece.turn%2?[depth,width]:[width,depth];
  const box=[at[0]-w/2,at[1]-h/2,at[0]+w/2,at[1]+h/2];
  const clear=height+(hung[piece.name]||0)<=M.ceil&&insideRing(M.outline,at)&&!crossesFootprint(M.outline,box)&&
    !piece.blocks.some(q=>Array.isArray(q[0])?insideRing(q,at)||crossesFootprint(q,box):overlaps(box,q));
  return {at,box,clear,height};
}

function pieceTarget(e){
  const hit=node=>{
    const r=node.getBoundingClientRect();
    return e.clientX>=r.left&&e.clientX<r.right&&e.clientY>=r.top&&e.clientY<r.bottom;
  };
  if(drawing.style.display!=='none'&&hit(drawing)){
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
  return {...piecePosition(p.x*1000,p.z*1000),project,volume:true};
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
  group.position.set(target.at[0]/1000,(hung[piece.name]||0)/1000,target.at[1]/1000);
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
  const base=corners.map(q=>screen(q,0)), color=target.clear?'#00816e':'#c54426';
  let lines='';
  if(target.volume){
    const roof=corners.map(q=>screen(q,target.height));
    lines='<polygon points="'+roof.join(' ')+'"/><path d="'+base.map((p,i)=>'M'+p+'L'+roof[i]).join('')+'"/>';
  }
  ghost.innerHTML=`<g fill="${color}" fill-opacity=".22" stroke="${color}" stroke-width="2">
    <polygon points="${base.join(' ')}"/>${lines}<path stroke-width="5" d="M${base[(2-piece.turn+4)%4]}L${base[(3-piece.turn+4)%4]}"/></g>`;
  $('hint').textContent=target.clear?pieceLabel(piece.name)+' · '+target.at.join(', ')+' mm · '+faces[piece.turn]:'Choose clear space inside the floor';
}
function turnPiece(){
  if(!piece)return;
  piece.turn=(piece.turn+1)%4;
  if(piece.last) previewPiece(piece.last);
  else $('hint').textContent=pieceLabel(piece.name)+' · Facing '+faces[piece.turn];
}
function addPiece(target){
  if(!target?.clear)return false;
  const {name,turn}=piece;
  showFurniture(false);
  edit(()=>{
    const list=plan.items??=[];
    selected='items-'+list.length;
    list.push({type:furnitureTypes[name],model:name,at:target.at,face:faces[turn],...(hung[name]?{above_floor:hung[name],walk_through:true}:{})});
  });
  $('hint').textContent=pieceLabel(name)+' added · Rotate or adjust its position';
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
  $('browseFurniture').onclick=()=>showFurniture(true);
  $('closeCatalog').onclick=()=>showFurniture(false);
  $('catalogSearch').oninput=()=>{cancelPiece();filterFurniture();};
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
