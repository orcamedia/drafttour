// Shot counts guide the photographer. No camera poses or coverage are inferred here.
const CAPTURE_GUIDES={
  room:[
    ['Eye level',50,'Walk the perimeter slowly, looking across the room. Keep about three quarters of the last view in each photo.'],
    ['Low',50,'Repeat at waist or knee height. Include floor edges, furniture legs and doorways.'],
    ['High',50,'Hold the phone higher. Include the tops of furniture, corners and ceiling edges.']
  ],
  furniture:[
    ['Middle',30,'Walk a circle around the piece. Keep it still, fully in frame, with overlapping views.'],
    ['Low',30,'Circle again near the base to capture legs and undersides.'],
    ['High',30,'Look down at the top from all sides. Use the same lens and lighting.']
  ],
  outside:[
    ['Wide',50,'Walk around the site with overlapping views. Keep stable landmarks in frame.'],
    ['Details',30,'Move closer to entrances and textured surfaces. Avoid moving people, water and foliage.']
  ],
  panorama:[['360°',1,'Import a stitched 2:1 equirectangular image. A normal camera frame is not a panorama.']],
  drone:[['Aerial',0,'Import overlapping aerial photos in sequence. Original files retain camera and GPS metadata.']]
};
function captureId(){
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
}
// Keep large image blobs separate. A revision check prevents two tabs from overwriting each other.
function captureStore(){
  const scope=new URL('./',location.href).href;
  const ready=new Promise((resolve,reject)=>{
    const req=indexedDB.open('drafttour-capture:'+scope+':'+DATA.pwa,1);
    req.onupgradeneeded=()=>{
      req.result.createObjectStore('sessions',{keyPath:'id'});
      req.result.createObjectStore('images');
    };
    req.onsuccess=()=>resolve(req.result);
    req.onerror=()=>reject(req.error);
  });
  return async(action,value,photo,blob)=>{
    const db=await ready;
    return new Promise((resolve,reject)=>{
      const read=action==='list'||action==='image';
      const tx=db.transaction(['sessions','images'],read?'readonly':'readwrite');
      const sessions=tx.objectStore('sessions'),images=tx.objectStore('images');
      let result,problem;
      tx.oncomplete=()=>resolve(result);
      tx.onabort=()=>reject(problem||tx.error||Error('Storage unavailable.'));
      if(read){
        const request=action==='list'?sessions.getAll():images.get(value);
        request.onsuccess=()=>{result=request.result;};
        return;
      }
      const get=sessions.get(value.id);
      get.onsuccess=()=>{
        const old=get.result;
        if((old?.revision||0)!==value.revision){
          problem=Error('This session changed in another tab. Reopen it from Sessions.');tx.abort();return;
        }
        if(action==='delete'){
          for(const item of old.photos)images.delete(item.id);
          sessions.delete(value.id);
          return;
        }
        const photos=value.photos.slice();
        const index=photo?photos.findIndex(p=>p.id===photo.id):-1;
        if((action==='remove'||action==='replace')&&index<0){
          problem=Error('Photo missing. Reopen the session.');tx.abort();return;
        }
        if(action==='remove')photos.splice(index,1);
        if(action==='add')photos.push(photo);
        if(action==='replace')photos[index]=photo;
        if(action==='remove')images.delete(photo.id);
        if(blob)images.put(blob,photo.id);
        result={...value,photos,updated:Date.now(),revision:value.revision+1};
        sessions.put(result);
      };
    });
  };
}

// A stored ZIP avoids recompressing JPEGs. Read one image at a time for its checksum.
const captureCrcTable=Uint32Array.from({length:256},(_,n)=>{
  for(let i=0;i<8;i++)n=(n>>>1)^((n&1)?0xedb88320:0);
  return n;
});
async function captureArchive(session,read,progress){
  const parts=[],directory=[],encoder=new TextEncoder();
  let offset=0;
  async function entry(name,blob){
    if(!blob)throw Error('A photo is missing. Reopen the session and try again.');
    const path=encoder.encode(name),size=blob.size;
    if(offset+size+30+path.length>0xff000000||directory.length>=65534)throw Error('This ZIP is too large. Export smaller sessions.');
    let crc=0xffffffff;
    for(const byte of new Uint8Array(await blob.arrayBuffer()))crc=(crc>>>8)^captureCrcTable[(crc^byte)&255];
    const header=new DataView(new ArrayBuffer(30+path.length));
    const word=(i,n)=>header.setUint16(i,n,true),long=(i,n)=>header.setUint32(i,n,true);
    long(0,0x04034b50);word(4,20);word(12,33);long(14,~crc);long(18,size);long(22,size);word(26,path.length);
    new Uint8Array(header.buffer,30).set(path);
    const central=new DataView(new ArrayBuffer(46+path.length));
    central.setUint32(0,0x02014b50,true);central.setUint16(4,20,true);
    new Uint8Array(central.buffer,6,26).set(new Uint8Array(header.buffer,4,26));
    central.setUint32(42,offset,true);new Uint8Array(central.buffer,46).set(path);
    directory.push(central);parts.push(header,blob);offset+=header.byteLength+size;
  }
  const {photos,...info}=session,files=[];
  for(const [i,{thumb,id,pass,ext,...details}] of photos.entries()){
    const file='images/'+String(i+1).padStart(5,'0')+'.'+ext;
    progress(i+1);
    await entry(file,await read(id));
    files.push({file,pass:CAPTURE_GUIDES[session.kind][pass][0],...details});
  }
  await entry('capture.json',new Blob([JSON.stringify({format:'drafttour-capture-v1',...info,photos:files},null,2)]));
  const end=new DataView(new ArrayBuffer(22));
  end.setUint32(0,0x06054b50,true);
  for(const pos of [8,10])end.setUint16(pos,directory.length,true);
  end.setUint32(12,directory.reduce((n,d)=>n+d.byteLength,0),true);end.setUint32(16,offset,true);
  return new Blob([...parts,...directory,end],{type:'application/zip'});
}
function captureQuality(pixels){
  let dark=0,bright=0;
  for(let i=0;i<pixels.length;i+=4){
    const light=(pixels[i]+2*pixels[i+1]+pixels[i+2])/4;
    if(light<24)dark++;
    if(light>240)bright++;
  }
  return dark>pixels.length*.15?'Very dark':bright>pixels.length*.15?'Very bright':'';
}
async function captureImage(blob,kind){
  const ext={'image/jpeg':'jpg','image/png':'png','image/webp':'webp'}[blob.type];
  if(!ext||blob.size>64*1024*1024)throw Error('Choose a JPEG, PNG or WebP up to 64 MB.');
  const image=await createImageBitmap(blob);
  try{
    const {width,height}=image;
    if(kind==='panorama'&&Math.abs(width/height-2)>.04)throw Error('Choose a stitched 2:1 panorama.');
    const thumb=document.createElement('canvas'),k=180/Math.max(width,height);
    thumb.width=Math.max(1,Math.round(width*k));thumb.height=Math.max(1,Math.round(height*k));
    const pen=thumb.getContext('2d');
    pen.drawImage(image,0,0,thumb.width,thumb.height);
    const warning=captureQuality(pen.getImageData(0,0,thumb.width,thumb.height).data);
    return {width,height,ext,warning,bytes:blob.size,thumb:thumb.toDataURL('image/jpeg',.78)};
  }finally{image.close();}
}

function setupCapture(){
  const dialog=$('captureDialog'),msg=$('capMessage'),video=$('capVideo'),strip=$('capStrip');
  const files=$('capFiles'),single=$('capSingle'),preview=$('capPreview'),ghost=$('capGhost');
  let store,session,pass=0,stream,busy=false,selectedPhoto=null,previewURL,ticket=0;
  const say=text=>{msg.textContent=text;};
  const shots=()=>session.photos.filter(p=>p.pass===pass);
  const originalOnly=()=>['panorama','drone'].includes(session.kind);
  function stop(){
    ticket++;
    stream?.getTracks().forEach(track=>track.stop());
    stream=null;video.srcObject=null;
    $('capLive').hidden=true;
    $('capFrame').hidden=!selectedPhoto;
    $('capStart').parentElement.hidden=false;
    ghost.hidden=true;
  }
  function clearPreview(){
    if(previewURL)URL.revokeObjectURL(previewURL);
    $('capDownload').removeAttribute('href');
    previewURL=null;preview.removeAttribute('src');selectedPhoto=null;
  }
  function controls(){
    $('capHome').hidden=!!session;$('capWork').hidden=!session;
    $('capTitle').textContent=session?.name||'Capture';
    if(!session)return;
    const list=shots(),passes=CAPTURE_GUIDES[session.kind],[label,target,guide]=passes[pass];
    $('capGuide').textContent=guide;
    $('capSummary').textContent=label+' · '+list.length+(target?' / '+target:'')+' · '+session.photos.length+' total';
    const meter=$('capProgress');
    meter.hidden=!target;meter.max=target||1;meter.value=list.length;
    $('capPasses').hidden=passes.length===1;
    $('capPasses').replaceChildren(...passes.map(([name],i)=>{
      const b=document.createElement('button');b.textContent=name;
      b.setAttribute('aria-pressed',String(i===pass));
      b.onclick=()=>switchPass(i);return b;
    }));
    $('capFrame').hidden=!stream&&!selectedPhoto;
    $('capStart').hidden=$('capNative').hidden=originalOnly();
    $('capLive').hidden=!stream;
    $('capStart').parentElement.hidden=!!stream;
    $('capShoot').hidden=!!selectedPhoto;$('capReview').hidden=!selectedPhoto;
    $('capRetake').textContent=originalOnly()?'Replace':'Retake';
    preview.hidden=!selectedPhoto;video.hidden=!stream;
    $('capNext').hidden=pass===passes.length-1;
    $('capExport').disabled=!session.photos.length;
    $('capOverlay').disabled=!list.length;
    ghost.hidden=!stream||!list.length||$('capOverlay').getAttribute('aria-pressed')!=='true';
    if(!ghost.hidden)ghost.src=list.at(-1).thumb;
    strip.replaceChildren(...list.map((photo,i)=>{
      const b=document.createElement('button'),img=document.createElement('img'),badge=document.createElement('b');
      img.src=photo.thumb;img.alt='Photo '+(i+1);img.loading='lazy';
      badge.textContent=(i+1)+(photo.warning?' !':'');b.append(img,badge);
      b.setAttribute('aria-pressed',String(photo===selectedPhoto));
      b.onclick=()=>run(async()=>{
        stop();clearPreview();
        const blob=await store('image',photo.id);
        if(!blob)throw Error('Photo missing. Reopen the session.');
        selectedPhoto=photo;previewURL=URL.createObjectURL(blob);preview.src=previewURL;
        $('capDownload').href=previewURL;
        $('capDownload').download='photo-'+(session.photos.indexOf(photo)+1)+'.'+photo.ext;
        controls();say([photo.width+' × '+photo.height,photo.warning].filter(Boolean).join(' · '));
      });
      return b;
    }));
  }
  function switchPass(i){
    clearPreview();pass=i;controls();say('');
  }
  async function run(fn){
    if(busy)return;
    busy=true;say('');
    $('capWork').inert=$('capHome').inert=true;
    try{store??=captureStore();await fn();}
    catch(e){
      if(e.name==='QuotaExceededError')say('Device storage full. Export your saved shots and free space.');
      else say(e.message||'Could not save on this device.');
    }finally{
      busy=false;$('capWork').inert=$('capHome').inert=false;
    }
  }
  function resume(row){
    session=row;pass=row.photos.at(-1)?.pass||0;
    $('capOverlay').setAttribute('aria-pressed','false');
    controls();dialog.scrollTop=0;
  }
  async function home(){
    stop();clearPreview();session=null;controls();
    const shelf=$('capSessions');shelf.replaceChildren();
    const rows=await store('list');
    if(!rows.length)shelf.textContent='No sessions yet.';
    for(const row of rows.sort((a,b)=>b.updated-a.updated)){
      const line=document.createElement('div'),label=document.createElement('span'),meta=document.createElement('small');
      line.className='capBar';label.translate=false;label.textContent=row.name;
      meta.textContent=[row.project,row.floor,row.room,row.kind,row.photos.length+' photos',new Date(row.updated).toLocaleDateString()].filter(Boolean).join(' · ');
      label.append(meta);line.append(label);
      const open=document.createElement('button'),del=document.createElement('button');
      open.textContent='Open';open.onclick=()=>{say('');resume(row);};
      del.textContent='Delete';del.onclick=()=>run(async()=>{
        if(!await askFirst('Delete “'+row.name+'” and its '+row.photos.length+' photos from this device?',{yes:'Delete',danger:true}))return;
        await store('delete',row);await home();
      });
      line.append(open,del);shelf.append(line);
    }
    dialog.scrollTop=0;
  }
  $('openCapture').hidden=false;
  $('openCapture').onclick=()=>{
    if(busy||dragging()||orbit)return;
    if(walking)stopSteps();
    $('capProject').textContent=[all.name,M.title,designName].filter(Boolean).join(' · ');
    $('capRoom').replaceChildren(new Option('No room selected',''),...plan.rooms.map(r=>new Option(r.name,r.name)));
    $('capName').value=$('capFeature').value=$('capLength').value='';
    dialog.showModal();run(home);
  };
  $('capPlan').onclick=()=>{dialog.close();$('importFile').click();$('planCamera').click();};
  $('capNew').onclick=()=>run(async()=>{
    const name=$('capName').value.trim(),feature=$('capFeature').value.trim(),mm=Number($('capLength').value);
    if(!name)return say('Enter a session name.');
    if((feature||$('capLength').value)&&(!feature||!Number.isFinite(mm)||mm<=0))return say('Give the measured feature and its positive length, or leave both blank.');
    const row={id:captureId(),name,kind:$('capKind').value,project:all.name,design:designName,
      floor:M.title||'Floor '+(floor+1),room:$('capRoom').value,created:Date.now(),revision:0,photos:[],
      reference:feature?{feature,mm}:null};
    resume(await store('create',row));
  });
  $('capClose').onclick=()=>dialog.close();
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=()=>{stop();clearPreview();};
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  window.addEventListener('pagehide',stop);
  $('capBack').onclick=()=>run(home);
  $('capNext').onclick=()=>switchPass(pass+1);
  $('capOverlay').onclick=()=>{
    const toggle=$('capOverlay');toggle.setAttribute('aria-pressed',String(toggle.getAttribute('aria-pressed')!=='true'));controls();
  };
  $('capStop').onclick=stop;
  $('capStart').onclick=async()=>{
    if(stream)return;
    const requested=++ticket;
    say('Opening camera…');
    try{
      const media=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:'environment'},width:{ideal:3840},height:{ideal:2160}}});
      if(requested!==ticket||!dialog.open||document.hidden){media.getTracks().forEach(track=>track.stop());return;}
      stream=media;video.srcObject=stream;controls();
      stream.getVideoTracks()[0].onended=()=>{if(stream===media)stop();};
      await video.play();
      if(requested===ticket)say('');
    }catch{
      if(requested!==ticket)return;
      stop();say('Live camera unavailable. Allow camera access on HTTPS, use Take photo or add existing photos.');
    }
  };
  async function save(blob,source){
    const data=await captureImage(blob,session.kind);
    const bytes=session.photos.reduce((sum,item)=>sum+item.bytes,0)+blob.size-(selectedPhoto?.bytes||0);
    if(bytes>0xfe000000||(!selectedPhoto&&session.photos.length>=65000)){
      throw Error('Session at ZIP limit. Export and start a new session.');
    }
    const photo={...data,id:selectedPhoto?.id||captureId(),pass,source,added:Date.now()};
    session=await store(selectedPhoto?'replace':'add',session,photo,blob);
    clearPreview();
    return data.warning;
  }
  $('capShutter').onclick=()=>run(async()=>{
    if(!stream||!video.videoWidth)return say('Wait for the live view.');
    const frame=document.createElement('canvas');
    frame.width=video.videoWidth;frame.height=video.videoHeight;
    frame.getContext('2d').drawImage(video,0,0);
    const blob=await new Promise(resolve=>frame.toBlob(resolve,'image/jpeg',.95));
    if(!blob)throw Error('Could not capture this frame.');
    const warning=await save(blob,'live');
    controls();strip.scrollLeft=strip.scrollWidth;
    say(warning?warning+' · Check the last photo.':'Photo saved on device.');
  });
  $('capNative').onclick=()=>{stop();single.click();};
  $('capAdd').onclick=()=>{stop();files.multiple=true;files.click();};
  $('capRetake').onclick=()=>{files.multiple=false;(originalOnly()?files:single).click();};
  files.onchange=single.onchange=e=>{
    const input=e.target,items=Array.from(input.files);input.value='';
    if(!items.length)return;
    run(async()=>{
      let saved=0,failed='';
      for(const file of items){
        if(!dialog.open)break;
        say('Saving '+(saved+1)+' of '+items.length+'…');
        try{await save(file,input===single?'camera':'import');saved++;}
        catch(error){
          if(error.name==='QuotaExceededError'){controls();throw error;}
          failed=error.message;
        }
      }
      controls();strip.scrollLeft=strip.scrollWidth;
      say(saved+' saved on device.'+(failed?' '+(items.length-saved)+' skipped. '+failed:''));
    });
  };
  $('capReturn').onclick=()=>switchPass(pass);
  $('capRemove').onclick=()=>run(async()=>{
    if(!await askFirst('Remove this photograph from the session?',{yes:'Remove',danger:true}))return;
    session=await store('remove',session,selectedPhoto);
    switchPass(pass);
  });
  $('capExport').onclick=()=>run(async()=>{
    stop();
    const archive=await captureArchive(session,id=>store('image',id),i=>{
      if(!dialog.open)throw Error('Export cancelled.');
      say('Packing '+i+' of '+session.photos.length+'…');
    });
    if(!dialog.open)return;
    const a=document.createElement('a');
    a.download=(session.name.replace(/[^a-z0-9_-]+/gi,'-')||'capture')+'.zip';
    a.href=URL.createObjectURL(archive);a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),60000);
    say('ZIP ready. Check the download before deleting your originals.');
  });
}
