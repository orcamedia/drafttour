// Shots are local to the current floor and session. Interpolate angles along
// the short arc, slowing to a stop at each saved composition.
function movieView(points,progress){
  const i=Math.min(points.length-2,Math.floor(progress));
  const a=points[i],b=points[i+1],u=Math.min(1,progress-i),s=u*u*(3-2*u);
  const turn=b.yaw-a.yaw;
  return {x:a.x+(b.x-a.x)*s,y:a.y+(b.y-a.y)*s,pitch:a.pitch+(b.pitch-a.pitch)*s,
    yaw:a.yaw+Math.atan2(Math.sin(turn),Math.cos(turn))*s};
}

function blockedMove(points,clear){
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i],steps=Math.max(1,Math.ceil(Math.hypot(b.x-a.x,b.y-a.y)/40));
    for(let j=0;j<=steps;j++){
      if(!clear(a.x+(b.x-a.x)*j/steps,a.y+(b.y-a.y)*j/steps))return i;
    }
  }
  return 0;
}

function movieRecorder(stream,bits){
  const types=['video/mp4;codecs=avc1.42E028','video/mp4','video/webm;codecs=vp9','video/webm;codecs=vp8','video/webm']
    .filter(type=>MediaRecorder.isTypeSupported?.(type));
  // Some devices advertise a codec but reject it at the chosen dimensions.
  for(const mimeType of types){
    try{return new MediaRecorder(stream,{mimeType,videoBitsPerSecond:bits});}
    catch{ /* try the next supported container */ }
  }
  return new MediaRecorder(stream,{videoBitsPerSecond:bits});
}

function setupWalkMovie(){
  const dialog=$('movieDialog'),move=$('movieMove'),notice=$('movieNotice'),bar=$('movieBar');
  const player=$('moviePlayer'),save=$('movieSave'),points=[];
  let current=null,finishing=false,url='',project=0;
  const supported=()=>!!globalThis.MediaRecorder&&typeof canvas.captureStream==='function';
  const seconds=()=>Number($('movieSeconds').value);
  function sync(){
    const path=move.value==='path',duration=(points.length-1)*seconds();
    $('moviePath').hidden=!path;
    $('moviePace').hidden=move.value==='walk';
    $('movieUndo').disabled=$('movieClear').disabled=!points.length;
    $('movieAdd').disabled=points.length>=31||!view;
    $('movieCount').textContent=points.length+' saved views'+(points.length>1?' · '+duration+' seconds':' · Save at least two views');
    const unavailable=!view||!scene||!renderer||!!walkTimer||finishing||!!current;
    $('moviePreview').disabled=unavailable||path&&(points.length<2||duration>120);
    $('movieStart').disabled=$('moviePreview').disabled||!supported();
    notice.textContent=finishing?'Finishing the video…':unavailable?'Wait for a clear Walk view.':
      path&&duration>120?'Choose a shorter move or remove views to fit two minutes.':
      !supported()?'This browser can preview camera moves but cannot record the canvas. Try a browser with MediaRecorder support.':
      'Recording stays on this device. Download a clip before replacing it.';
  }
  function open(){
    stopSteps();
    sync();
    if(!dialog.open)dialog.showModal();
  }
  function result(chunks,type){
    const format=type.split(';')[0].toLowerCase(),ext=format==='video/mp4'?'mp4':'webm';
    const file=new Blob(chunks,{type:format});
    if(!file.size)return false;
    const next=URL.createObjectURL(file);
    player.src=save.href=next;
    if(url)URL.revokeObjectURL(url);
    url=next;
    save.download=(String(all.name||'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'drafttour')+'-walkthrough.'+ext;
    save.textContent='Download '+ext.toUpperCase()+' · '+(file.size/1048576).toFixed(1)+' MB';
    $('movieResult').hidden=false;
    return true;
  }
  function finish(shot){
    if(shot.done)return;
    shot.done=true;
    for(const track of shot.stream?.getTracks()||[])track.stop();
    finishing=false;
    if(shot.project!==project){sync();return;}
    let message=shot.error;
    if(shot.recorder&&!message){
      const type=shot.chunks[0]?.type||shot.recorder.mimeType||'video/webm';
      if(!result(shot.chunks,type))message='No video frames were received. Try recording a longer clip at 720p.';
    }
    if(shot.reopen&&walking)open();
    else sync();
    if(message)notice.textContent=message;
  }
  function stop(reopen=true){
    const shot=current;
    if(!shot)return;
    current=null;
    shot.reopen=reopen;
    cancelAnimationFrame(shot.frame);
    clearTimeout(shot.timer);
    stopSteps();
    bar.hidden=true;
    canvas.classList.remove('filming');
    $('walkUI').classList.remove('filming','guided');
    if(shot.guided||!shot.recorder)view=shot.original;
    if(shot.recorder&&shot.started){
      finishing=true;
      if(shot.recorder.state!=='inactive')shot.recorder.stop();
    }else finish(shot);
    if(reopen&&walking)paintWalk();
  }
  function start(record){
    if(current||finishing||!walking||!view||!scene||!renderer||walkTimer){sync();return;}
    const original={...view},guided=move.value!=='walk';
    const path=move.value==='pan'?[original,{...original,yaw:view.yaw+Math.PI/3}]:points.slice();
    const pace=seconds(),duration=guided?(path.length-1)*pace:120;
    if(guided){
      if(path.length<2||duration>120)return sync();
      const blocked=blockedMove(path,canStand);
      if(blocked){notice.textContent='Move '+blocked+' is blocked. Save a view at the doorway or around the obstacle.';return;}
    }
    const short=Number($('movieSize').value),long=short*16/9,tall=$('movieShape').value==='tall';
    const shot=current={project,original,guided,width:tall?short:long,height:tall?long:short,chunks:[],version:walkVersion};
    try{
      stopSteps();togglePlacement(false);orbit=null;
      if(insideEdit)insideMode(false);  // a film has its own shape, so a tap would land beside what it shows
      dialog.close();
      canvas.classList.add('filming');
      $('walkUI').classList.add('filming');
      $('walkUI').classList.toggle('guided',guided);
      bar.hidden=false;
      bar.classList.toggle('recording',record);
      // Keep the encoder size constant even if Auto changes quality or the phone rotates.
      renderer.setPixelRatio(1);
      renderer.setSize(shot.width,shot.height,false);
      if(guided)view={...path[0]};
      paintWalk();
      if(record){
        shot.stream=canvas.captureStream(30);
        const rec=shot.recorder=movieRecorder(shot.stream,short===720?5000000:9000000);
        rec.ondataavailable=e=>{if(e.data.size)shot.chunks.push(e.data);};
        rec.onerror=()=>{
          shot.error='The browser could not encode this video. Try 720p or another browser.';
          if(current===shot)stop();
        };
        rec.onstop=()=>{
          if(current===shot)stop();
          finish(shot);
        };
        rec.start(1000);
        shot.started=true;
      }
      const began=performance.now();
      let last=-Infinity;
      const tick=now=>{
        if(current!==shot)return;
        if(!walking||!view||!scene||walkVersion!==shot.version)return stop(false);
        const elapsed=Math.max(0,(now-began)/1000);
        if(now-last>=1000/30-1||elapsed>=duration){
          last=now;
          if(guided)view=movieView(path,elapsed/pace);
          $('movieTime').textContent=(record?'Recording':'Preview')+' · '+Math.floor(elapsed)+' s';
          paintWalk();
        }
        if(elapsed>=duration)return stop();
        shot.frame=requestAnimationFrame(tick);
      };
      shot.timer=setTimeout(()=>{if(current===shot)stop();},duration*1000+250);
      tick(began);
    }catch(error){
      shot.error='Video could not start. Try 720p or another browser.';
      stop();
    }
  }
  dialog.onkeydown=e=>e.stopPropagation();
  $('movieOpen').onclick=open;
  $('movieClose').onclick=()=>dialog.close();
  dialog.onclose=()=>player.pause();
  move.onchange=$('movieSeconds').onchange=sync;
  $('movieAdd').onclick=()=>{if(view&&points.length<31){points.push({...view});sync();dialog.close();}};
  $('movieUndo').onclick=()=>{points.pop();sync();};
  $('movieClear').onclick=()=>{points.length=0;sync();};
  $('moviePreview').onclick=()=>start(false);
  $('movieStart').onclick=()=>start(true);
  $('movieStop').onclick=()=>stop();
  window.addEventListener('keydown',e=>{if(e.key==='Escape'&&current)stop();});
  window.addEventListener('visibilitychange',()=>{
    if(document.hidden)stop(false);
    else if(walking&&scene)paintWalk();
  });
  window.addEventListener('pagehide',()=>stop(false));
  function reset(){
    stop(false);
    points.length=0;
  }
  function changeProject(){
    project++;
    reset();
    if(!url)return;
    player.pause();
    player.removeAttribute('src');
    player.load();
    save.removeAttribute('href');
    $('movieResult').hidden=true;
    URL.revokeObjectURL(url);
    url='';
  }
  return {shot:()=>current,stop,reset,changeProject};
}
