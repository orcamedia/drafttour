// Shared by the editor, offline tours and Studio. One repeat is measured in metres.
const finishPresets={
  paint:['Paint','#ede6d9',1,.9], wood:['Oak','#cb9b68',2,.52],
  marble:['Marble','#eeeae3',1.5,.24], tile:['Tile','#9ab5b2',.6,.32],
  carpet:['Carpet','#8795a4',.45,1], concrete:['Concrete','#b8b5ae',2,.92]
};
// Finishes from photos: { kind: { name, like, color, size, gain, rough, map, bumps } }, as photofinish.py gives them. A page has all or only those it
// shows. The picture says how each spot differs from the average, so the colour goes with it, times gain
const finishPhotos={};
function addFinishPhotos(photos){
  for(const [kind,p] of Object.entries(photos||{})){finishPhotos[kind]=p;finishPresets[kind]=[p.name,p.color,p.size,p.rough];}
}
const finishColour=(colour,s)=>{colour.set(s.color);if(finishPhotos[s.kind])colour.multiplyScalar(finishPhotos[s.kind].gain);return colour;};
const finishPatterns=new Map();
function finishPattern(kind){
  if(finishPatterns.has(kind)) return finishPatterns.get(kind);
  const c=document.createElement('canvas'), n=512;
  c.width=c.height=n;
  const g=c.getContext('2d');
  let seed=37;
  const random=()=> (seed=seed*16807%2147483647)/2147483647;
  g.fillStyle='#fff';g.fillRect(0,0,n,n);
  if(kind==='wood'){
    for(let y=0;y<n;y+=32){
      const offset=Math.floor(random()*256);
      g.fillStyle='rgba(96,48,12,'+random()*.22+')';g.fillRect(0,y,n,32);
      for(let i=0;i<28;i++){
        const v=y+random()*32, bend=random()*7-3.5;
        g.strokeStyle='rgba(95,52,23,'+random()*.22+')';
        g.beginPath();g.moveTo(0,v);g.bezierCurveTo(170,v+bend,342,v-bend,n,v);g.stroke();
      }
      g.fillStyle='#4a260d88';g.fillRect(0,y,n,1);
      for(const x of [offset,offset+256]) g.fillRect(x,y,1,32);
    }
  }else if(kind==='grain'){                                // a sheet of veneer: straight grain along v, with the arches of a flat cut here and there
    const wave=(y,a,b)=>Math.sin(2*Math.PI*y/n+a)*5+Math.sin(4*Math.PI*y/n+b)*2.5;
    const streak=(x,a,b,tone,width)=>{for(const dx of [-n,0,n]){g.strokeStyle='rgba(92,50,18,'+tone+')';g.lineWidth=width;g.beginPath();for(let y=0;y<=n;y+=16)g.lineTo(x+dx+wave(y,a,b),y);g.stroke();}};
    for(let i=0;i<14;i++)streak(random()*n,random(),random(),.03+random()*.05,14+random()*30);
    for(let i=0;i<330;i++)streak(i/330*n+random()*2,.3+Math.sin(i/330*6.283)*.5,.8,.04+random()*.17,.5+random()*.9);
    for(const cx of [n*.24,n*.71])for(let k=1;k<9;k++){     // each arch rises through the sheet and closes in the next repeat
      for(const dy of [-n,0,n]){g.strokeStyle='rgba(88,46,16,'+(.1+random()*.1)+')';g.lineWidth=1.1;g.beginPath();for(let t=-1;t<=1.001;t+=.05)g.lineTo(cx+t*(6+k*6.5),n*.5+dy-k*13+Math.abs(t)**2.4*n*(.32+k*.02)-60);g.stroke();}
    }
  }else if(kind==='marble'){
    // Periodic veins wrap continuously across neighbouring repeats.
    const pixels=g.createImageData(n,n), tau=2*Math.PI;
    for(let y=0;y<n;y++) for(let x=0;x<n;x++){
      const u=x*tau/n,v=y*tau/n;
      const wave=u+v+.45*Math.sin(3*u-v)+.21*Math.sin(5*v+u)+.06*Math.cos(19*u+8*v)+.022*Math.sin(51*v-u);
      const vein=Math.abs(Math.sin(wave+random()*.034));
      const tone=255-82*Math.exp(-vein*36)-30*Math.exp(-vein*5)-random()*6;
      pixels.data.set([tone,tone,tone,255],4*(y*n+x));
    }
    g.putImageData(pixels,0,0);
  }else if(kind==='stripes'){
    // Wallpapers: one repeat is two stripes, a diamond of trellis, a width of woven grass or a scatter of leaves.
    g.fillStyle='#d6d6d6';g.fillRect(0,0,n/2,n);
    for(let i=0;i<12000;i++){g.fillStyle='rgba(40,35,30,'+random()*.07+')';g.fillRect(random()*n,random()*n,1,3);}
  }else if(kind==='lattice'){
    g.strokeStyle='#bcbcbc';g.lineWidth=9;g.beginPath();
    g.moveTo(0,0);g.lineTo(n,n);g.moveTo(n,0);g.lineTo(0,n);g.stroke();
    g.fillStyle='#a9a9a9';
    for(const [x,y] of [[0,0],[n,0],[0,n],[n,n],[n/2,n/2]]){g.beginPath();g.arc(x,y,15,0,7);g.fill();}
  }else if(kind==='handmade'){                             // glazed tiles, 16 across and 4 up. No two are quite the same
    const w=n/16,h=n/4;
    for(let i=0;i<16;i++) for(let j=0;j<4;j++){
      const tone=212+random()*34, x=i*w, y=j*h, glaze=g.createLinearGradient(x,y,x+w*(random()*2-.5),y+h), shade=v=>'rgb('+v+','+v+','+v+')';
      glaze.addColorStop(0,shade(tone+random()*9));glaze.addColorStop(.3+random()*.4,shade(tone-random()*12));glaze.addColorStop(1,shade(tone+random()*9));
      g.fillStyle=glaze;g.fillRect(x+.8,y+.8,w-1.6,h-1.6);
      for(let k=0;k<5;k++){g.fillStyle='rgba(255,255,255,'+random()*.1+')';g.beginPath();g.ellipse(x+w*(.2+random()*.6),y+h*random(),w*.18,h*(.04+random()*.12),0,0,7);g.fill();}
      g.fillStyle='rgba(60,60,50,.13)';g.fillRect(x+.8,y+h-2.2,w-1.6,1.4);
    }
  }else if(kind==='grasscloth'){
    for(let y=0;y<n;y+=2){g.fillStyle='rgba(60,50,38,'+(.04+random()*.2)+')';g.fillRect(0,y,n,1+random());}
    for(let i=0;i<2600;i++){
      const x=random()*n,y=random()*n,w=20+random()*90;
      g.fillStyle='rgba(60,50,38,'+random()*.16+')';g.fillRect(x,y,w,1.5);g.fillRect(x-n,y,w,1.5);
    }
  }else if(kind==='leaves'){
    for(let i=0;i<34;i++){
      const x=random()*n,y=random()*n,s=26+random()*22,turn=random()*6.283,tone=random()>.5?'#c2c2c2':'#d8d8d8';
      for(const dx of [-n,0,n]) for(const dy of [-n,0,n]){
        g.save();g.translate(x+dx,y+dy);g.rotate(turn);
        g.fillStyle=tone;g.beginPath();g.moveTo(0,-s);g.quadraticCurveTo(s*.62,0,0,s);g.quadraticCurveTo(-s*.62,0,0,-s);g.fill();
        g.strokeStyle='#ffffffaa';g.lineWidth=1.5;g.beginPath();g.moveTo(0,-s*.8);g.lineTo(0,s*.9);g.stroke();
        g.restore();
      }
    }
  }else{
    const tufts=kind==='carpet';
    for(let i=0;i<(tufts?80000:42000);i++){
      g.fillStyle='rgba(40,35,30,'+random()*(tufts?.42:.18)+')';
      g.fillRect(random()*n,random()*n,tufts?2:1,tufts?4:2);
    }
    if(kind==='tile'){
      g.lineWidth=6;g.strokeStyle='#777';g.strokeRect(0,0,n,n);
    }
  }
  finishPatterns.set(kind,c);
  return c;
}
// The width sets the real-world repeat. Preserve the photograph's aspect
// ratio when the image decodes, including edits made while it was loading.
function finishRepeat(map,width){
  const image=map.image,ratio=image?.height?image.width/image.height:1;
  map.repeat.set(1/width,ratio/width);
}
// Linen as bedding and cushions have it, from the photo of the weave (map and relief): a metre of it, with threads that are thicker and thinner along
// their length, both ways, as linen has them. A weave alone is one even colour from across a room. Returns [colour, relief] as canvases that repeat
function threadedLinen(map,bumps){
  const n=1024,k=4,sheet=()=>{const c=document.createElement('canvas');c.width=c.height=n;return [c,c.getContext('2d',{willReadFrequently:true})];},[a,g]=sheet(),[b,h]=sheet();
  for(let y=0;y<k;y++)for(let x=0;x<k;x++){g.drawImage(map,x*n/k,y*n/k,n/k,n/k);h.drawImage(bumps,x*n/k,y*n/k,n/k,n/k);}
  let seed=91;const rnd=()=>(seed=seed*16807%2147483647)/2147483647;
  // how thick each thread is along its length: threads lie side by side, wide pixels each, and change parts times over the sheet
  const threads=(wide,parts)=>{const many=n/wide,v=Float32Array.from({length:many*parts},()=>rnd()+rnd()-1);return(across,along)=>{const r=along*parts/n,i=Math.floor(r),f=r-i,t=f*f*(3-2*f),q=Math.floor(across/wide)*parts;return v[q+i]*(1-t)+v[q+(i+1)%parts]*t;};};
  const [warp,weft,warp2,weft2]=[threads(4,7),threads(4,7),threads(16,5),threads(16,5)];
  const A=g.getImageData(0,0,n,n),B=h.getImageData(0,0,n,n),H=new Float32Array(n*n);
  for(let y=0;y<n;y++)for(let x=0;x<n;x++)H[y*n+x]=warp(x,y)+weft(y,x)+.5*(warp2(x,y)+weft2(y,x));
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){const i=(y*n+x)*4,q=1+.085*H[y*n+x],dx=H[y*n+(x+2)%n]-H[y*n+(x+n-2)%n],dy=H[((y+2)%n)*n+x]-H[((y+n-2)%n)*n+x];
    for(let c=0;c<3;c++)A.data[i+c]*=q;
    B.data[i]+=-dx*16;B.data[i+1]+=dy*16;}
  g.putImageData(A,0,0);h.putImageData(B,0,0);return[a,b];
}
const finishProperties=['roughness','metalness','relief','normal','roughness_map'];
const finishRoughness=s=>s.roughness??(s.roughness_map?1:s.kind==='handmade' ? .16 : finishPhotos[s.kind]?.rough??finishPresets[s.kind]?.[3]??.75);
function finishOptions(T,s,redraw){
  const {kind,color,scale,rotation}=s,photo=finishPhotos[kind];
  const options={color,roughness:finishRoughness(s)};
  if(s.metalness!==undefined)options.metalness=s.metalness;
  function laid(src,colour=false){
    const t=src?new T.TextureLoader().load(src,texture=>{
      finishRepeat(texture,1/texture.repeat.x);
      redraw();
    }):new T.CanvasTexture(finishPattern(kind));
    if(colour)t.colorSpace=T.SRGBColorSpace;
    t.wrapS=t.wrapT=T.RepeatWrapping;
    t.anisotropy=8;
    finishRepeat(t,scale);
    t.rotation=rotation*Math.PI/180;
    return t;
  }
  if(photo)options.color=finishColour(new T.Color(),s);
  if(kind!=='paint')options.map=laid(photo?.map||s.image,true);
  if(s.normal||photo?.bumps){
    options.normalMap=laid(s.normal||photo.bumps);
    options.normalScale=new T.Vector2().setScalar(s.relief??1);
  }
  if(s.roughness_map)options.roughnessMap=laid(s.roughness_map);
  return options;
}

// A rough wall, such as one of coral stone, where the light is calculated. That light says how bright a spot is, not where it comes from, so this weighs
// the windows, or the lamps at night, as each spot sees them, and lets the relief turn towards them or away. Outside it is the sun, where the light is as
// bright as that, and the sky. Beside an opening and at a corner the stones end in lime, and the foot of an outer wall is a little damp.
// day and night: [{ at, way, power, room }] in metres, with way where it shines to and room as [x0, z0, x1, z1]. openings: [[x0, y0, z0, x1, y1, z1]], corners: [[x, z]],
// ground: how high it is. photo, scale: what the stones look like. steps: how finely to look for the stone that hides another; 0 keeps the wall flat
const RELIEF_MOST=12,RELIEF_HOLES=20,RELIEF_CORNERS=12;
function reliefLight(T,{day=[],night=[],sun=null,openings=[],corners=[],ground=null,photo,scale=1,steps=0,redraw=()=>{}}){
  const pad=(list,most,f,C=T.Vector4)=>Array.from({length:most},(_,i)=>new C(...(list[i]?f(list[i]):[0,0,0,0])));
  const sets=[day,night].map(list=>({count:Math.min(list.length,RELIEF_MOST),at:pad(list,RELIEF_MOST,q=>[...q.at,q.power]),way:pad(list,RELIEF_MOST,q=>[...q.way,0]),room:pad(list,RELIEF_MOST,q=>q.room)}));
  const uniforms={reliefCount:{value:0},reliefAt:{value:[]},reliefWay:{value:[]},reliefRoom:{value:[]},reliefSun:{value:new T.Vector4(0,1,0,0)},
    holeCount:{value:Math.min(openings.length,RELIEF_HOLES)},holeLow:{value:pad(openings,RELIEF_HOLES,q=>q.slice(0,3),T.Vector3)},holeHigh:{value:pad(openings,RELIEF_HOLES,q=>q.slice(3),T.Vector3)},
    cornerCount:{value:Math.min(corners.length,RELIEF_CORNERS)},corner:{value:pad(corners,RELIEF_CORNERS,q=>q,T.Vector2)},groundAt:{value:ground??-1e4},reliefHeight:{value:null}};
  if(steps){
    const t=new T.TextureLoader().load(photo.height,redraw);
    t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=4;uniforms.reliefHeight.value=t;
  }
  const show=dark=>{
    const q=sets[dark?1:0];
    uniforms.reliefCount.value=q.count;uniforms.reliefAt.value=q.at;uniforms.reliefWay.value=q.way;uniforms.reliefRoom.value=q.room;
    if(sun)uniforms.reliefSun.value.set(...sun,dark?0:1);
  };
  show(false);
  const tell=s=>{
    Object.assign(s.uniforms,uniforms);
    s.vertexShader=`varying vec3 vReliefAt;varying vec3 vReliefEye;varying vec3 vReliefOut;
`+s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvReliefAt=position;vReliefOut=normal;vReliefEye=cameraPosition-(modelMatrix*vec4(position,1.)).xyz;');
    const shifted=(chunk,uv)=>T.ShaderChunk[chunk].replace(/texture2D\( (\w+), \w+Uv \)/g,`textureGrad( $1, reliefUv, dFdx( ${uv} ), dFdy( ${uv} ) )`);
    s.fragmentShader=`varying vec3 vReliefAt;varying vec3 vReliefEye;varying vec3 vReliefOut;
uniform int reliefCount;uniform vec4 reliefAt[${RELIEF_MOST}];uniform vec4 reliefWay[${RELIEF_MOST}];uniform vec4 reliefRoom[${RELIEF_MOST}];uniform vec4 reliefSun;
uniform int holeCount;uniform vec3 holeLow[${RELIEF_HOLES}];uniform vec3 holeHigh[${RELIEF_HOLES}];uniform int cornerCount;uniform vec2 corner[${RELIEF_CORNERS}];uniform float groundAt;uniform sampler2D reliefHeight;
float relief(vec3 flat_,vec3 rough_,float bright){
  float up=reliefSun.w>0.?.55:.3;
  vec2 sum=.1*vec2(1.+up*flat_.y,1.+up*rough_.y);
  for(int i=0;i<${RELIEF_MOST};i++){
    if(i>=reliefCount)break;
    vec3 d=reliefAt[i].xyz-vReliefAt;float far=dot(d,d);d/=sqrt(far);
    vec4 r=reliefRoom[i];bool in_=vReliefAt.x>r.x-.3&&vReliefAt.x<r.z+.3&&vReliefAt.z>r.y-.3&&vReliefAt.z<r.w+.3;
    sum+=reliefAt[i].w*max(0.,dot(-d,reliefWay[i].xyz))/(far+.25)*(in_?1.:.03)*max(vec2(0.),vec2(dot(flat_,d),dot(rough_,d)));
  }
  if(reliefSun.w>0.)sum+=.5*smoothstep(.3,.7,bright)*max(vec2(0.),vec2(dot(flat_,reliefSun.xyz),dot(rough_,reliefSun.xyz)));
  return clamp(sum.y/sum.x,.3,1.9);
}
// how much lime there is instead of stone, and how far the wall turns around a corner
vec2 limeAt(float ragged){
  float hole=9.,turn=9.;
  for(int i=0;i<${RELIEF_HOLES};i++){if(i>=holeCount)break;hole=min(hole,length(max(max(holeLow[i]-vReliefAt,vReliefAt-holeHigh[i]),vec3(0.))));}
  for(int i=0;i<${RELIEF_CORNERS};i++){if(i>=cornerCount)break;turn=min(turn,distance(corner[i],vReliefAt.xz));}
  float wide=.01+.03*ragged;
  return vec2(1.-smoothstep(wide,wide+.012,min(hole,turn+.008)),1.-smoothstep(0.,.03,turn));
}
vec2 reliefUv;vec2 lime;
`+s.fragmentShader.replace('#include <map_fragment>',`reliefUv=vMapUv;
#if ${steps} > 0
{
  vec3 side=normalize(vec3(vReliefOut.z,0.,-vReliefOut.x)),eye=normalize(vReliefEye);
  float away=length(vReliefEye),much=(1.-smoothstep(3.5,6.,away))*step(abs(vReliefOut.y),.5);
  if(much>0.){
    vec2 way=-vec2(dot(eye,side),eye.y)/max(dot(eye,normalize(vReliefOut)),.3)*${((photo?.deep||0)/1000/scale).toFixed(5)}*much,du=dFdx(vMapUv),dv=dFdy(vMapUv);
    float last=0.,was=0.;
    for(int i=0;i<=${steps};i++){
      float down=float(i)/${steps.toFixed(1)},stone=1.-textureGrad(reliefHeight,vMapUv+way*down,du,dv).r,over=down-stone;
      if(over>=0.){float back=i==0?0.:over/(over-was);reliefUv=vMapUv+way*mix(down,last,back);break;}
      last=down;was=over;reliefUv=vMapUv+way*down;
    }
  }
}
#endif
${shifted('map_fragment','vMapUv')}
{
  float ragged=texture2D(map,vMapUv*vec2(1.7,.61)+.37).r,fine=texture2D(map,vMapUv*3.3).r;
  lime=limeAt(ragged);
  diffuseColor.rgb=mix(diffuseColor.rgb,diffuse*(.62+.1*fine),lime.x);
  diffuseColor.rgb*=1.-(1.-smoothstep(.02,.25+.5*ragged,vReliefAt.y-groundAt))*vec3(.2,.19,.24);
}`).replace('#include <normal_fragment_maps>',`${shifted('normal_fragment_maps','vNormalMapUv')}
normal=normalize(mix(normal,nonPerturbedNormal,lime.x*.75));`).replace('#include <lights_fragment_maps>',`#include <lights_fragment_maps>
#ifdef USE_LIGHTMAP
irradiance*=relief(inverseTransformDirection(nonPerturbedNormal,viewMatrix),inverseTransformDirection(normal,viewMatrix),dot(lightMapTexel.rgb,vec3(.3334)));
#elif defined(USE_VLIGHT)
irradiance=vLight*relief(inverseTransformDirection(nonPerturbedNormal,viewMatrix),inverseTransformDirection(normal,viewMatrix),dot(vLight,vec3(.3334))/vBright);
#endif
irradiance*=1.-.22*lime.y;`);
  };
  return {tell,show};
}

// Project world coordinates onto each face, keeping grain aligned across openings. On a curved wall the pattern runs along the curve.
function finishUV(T,geo){
  const {position:p,normal:n,bent,flat}=geo.attributes,uv=[];           // flat: where a curved ceiling would be if it lay flat
  for(let i=0;i<p.count;i++){
    const x=p.getX(i),y=p.getY(i),z=p.getZ(i);
    if(flat) uv.push(flat.getX(i),-flat.getY(i));
    else if(bent?.getX(i)) uv.push(bent.getY(i),y);
    else if(Math.abs(n.getY(i))>.5) uv.push(x,-z);
    else uv.push(x*n.getZ(i)-z*n.getX(i),y);
  }
  geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
  return geo;
}
