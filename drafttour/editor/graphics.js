// Three prepares every object again for a camera it has not seen, and keeps what it made for the ones before.
// So a scene is always drawn with the same camera, moved to where the new one is.
function drawWorld(renderer,world,camera){
  const kept=world.userData.cameras??={},eye=kept[camera.type]??=new camera.constructor();
  renderer.render(world,eye.copy(camera));
}
// Studio renders on demand. Count at most one draw per display frame, and
// sample a short stretch of idle frames to detect a throttled display.
function setupPreviewGraphics(){
  const select=$('previewQuality'),note=$('previewDetail');
  let active=false,pending=false,passive=false,idle=0,shadowSize=2048;
  const control=setupQuality({
    rend:null,viewport:()=>canvas,select,key:'drafttour-preview-quality',most:2048,
    daylight:{detail:n=>{shadowSize=n;}},
    redraw:()=>{} // Apply to the current renderer and scene in size(), including after device loss.
  });
  function repaint(){
    passive=true;
    try{paint();}finally{passive=false;}
  }
  const choose=select.onchange;
  select.onchange=()=>{
    choose();
    active=false;
    repaint();
  };
  function sample(now){
    pending=false;
    if(!scene||canvas.hidden||control.state().mode!=='auto')return;
    const before=control.state();
    control.frame(now,active);
    const after=control.state();
    idle=active?0:idle+1;
    active=false;
    if(before.ratio!==after.ratio||before.simple!==after.simple)repaint();
    if(idle<42||after.ratio!==after.sharp)schedule();
  }
  function schedule(){
    if(pending)return;
    pending=true;
    requestAnimationFrame(sample);
  }
  function size(w,h){
    control.resize();
    const q=control.state();
    if(!passive&&q.mode==='auto'){
      active=true;
      schedule();
    }
    const data=scene.userData,n=Math.min(shadowSize,textureLimit(renderer));
    if(data.daylight&&data.daylight.sun.shadow.mapSize.x!==n){
      data.daylight.detail(n);
      data.daylight.sun.shadow.needsUpdate=true;
      renderer.shadowMap.needsUpdate=true;
    }
    if(renderer.getPixelRatio()!==q.ratio)renderer.setPixelRatio(q.ratio);
    if(canvas.width!==Math.floor(w*q.ratio)||canvas.height!==Math.floor(h*q.ratio))renderer.setSize(w,h,false);
    const text=(q.mode==='auto'?'Auto · ':'')+Math.round(100*q.ratio/q.sharp)+'% resolution · '+
      (q.simple?'Simpler shadows and reflections':'Full detail')+' · Studio only';
    if(note.textContent!==text)note.textContent=text;
    return q;
  }
  return {size,repaint,state:control.state};
}
