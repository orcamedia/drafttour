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
  if($('materialCollection').value==='project')buildSwatches();
  else for(const item of $('swatches').children){
    const card=item.finish?item:item.firstElementChild;
    card.setAttribute('aria-pressed',String(sameFinish(card.finish,s)));
  }
  $('saveSample').disabled=!s||!storageReady;
  const matched=materialEntries('saved').concat(materialEntries('catalog')).find(row=>sameFinish(row.s,s));
  $('finishColor').value=s?.color||all.palette?.[surface]||({floor:'#c5a984',wall:'#e9e2d6',ceil:'#e9e4db'})[surface];
  $('patternControls').hidden=!s||s.kind==='paint';
  $('finishScale').value=s?.scale??1;
  $('finishRotation').value=s?.rotation??0;
  $('scaleRead').textContent=(s?.scale??1)+' m';
  $('rotationRead').textContent=(s?.rotation??0)+'°';
  $('resetFinish').disabled=!s;
  $('finishHint').textContent=(s?.kind==='custom'?'Uploaded texture'+(matched?' · '+matched.name:''):matched?.name||finishPresets[s?.kind]?.[0]||'Original')+
    ' · '+$(finishTargets[surface]).textContent+' on this level. Tap a finish or drag it onto a 3D surface.';
}
function applyFinish(key,s,gesture=null){
  surface=key;
  const previous=plan.finishes?.[key];
  if(sameFinish(previous,s)) return syncMaterials();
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
        finishRepeat(m.map,s.scale);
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
// Keep reusable samples in this browser. A project gets a copy of a finish,
// never an identifier that would need this device to open the tour.
const materialVariants=[
  ['Ash','wood','#eddbbd',1.8],['Walnut','wood','#89583c',2],['Smoked oak','wood','#5d493d',2.4],
  ['Ivory','marble','#fff2d9',1.6],['Slate','marble','#68717b',1.2],
  ['Terracotta','tile','#c97753',.35],['Porcelain','tile','#ede9de',.75],['Sea glass','tile','#579d98',.15],
  ['Sand','carpet','#d1b99a',.4],['Graphite','carpet','#525862',.5],
  ['Limestone','concrete','#d3c5af',1],['Charcoal','concrete','#626160',1],
  ['Sage','paint','#9ba791',1],['Clay','paint','#ba806b',1],['Ink','paint','#2d465b',1]
];
const savedMaterials=new Map();
let materialStore,storageReady,uploadId=0,managedId=null;
const sameFinish=(a,b)=>a===b||!!a&&!!b&&['kind','color','scale','rotation','image'].every(k=>a[k]===b[k]);
const materialStatus=text=>{$('libraryNotice').textContent=text;};

function libraryRequest(store,mode,action){
  return new Promise((resolve,reject)=>{
    const tx=store.transaction('samples',mode);
    const request=action(tx.objectStore('samples'));
    tx.oncomplete=()=>resolve(request.result);
    tx.onabort=tx.onerror=()=>reject(tx.error);
  });
}
function loadMaterials(){
  return storageReady??=(async()=>{
    try{
      const db=await new Promise((resolve,reject)=>{
        const open=indexedDB.open('plan2tour-materials',1);
        open.onupgradeneeded=()=>open.result.createObjectStore('samples',{keyPath:'id'});
        open.onsuccess=()=>resolve(open.result);
        open.onerror=()=>reject(open.error);
        open.onblocked=()=>reject(Error('Material storage is busy'));
      });
      const records=await libraryRequest(db,'readonly',s=>s.getAll());
      for(const record of records)savedMaterials.set(record.id,record);
      materialStore=db;
      db.onversionchange=()=>{db.close();materialStore=null;$('storageInfo').textContent='Storage changed. Reopen the editor to reload saved samples.';};
    }catch{
      $('storageInfo').textContent='Browser storage unavailable. New samples last until this tab closes.';
    }
    if(materialsOpen&&$('materialCollection').value==='saved')buildSwatches();
  })();
}
async function storeMaterial(record,remove=false){
  let stored=false;
  if(materialStore)try{
    await libraryRequest(materialStore,'readwrite',s=>remove?s.delete(record.id):s.put(record));
    stored=true;
  }catch{
    $('storageInfo').textContent='Storage full or unavailable. New samples may only last until this tab closes.';
    if(remove||savedMaterials.has(record.id)){
      materialStatus('Could not update browser storage. Your saved sample is unchanged.');
      return false;
    }
  }
  if(remove)savedMaterials.delete(record.id);
  else savedMaterials.set(record.id,record);
  materialStatus(remove?'Removed from Saved. Applied finishes stay in the plan.':
    stored?'Saved in this browser.':'Available in this tab only. Browser storage is unavailable or full.');
  return true;
}
function materialId(){
  return Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
}
function materialName(text){
  const base=text.trim().slice(0,60)||'Texture';
  const names=new Set([...savedMaterials.values()].map(r=>r.name.toLowerCase()));
  let name=base;
  for(let i=2;names.has(name.toLowerCase());i++)name=base.slice(0,54)+' '+i;
  return name;
}
function projectMaterials(){
  return models.flatMap((_,i)=>Object.entries(planAt(i).finishes||{}).map(([key,s])=>({
    name:(planAt(i).name||'Level '+(i+1))+' · '+({wall:'Walls',ceil:'Ceiling',floor:'Floor'})[key],s
  })));
}
function materialEntries(group){
  if(group==='saved')return [...savedMaterials.values()].reverse();
  if(group==='project')return projectMaterials();
  const defaults=Object.entries(finishPresets).map(([kind,[name]])=>({name,s:presetFinish(kind)}));
  return defaults.concat(materialVariants.map(([name,kind,color,scale])=>({name,s:{kind,color,scale,rotation:0}})));
}
function selectCollection(group){
  $('materialCollection').value=group;
  $('materialSearch').value='';
  buildSwatches();
}
function sampleCard({name,s,id}){
  const card=document.createElement('button'),sample=document.createElement('canvas');
  const {kind,color}=s;
  card.title=name;card.dataset.kind=kind;card.finish=s;
  card.setAttribute('aria-label',name+' · '+(kind==='custom'?'Uploaded texture':kind));
  card.setAttribute('aria-pressed',String(sameFinish(plan.finishes?.[surface],s)));
  sample.width=128;sample.height=96;
  const g=sample.getContext('2d');
  g.fillStyle=color;g.fillRect(0,0,128,96);
  g.globalCompositeOperation='multiply';
  function paintSample(image,w,h){
    const angle=s.rotation*Math.PI/180,c=Math.abs(Math.cos(angle)),b=Math.abs(Math.sin(angle));
    const factor=Math.max((128*c+96*b)/w,(128*b+96*c)/h);
    if(s.rotation){g.translate(64,48);g.rotate(angle);}
    g.drawImage(image,(s.rotation?0:64)-w*factor/2,(s.rotation?0:48)-h*factor/2,w*factor,h*factor);
  }
  if(kind==='custom'){
    const image=new Image();
    image.onload=()=>paintSample(image,image.naturalWidth,image.naturalHeight);
    image.src=s.image;
  }else if(kind!=='paint')paintSample(finishPattern(kind),512,512);
  card.append(sample,name);
  card.draggable=true;
  card.onclick=()=>applyFinish(surface,{...s});
  card.ondragstart=e=>{
    dragFinish=s;
    e.dataTransfer.effectAllowed='copy';e.dataTransfer.setData('text/plain',name);
  };
  card.ondragend=()=>{dragFinish=null;};
  if(!id)return card;
  const item=document.createElement('div'),manage=document.createElement('button');
  manage.textContent='Edit';manage.className='editSample';
  manage.setAttribute('aria-label','Manage '+name);
  manage.onclick=()=>openMaterialDialog(id);
  item.append(card,manage);
  return item;
}
function buildSwatches(){
  const group=$('materialCollection').value||'catalog',query=($('materialSearch').value||'').trim().toLowerCase();
  const entries=materialEntries(group).filter(({name,s})=>(name+' '+s.kind).toLowerCase().includes(query));
  const grid=$('swatches');
  grid.replaceChildren();
  for(const entry of entries)grid.append(sampleCard(entry));
  $('materialEmpty').hidden=!!entries.length;
  $('materialEmpty').textContent=query?'No matching materials.':group==='project'?'No finishes applied yet.':'Upload a texture or save the selected finish.';
}
function openMaterialDialog(id){
  const record=savedMaterials.get(id);
  managedId=id;
  $('sampleTitle').textContent=record?'Edit saved material':'Save a copy';
  $('sampleName').value=record?.name||materialName(finishPresets[plan.finishes?.[surface]?.kind]?.[0]||'Texture');
  $('removeSample').hidden=!record;
  $('removeSample').textContent='Remove';
  $('sampleError').textContent='';
  $('sampleDialog').showModal();
  $('sampleName').focus();
}
async function editSample(remove){
  const record=savedMaterials.get(managedId),name=$('sampleName').value.trim();
  if(remove&&!record)return;
  if(remove&&$('removeSample').textContent==='Remove'){
    $('removeSample').textContent='Confirm removal';return;
  }
  if(!remove&&(!name||[...savedMaterials.values()].some(r=>r.id!==managedId&&r.name.toLowerCase()===name.toLowerCase()))){
    $('sampleError').textContent='Enter a unique material name.';return;
  }
  const s=record?.s||plan.finishes?.[surface];
  if(!s)return;
  $('sampleDialog').close();
  if(await storeMaterial({id:record?.id||materialId(),name,s:{...s}},remove)){
    selectCollection('saved');syncMaterials();
  }
}
async function textureData(file){
  if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>16*1024*1024)throw Error('Use PNG, JPEG or WebP up to 16 MB.');
  const url=URL.createObjectURL(file);
  try{
    const image=new Image();
    image.src=url;await image.decode();
    const w=image.naturalWidth,h=image.naturalHeight;
    if(!w||!h||Math.max(w,h)>32*Math.min(w,h))throw Error('Check image dimensions.');
    const c=document.createElement('canvas'),factor=Math.min(1,1024/Math.max(w,h));
    c.width=Math.max(1,Math.round(w*factor));c.height=Math.max(1,Math.round(h*factor));
    const g=c.getContext('2d');
    g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);
    g.drawImage(image,0,0,c.width,c.height);
    const data=c.toDataURL('image/jpeg',.88);
    if(!data.startsWith('data:image/jpeg;base64,')||data.length>2000000)throw Error('Image too large.');
    return data;
  }finally{URL.revokeObjectURL(url);}
}
async function uploadTextures(files,target=surface){
  if(!files.length)return;
  if(files.length>20){materialStatus('Choose up to 20 textures at once.');return;}
  const owner=plan,previous=plan.finishes?.[target],ticket=++uploadId;
  await loadMaterials();
  let accepted=0,failed=0,first;
  for(const file of files){
    if(uploadId!==ticket)return;
    materialStatus('Reading '+file.name+'…');
    try{
      const image=await textureData(file);
      if(uploadId!==ticket)return;
      const s={kind:'custom',color:'#ffffff',scale:1,rotation:0,image};
      if(![...savedMaterials.values()].some(r=>sameFinish(r.s,s))){
        await storeMaterial({id:materialId(),name:materialName(file.name.replace(/\.[^.]+$/,'')),s});
      }
      accepted++;first??=s;
    }catch{failed++;}
  }
  if(uploadId!==ticket)return;
  if(accepted){
    selectCollection('saved');
    if(files.length===1&&materialsOpen&&owner===plan&&surface===target&&previous===plan.finishes?.[target])applyFinish(target,first);
  }
  materialStatus((accepted?accepted+' ready. '+(files.length>1?'Choose a swatch to apply it. ':''):'')+
    (failed?failed+' skipped. Use PNG, JPEG or WebP up to 16 MB. ':''));
}
function showMaterials(open){
  if(!open)uploadId++;
  materialsOpen=open;
  finishGesture=null;
  $('materials').hidden=!open;
  $('properties').hidden=open;
  $('browseMaterials').setAttribute('aria-expanded',String(open));
  $('inspector').scrollTop=0;
  if(open){
    buildSwatches();
    loadMaterials().then(()=>{if(materialsOpen)syncMaterials();});
    if(canvas.hidden) mode(true);
    syncMaterials();
  }
  (open?$('closeMaterials'):$('browseMaterials')).focus({preventScroll:true});
}
const textureDrop=e=>e.dataTransfer.files.length&&
    ![...e.dataTransfer.files].some(f=>/\.(glb|gltf|dxf|pdf)$/i.test(f.name));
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
    const files=[...e.target.files];e.target.value='';
    uploadTextures(files);
  };
  $('materialSearch').oninput=buildSwatches;
  $('materialCollection').onchange=e=>selectCollection(e.target.value);
  $('saveSample').onclick=async()=>{await loadMaterials();openMaterialDialog(null);};
  $('sampleCancel').onclick=()=>$('sampleDialog').close();
  $('sampleDialog').onkeydown=e=>{
    e.stopPropagation();
    if(e.key==='Enter'&&e.target===$('sampleName')){e.preventDefault();editSample(false);}
  };
  $('saveSampleName').onclick=()=>editSample(false);
  $('removeSample').onclick=()=>editSample(true);
  $('materials').ondragover=e=>{
    if(!e.dataTransfer.types.includes('Files'))return;
    e.preventDefault();e.stopPropagation();$('dropShade').hidden=true;
    $('uploadTexture').classList.toggle('over',true);
  };
  $('materials').ondragleave=()=>$('uploadTexture').classList.toggle('over',false);
  $('materials').ondrop=e=>{
    if(!textureDrop(e))return;
    e.preventDefault();e.stopPropagation();$('materials').ondragleave();
    $('dropShade').hidden=true;uploadTextures([...e.dataTransfer.files]);
  };
  bindFinishDrops();
}
function bindFinishDrops(){
  for(const [target,key] of [[canvas,null],...Object.entries(finishTargets).map(([k,id])=>[$(id),k])]){
    target.ondragover=e=>{
      if(!dragFinish&&!(materialsOpen&&e.dataTransfer.types.includes('Files')))return;
      e.preventDefault();
      $('dropShade').hidden=true;e.stopPropagation();
      e.dataTransfer.dropEffect='copy';
      if(key) target.classList.toggle('over',true);
    };
    target.ondragleave=()=>target.classList.toggle('over',false);
    target.ondrop=e=>{
      if(!dragFinish&&!(materialsOpen&&textureDrop(e)))return;
      e.preventDefault();e.stopPropagation();
      target.ondragleave();
      $('dropShade').hidden=true;
      const hit=key||surfaceAt(e);
      if(hit){
        if(hit==='ceil'&&!walking) mode(false,true);
        if(dragFinish)applyFinish(hit,{...dragFinish});
        else{
          surface=hit;syncMaterials();
          uploadTextures([...e.dataTransfer.files],hit);
        }
      }else $('finishHint').textContent='Drop on a floor, wall or ceiling, or use the surface buttons.';
      dragFinish=null;
    };
  }
}
