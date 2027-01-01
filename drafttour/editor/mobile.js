// Take over a two-finger gesture before the drawing can move an object.
// Revert the first finger's tentative drag, then keep the midpoint anchored.
function setupPinch(surface){
  if(!surface.addEventListener)return;
  const fingers=new Map();
  let pinch=null;
  function pair(){
    const [a,b]=fingers.values();
    return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
  }
  const position=e=>({x:e.clientX,y:e.clientY});
  const local=p=>point({clientX:p.x,clientY:p.y});
  surface.addEventListener('pointerdown',e=>{
    if(e.pointerType!=='touch'||wallView||piece||placing||stairHold||(surface===canvas&&walking))return;
    if(surface===drawing&&(tracing||linking||ruler||directTool||serviceTool||railTool||structTool||wallFinishTool||pickingSeveral))return;
    fingers.set(e.pointerId,position(e));
    if(fingers.size===1&&!pinch)return;
    e.stopImmediatePropagation();
    surface.setPointerCapture(e.pointerId);
    if(fingers.size!==2)return;
    if(surface===canvas){insideUp(null,true);modelUp(true);}
    else if(drag)finishDrag(true);
    orbit=null;
    const start=pair();
    pinch={zoom,distance:start.distance,anchor:surface===drawing?local(start):modelLevel({clientX:start.x,clientY:start.y},viewLevel())};
  },true);
  surface.addEventListener('pointermove',e=>{
    if(!fingers.has(e.pointerId))return;
    fingers.set(e.pointerId,position(e));
    if(!pinch)return;
    e.stopImmediatePropagation();
    if(fingers.size!==2)return;
    const now=pair();
    magnify(pinch.zoom*now.distance/pinch.distance/zoom);
    if(pinch.anchor){
      if(surface===canvas){
        const q=modelLevel({clientX:now.x,clientY:now.y},viewLevel());
        if(q) shiftView(pinch.anchor.map((v,i)=>v-q[i]));
        paint();
        return;
      }
      const q=local(now);
      cx+=pinch.anchor.x-q.x;cy+=pinch.anchor.y-q.y;
      draw();
    }
  },true);
  const end=e=>{
    fingers.delete(e.pointerId);
    if(!fingers.size)pinch=null;
  };
  for(const type of ['pointerup','pointercancel','lostpointercapture'])surface.addEventListener(type,end,true);
  surface.addEventListener('pointerleave',end);
}

// The structured clone made by IndexedDB keeps sheetModel and its floor
// together. Save the imported meshes too, never the renderer or the undo stack.
function projectState(){
  const imports=Object.fromEntries(Object.keys(furnitureTypes)
    .filter(k=>DATA.catalog[k].group==='Imported').map(k=>[k,library[k]]));
  // The YAML writer recognises the original floors by reference. Restore that
  // identity on open instead of storing a redundant copy of the built scene.
  return {all,models:models===DATA.models?null:models,floor,sheetModel,imports,designName,alternatives};
}
function loadProject(state){
  walkMovie.changeProject();
  if(libraryOpen)showFurniture(false);
  if(floorsOpen)showLevels(false);
  if(lightingOpen)showLighting(false);
  if(materialsOpen)showMaterials(false);
  if(checkOpen)showLayoutCheck(false);
  if(tourResult){URL.revokeObjectURL(tourResult.url);tourResult=null;}
  mode(false);
  directTool=null;directUI();setSeveral(false);picked=[];pickedAs=null;
  lightGesture=finishGesture=null;repeat=null;
  for(const k of Object.keys(furnitureTypes)){
    if(DATA.catalog[k].group!=='Imported')continue;
    delete furnitureTypes[k];delete DATA.catalog[k];delete library[k];
  }
  for(const [k,model] of Object.entries(state.imports)){
    library[k]=model;furnitureTypes[k]='box';DATA.catalog[k]={type:'box',group:'Imported'};
  }
  catalogObserver?.disconnect();
  $('catalogList').replaceChildren();
  $('catalogFilters').replaceChildren(new Option('All categories','All'));
  $('catalogStyle').replaceChildren(new Option('All styles',''));
  resetCatalog();
  past.length=future.length=0;
  firstPoint=null;tracing=false;selected='';layer='objects';
  ({all,models,floor,sheetModel}=state);
  models??=DATA.models;
  designName=state.designName||'Option A';alternatives=state.alternatives||[];
  keptHolds=null;lockedKinds={};hiddenKinds={};
  show();setupHolds();
  $('fit').click();
  saved=yaml();
}

function projectStore(){
  // A new source plan must never be used as the YAML baseline of an older save.
  const scope=new URL('./',location.href).href;
  const opened=new Promise((resolve,reject)=>{
    const request=indexedDB.open('drafttour:'+scope+':'+DATA.pwa,1);
    request.onupgradeneeded=()=>{
      request.result.createObjectStore('list',{autoIncrement:true});
      request.result.createObjectStore('drafts');
    };
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(request.error);
  });
  return async(action,key,name)=>{
    const db=await opened;
    return new Promise((resolve,reject)=>{
      const read=action==='list'||action==='open';
      const tx=db.transaction(['list','drafts'],read?'readonly':'readwrite');
      const list=tx.objectStore('list'),drafts=tx.objectStore('drafts');
      let result;
      tx.oncomplete=()=>resolve(result);
      tx.onabort=()=>reject(tx.error);
      if(action==='list'){
        result=[];
        const cursor=list.openCursor(null,'prev');
        cursor.onsuccess=()=>{
          const row=cursor.result;
          if(row){result.push({key:row.key,...row.value});row.continue();}
        };
      }else if(action==='open'){
        const get=drafts.get(key);
        get.onsuccess=()=>{result=get.result;};
      }else if(action==='save'){
        const state=projectState();
        const added=list.add({name,date:Date.now()});
        added.onsuccess=()=>drafts.add(state,added.result);
      }else if(action==='delete'){
        list.delete(key);drafts.delete(key);
      }
    });
  };
}

function setupProjects(){
  const dialog=$('projectsDialog'),status=$('deviceStatus'),help=$('installHelp');
  const error=$('projectError'),save=$('saveProject');
  let store,install;
  dialog.onkeydown=e=>e.stopPropagation();
  $('deviceProjects').hidden=false;
  const hosted=window.isSecureContext&&location.protocol!=='file:'&&'serviceWorker' in navigator;
  status.textContent=hosted?'Preparing offline access…':'Install and offline launch require HTTPS or localhost.';
  if(hosted){
    navigator.serviceWorker.register('./sw.js').then(registration=>{
      const worker=registration.installing;
      if(!worker||registration.active)return navigator.serviceWorker.ready;
      return new Promise((resolve,reject)=>{
        const check=()=>{
          if(worker.state==='activated')resolve();
          if(worker.state==='redundant')reject(Error('Offline files unavailable'));
        };
        worker.addEventListener('statechange',check);check();
      });
    })
      .then(()=>{status.textContent='Ready for offline use';})
      .catch(()=>{status.textContent='Offline setup failed. Reopen while connected to retry.';});
    help.textContent='Use your browser’s Install option or Share → Add to Home Screen.';
    if(matchMedia('(display-mode: standalone)').matches||navigator.standalone)help.hidden=true;
    window.addEventListener('beforeinstallprompt',e=>{
      e.preventDefault();install=e;$('installApp').hidden=false;
    });
    $('installApp').onclick=async()=>{
      if(!install)return;
      const event=install;install=null;$('installApp').hidden=true;
      await event.prompt();
    };
    window.addEventListener('appinstalled',()=>{help.hidden=$('installApp').hidden=true;});
  }
  async function action(fn){
    error.textContent='';
    try{
      store??=projectStore();
      await fn();
    }catch(e){
      store=null;
      error.textContent='Could not access device storage. Export YAML to keep your work.';
    }
  }
  async function list(){
    const rows=await store('list');
    $('projectList').replaceChildren();
    if(!rows.length)$('projectList').textContent='No copies saved on this device yet.';
    for(const row of rows){
      const li=document.createElement('li'),label=document.createElement('span'),time=document.createElement('small');
      label.translate=false;label.textContent=row.name;time.textContent=new Date(row.date).toLocaleString();label.append(time);li.append(label);
      for(const text of ['Open','Delete']){
        const b=document.createElement('button');b.textContent=text;
        b.onclick=()=>action(async()=>{
          if(text==='Delete'){
            if(!confirm('Delete the saved copy “'+row.name+'” from this device?'))return;
            await store('delete',row.key);await list();
          }else{
            const state=await store('open',row.key);
            if(!dialog.open)return;
            if(yaml()!==saved&&!confirm('Open this copy and discard unsaved changes?'))return;
            if(!state){await list();return;}
            loadProject(state);dialog.close();
          }
        });
        li.append(b);
      }
      $('projectList').append(li);
    }
  }
  $('deviceProjects').onclick=()=>{
    if(dragging()||orbit)return;
    if(walking)stopSteps();
    $('projectName').value=all.name||DATA.name;
    dialog.showModal();
    action(list);
  };
  save.onclick=()=>action(async()=>{
    const name=$('projectName').value.trim();
    if(!name){error.textContent='Enter a project name.';return;}
    save.disabled=true;
    try{
      const draft=yaml();
      await store('save',null,name);
      if(yaml()===draft){saved=draft;$('hint').textContent='Copy saved on this device';}
      await list();
    }finally{save.disabled=false;}
  });
  $('blankProject').onclick=()=>{
    const width=Number($('blankWidth').value),height=Number($('blankDepth').value);
    if(!Number.isInteger(width)||!Number.isInteger(height)||width<500||height<500||
       width>200000||height>200000||width*height>2e9){
      error.textContent='Use whole millimetres from 500 to 200,000 per side, up to 2,000 m².';
      return;
    }
    if(yaml()!==saved&&!confirm('Start a blank floor and discard unsaved changes?'))return;
    const sheet=newSheet($('projectName').value.trim()||'Untitled',width,height);
    loadProject({all:sheet.doc,models:[sheet.model],floor:0,sheetModel:sheet.model,imports:{}});
    saved='';
    dialog.close();
  };
  $('backupProject').onclick=()=>$('export').click();
  $('closeProjects').onclick=()=>dialog.close();
}


function setupMobile(){
  if(!window.matchMedia)return;
  const compact=matchMedia('(max-width:750px),(max-width:950px) and (max-height:500px)');
  const tools=$('dockToggle'),menu=$('tourMenu');
  $('mobileFurniture').onclick=()=>showFurniture(!libraryOpen);
  tools.onclick=()=>foldDock(tools.getAttribute('aria-expanded')==='true');
  function arrange(){
    foldDock(false);
    menu.setAttribute('aria-expanded','false');
    if(compact.matches)$('tourActions').append($('exportModel'));
    else $('export').after($('exportModel'));
  }
  arrange();
  compact.addEventListener('change',arrange);
  menu.onclick=()=>menu.setAttribute('aria-expanded',String(menu.getAttribute('aria-expanded')!=='true'));
  document.addEventListener('click',e=>{
    if(e.target!==menu)menu.setAttribute('aria-expanded','false');
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu.getAttribute('aria-expanded')==='true'){
      menu.setAttribute('aria-expanded','false');menu.focus();e.stopPropagation();
    }
  });
  $('rail').addEventListener('click',e=>{
    const button=e.target.closest('button');
    if(compact.matches&&button&&button!==tools)foldDock(false);
  });
  $('cameraButton').onclick=()=>$('planCamera').click();
  $('planCamera').onchange=async e=>{
    const [file]=e.target.files;e.target.value='';
    const ticket=importTicket;
    if(!file)return;
    try{
      const bitmap=await createImageBitmap(file);
      const ratio=Math.min(1,3500/Math.max(bitmap.width,bitmap.height));
      const photo=document.createElement('canvas');
      photo.width=Math.round(bitmap.width*ratio);photo.height=Math.round(bitmap.height*ratio);
      photo.getContext('2d').drawImage(bitmap,0,0,photo.width,photo.height);
      bitmap.close();
      const blob=await new Promise(resolve=>photo.toBlob(resolve,'image/jpeg',.94));
      if(!blob)throw Error();
      if(ticket===importTicket&&$('importDialog').open)loadImport([new File([blob],'Camera.jpg',{type:'image/jpeg'})]);
    }catch{if(ticket===importTicket&&$('importDialog').open)loadImport([file]);}
  };

  setupPinch(drawing);
  if(DATA.pwa){setupProjects();setupCapture();}
}
function foldDock(folded){
  $('dock').classList.toggle('folded',folded);
  $('dockToggle').setAttribute('aria-expanded',String(!folded));
}
