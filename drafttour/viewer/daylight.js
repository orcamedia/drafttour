// World coordinates are metres, +X right, +Y up, +Z down the plan.
const defaultSun=[-15.8,15,13.4];
// web.daylight() supplies lightDefaults from the same settings as the bake.
// Only the glass or diffuser emits. Keep the housing lit by its surroundings.
function setLampSurface(material,intensity){
  material.color.setHex(intensity>0 ? 0xffdfa0 : 0xffffff);
  material.emissive.setHex(0xffc35c);
  material.emissiveIntensity=3.5*intensity;
}

// The glow of hidden strips on a ceiling, for a view without baked light: brightest at the strip, fading to nothing.
function haloMesh(T,halos){
  const spots=[],colors=[],n=8;
  for(const {p:[a,b,c,d],c:tint} of halos){
    const at=(u,v)=>[0,1,2].map(k=>(a[k]+(b[k]-a[k])*u)*(1-v)+(d[k]+(c[k]-d[k])*u)*v);
    for(let i=0;i<n;i++)for(const [u,j] of [[0,i],[1,i],[1,i+1],[0,i],[1,i+1],[0,i+1]]){
      spots.push(...at(u,j/n));colors.push(...tint.map(v=>v*(1-j/n)**2));
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(spots,3));
  g.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  return new T.Mesh(g,new T.MeshBasicMaterial({vertexColors:true,transparent:true,blending:T.AdditiveBlending,depthWrite:false,side:T.DoubleSide}));
}
const setHalo=(material,intensity)=>material.color.setScalar(.75*Math.min(1.5,intensity));

// A shade of fabric or glass keeps its own colour and is lit from inside while the lamp is on.
function setLampShade(material,intensity){
  material.emissive.copy(material.color).multiply({r:1,g:.86,b:.66});
  material.emissiveMap=material.map;
  material.emissiveIntensity=.85*intensity;
}

// Night is a temporary view. Keep the saved sun, brightness and lamp settings intact.
function previewLighting(day,night){
  const settings={...lightDefaults,...day,night:false}; // in a plan, night asks for baked light by night as well
  if(!night)return settings;
  return {...settings,night:true,direct:0,sky:.16,lamps:settings.lamps||1};
}
function bindTimeOfDay(get,change){
  function select(night){
    get('viewDay').setAttribute('aria-pressed',String(!night));
    get('viewNight').setAttribute('aria-pressed',String(night));
    change(night);
  }
  get('viewDay').onclick=()=>select(false);
  get('viewNight').onclick=()=>select(true);
}
function daylightSky(T,settings){
  if(settings.night)return new T.Color(0x152847);
  const {direct,sky,warmth}={...lightDefaults,...settings};
  return new T.Color(0xcce5fa).lerp(new T.Color(0xffc18a),warmth*warmth)
    .multiplyScalar(.15+.7*sky+.5*direct);
}

// Use a small, spatially distributed set of fittings for the live preview.
// Full area lighting and bounced light are computed by the optional Blender bake.
function liveFittings(lights,styled=true){
  const pool=lights.filter(l=>(l.g==='ceil'||(styled&&l.fixture&&l.g==='style'))&&!l.bake&&l.dir[1]<-.5).sort((a,b)=>b.e-a.e);
  const chosen=[];
  while(pool.length&&chosen.length<4){
    const light=pool.shift();
    chosen.push(light);
    const score=l=>Math.min(...chosen.map(q=>Math.hypot(q.p[0]-l.p[0],q.p[2]-l.p[2])))*Math.sqrt(l.e);
    pool.sort((a,b)=>score(b)-score(a));
  }
  return chosen;
}

// The shadows of the sun on the ground around a building, for a tour with baked light, which has no sun of its own. They are drawn once, from above, into a
// picture that the grounds are multiplied with, so that walking there costs nothing. grounds: the meshes, casters: what stands in the sun, box: left, top,
// right and bottom in metres. A ground keeps as much light in the shade as its colours give it without the sun: see SITE in app.js. rend: a WebGLRenderer
function sunShade(T,rend,{grounds,casters,box:[a,b,c,d],high,sun,size}){
  const wide=c-a, deep=d-b, up=new T.Vector3(...sun).normalize(), k=.5*up.y/(.58+.5*up.y), w=wide>=deep?size:Math.round(size*wide/deep), h=wide>=deep?Math.round(size*deep/wide):size;
  const target=new T.WebGLRenderTarget(w,h,{generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter}), map=target.texture;
  map.channel=2;map.anisotropy=4;
  for(const {geometry:g} of grounds){
    const p=g.attributes.position, uv=new Float32Array(p.count*2);
    for(let i=0;i<p.count;i++){uv[i*2]=(p.getX(i)-a)/wide;uv[i*2+1]=(d-p.getZ(i))/deep;}
    g.setAttribute('uv2',new T.BufferAttribute(uv,2));
  }
  for(const m of new Set(grounds.map(q=>q.material))){m.aoMap=map;m.aoMapIntensity=0;m.needsUpdate=true;}
  function draw(){
    const strips=[], scene=new T.Scene(), white=new T.MeshLambertMaterial(), made=[white], light=new T.DirectionalLight(0xffffff,Math.PI*k/up.y), reach=Math.hypot(wide,deep,high)*.52;
    scene.background=new T.Color(1,1,1);scene.add(new T.AmbientLight(0xffffff,Math.PI*(1-k)),light,light.target);
    light.target.position.set((a+c)/2,0,(b+d)/2);light.position.copy(up).multiplyScalar(reach*2+high).add(light.target.position);
    light.castShadow=true;light.shadow.mapSize.set(size,size);light.shadow.radius=2;light.shadow.bias=-.0003;light.shadow.normalBias=.03;
    Object.assign(light.shadow.camera,{left:-reach,right:reach,top:reach,bottom:-reach,near:.05,far:reach*4+high*2});
    const put=(m,material)=>{m.updateWorldMatrix(true,false);const q=new T.Mesh(m.geometry,material);q.matrixAutoUpdate=false;q.matrix.copy(m.matrixWorld);scene.add(q);return q;};
    for(const m of grounds) put(m,white).receiveShadow=true;
    for(const m of casters){                                        // they throw a shadow, and are not in the picture themselves
      const {map=null,alphaTest=0,side}=m.material, ghost=new T.MeshBasicMaterial({map,alphaTest,side,colorWrite:false,depthWrite:false});
      made.push(ghost);put(m,ghost).castShadow=true;
    }
    // the ground beyond the picture takes the colour of its edge, so there is no shadow there
    const plain=new T.MeshBasicMaterial(), rim=4*wide/w;made.push(plain);
    for(const [x,z,l,m] of [[a,(b+d)/2,rim,deep],[c,(b+d)/2,rim,deep],[(a+c)/2,b,wide,rim],[(a+c)/2,d,wide,rim]]){const q=new T.Mesh(new T.PlaneGeometry(l,m).rotateX(-Math.PI/2),plain);q.position.set(x,high+20,z);strips.push(q.geometry);scene.add(q);}
    const eye=new T.OrthographicCamera(-wide/2,wide/2,deep/2,-deep/2,.1,high+60);
    eye.position.set((a+c)/2,high+30,(b+d)/2);eye.up.set(0,0,-1);eye.lookAt(eye.position.x,0,eye.position.z);
    const {enabled,needsUpdate,type}=rend.shadowMap, was=rend.getRenderTarget(), xr=rend.xr.enabled;
    Object.assign(rend.shadowMap,{enabled:true,needsUpdate:true,type:T.PCFShadowMap});rend.xr.enabled=false;
    rend.setRenderTarget(target);rend.render(scene,eye);rend.setRenderTarget(was);
    Object.assign(rend.shadowMap,{enabled,needsUpdate,type});rend.xr.enabled=xr;
    light.shadow.map?.dispose();for(const m of [...made,...strips]) m.dispose();
  }
  const at=(x,z)=>{const q=new Uint8Array(4);rend.readRenderTargetPixels(target,Math.floor((x-a)/wide*w),Math.floor((d-z)/deep*h),1,1,q);return q[0]/255;}; // how much light the ground has there: 1 in the sun
  return {draw,map,at,show:on=>{for(const m of new Set(grounds.map(q=>q.material))) m.aoMapIntensity=on?1:0;}};
}

function createDaylight(T,scene,width,depth,height,resolution){
  const sky=new T.HemisphereLight(0xe3efff,0xd9c3a3);
  const sun=new T.DirectionalLight();
  const center=new T.Vector3(width/2,height/2,depth/2);
  // Enclose the whole building at every azimuth, including upper storeys.
  const radius=Math.hypot(width,depth,height)*.52;
  sun.target.position.copy(center);
  const home=center.clone(); let wide=radius;
  sun.castShadow=true;
  const shadow=sun.shadow;
  shadow.mapSize.set(resolution,resolution);
  Object.assign(shadow.camera,{left:-radius,right:radius,top:radius,bottom:-radius,near:.05,far:radius*3.1});
  shadow.camera.updateProjectionMatrix();
  shadow.bias=-.00012;
  // How fine the shadows are drawn. Fewer pixels are faster.
  function detail(size){
    shadow.mapSize.set(size,size);
    shadow.normalBias=Math.min(size<resolution?.05:.025,radius*2/size);
    shadow.map?.dispose();
    shadow.map=null;
  }
  shadow.normalBias=Math.min(.025,radius*2/resolution);
  scene.add(sky,sun,sun.target);
  const lamps=[];
  // What the shadows cover: the building, or the whole plot when it is seen from outside. box: left, top, right, bottom and height in metres, or nothing for the building
  function reach(box){
    center.copy(box?new T.Vector3((box[0]+box[2])/2,box[4]/2,(box[1]+box[3])/2):home);
    wide=box?Math.hypot(box[2]-box[0],box[3]-box[1],box[4])*.52:radius;
    sun.target.position.copy(center);
    Object.assign(shadow.camera,{left:-wide,right:wide,top:wide,bottom:-wide,far:wide*3.1});
    shadow.camera.updateProjectionMatrix();
    shadow.normalBias=Math.min(shadow.mapSize.x<resolution?.05:.025,wide*2/shadow.mapSize.x);
  }
  function update(direction,settings,walk,fittings=[],level=0){
    const s={...lightDefaults,...settings};
    sun.position.fromArray(direction||defaultSun).setLength(wide*2).add(center);
    sun.color.setRGB(1,1-.45*s.warmth,1-.8*s.warmth);
    sun.intensity=(walk?5:2.6)*s.direct;
    shadow.radius=.5+3.5*s.softness;
    sky.color.setHex(s.night?0x93b5f0:0xe3efff);
    sky.groundColor.setHex(s.night?0x717b96:0xd9c3a3);
    sky.intensity=(walk?1.5:1.05)*s.sky;
    const active=walk||s.night?fittings:[];
    for(let i=0;i<Math.max(active.length,lamps.length);i++){
      if(!active[i]){lamps[i].intensity=0;continue;} // it stays: with another number of lights every material has to be prepared again
      const {p,c,e,dir,spread}=active[i];
      if(!lamps[i]){
        const lamp=new T.SpotLight(0xffffff,1,5,Math.PI*.36,.8,2);
        lamps.push(lamp);
        scene.add(lamp,lamp.target);
      }
      const lamp=lamps[i];
      lamp.position.fromArray(p);
      lamp.position.y+=level-.06;
      lamp.target.position.fromArray(dir).add(lamp.position);
      lamp.color.fromArray(c);
      // a cone is brighter in its middle than light that goes everywhere, though less so than a real one: only a few lamps stand for all of them here
      lamp.angle=spread?spread/2:Math.PI*.36;
      lamp.penumbra=spread?1:.8;
      lamp.intensity=Math.min(16,e*.35)*s.lamps*(spread?Math.min(2.5,Math.PI*.36/lamp.angle):1);
    }
  }
  return {update,detail,reach,sun,sky,lamps};
}

// Shared reflection environment for glass, polished stone and metal.
function reflectionStudio(T,rend){
  const e = new T.Scene(), add = (c, w, h, l, x, y, z) => { const m = new T.Mesh(new T.BoxGeometry(w, h, l), new T.MeshBasicMaterial({ color: c, side: T.BackSide })); m.material.color.multiplyScalar(w > 9 ? 1 : 7); if (w < 9) m.material.side = T.FrontSide; m.position.set(x, y, z); e.add(m); };
  add(0x8d8880, 10, 5, 10, 0, 0, 0); add(0xffffff, 6, .1, 1, 0, 2.3, -2); add(0xffffff, 6, .1, 1, 0, 2.3, 2); add(0xfff4e4, .1, 3, 6, -4.8, 0, 0);
  const Generator = rend.isWebGPURenderer ? T.WebGPUPMREMGenerator : T.PMREMGenerator;
  const pm = new Generator(rend); const target = pm.fromScene(e, .04); pm.dispose();
  for(const mesh of e.children){mesh.geometry.dispose();mesh.material.dispose();}
  return target;
}
