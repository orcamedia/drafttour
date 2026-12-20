// A finish belongs to one surface type on the current level.
const finishTargets={floor:'targetFloor',wall:'targetWalls',ceil:'targetCeiling'};
let materialsOpen=false,surface='floor',dragFinish=null,finishGesture=null;
function presetFinish(kind){
  const [,color,scale]=finishPresets[kind];
  return {kind,color,scale,rotation:0};
}
function syncMaterials(){
  syncThemes();
  const s=plan.finishes?.[surface];
  for(const [key,id] of Object.entries(finishTargets)) $(id).setAttribute('aria-pressed',String(key===surface));
  for(const card of $('swatches').children) card.setAttribute('aria-pressed',String(card.dataset.kind===s?.kind));
  $('finishColor').value=s?.color||all.palette?.[surface]||({floor:'#c5a984',wall:'#e9e2d6',ceil:'#e9e4db'})[surface];
  $('patternControls').hidden=!s||s.kind==='paint';
  $('finishScale').value=s?.scale??1;
  $('finishRotation').value=s?.rotation??0;
  $('scaleRead').textContent=(s?.scale??1)+' m';
  $('rotationRead').textContent=(s?.rotation??0)+'°';
  $('resetFinish').disabled=!s;
  $('finishHint').textContent=(s?.kind==='custom'?'Uploaded texture':finishPresets[s?.kind]?.[0]||'Original')+
    ' · '+$(finishTargets[surface]).textContent+' on this level. Tap a finish or drag it onto a 3D surface.';
}
function applyFinish(key,s,gesture=null){
  surface=key;
  const previous=plan.finishes?.[key];
  if(previous===s||previous&&s&&['kind','color','scale','rotation','image'].every(k=>previous[k]===s[k])) return syncMaterials();
  if(!gesture||finishGesture!==gesture) remember();
  finishGesture=gesture;
  if(s) (plan.finishes??={})[key]=s;
  else{
    delete plan.finishes[key];
    if(!Object.keys(plan.finishes).length) delete plan.finishes;
  }
  // While a slider moves, update the existing GPU material without rebuilding furniture.
  if(gesture&&previous&&scene&&!canvas.hidden&&!walkTimer){
    for(const mesh of scene.children){
      const m=mesh.material;
      if(m?.userData.surface!==key) continue;
      m.color.set(s.color);
      if(m.map){
        m.map.rotation=s.rotation*Math.PI/180;
        m.map.repeat.set(1/s.scale,1/s.scale);
      }
    }
    if(walking) walkVersion=''; // Undo must rebuild even when it restores the last full render.
    historyButtons();syncMaterials();paint();
  }else refresh();
}
function surfaceAt(e){
  if(!scene||canvas.hidden||(walking&&!view)) return;
  const r=canvas.getBoundingClientRect(),aspect=r.width/r.height;
  const camera=walking?walkCamera(aspect):cutawayCamera(aspect);
  camera.updateMatrixWorld();
  const ray=new THREE.Raycaster();
  ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
  return ray.intersectObjects(scene.children).find(hit=>!hit.object.material.transparent)?.object.material.userData.surface;
}
function buildSwatches(){
  for(const [kind,[name,color]] of Object.entries(finishPresets)){
    const card=document.createElement('button'), sample=document.createElement('canvas');
    sample.width=128;sample.height=96;
    const g=sample.getContext('2d');
    g.fillStyle=color;g.fillRect(0,0,128,96);
    g.globalCompositeOperation='multiply';
    if(kind!=='paint') g.drawImage(finishPattern(kind),0,0,128,128);
    card.append(sample,name);
    card.dataset.kind=kind;
    card.draggable=true;
    card.onclick=()=>applyFinish(surface,presetFinish(kind));
    card.ondragstart=e=>{
      dragFinish=kind;
      e.dataTransfer.effectAllowed='copy';
      e.dataTransfer.setData('text/plain',name);
    };
    card.ondragend=()=>{dragFinish=null;};
    $('swatches').append(card);
  }
}
async function uploadFinish(file){
  const target=surface,owner=plan;
  const url=URL.createObjectURL(file);
  try{
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>16*1024*1024) throw Error();
    const image=new Image();
    image.src=url;await image.decode();
    if(owner!==plan||!materialsOpen||target!==surface) return;
    const c=document.createElement('canvas');
    c.width=c.height=Math.min(1024,Math.max(image.naturalWidth,image.naturalHeight));
    const g=c.getContext('2d');
    g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);
    g.drawImage(image,0,0,c.width,c.height);
    const data=c.toDataURL('image/jpeg',.88);
    if(data.length>2000000) throw Error();
    applyFinish(target,{kind:'custom',color:'#ffffff',scale:1,rotation:0,image:data});
  }catch{
    $('finishHint').textContent='Choose a valid PNG, JPEG or WebP up to 16 MB.';
  }finally{URL.revokeObjectURL(url);}
}
function showMaterials(open){
  materialsOpen=open;
  finishGesture=null;
  $('materials').hidden=!open;
  $('properties').hidden=open;
  $('browseMaterials').setAttribute('aria-expanded',String(open));
  $('inspector').scrollTop=0;
  if(open){
    if(!$('swatches').children.length) buildSwatches();
    if(canvas.hidden) mode(true);
    syncMaterials();
  }
  (open?$('closeMaterials'):$('browseMaterials')).focus({preventScroll:true});
}
function setupMaterials(){
  setupThemes();
  $('browseMaterials').onclick=()=>showMaterials(true);
  $('closeMaterials').onclick=()=>showMaterials(false);
  for(const [key,id] of Object.entries(finishTargets)){
    $(id).onclick=()=>{
      surface=key;
      if(key==='ceil'&&!walking) mode(false,true);
      syncMaterials();
    };
  }
  for(const [id,key] of Object.entries({finishColor:'color',finishScale:'scale',finishRotation:'rotation'})){
    $(id).oninput=e=>{
      const s=plan.finishes?.[surface]||presetFinish('paint');
      applyFinish(surface,{...s,[key]:key==='color'?e.target.value:e.target.valueAsNumber},e.target);
    };
    $(id).onchange=$(id).onblur=()=>{finishGesture=null;};
  }
  $('resetFinish').onclick=()=>applyFinish(surface,undefined);
  $('uploadTexture').onclick=()=>$('textureFile').click();
  $('textureFile').onchange=e=>{
    const file=e.target.files[0];e.target.value='';
    if(file) uploadFinish(file);
  };
  for(const [target,key] of [[canvas,null],...Object.entries(finishTargets).map(([k,id])=>[$(id),k])]){
    target.ondragover=e=>{
      if(!dragFinish) return;
      e.preventDefault();
      e.dataTransfer.dropEffect='copy';
      if(key) target.classList.toggle('over',true);
    };
    target.ondragleave=()=>target.classList.toggle('over',false);
    target.ondrop=e=>{
      if(!dragFinish) return;
      e.preventDefault();e.stopPropagation();
      target.ondragleave();
      const hit=key||surfaceAt(e);
      if(hit){
        if(hit==='ceil'&&!walking) mode(false,true);
        applyFinish(hit,presetFinish(dragFinish));
      }else $('finishHint').textContent='Drop on a floor, wall or ceiling, or use the surface buttons.';
      dragFinish=null;
    };
  }
}
