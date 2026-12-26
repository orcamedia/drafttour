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
  world.environmentIntensity=nightPreview ? .16 : 1;
  daylight.update(all.sun,settings,live,fittings);
  if(lamp)setLampSurface(lamp,settings.lamps);
  for(const shade of shades||[])setLampShade(shade,settings.lamps);
  for(const o of world.children) o.userData.night?.(nightPreview);                                // the lamps of the garden
  if(world.userData.halo)setHalo(world.userData.halo,settings.lamps);
  for(const material of materials) material.envMapIntensity=.55*settings.sky;
  world.background=live?daylightSky(THREE,settings):null;
  if(renderer){
    renderer.toneMappingExposure=settings.exposure;
    if(recast) renderer.shadowMap.needsUpdate=true;
  }
}
function syncLighting(){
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
    updateLighting(scene,walking||!!wallView,previousSun!==all.sun);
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
  (open?$('closeLighting'):$('browseLighting')).focus({preventScroll:true});
}
function setupLighting(){
  bindTimeOfDay($,night=>{
    nightPreview=night;
    $('dayControls').hidden=night;
    $('nightNote').hidden=!night;
    if(scene&&!canvas.hidden){
      updateLighting(scene,walking||!!wallView);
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
