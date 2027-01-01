// World coordinates are metres, +X right, +Y up, +Z down the plan.
const defaultSun=[-15.8,15,13.4];
// web.daylight() supplies lightDefaults from the same settings as the bake.
// Only the glass or diffuser emits. Keep the housing lit by its surroundings.
// alone: with baked light nothing in the scene lights it, so one that is off shows as pale glass by itself, and not black.
function setLampSurface(material,intensity,alone=false){
  const off=alone&&!(intensity>0);
  material.color.setHex(intensity>0 ? 0xffdfa0 : 0xffffff);
  material.emissive.setHex(off ? 0xe9e6df : 0xffc35c);
  material.emissiveIntensity=off ? .8 : 3.5*intensity;
}

// Light laid over what is drawn already. A WebGPURenderer adds it before the picture is made ready for the screen, a WebGLRenderer after that, where the same
// light is far too bright and turns a pool white. There it is added as plain light, and the more there is the less it adds.
function laidLight(T,m,rend){
  if(!rend?.isWebGLRenderer)return m;
  Object.assign(m,{blending:T.CustomBlending,blendSrc:T.OneFactor,blendDst:T.OneMinusSrcColorFactor});
  m.onBeforeCompile=s=>{s.fragmentShader=s.fragmentShader.replace('#include <colorspace_fragment>','gl_FragColor.rgb=min(gl_FragColor.rgb*gl_FragColor.a,vec3(1.));');};
  m.customProgramCacheKey=()=>'laid';
  return m;
}

// The glow of hidden strips on a ceiling, for a view without baked light: brightest at the strip, fading to nothing.
function haloMesh(T,halos,rend){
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
  return new T.Mesh(g,laidLight(T,new T.MeshBasicMaterial({vertexColors:true,transparent:true,blending:T.AdditiveBlending,depthWrite:false,side:T.DoubleSide}),rend));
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

// The sky around a tour, as a picture to multiply the colour of the horizon with: white there, blue overhead, pale near the sun, with thin clouds. So it meets
// the haze over the land without an edge, and is as bright as the plan's light. across: once around, up: from the horizon to straight overhead
function skyPicture(T,sun,across=1536,up=384){
  const c=document.createElement('canvas'), g=c.getContext('2d'), q=g.createImageData(across,up), N=256, soft=t=>t*t*(3-2*t);c.width=across;c.height=up;
  let seed=71;const rnd=()=>(seed=seed*16807%2147483647)/2147483647, dots=Float32Array.from({length:N*N},rnd), dot=(x,y)=>dots[(y&N-1)*N+(x&N-1)];
  const noise=(x,y)=>{const i=Math.floor(x), j=Math.floor(y), u=soft(x-i), v=soft(y-j), a=dot(i,j), b=dot(i,j+1);return a+(dot(i+1,j)-a)*u+(b+(dot(i+1,j+1)-b)*u-a-(dot(i+1,j)-a)*u)*v;};
  const cloud=(x,y)=>{let s=0, k=.5;for(let i=0;i<5;i++){s+=noise(x,y)*k;x=x*2.03+17;y=y*2.03+5;k*=.5;}return s;};
  const l=Math.hypot(...sun), [sx,sy,sz]=sun.map(v=>v/l);
  for(let j=0;j<up;j++){
    const high=(1-(j+.5)/up)**1.5*Math.PI/2, y=Math.sin(high), flat=Math.cos(high), blue=1-Math.exp(-3.4*y);       // finer near the horizon, where one looks
    for(let i=0;i<across;i++){
      const t=(i+.5)/across*2*Math.PI, x=-Math.cos(t)*flat, z=Math.sin(t)*flat, near=Math.max(0,x*sx+y*sy+z*sz), glow=.55*near**24+.25*near**5;
      const k=2.2/(y+.16), veil=soft(Math.min(1,Math.max(0,(cloud(x*k+40,z*k*1.5+40)-.47)/.26)))*Math.min(1,y*7)*.85, w=1-(1-veil)*(1-glow), n=(j*across+i)*4;
      [.2,.42,.78].forEach((v,m)=>{const s=1+(v-1)*blue;q.data[n+m]=255*(s+(1-s)*w)**(1/2.2);});q.data[n+3]=255;
    }
  }
  g.putImageData(q,0,0);const map=new T.CanvasTexture(c);map.colorSpace=T.SRGBColorSpace;map.wrapS=T.RepeatWrapping;map.generateMipmaps=false;map.minFilter=T.LinearFilter;return map;
}
// The sky itself: a ball around the camera that is drawn before everything else, whatever its size. Below the horizon it has the colour of the haze
function skyDome(T,sun){
  const geo=new T.SphereGeometry(20,64,48), p=geo.attributes.position, uv=geo.attributes.uv;
  for(let i=0;i<p.count;i++) uv.setY(i,Math.max(0,Math.asin(Math.min(1,p.getY(i)/20))/(Math.PI/2))**(1/1.5));
  const mesh=new T.Mesh(geo,new T.MeshBasicMaterial({map:skyPicture(T,sun),side:T.BackSide,depthTest:false,depthWrite:false,fog:false}));
  mesh.name='Sky';mesh.renderOrder=-100;mesh.frustumCulled=false;mesh.raycast=()=>{};
  mesh.onBeforeRender=(r,s,camera)=>mesh.matrixWorld.copyPosition(camera.matrixWorld);
  // The haze is laid over the finished picture by a WebGLRenderer, and is part of the light in a WebGPURenderer
  mesh.tint=(colour,rend)=>{const m=mesh.material, plain=!!rend.isWebGLRenderer;if(m.toneMapped===plain){m.toneMapped=!plain;m.needsUpdate=true;}m.color.copy(colour);if(plain) m.color.setRGB(...m.color.toArray().map(v=>Math.min(1,v)));};
  return mesh;
}

// The shadows of the sun around a building, for a tour with baked light, which has no sun of its own. How far the sun reaches is drawn once, as seen from
// the sun, and kept. What lies in the shade loses the part of its colours that came from the sun: see SITE in app.js for those. rend: a WebGLRenderer.
// box: left, top, right and bottom in metres, casters: the meshes that stand in the sun, soft: how blurred the edge of a shadow is, from 0 to 1
const SUNLIT={sky:.26,up:.14,sun:.8}; // the light on what stands outside: from everywhere, from above, and from the sun
function sunShade(T,rend,{box:[a,b,c,d],high,sun,soft=0,size}){
  const up=new T.Vector3(...sun).normalize(), mid=new T.Vector3((a+c)/2,high/2,(b+d)/2), reach=Math.hypot(c-a,d-b,high)*.51, eye=new T.OrthographicCamera(-reach,reach,reach,-reach,.1,reach*2+2);
  eye.position.copy(up).multiplyScalar(reach+1).add(mid);eye.lookAt(mid);eye.updateMatrixWorld();
  const target=new T.WebGLRenderTarget(size,size,{generateMipmaps:false,minFilter:T.NearestFilter,magFilter:T.NearestFilter,depthTexture:new T.DepthTexture(size,size)}), half=new T.Matrix4().set(.5,0,0,.5,0,.5,0,.5,0,0,.5,.5,0,0,0,1);
  const uniforms={shadeMap:{value:target.depthTexture},shadeFrom:{value:half.multiply(eye.projectionMatrix).multiply(eye.matrixWorldInverse)},shadeSun:{value:up},shadeOn:{value:0},shadeFast:{value:0},shadeStep:{value:(1+soft)/size},shadeOff:{value:Math.max(.03,reach*3/size)}};
  // fine: a soft edge, which takes more looks at the picture than one. net: the light that waves throw on the floor of a pool, stronger where the sun comes in
  const tell=(m,fine=true,net=null)=>{m.defines={...m.defines,SHADE_FINE:fine?1:0,SHADE_NET:net?1:0};m.onBeforeCompile=s=>{
    Object.assign(s.uniforms,uniforms,net?{netMap:{value:net},netAt:{value:net.offset}}:{});
    s.vertexShader='uniform mat4 shadeFrom;uniform vec3 shadeSun;uniform float shadeOff;varying vec3 vShade;varying float vDim;varying vec2 vNet;\n'+s.vertexShader.replace('#include <begin_vertex>',`#include <begin_vertex>
vec3 out_=normalize(mat3(modelMatrix)*normal);float face=dot(out_,shadeSun),sky_=${SUNLIT.sky.toFixed(2)}+${SUNLIT.up.toFixed(2)}*out_.y;
vec3 there=(modelMatrix*vec4(position,1.)).xyz;vNet=(there.xz+there.y*.7)/1.7;vDim=sky_/(sky_+${SUNLIT.sun.toFixed(2)}*max(0.,face));vShade=(shadeFrom*vec4(there+out_*shadeOff*sign(face)+shadeSun*shadeOff,1.)).xyz;`);
    s.fragmentShader='uniform highp sampler2D shadeMap;uniform float shadeOn;uniform float shadeFast;uniform float shadeStep;varying vec3 vShade;varying float vDim;varying vec2 vNet;\n#if SHADE_NET==1\nuniform sampler2D netMap;uniform vec2 netAt;\n#endif\nfloat sunAt(vec2 p){return step(vShade.z,texture2D(shadeMap,p).r);}\n'+s.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
float lit=1.;if(shadeOn>0.&&vDim<.995&&vShade.z<1.&&all(greaterThan(vShade.xy,vec2(.002)))&&all(lessThan(vShade.xy,vec2(.998)))){
#if SHADE_FINE==1
if(shadeFast<.5){vec2 part=fract(vShade.xy/shadeStep-.5),from=(floor(vShade.xy/shadeStep-.5)-.5)*shadeStep;float row[4];
for(int j=0;j<4;j++){float r=0.;for(int i=0;i<4;i++)r+=sunAt(from+vec2(i,j)*shadeStep)*(i==0?1.-part.x:i==3?part.x:1.);row[j]=r;}
lit=(row[0]*(1.-part.y)+row[1]+row[2]+row[3]*part.y)/9.;}else
#endif
lit=sunAt(vShade.xy);
diffuseColor.rgb*=mix(1.,mix(vDim,1.,lit),shadeOn);}
#if SHADE_NET==1
diffuseColor.rgb*=1.+(.3+.5*lit)*shadeOn*texture2D(netMap,vNet+netAt).r;
#endif`);
  };return m;};
  function draw(casters){
    const scene=new T.Scene(), made=new Map();
    for(const m of casters){
      const {map=null,alphaTest=0}=m.material;let ghost=made.get(m.material);
      if(!ghost) made.set(m.material,ghost=new T.MeshBasicMaterial({map:alphaTest?map:null,alphaTest,side:T.DoubleSide,colorWrite:false}));
      m.updateWorldMatrix(true,false);const q=new T.Mesh(m.geometry,ghost);q.matrixAutoUpdate=false;q.matrix.copy(m.matrixWorld);scene.add(q);
    }
    const was=rend.getRenderTarget(), xr=rend.xr.enabled;
    rend.xr.enabled=false;rend.setRenderTarget(target);rend.clear();rend.render(scene,eye);rend.setRenderTarget(was);rend.xr.enabled=xr;
    for(const m of made.values()) m.dispose();
  }
  // How much of its light a level surface keeps at a place, in metres: 1 in the sun
  let spot=null;function at(x,y,z){
    if(!spot){const mesh=new T.Mesh(new T.PlaneGeometry(.02,.02).rotateX(-Math.PI/2),tell(new T.MeshBasicMaterial())), scene=new T.Scene();scene.add(mesh);spot={one:new T.WebGLRenderTarget(1,1),mesh,scene,look:new T.OrthographicCamera(-.01,.01,.01,-.01,.1,2),q:new Uint8Array(4)};}
    const {one,mesh,scene,look,q}=spot, was=rend.getRenderTarget(), on=uniforms.shadeOn.value;
    mesh.position.set(x,y,z);look.position.set(x,y+1,z);look.up.set(0,0,-1);look.lookAt(x,y,z);uniforms.shadeOn.value=1;
    rend.setRenderTarget(one);rend.render(scene,look);rend.readRenderTargetPixels(one,0,0,1,1,q);rend.setRenderTarget(was);uniforms.shadeOn.value=on;
    return q[0]/255;
  }
  return {tell,draw,at,simple:on=>{uniforms.shadeFast.value=on?1:0;},show:on=>{uniforms.shadeOn.value=on?1:0;}};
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
      const {p,c,e,dir,spread=active[i].live}=active[i];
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
