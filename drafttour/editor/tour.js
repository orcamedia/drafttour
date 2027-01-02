// Rebuild viewer inputs from the current plan. The editor's original grid,
// wall cuts and room targets may be stale after an edit.
function tourFloor(){
  obstacles=walkObstacles();
  const nx=Math.ceil(M.X/100),ny=Math.ceil(M.Y/100);
  if(nx*ny>500000) throw Error('This floor is too large for an offline preview. Use Studio mode.');
  const runs=[0];
  for(let j=0;j<ny;j++) for(let i=0;i<nx;i++){
    const free=canStand(i*100+50,j*100+50);
    if(free!==!!((runs.length-1)%2)) runs.push(0);
    runs[runs.length-1]++;
  }
  if(runs.length===1) throw Error('No space to walk on floor '+(floor+1)+'. Check the scale and walls.');
  const rooms=plan.rooms.map(r=>{
    const pin=roomCentre(r), spot=freeSpot(r.stand||pin,r);
    if(!spot) throw Error('No standing space in '+r.name+'. Check its boundaries and furniture.');
    const [a,b,c,d]=bounds(roomRings(r).flat());
    const size=r.size?.map(v=>[Number(String(v).replace(/^~/,'')),!String(v).startsWith('~')]);
    return {name:r.name,rects:r.rects,poly:r.shape||curvesHere(r)&&r.rects.length===1?roomRings(r)[0]:undefined,short:r.short,pin,spot,area:areaOf(r),size,
      box:[c-a,d-b],look:tourLook(r,spot),tile:roomTiled(r),bright:r.brightness,...(floorFinish(r)?{finish:laidFinish(floorFinish(r))}:{}),...((floorFinish(r)||roomTiled(r))&&laidOf(r)?{laid:laidOf(r)}:{})};
  });
  const {items:here,windows,doors}=sceneObjects(true), items=inTheGarden(here), stands=levelScene(items,doors);
  const used=records().filter(o=>o.key==='items');
  items.forEach((item,i)=>{
    if(item.parametric){
      const problem=furnitureProblem(item,M.ceil);
      if(problem)throw Error('Custom furniture '+(i+1)+': '+problem);
      Object.assign(item,furniturePlan(item.type,item.w,item.l,item.parametric));
      return;
    }
    if(item.units&&['kitchen','cabinet'].includes(item.type)){
      item.svg=cabinetOutline(item);
      item.detail=cabinetPlan(item);
      return;
    }
    if(item.type==='shower'&&!item.model){Object.assign(item,showerPlan(item.w,item.l,item));return;}
    if(item.type==='wall_light'){
      const problem=wallLightProblem(item,item.w,item.l,M.ceil);
      if(problem)throw Error('Wall light: '+problem);
      Object.assign(item,{...DATA.wallLights.usual,...item},wallLightPlan(item.w,item.l));
      return;
    }
    const sofa=cornerSofa(item,item.w,item.l);
    if(sofa){Object.assign(item,sofa);return;}
    const source=M.items[used[i].i];
    const exact=source?.type===item.type&&!DATA.catalog[source.model]?.long&&source.w===item.w&&source.l===item.l;
    item.svg=exact?source.svg:item.type==='decor'?'':shapes[item.type];
    item.detail=exact?source.detail:'';
    if(!exact) item.symbolScale=[item.w/1000,item.l/1000];
  });
  const rings=(openings,z=0,niches)=>{
    const {boxes,parts}=openWalls(openings,niches);
    return [...boxes.map(b=>[posedBox([0,0,0],b)]),...parts.filter(p=>!p.height||p.height>z).map(p=>[posedBox(p.pose,p.box)])];
  };
  const openings=[...allDoors().map((o,i)=>({o,grow:doors[i].frame})),...(plan.windows||[]).map(o=>({o}))];
  const niches=nicheData(), walls=rings(openings,0,niches);
  const lowWalls=openWalls(openings).parts.filter(p=>p.height&&p.height<M.ceil)
    .map(p=>({height:p.height,polys:[[posedBox(p.pose,p.box)]]}));
  const fullWalls=lowWalls.length?rings(openings,M.ceil-0.01,niches):undefined;
  const bands=[{z0:0,z1:900,polys:rings(openings.filter(({o})=>o.swing||(o.sill??(o.glazed?100:900))<900),899.99,niches?.filter(v=>v.sill<900&&v.head>=900))},
    {z0:900,z1:M.ceil,polys:rings([],M.ceil-0.01)}];
  const dims=(plan.dimensions||[]).map(o=>{
    const [a,b]=o[dimAxis(o)]||[];
    const line=o.between?between(o).drawn.flat():o.down?[o.line,a,o.line,b]:[a,o.line,b,o.line];
    const inches=Math.round(o.mm/25.4*10);
    return [...line,o.mm+dimensionMark(o),Math.floor(inches/120)+"' "+(inches%120/10)+'"',o.tour_only?1:0];
  });
  const extent=bounds([...M.outline,...dims.flatMap(d=>[d.slice(0,2),d.slice(2,4)])]);
  const skirting=skirtingData(), wallFinishes=wallFinishData(), railings=levelRails(railingData()), curtains=curtainData();
  const ends=M.under&&joinRegions([...bands[1].polys,...floorColumns().map(([x,y,w,l])=>[[[x-w/2,y-l/2],[x+w/2,y-l/2],[x+w/2,y+l/2],[x-w/2,y+l/2]]])].map(([r])=>[[leftTurning(r)]]));
  return {...M,...(ends&&{wallTops:wallEnds(ends,M.under,M.ceil).map(k=>({polys:regionRound(k.polys),plane:k.plane}))}),...openSides(),...stands,columns:floorColumns(),hoods:floorSurrounds(),...shopData(),niches,wallFinishes:wallFinishes.length?wallFinishes:undefined,skirting:skirting.length?skirting:undefined,lightFiles:lightFileData(),railings:railings.length?railings:undefined,curtains:curtains.length?curtains:undefined,palette:all.palette||{},sun:all.sun||defaultSun,finishes:Object.fromEntries(Object.entries(plan.finishes||{}).map(([on,s])=>[on,laidFinish(s)])),y:M.y??0,extent,rooms,items,doors,windows,dims,plan:walls,bands,fullWalls,lowWalls,
    fittings:hangFittings(),lifts:liftData(),solid:boxWalls(),curves:curveData(plan),leans:openWalls([]).parts.map(p=>posedBox(p.pose,p.box)),grid:{nx,ny,cell:100,runs}};
}

function tourData(){
  const saved={floor,M,plan,obstacles};
  try{
    const floors=models.map((model,i)=>{
      floor=i;M=model;plan=all.floors?.[i]||all;
      return tourFloor();
    });
    const outside=outsideForTour(), names=[...floors.flatMap(f=>f.rooms.map(r=>r.name)),...(outside?.places||[]).map(p=>p.name)];
    const tour=(all.tour?.length?all.tour:names).filter(n=>names.includes(n));
    const extent=bounds(floors.flatMap(f=>[f.extent.slice(0,2),f.extent.slice(2)]));
    return {name:all.name,X,Y,extent,floors,tour:tour.length?tour:names,
      start:startOf(0),sun:all.sun||defaultSun,lighting:planLighting(),...(all.environment?{environment:all.environment}:{}),accent:all.accent||'#6f4a37',...(outside&&{outside})};
  }finally{({floor,M,plan,obstacles}=saved);}
}

// The models as JavaScript, with every picture written once, as models.py does it.
function modelScript(models){
  const pictures=[];
  const text=JSON.stringify(models,(key,value)=>{
    if(!['map','bump','rough'].includes(key)||typeof value!=='string') return value;
    if(!pictures.includes(value)) pictures.push(value);
    return '@picture '+pictures.indexOf(value)+'@';
  });
  return '(p=>('+text.replace(/"@picture (\d+)@"/g,'p[$1]')+'))('+JSON.stringify(pictures)+')';
}
// Only the pictures of the ground that this garden shows, as grounds in web.py
function groundsOf(o){
  const hedge=o.fence?.type==='hedge', lush=o.planting==='realistic'&&(hedge||o.plants.length||o.flowers?.length||o.beyond);
  const kinds=[o.ground.type,...o.areas.map(q=>q.type),...(o.pools.some(p=>p.over)?['gravel']:[]),...(o.pools.length||o.levels||o.low_walls?['paving']:[]),...(o.roof?.type==='flat'?['gravel']:[]),...(lush?['plants','bark',...(hedge?['hedge']:[])]:[])];
  return Object.fromEntries(Object.entries(DATA.ground).filter(([kind])=>kinds.includes(kind)));
}
// Only the photos of the finishes that these floors and the outer walls show, as used in photofinish.py
function photosOf(floors,outside){
  const shown=new Set([{kind:outside?.walls?.kind},...floors.flatMap(f=>[...Object.values(f.finishes||{}),...f.rooms.map(r=>r.finish),...(f.wallFinishes||[]).map(w=>w.finish),...f.items.flatMap(i=>Object.values(i.cloth||{}))])].map(s=>s?.kind));
  return Object.fromEntries(Object.entries(finishPhotos).filter(([kind])=>shown.has(kind)));
}
// A sentence that the tour can say in another language, as says() in web.py
const tourSays=(text,put={})=>`<span data-say="${escapeText(text)}" data-put="${escapeText(JSON.stringify(put))}">${escapeText(text.replace(/\{(\w+)\}/g,(_,k)=>put[k]))}</span>`;
function offlineTour(){
  const data=tourData(), modelsUsed={}, shownPhotos=photosOf(data.floors,data.outside);
  for(const f of data.floors) for(const i of f.items) for(const n of modelNames(i)) modelsUsed[n]=library[n];
  const code={...DATA.viewer.scripts,'plan-data.js':'const PLAN='+JSON.stringify(data)+';const REVIEW=null;'+(data.outside?'const GROUND='+JSON.stringify(groundsOf(data.outside))+';':'')+(Object.keys(shownPhotos).length?'const PHOTOS='+JSON.stringify(shownPhotos)+';':''),
    'models.js':'const MODELS='+modelScript(modelsUsed)+';','light.js':'const LIGHT=null;'};
  const mark=brandNow(), firm=escapeText(mark.firm||''), logo=mark.logo||'';
  const labels={NAME:escapeText(data.name),AREA:all.area?tourSays('{area}, to scale from the floor plan',{area:String(all.area).replace('Sqm','sq m').replace('Sqft','sq ft')}):tourSays('Interactive tour, to scale from the floor plan'),ACCENT:data.accent,
    ACCENT_DARK:all.accent_dark||'#cfa587',NOTES:'<li>'+tourSays('Generated from the edited floor plan. Check measurements on site.')+'</li>',
    BRAND:firm||logo?`<p class="brand" translate="no">${logo?`<img src="${logo}" alt="">`:''}${firm?`<span>${firm}</span>`:''}</p>`:'',
    DISCLAIMER:mark.disclaimer?`<p class="disclaimer" translate="no">${escapeText(mark.disclaimer)}</p>`:''};
  // Replace trusted template slots in one pass so user text cannot introduce slots.
  return DATA.viewer.page.replace(/\{\{(\w+)\}\}|<script src="([^"]+)"><\/script>/g,
    (_,key,file)=>key?labels[key]:'<script>'+code[file].replaceAll('</','<\\/').replaceAll('<!--','<\\!--')+'<'+ '/script>');
}

let tourResult=null,sharePano;
async function studioRequest(action,body,headers={}){
  const response=await fetch('/'+action,{method:'POST',headers:{...headers,'X-Studio':DATA.studio.token,'X-Page':DATA.studio.page||'','Content-Type':'text/plain'},body});
  if(!response.ok) throw Error(await response.text());
  return response;
}

function setupTours(){
  const dialog=$('tourDialog'),status=$('tourStatus');
  const busy=on=>{
    for(const id of ['clientPacket','generateTour','publishTour','confirmPublish','closeTour']) $(id).disabled=on;
    dialog.oncancel=e=>{if(on)e.preventDefault();};
  };
  const showLink=url=>{
    $('publicLink').href=url;
    $('publicLink').textContent=url;
    $('sharedTour').hidden=false;
    $('confirmPublish').hidden=true;
    status.textContent='Published to GitHub. Pages may take a few minutes to deploy.';
  };
  // One button makes the tour. What can be done with it is in the window that opens: look at it, download it, check it, and publish it
  async function open(){
    if(dragging()||dialog.open)return;
    if(walking) stopSteps();
    $('clientPacket').hidden=true;
    for(const id of ['tourCheck','tourHeadset','publishTour']) $(id).style.display='';
    for(const id of ['tourReady','sharedTour','confirmPublish','offlineShare','publishNote']) $(id).hidden=true;
    $('tourHeading').textContent='Tour';
    status.textContent='Building the current floor plan…';
    dialog.showModal();
    busy(true);
    try{
      await new Promise(resolve=>setTimeout(resolve,0));
      const draft=yaml(false);
      if(tourResult?.draft!==draft){
        const response=DATA.studio?await studioRequest('generate',draft):null;
        const blob=response?await response.blob():new Blob([offlineTour()],{type:'text/html;charset=utf-8'});
        const name=(String(all.name).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'plan')+'-tour.html';
        if(tourResult) URL.revokeObjectURL(tourResult.url);
        tourResult={draft,blob,name,url:URL.createObjectURL(blob),id:response?.headers.get('X-Tour')};
      }
      const {blob,name,url}=tourResult;
      $('previewTour').href=$('saveTour').href=url;
      $('saveTour').download=name;
      $('tourReady').hidden=false;
      $('clientPacket').hidden=!DATA.studio;
      status.textContent=name+' · '+(blob.size/1048576).toFixed(1)+' MB · Ready to view';
    }catch(error){status.textContent=error.message;}
    finally{busy(false);}
  }
  // The tour that was made goes public: the link if it is there already, else where it would go, to be confirmed
  function publish(){
    const {blob,name,publicURL}=tourResult;
    $('tourHeading').textContent='Publish & Share';
    $('publishTour').style.display='none';
    if(publicURL) showLink(publicURL);
    else if(DATA.studio&&!DATA.studio.repo) status.textContent='Publishing is not set up for this Studio, so the tour stays on this computer. Download the HTML and send that file instead. The README says how to set publishing up, under Start Studio.';
    else if(DATA.studio){
      $('publishNote').hidden=$('confirmPublish').hidden=false;
      $('publishTarget').textContent=DATA.studio.repo;
    }else{
      $('offlineShare').hidden=false;
      $('shareFile').hidden=!navigator.canShare?.({files:[new File([blob],name,{type:'text/html'})]});
    }
  }
  sharePano=result=>{ // the 360° tour goes the same way. The next 3D tour is made anew
    if(dialog.open) return;
    if(tourResult) URL.revokeObjectURL(tourResult.url);
    tourResult={...result,draft:null,url:URL.createObjectURL(result.blob)};
    for(const id of ['sharedTour','offlineShare','clientPacket']) $(id).hidden=true;
    for(const id of ['tourCheck','tourHeadset','publishTour']) $(id).style.display='none'; // they are for the 3D tour, and publishing is asked here already
    $('tourHeading').textContent='Publish & Share';
    status.textContent=result.name+' · '+(result.blob.size/1048576).toFixed(1)+' MB · Ready to view';
    $('previewTour').href=$('saveTour').href=tourResult.url;$('saveTour').download=result.name;
    $('tourReady').hidden=$('publishNote').hidden=$('confirmPublish').hidden=false;
    $('publishTarget').textContent=DATA.studio.repo;
    dialog.showModal();
  };
  $('clientPacket').onclick=async()=>{
    busy(true);
    status.textContent='Preparing measured sheets and client packet…';
    try{
      const response=await studioRequest('generate',tourResult.draft,{'X-Client-Packet':'1'});
      const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');
      link.href=url;link.download=tourResult.name.replace(/-tour.html$/,'-packet.html');
      link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
      status.textContent='Client packet ready. Send the downloaded HTML to your client.';
    }catch(error){status.textContent=error.message;}
    finally{busy(false);}
  };
  $('generateTour').onclick=open;
  $('publishTour').onclick=publish;
  $('closeTour').onclick=()=>dialog.close();
  $('confirmPublish').onclick=async()=>{
    busy(true);
    status.textContent='Publishing the generated tour…';
    try{
      const result=await studioRequest('publish',tourResult.id);
      tourResult.publicURL=(await result.json()).url;
      $('publishNote').hidden=true;
      showLink(tourResult.publicURL);
    }catch(error){
      status.textContent=error.message;
      if(tourResult) tourResult.draft=null;
      $('confirmPublish').hidden=true;
    }finally{busy(false);}
  };
  $('copyTour').onclick=async()=>{
    try{await navigator.clipboard.writeText(tourResult.publicURL);status.textContent='Link copied.';}
    catch{status.textContent='Select and copy the link below.';}
  };
  $('shareFile').onclick=async()=>{
    const {blob,name}=tourResult;
    try{await navigator.share({files:[new File([blob],name,{type:'text/html'})]});}
    catch(e){if(e.name!=='AbortError')status.textContent='File sharing unavailable. Download the HTML instead.';}
  };
}

// Studio renders the current draft locally. Its gallery never replaces a tour
// preview or its publication key.
function setupRenders(){
  const dialog=$('renderDialog'), status=$('renderStatus'), run=$('renderNow');
  const fields=['renderRoom','renderKind','renderQuality'];
  const off=DATA.studio?.off?.includes('render');
  $('roomImages').hidden=!!off;
  const SIZE={draft:['Preview',640,1024],standard:['Standard',1280,2048],high:['High',2048,4096]};
  const slow=DATA.studio?.slow?' Without Blender this PC draws the pictures on its processor, which can take minutes for each. Start with Preview.':'';
  function clear(){
    const tour=$('renderKind').value==='tour';
    const quality=$('renderQuality').value;
    $('renderQuality').replaceChildren(...Object.entries(SIZE).map(([k,q])=>new Option(q[0]+' · '+q[tour?2:1]+' px',k)));
    $('renderQuality').value=quality;
    $('renderRoom').disabled=tour;
    if(tour) status.textContent='One page with every room'+(all.outside?' and the garden':'')+'. Visitors look around and go through the doors to the next room, also without internet. '+(all.lighting?.night?'It has Day and Night. ':'')+'Some call it a 720° tour.'+(DATA.studio?.photo?'':' With Blender 5 installed, which is free, the pictures have the quality of a photo.')+slow+' You can go on editing meanwhile.';
    else status.textContent='The camera stands where it shows the most of the room. '+(DATA.studio?.photo?'The pictures have the quality of a photo.'+slow:'With Blender 5 installed, which is free, the pictures have the quality of a photo.')+' You can go on editing meanwhile.';
  }
  $('roomImages').onclick=()=>{
    if(dragging()||dialog.open)return;
    if(jobRuns()) return void $('jobDialog').showModal();
    if(walking)stopSteps();
    clear();
    $('renderOptions').hidden=run.hidden=!DATA.studio;
    if(DATA.studio){
      const options=(all.floors||[all]).flatMap(level=>level.rooms.map(r=>
        new Option(all.floors?level.name+' · '+r.name:r.name,r.name)));
      if(all.outside) options.push(new Option('House from outside','House from outside'),...outsideNames().map(n=>new Option('Outside · '+n,n)));
      $('renderRoom').replaceChildren(new Option(all.outside?'Every room and the outside':'Every room',''),...options);
      $('renderRoom').value=plan.rooms[0].name;
    }else status.textContent='Export your draft, then open it in local Studio with python build.py PROJECT --draft FILE --studio. Choose Renders & 360° there to create images.';
    dialog.showModal();
  };
  $('closeRender').onclick=()=>dialog.close();
  for(const id of fields) $(id).onchange=clear;
  run.onclick=async()=>{
    run.disabled=true;
    try{
      const [room,kind,quality]=fields.map(id=>$(id).value);
      await startJob('render',{draft:yaml(false),room,kind,quality});
      dialog.close();
    }catch(error){status.textContent=error.message;}
    finally{run.disabled=false;}
  };
}
