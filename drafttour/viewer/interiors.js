// Shared by Studio and Walk. Work in metres after transforming each window
// from its wall coordinates. Only dress the inside face of exterior windows.
function insideWindows(T,windows,outline){
  const inside=(x,z)=>{
    let yes=false;
    for(let i=0,j=outline.length-1;i<outline.length;j=i++){
      const [a,b]=outline[i],[c,d]=outline[j];
      if((b>z)!==(d>z)&&x<a+(z-b)*(c-a)/(d-b))yes=!yes;
    }
    return yes;
  };
  const result=[];
  for(const w of windows){
    if(w.hatch||w.arch||w.form||w.wall)continue;
    const [a,b,c,d]=w.at,[x,z,angle]=w.pose||[0,0,0],v=w.v??d-b>c-a;
    const t=angle*Math.PI/180,u=Math.cos(t),s=Math.sin(t);
    const mx=x+((a+c)*u-(b+d)*s)/2,mz=z+((a+c)*s+(b+d)*u)/2;
    const half=(v?c-a:d-b)/2,width=(v?d-b:c-a)/1000;
    const normal=new T.Vector3(v?u:-s,0,v?s:u);
    const test=k=>inside(mx+k*(half+25)*normal.x,mz+k*(half+25)*normal.z);
    const plus=test(1);
    if(plus===test(-1)||width<=0||w.z1<=w.z0)continue;
    if(!plus)normal.negate();
    const center=new T.Vector3(mx/1000,0,mz/1000).addScaledVector(normal,half/1000);
    result.push({center,normal,width,low:w.z0/1000,high:w.z1/1000});
  }
  return result;
}

// Assemble each floor's casing, stepped bead and projecting stool in one draw.
function windowCasing(T,openings,style,ceiling){
  const positions=[],normals=[],classic=style==='classic',edge=classic?.072:.038;
  const box=new T.BoxGeometry().toNonIndexed(),p=box.attributes.position,n=box.attributes.normal;
  for(const {center,normal,width,low,high} of openings){
    const r=width/2,nx=normal.x,nz=normal.z;
    function rail(x,y,w,h,depth,start=0){
      if(h<=0||w<=0)return;
      for(let i=0;i<p.count;i++){
        const a=x+w*p.getX(i),b=start+depth*(.5+p.getZ(i));
        positions.push(center.x+nz*a+nx*b,y+h*p.getY(i),center.z-nx*a+nz*b);
        normals.push(nz*n.getX(i)+nx*n.getZ(i),n.getY(i),-nx*n.getX(i)+nz*n.getZ(i));
      }
    }
    const head=Math.min(edge,ceiling-high);
    for(const side of [-1,1]){
      rail(side*(r+edge/2),(high+low)/2,edge,high-low,.014);
      if(classic)rail(side*(r+edge-.012),(high+low)/2,.016,high-low,.009,.014);
    }
    rail(0,high+head/2,width+2*edge,head,.014);
    if(classic&&head>.025)rail(0,high+head-.012,width+2*edge,.016,.009,.014);
    if(low>.045)rail(0,low-.015,width+2*edge+.036,.03,classic?.08:.048);
    if(classic&&low>.12)rail(0,low-.065,width+2*edge,.07,.016);
  }
  box.dispose();
  if(!positions.length)return null;
  const geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute(positions,3));
  geo.setAttribute('normal',new T.Float32BufferAttribute(normals,3));
  const mesh=new T.Mesh(geo,new T.MeshStandardMaterial({color:classic?0xf5eee1:0xe7e4df,roughness:.48}));
  mesh.castShadow=mesh.receiveShadow=true;
  return mesh;
}

// Approximate one diffuse reflection. The strongest three patches share a
// fixed light budget across the active storey. No additional shadow maps.
function floorBounce(T,scene){
  const lights=Array.from({length:3},()=>{
    const light=new T.PointLight(0xffffff,0,4,1);
    scene.add(light);
    return light;
  });
  return (amount,openings,materials,direction,s,fittings,level=0)=>{
    const patches=[],sun=new T.Vector3().fromArray(direction||defaultSun).normalize();
    const tint=new T.Color(materials.floor.c).lerp(new T.Color(materials.wall.c),.25);
    if(amount&&!s.night)for(const {center,normal,width,high,low} of openings){
      const incidence=Math.max(0,-normal.dot(sun)),area=Math.min(5,width*(high-low));
      const strength=area*(.22*s.sky+1.5*s.direct*incidence);
      const p=center.clone().addScaledVector(normal,.48);
      p.addScaledVector(sun,-Math.min(1.8,(high+low)/2/Math.max(.1,sun.y)));
      if(p.clone().sub(center).dot(normal)<.35)p.copy(center).addScaledVector(normal,.48);
      const color=new T.Color(1,1-.32*s.warmth,1-.58*s.warmth).multiply(tint);
      patches.push({p,color,strength});
    }
    if(amount&&s.lamps)for(const {p,c,e} of fittings){
      patches.push({p:new T.Vector3().fromArray(p),color:new T.Color().fromArray(c).multiply(tint),strength:Math.min(5,e*.13)*s.lamps});
    }
    patches.sort((a,b)=>b.strength-a.strength);
    lights.forEach((light,i)=>{
      const patch=patches[i];
      light.intensity=patch?amount*patch.strength:0;
      if(!patch)return;
      light.position.copy(patch.p);
      light.position.y=level+.32;
      light.color.copy(patch.color);
    });
  };
}

// Tile a small normal map over metre-scale cloth UVs. Share the texture
// between fabrics within one scene, leaving custom finishes untouched.
function textileFinish(T,style){
  let weave;
  return (name,color,options={})=>{
    if(!style||!/^(fabric|linen|sheer|drape\d+)$/.test(name))return null;
    const velvet=style==='velvet'&&name!=='sheer';
    if(!weave){
      const data=new Uint8Array(64*64*4);
      for(let y=0;y<64;y++)for(let x=0;x<64;x++){
        const over=((x>>2)+(y>>2))%2;
        data.set([128+Math.sin(x*Math.PI/2)*(over?42:10),128+Math.sin(y*Math.PI/2)*(over?10:42),250,255],4*(64*y+x));
      }
      weave=new T.DataTexture(data,64,64);
      weave.wrapS=weave.wrapT=T.RepeatWrapping;
      weave.repeat.set(12,12);
      weave.generateMipmaps=true;
      weave.minFilter=T.LinearMipmapLinearFilter;
      weave.magFilter=T.LinearFilter;
      weave.needsUpdate=true;
    }
    const material=new T.MeshPhysicalMaterial({color,side:T.DoubleSide,roughness:velvet?.72:.93,
      sheen:velvet?.85:.22,sheenColor:new T.Color(color).lerp(new T.Color(0xffffff),.38),
      sheenRoughness:velvet?.42:.78,normalMap:weave,...options});
    material.normalScale.setScalar(velvet?.3:.75);
    material.userData.cloth={grain:0};
    return material;
  };
}
