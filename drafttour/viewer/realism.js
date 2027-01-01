// Radiance RGBE. Decode one scanline at a time, bounding both allocation and work.
// Radiance stores north first. DataTexture has flipY=false, so write south first.
function radianceMap(T,source){
  const raw=atob(source.slice(source.indexOf(',')+1));
  const header=/^#\?(?:RADIANCE|RGBE)\r?\n[\s\S]*?\r?\n\r?\n-Y (\d+) \+X (\d+)\r?\n/.exec(raw.slice(0,4096));
  if(!header||!header[0].includes('FORMAT=32-bit_rle_rgbe'))throw Error('Use a Radiance RGBE file with -Y +X orientation.');
  const h=+header[1],w=+header[2];
  if(w!==2*h||w<8||w>4096)throw Error('Use a 2:1 panorama up to 4096 × 2048.');
  let offset=header[0].length;
  const invalid=()=>{throw Error('Damaged HDR scanline.');};
  const byte=()=>offset<raw.length?raw.charCodeAt(offset++):invalid();
  const row=new Uint8Array(w*4),data=new Uint16Array(w*h*4);
  for(let y=h-1;y>=0;y--){
    for(let j=0;j<4;j++)row[j]=byte();
    if(row[0]===2&&row[1]===2&&row[2]<128){
      if(row[2]*256+row[3]!==w)invalid();
      for(let c=0;c<4;c++){
        for(let x=0;x<w;){
          const code=byte(),count=code>128?code-128:code;
          if(!count||x+count>w)invalid();
          const value=code>128?byte():0;
          for(let j=0;j<count;j++)row[4*(x++)+c]=code>128?value:byte();
        }
      }
    }else for(let j=4;j<row.length;j++)row[j]=byte();
    for(let i=0;i<row.length;i+=4){
      const k=y*w*4+i,gain=2**(row[i+3]-136);
      for(let c=0;c<3;c++)data[k+c]=T.DataUtils.toHalfFloat(Math.min(65504,row[i+c]*gain));
      data[k+3]=0x3c00;
    }
  }
  const map=new T.DataTexture(data,w,h,T.RGBAFormat,T.HalfFloatType);
  map.minFilter=map.magFilter=T.LinearFilter;
  map.needsUpdate=true;
  return map;
}

// A pair of linear HDR skies for projects without a site panorama. The landscape
// is distant, with no parallax. Longitude is periodic so the seam stays hidden.
function landscapeMap(T,dusk){
  const w=1024,h=w/2,data=new Uint16Array(w*h*4),pi=Math.PI;
  const mix=(a,b,t)=>a+(b-a)*t;
  const horizon=dusk?[1.7,.64,.33]:[1.34,1.56,1.78],zenith=dusk?[.085,.11,.23]:[.14,.42,1.06];
  const sun=dusk?[1,.48,.17]:[1,.92,.73],elevation=dusk ? .085:.44;
  const land=dusk?[.052,.065,.07]:[.085,.18,.16];
  for(let x=0;x<w;x++){
    const a=2*pi*((x+.5)/w-.5);
    const ridge=(n)=>{
      let z=0;
      for(let k=1;k<=128;k*=2)z+=Math.sin((k+n)*a+3*Math.sin(k*43+n))/k**.83;
      return (dusk ? .125:.036)*(1.7-n*.4+z);
    };
    const far=ridge(1),mid=ridge(2),near=ridge(3);
    for(let y=0;y<h;y++){
      const b=pi*((y+.5)/h-.5),up=Math.sin(b),flat=Math.cos(b);
      const align=Math.min(1,flat*Math.cos(a+.8)*Math.cos(elevation)+up*Math.sin(elevation));
      const glow=align>0?(.28*align**6+1.4*align**80+46*align**32000):0;
      const mist=Math.exp(-Math.abs(up)*5);
      const layer=b<near ? .08:b<mid ? .29:b<far ? .55:1;
      const ripple=Math.sin(281*b+2*Math.sin(57*a)+Math.sin(691*b))**2;
      const glint=Math.max(0,Math.cos(a+.8))**100*ripple;
      const i=4*(w*y+x);
      for(let c=0;c<3;c++){
        let v=mix(zenith[c],horizon[c],mist)+sun[c]*glow;
        if(layer<1)v=mix(land[c],horizon[c],layer*(.45+.55*mist));
        if(!dusk&&b<0)v=mix([.014,.17,.21][c],horizon[c],.48*mist)+sun[c]*glint*mist*.85;
        data[i+c]=T.DataUtils.toHalfFloat(v);
      }
      data[i+3]=0x3c00;
    }
  }
  const map=new T.DataTexture(data,w,h,T.RGBAFormat,T.HalfFloatType);
  map.minFilter=map.magFilter=T.LinearFilter;
  map.needsUpdate=true;
  return map;
}

// What shows the scenery as a reflection only: metal, clear glass and water have no light of their own colour to give back,
// so the scenery does not tint them. Everything else keeps the neutral studio, or a green coast would make white walls green.
const mirrorsScenery=m=>!!m.isMeshStandardMaterial&&(m.metalness>=.5&&m.roughness<.6||m.roughness<.3&&(m.transmission>0||m.transparent||m.color.getHex()===0));
function showScenery(m){
  if(m.userData.room)return;                             // it shows the room around it: see walkProbe
  const s=m.userData.scenery,next=s?.map||m.userData.studio||null;
  if(m.envMap!==next){m.envMap=next;m.needsUpdate=true;}
  if(s){m.envMapRotation.y=s.angle;m.envMapIntensity=s.strength;}
  else if(m.userData.studio)m.envMapIntensity=m.userData.share*m.userData.dusk;
}
// A material that wants only a share of the light of the studio has to hold the studio itself: with that of the scene, Three passes over its envMapIntensity
// and everything gets all of it, which makes a tour pale.
function takeShare(m,studio,dusk){
  if(!m.isMeshStandardMaterial||m.userData.water)return;
  if(m.userData.share===undefined){
    if(m.envMap||m.envMapIntensity===1)return;
    m.userData.share=m.envMapIntensity;
  }
  Object.assign(m.userData,{studio,dusk});
  showScenery(m);
}

// Keep a single decoded image across editor rebuilds. Three prefilters it for PBR.
function panoramaView(T){
  let source,map,ready=false;
  function clear(){
    map?.dispose();
    map=source=null;
    ready=false;
  }
  function apply(scene,studio,s={},visible,night,refresh){
    const next=s.image||s.preset;
    if(source!==next){
      clear();
      source=next;
      if(source){
        try{
          if(!s.image){
            map=landscapeMap(T,source==='hills');
            ready=true;
          }else if(source.startsWith('data:image/vnd.radiance;')){
            map=radianceMap(T,source);
            ready=true;
          }else{
            map=new T.TextureLoader().load(source,loaded=>{
              if(loaded===map){ready=true;refresh();}
            },undefined,()=>console.warn('Panorama unavailable. Using the default sky.'));
            map.colorSpace=T.SRGBColorSpace;
          }
          map.mapping=T.EquirectangularReflectionMapping;
        }catch(e){console.warn(e.message);}
      }
    }
    const angle=ready?(s.rotation||0)*Math.PI/180:0;
    scene.environment=studio;
    scene.environmentIntensity=night ? .16:1;
    scene.backgroundRotation.y=angle;
    const seen=new Set();
    scene.traverse(o=>{for(const m of [o.material].flat())if(m)seen.add(m);});
    for(const m of seen){
      takeShare(m,studio,night ? .16:1);
      const was=m.userData.scenery;
      if(ready&&(was||(!m.envMap||m.envMap===m.userData.studio)&&mirrorsScenery(m))){
        m.userData.scenery={map,angle,strength:(night ? .06:.9)*(s.intensity??1),own:was?was.own:m.userData.share??m.envMapIntensity}; // own: how strongly it shows the studio
        showScenery(m);
      }else if(was){
        delete m.userData.scenery;
        m.envMapIntensity=was.own;
        showScenery(m);
      }
    }
    if(ready&&visible){
      scene.background=map;
      scene.backgroundIntensity=(night ? .06:1)*(s.brightness??1);
      return true;
    }
    return false;
  }
  return {apply,clear};
}

// Floor-space ambient occlusion. Project the footprint of each solid into a bounded
// mask. Contact falls off over centimetres, indirect light over a wider radius.
function floorShade(T,width,depth,walls,items,settings={}){
  const contact=settings.contact??0,ambient=settings.occlusion??0;
  if(!contact&&!ambient)return null;
  const scale=Math.min(.06,768/Math.max(width,depth));
  const w=Math.max(1,Math.ceil(width*scale)),h=Math.max(1,Math.ceil(depth*scale));
  const pixels=new Uint8Array(w*h*4).fill(255);
  function stamp(x,z,a,b,angle,weight){
    const c=Math.cos(angle),s=Math.sin(angle),pad=ambient?420:120;
    const rx=Math.abs(c)*a+Math.abs(s)*b+pad,rz=Math.abs(s)*a+Math.abs(c)*b+pad;
    const right=Math.min(w,Math.ceil((x+rx)*scale)),bottom=Math.min(h,Math.ceil((z+rz)*scale));
    for(let j=Math.max(0,Math.floor((z-rz)*scale));j<bottom;j++){
      for(let i=Math.max(0,Math.floor((x-rx)*scale));i<right;i++){
        const dx=(i+.5)/scale-x,dz=(j+.5)/scale-z;
        const u=Math.abs(c*dx-s*dz)-a,v=Math.abs(s*dx+c*dz)-b;
        const distance=Math.hypot(Math.max(0,u),Math.max(0,v));
        const shade=contact*.54*Math.max(0,1-distance/120)**2+ambient*.36*Math.max(0,1-distance/420)**2;
        const k=4*(j*w+i);
        pixels[k]=Math.min(pixels[k],Math.round(255*(1-weight*shade)));
      }
    }
  }
  for(const [x,z,r,d] of walls)stamp((x+r)/2,(z+d)/2,Math.abs(r-x)/2,Math.abs(d-z)/2,0,1);
  for(const i of items){
    if(i.lampWatts||(i.above_floor||0)>200)continue;
    stamp(i.x,i.d,i.w*.46,i.l*.46,(i.turn||0)*Math.PI/2-(i.angle||0)*Math.PI/180,.72*(1-(i.above_floor||0)/220));
  }
  const map=new T.DataTexture(pixels,w,h);
  map.channel=2;
  map.minFilter=map.magFilter=T.LinearFilter;
  map.needsUpdate=true;
  return map;
}
function shadeFloorMesh(T,mesh,map,width,depth){
  if(!map)return;
  const g=mesh.geometry,p=g.attributes.position,uv=new Float32Array(2*p.count);
  for(let i=0;i<p.count;i++){
    uv[2*i]=p.getX(i)*1000/width;
    uv[2*i+1]=p.getZ(i)*1000/depth;
  }
  g.setAttribute('uv2',new T.BufferAttribute(uv,2));
  mesh.material.aoMap=map;
}

// Switching the optional furniture layer must remove its shadows as well.
function tourFloorShade(T,width,depth,floors,plan,settings){
  const maps=new Map();
  return styled=>{
    if(!maps.has(styled)){
      const items=plan.items.filter(i=>styled||!i.added);
      maps.set(styled,floorShade(T,width,depth,plan.solid,items,settings));
    }
    for(const mesh of floors){
      if(!mesh.geometry.attributes.uv2)shadeFloorMesh(T,mesh,maps.get(styled),width,depth);
      else mesh.material.aoMap=maps.get(styled);
    }
  };
}
