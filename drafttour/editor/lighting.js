// Lighting belongs to the whole project. Only the view and fittings change by floor.
const lightPresets={
  Morning:[80,23,.95,.95,.72,.32,.7,1],
  Noon:[165,65,1.25,1.1,.18,.15,.45,.95],
  Sunset:[265,11,.92,.55,.98,.55,1.25,1.08],
  Overcast:[195,40,.08,1.45,.08,1,.8,1.05]
};
const lightFields={
  bearing:['Sun direction',0,359],altitude:['Elevation',1,89],
  direct:['Sunlight',0,200],sky:['Sky fill',0,200],warmth:['Warmth',0,100],
  softness:['Shadow softness',0,100],lamps:['Lamp intensity',0,200],exposure:['Exposure',50,200]
};
const editorPanorama=panoramaView(THREE);
const envDefaults={rotation:0,intensity:1,brightness:1,contact:0,occlusion:0,rays:0,haze:0,breeze:0,ripples:0,bounce:0};
let lightingOpen=false,lightGesture=null,nightPreview=false;
function sunAngles(direction){
  const [x,y,z]=direction||defaultSun;
  return {bearing:(Math.round(Math.atan2(x,-z)*180/Math.PI)+360)%360,
    altitude:Math.min(89,Math.max(1,Math.round(Math.atan2(y,Math.hypot(x,z))*180/Math.PI)))};
}
function sunVector(bearing,altitude){
  const a=bearing*Math.PI/180,h=altitude*Math.PI/180;
  return [Math.sin(a)*Math.cos(h),Math.sin(h),-Math.cos(a)*Math.cos(h)].map(v=>+v.toFixed(6));
}
// A preset sets the six values. Whether the finished tour also gets light for the night stays as it was, and so do the ceiling lights.
const presetLighting=values=>({...Object.fromEntries(Object.keys(lightDefaults).map((k,i)=>[k,values[i]])),...(all.lighting?.night?{night:true}:{}),...(all.lighting?.ceiling?{ceiling:all.lighting.ceiling}:{}),...(all.lighting?.beam?{beam:all.lighting.beam}:{})});
function planLighting(){
  const settings=all.lighting||{};
  if(settings.lamps===undefined && (all.floors||[all]).some(f=>f.items?.some(i=>DATA.catalog[i.model]?.lampWatts))){
    return {...settings,lamps:0};
  }
  return settings;
}
function updateLighting(world,live,recast=true){
  const {daylight,fittings,lamp,shades,materials}=world.userData;
  const settings=previewLighting(planLighting(),nightPreview);

  daylight.update(all.sun,settings,live,fittings);
  world.userData.bounce?.(all.environment?.bounce,world.userData.windows,world.userData.tints,all.sun,settings,fittings);
  if(lamp)setLampSurface(lamp,settings.lamps);
  for(const shade of shades||[])setLampShade(shade,settings.lamps);
  for(const o of world.children) o.userData.night?.(nightPreview);                                // the lamps of the garden
  if(world.userData.halo)setHalo(world.userData.halo,settings.lamps);
  for(const material of materials){
    material.envMapIntensity=.55*settings.sky;
    if(material.userData.scenery)material.userData.scenery.own=material.envMapIntensity;
  }
  world.background=live?daylightSky(THREE,settings):null;
  if(live&&all.environment?.haze)airHaze(THREE,world,all.environment.haze,world.background);
  const data=world.userData;
  if(data.openings&&data.beamSun!==all.sun){
    if(data.beam){
      world.remove(data.beam);
      data.beam.geometry.dispose();data.beam.material.dispose();
    }
    data.beam=windowRays(THREE,...data.openings,all.sun||defaultSun);
    data.beamSun=all.sun;
    if(data.beam)world.add(data.beam);
  }
  lightRays(data.beam,live&&all.environment?.rays,settings);
  editorPanorama.apply(world,environment?.texture||null,all.environment,live,nightPreview,()=>{
    if(scene){updateLighting(scene,walking||!!wallView||outsideOn(),false);paint();}
  });
  if(renderer){
    renderer.toneMapping=walkTone(THREE,all.environment);
    world.userData.probe?.refresh();
    if(!world.userData.meter||!walking)renderer.toneMappingExposure=settings.exposure;
    if(recast) renderer.shadowMap.needsUpdate=true;
  }
}
const lensDefaults={fov:'',tone:'aces',auto_exposure:false,reflections:false,glass:'',ior:1.5,thickness:10};
function lensRead(key,value){
  $(key+'Value').textContent=key==='ior'?Number(value).toFixed(2):value+' mm';
}
function changeLens(values,remove=[]){
  const next={...all.environment,...values};
  for(const key of remove)delete next[key];
  for(const key of Object.keys(values))if(next[key]==='')delete next[key];
  remember();
  if(Object.keys(next).length)all.environment=next;
  else delete all.environment;
  refresh();
}
function syncLighting(){
  const env=all.environment||{};
  for(const key of ['textile','casing'])$('interior-'+key).value=env[key]||'';
  const custom=env.fov&&![45,55,65,80].includes(env.fov);
  $('lensCustom').hidden=!custom;
  $('lensCustom').value=custom?env.fov:'custom';
  $('lensCustom').textContent=custom?env.fov+'°':'';
  $('lensPane').hidden=!env.glass;
  for(const [key,initial] of Object.entries(lensDefaults)){
    const input=$('lens-'+key),value=env[key]??initial;
    if(typeof initial==='boolean')input.checked=value;
    else input.value=value;
    if(key==='ior'||key==='thickness')lensRead(key,value);
  }
  $('envImageControls').hidden=!env.image&&!env.preset;
  $('envCustom').hidden=!env.image;
  $('envRemove').hidden=!env.image;
  $('envPreset').value=env.image?'custom':env.preset||'';
  $('envNote').textContent=!env.image?'':env.image.startsWith('data:image/vnd.radiance;')?'Radiance HDR panorama':'Photo panorama';
  for(const [key,value] of Object.entries(envDefaults)){
    const degrees=key==='rotation',v=Math.round((env[key]??value)*(degrees?1:100));
    $('env-'+key).value=v;
    $('env-'+key+'Read').textContent=v+(degrees?'°':'%');
  }
  const angles=sunAngles(all.sun),s={...lightDefaults,...planLighting()};
  for(const key of Object.keys(lightFields)){
    const value=angles[key]??Math.round(100*s[key]);
    $('light-'+key).value=value;
    $('read-'+key).textContent=value+(key in angles?'°':'%');
  }
  $('bakeNight').checked=!!s.night;
  $('ceilingLights').value=ceilingStyle();
  $('ceilingBeam').value=all.lighting?.beam||'even';
  const own=(all.floors||[all]).filter(f=>f.fittings).length, floors=all.floors?.length||1;
  $('ceilingLights').disabled=own===floors;
  $('ceilingNote').hidden=!own;
  $('ceilingNote').textContent=own===floors?'This plan has its own list of ceiling lights. Change them under Services.':'Floors with their own list of ceiling lights keep it. Change those under Services.';
  $('sunCompass').style.transform='rotate('+angles.bearing+'deg)';
  for(const [name,[bearing,altitude,...values]] of Object.entries(lightPresets)){
    const active=bearing===angles.bearing&&altitude===angles.altitude&&Object.keys(lightDefaults).every((k,i)=>s[k]===values[i]);
    $('preset-'+name).setAttribute('aria-pressed',String(active));
  }
}
function changeLight(fn,gesture=null){
  if(!gesture||gesture!==lightGesture) remember();
  lightGesture=gesture;
  const previousSun=all.sun, ceiling=ceilingStyle(), beam=all.lighting?.beam;
  fn();
  historyButtons();
  if(ceiling!==ceilingStyle()||beam!==all.lighting?.beam) return refresh();        // other lights hang in the rooms now, or they shine in another way
  syncLighting();
  if(scene&&!canvas.hidden){
    if(walking) walkVersion=''; // Undo may restore the settings used at the last full redraw.
    updateLighting(scene,walking||!!wallView||outsideOn(),previousSun!==all.sun);
    paint();
  }
}
function showLighting(open){
  lightingOpen=open;
  lightGesture=null;
  $('lightingPanel').hidden=!open;
  $('properties').hidden=open;
  $('browseLighting').setAttribute('aria-expanded',String(open));
  panelTop();
  if(open){
    if(canvas.hidden) mode(true);
    syncLighting();
  }
  (open?$('closeLighting'):launcher('browseLighting')).focus({preventScroll:true});
}
async function panoramaData(file){
  if(file.size>16*1024*1024)throw Error('Choose a file up to 16 MB.');
  if(/\.hdr$/i.test(file.name)){
    const source='data:image/vnd.radiance;base64,'+await asBase64(file);
    radianceMap(THREE,source).dispose();
    return source;
  }
  if(!['image/jpeg','image/png','image/webp'].includes(file.type))throw Error('Use HDR, JPEG, PNG or WebP.');
  const url=URL.createObjectURL(file);
  try{
    const image=new Image();
    image.src=url;
    await image.decode();
    if(image.naturalWidth!==2*image.naturalHeight||image.naturalWidth<8)throw Error('Use a full 2:1 panorama.');
    const c=document.createElement('canvas');
    c.width=Math.min(4096,image.naturalWidth);
    c.height=c.width/2;
    c.getContext('2d').drawImage(image,0,0,c.width,c.height);
    const data=c.toDataURL('image/jpeg',.92);
    if(!data.startsWith('data:image/jpeg;')||data.length>24000000)throw Error('Choose a smaller panorama.');
    return data;
  }finally{URL.revokeObjectURL(url);}
}
function setupLighting(){
  setupSolar();
  $('interiorPreset').onclick=()=>changeLens({bounce:.55,textile:'linen',casing:'classic'});
  $('interiorReset').onclick=()=>changeLens({},['bounce','textile','casing']);
  for(const key of ['textile','casing']){
    const input=$('interior-'+key);
    input.onchange=()=>changeLens({[key]:input.value});
  }
  $('naturePreset').onclick=()=>changeLens({rays:.48,haze:.32,breeze:.32,ripples:.55});
  $('natureClear').onclick=()=>changeLens({},['rays','haze','breeze','ripples']);
  let ticket=0;
  $('envPreset').onchange=()=>{
    const preset=$('envPreset').value;
    if(preset==='custom')return;
    ticket++;
    changeLight(()=>{
      const {image,preset:old,...rest}=all.environment||{};
      all.environment=preset?{...rest,preset}:rest;
    });
  };
  $('envUpload').onclick=()=>$('envFile').click();
  $('envFile').onchange=async e=>{
    const file=e.target.files[0],owner=all,id=++ticket;
    e.target.value='';
    if(!file)return;
    $('envNote').textContent='Reading panorama…';
    try{
      const image=await panoramaData(file);
      if(all===owner&&ticket===id)changeLight(()=>{const {preset,...rest}=all.environment||{};all.environment={...rest,image};});
    }catch(err){if(all===owner&&ticket===id)$('envNote').textContent=err.message;}
  };
  $('envRemove').onclick=()=>changeLight(()=>{ticket++;const {image,...rest}=all.environment;all.environment=rest;});
  $('envReset').onclick=()=>{ticket++;changeLens({},['preset','image','rotation','brightness','intensity','contact','occlusion']);};
  $('filmReset').onclick=()=>changeLens({},Object.keys(lensDefaults));
  $('filmPreset').onclick=()=>changeLens({fov:55,tone:'agx',reflections:true,auto_exposure:true,glass:'clear',ior:1.5,thickness:10});
  for(const [key,initial] of Object.entries(lensDefaults)){
    const input=$('lens-'+key);
    if(key==='ior'||key==='thickness')input.oninput=()=>lensRead(key,input.value);
    input.onchange=()=>{
      let value=input.value;
      if(typeof initial==='boolean')value=input.checked;
      else if(value&&(key==='fov'||typeof initial==='number'))value=Number(value);
      changeLens({[key]:value});
    };
  }
  for(const key of Object.keys(envDefaults)){
    const input=$('env-'+key),shade=['bounce','contact','occlusion','rays','haze','breeze','ripples'].includes(key);
    input.oninput=()=>{
      const value=+input.value/(key==='rotation'?1:100);
      $('env-'+key+'Read').textContent=input.value+(key==='rotation'?'°':'%');
      if(!shade)changeLight(()=>{all.environment={...all.environment,[key]:value};},input);
    };
    input.onchange=()=>{
      lightGesture=null;
      if(shade){remember();all.environment={...all.environment,[key]:+input.value/100};refresh();}
    };
    input.onblur=()=>{lightGesture=null;};
  }
  bindTimeOfDay($,night=>{
    nightPreview=night;
    $('dayControls').hidden=night;
    $('nightNote').hidden=!night;
    if(scene&&!canvas.hidden){
      updateLighting(scene,walking||!!wallView||outsideOn());
      paint();
    }
  });
  $('browseLighting').onclick=()=>showLighting(true);
  $('closeLighting').onclick=()=>showLighting(false);
  $('lightPresets').innerHTML=Object.keys(lightPresets).map(name=>'<button id="preset-'+name+'">'+name+'</button>').join('');
  for(const [name,[bearing,altitude,...values]] of Object.entries(lightPresets)){
    $('preset-'+name).onclick=()=>changeLight(()=>{
      all.sun=sunVector(bearing,altitude);
      all.lighting=presetLighting(values);
    });
  }
  $('lightControls').innerHTML=Object.entries(lightFields).map(([key,[label,min,max]])=>
    '<label for="light-'+key+'">'+label+'</label><output id="read-'+key+'" for="light-'+key+'"></output>'+
    '<input id="light-'+key+'" type="range" min="'+min+'" max="'+max+'">').join('');
  for(const key of Object.keys(lightFields)){
    const input=$('light-'+key);
    input.oninput=()=>changeLight(()=>{
      if(key==='bearing'||key==='altitude'){
        all.sun=sunVector(+$('light-bearing').value,+$('light-altitude').value);
      }else all.lighting={...all.lighting,[key]:+input.value/100};
    },input);
    input.onchange=input.onblur=()=>{lightGesture=null;};
  }
  $('bakeNight').onchange=()=>changeLight(()=>{
    const {night,...rest}=all.lighting||{};
    all.lighting=$('bakeNight').checked?{...rest,night:true}:rest;
  });
  $('ceilingLights').innerHTML=Object.entries(DATA.ceilingLights).map(([key,label])=>'<option value="'+key+'">'+label+'</option>').join('');
  $('ceilingLights').onchange=()=>changeLight(()=>{
    const {ceiling,...rest}=all.lighting||{}, chosen=$('ceilingLights').value;
    all.lighting=chosen==='downlights'?rest:{...rest,ceiling:chosen};
    if(!Object.keys(all.lighting).length) delete all.lighting;
  });
  $('ceilingBeam').innerHTML=DATA.beams.map(key=>'<option value="'+key+'">'+beamWords[key]+'</option>').join('');
  $('ceilingBeam').onchange=()=>changeLight(()=>{
    const {beam,...rest}=all.lighting||{}, chosen=$('ceilingBeam').value;
    all.lighting=chosen==='even'?rest:{...rest,beam:chosen};
    if(!Object.keys(all.lighting).length) delete all.lighting;
  });
  $('resetLighting').onclick=()=>changeLight(()=>{
    for(const key of ['lighting','sun']){
      if(!sheetModel&&raw[key]) all[key]=structuredClone(raw[key]);
      else delete all[key];
    }
  });
}
