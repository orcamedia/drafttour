// Shared by Walk in the editor and the standalone tour. The original lens and
// exposure remain in effect until a project chooses different settings.
function walkLens(settings,aspect,usual){
  return settings?.fov===undefined?usual:Math.min(100,settings.fov+(aspect<1?14:0));
}
function walkTone(T,settings){
  if(settings?.tone==='agx')return T.AgXToneMapping;
  if(settings?.tone==='neutral')return T.NeutralToneMapping;
  return T.ACESFilmicToneMapping;
}

// Estimate daylight entering the field of view from the angular size of nearby
// openings. No frame readback. A room's authored brightness stays the baseline.
function windowMeter(windows){
  const openings=windows.filter(w=>!w.hatch).map(({at:[a,b,c,d],pose,z0,z1})=>{
    const x=(a+c)/2,z=(b+d)/2,angle=(pose?.[2]||0)*Math.PI/180;
    return [(pose?.[0]||0)+x*Math.cos(angle)-z*Math.sin(angle),
      (pose?.[1]||0)+z*Math.cos(angle)+x*Math.sin(angle),
      Math.max(c-a,d-b)*Math.max(0,z1-z0)];
  });
  return (x,z,yaw,pitch,light)=>{
    const dx=-Math.sin(yaw),dz=-Math.cos(yaw);
    let area=0;
    for(const [a,b,size] of openings){
      const u=a-x,v=b-z,r=Math.max(300,Math.hypot(u,v));
      if(r>7000)continue;
      const facing=Math.max(0,(dx*u+dz*v)/r)*Math.cos(pitch);
      area+=Math.min(1,size/(r*r))*facing**4;
    }
    const daylight=light.night?0:(light.sky+light.direct)*.5;
    const level=daylight*(.4+Math.min(1.5,area))+.3*Math.min(1,light.lamps);
    return Math.max(.68,Math.min(1.35,1.12/Math.sqrt(.44+level)));
  };
}
function eyeAdapt(from,to,seconds){
  return from+(to-from)*(1-Math.exp(-seconds*(from<to?2.2:5)));
}

// Smoked and frosted panes use the renderer's scene-colour pass, which draws everything twice. Keep lightweight
// reflective glass available on devices where a second pass costs too much. Clear glass changes nothing of what is
// behind it, so there its reflections are laid over the picture, and everything is drawn once.
function walkGlass(T,s,original,rend){
  if(!s?.glass&&!s?.reflections)return original();
  if(s.glass==='clear'){
    const m=laidLight(T,new T.MeshPhysicalMaterial({color:0,roughness:.045,ior:s.ior??1.5,   // a pane is a thin box: one side of it faces the eye
      transparent:true,blending:T.AdditiveBlending,depthWrite:false}),rend);
    Object.assign(m.userData,{pane:true,transmit:false,alpha:1,physical:false});
    return m;
  }
  const smoke=s.glass==='smoke',soft=s.glass==='frosted';
  const m=new T.MeshPhysicalMaterial({
    color:smoke?0x93afb7:0xf5fcff,roughness:soft ? .46:.045,
    ior:s.ior??1.5,thickness:(s.thickness??10)/1000,
    attenuationDistance:smoke ? .025:1,attenuationColor:smoke?0x6799ab:0xe8ffff,
    side:T.DoubleSide,depthWrite:false
  });
  m.userData.pane=true;
  m.userData.transmit=!!s.glass;
  m.userData.alpha=soft ? .72:smoke ? .38:.16;
  glassQuality(m,false);
  return m;
}
function glassQuality(m,quick){
  const pass=m.userData.transmit&&!quick;
  if(m.userData.physical===pass)return;
  m.userData.physical=pass;
  m.transmission=pass?1:0;
  m.transparent=!pass;
  m.opacity=pass?1:m.userData.alpha;
  m.needsUpdate=true;
}

// Only one room is retained. Capture one cube face per frame with the panes
// hidden and the ordinary environment on shiny objects, avoiding feedback.
function walkProbe(T,rend,scene,settings){
  let cube,eye,job,done,maker,soft,failed=false,quick=false;       // soft: the capture, blurred for every roughness
  const shiny=new Set(),panes=new Set(),origin=new T.Vector3();
  scene.traverse(o=>{
    const m=o.material;
    if(!m?.isMeshStandardMaterial)return;
    if(m.userData.pane)panes.add(o);
    if(settings.reflections&&!m.userData.water&&(!m.envMap||m.userData.scenery)&&(m.userData.pane||!settings.glassOnly&&(m.roughness<.43||m.metalness>.35)))shiny.add(m);
  });
  function bind(map){
    for(const m of shiny){
      if(m.envMap===map)continue;
      m.userData.room=!!map;
      if(map){                                           // the room has the scenery in it, behind its windows, and is never turned
        m.envMap=map;
        m.envMapRotation.y=0;
        m.envMapIntensity=m.userData.scenery?.own??m.userData.share??m.envMapIntensity;
        m.needsUpdate=true;
      }else showScenery(m);
    }
  }
  // Kept until the tour ends or the graphics card is lost: a WebGPURenderer can still hold on to a picture that nothing shows any more, and draws nothing at
  // all once that is gone
  function rest(){
    if(done||job)bind(null);
    done=job=null;
  }
  function clear(){
    bind(null);
    cube?.dispose();
    soft?.dispose();
    maker?.dispose();
    cube=eye=job=done=maker=soft=null;
  }
  function side(index){
    const old=rend.getRenderTarget(),face=rend.getActiveCubeFace?.()||0,visible=[];
    try{
      for(const mesh of panes)if(mesh.visible){visible.push(mesh);mesh.visible=false;}
      rend.setRenderTarget(cube,index);
      rend.render(scene,eye.children[index]);
    }finally{
      rend.setRenderTarget(old,face);
      for(const mesh of visible)mesh.visible=true;
    }
  }
  function draw(position,key,fast=false){
    if(fast!==quick){
      quick=fast;
      for(const mesh of panes)glassQuality(mesh.material,fast);
    }
    if(!position||failed||!shiny.size||rend.xr?.isPresenting){
      rest();
      return false;
    }
    if(done===key&&origin.distanceToSquared(position)<4)return false;
    try{
      if(!cube){
        cube=new T.WebGLCubeRenderTarget(128,{type:T.HalfFloatType});
        eye=new T.CubeCamera(.05,80,cube);
        eye.coordinateSystem=rend.coordinateSystem;
        eye.updateCoordinateSystem();
      }
      if(!job||job.key!==key){
        origin.copy(position);                            // what was shown stays until the new picture is there, or glass would flash
        eye.position.copy(origin);
        eye.updateMatrixWorld(true);
        job={key,step:0};
        done=null;
      }
      side(job.step++);
      if(job.step<6)return true;
      // Made here: the copy that Three keeps of a cube can stay that of the capture before
      maker??=new (rend.isWebGPURenderer?T.WebGPUPMREMGenerator:T.PMREMGenerator)(rend);
      soft=maker.fromCubemap(cube.texture,soft||null);
      bind(soft.texture);
      done=key;
      job=null;
    }catch(error){
      clear();
      failed=true;
      console.warn('Room reflections unavailable. Keeping the environment.',error);
    }
    return false;
  }
  return {draw,clear,refresh(){done=job=null;}};
}
