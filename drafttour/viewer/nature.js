// Light shafts are slices of the window opening projected along the sunlight.
// Stop each strip at the floor or first solid wall. Coordinates here are mm.
function windowRays(T,windows,outline,solid,sun){
  const [x,y,z]=sun,len=Math.hypot(x,y,z),dx=-x/len,dy=-y/len,dz=-z/len;
  if(dy>=0||Math.hypot(dx,dz)<.025)return null;
  const inside=(a,b)=>{
    let hit=false;
    for(let i=0,j=outline.length-1;i<outline.length;j=i++){
      const [u,v]=outline[i],[r,s]=outline[j];
      if((v>b)!==(s>b)&&a<(r-u)*(b-v)/(s-v)+u)hit=!hit;
    }
    return hit;
  };
  const points=[],colors=[];
  for(const w of windows){
    if(w.hatch||w.form||w.arch||w.design?.glass==='frosted')continue;
    const [a,b,c,d]=w.at,t=(w.pose?.[2]||0)*Math.PI/180;
    const co=Math.cos(t),si=Math.sin(t),vertical=w.v??d-b>c-a;
    const ux=vertical?-si:co,uz=vertical?co:si,incidence=Math.abs(dx*uz-dz*ux);
    if(incidence<.08)continue;
    const width=vertical?d-b:c-a,half=(vertical?c-a:d-b)/2;
    const mx=(w.pose?.[0]||0)+(a+c)*co/2-(b+d)*si/2,mz=(w.pose?.[1]||0)+(a+c)*si/2+(b+d)*co/2;
    const step=(half+15)/incidence;
    if(!inside(mx+step*dx,mz+step*dz)||inside(mx-step*dx,mz-step*dz))continue;
    const strips=8,layers=12;
    for(let i=0;i<strips;i++){
      const u=width*((i+.5)/strips-.5),px=mx+ux*u+dx*step,pz=mz+uz*u+dz*step;
      let reach=7500;
      for(const [left,top,right,bottom] of solid){
        const ax=(left-px)/(dx||1e-10),bx=(right-px)/(dx||1e-10);
        const az=(top-pz)/(dz||1e-10),bz=(bottom-pz)/(dz||1e-10);
        const enter=Math.max(Math.min(ax,bx),Math.min(az,bz)),exit=Math.min(Math.max(ax,bx),Math.max(az,bz));
        if(exit>0&&enter<exit)reach=Math.min(reach,Math.max(0,enter));
      }
      for(let k=0;k<layers;k++){
        const height=w.z0+(w.z1-w.z0)*(k+.5)/layers+dy*step;
        const end=Math.min(reach,-height/dy);
        if(end<80||height<w.z0||height-2*dy*step>w.z1)continue;
        for(const [side,far] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]]){
          const v=(side-.5)*width/strips,r=far*end;
          points.push((px+ux*v+dx*r)/1000,(height+dy*r)/1000,(pz+uz*v+dz*r)/1000);
          const weight=far?0:Math.min(1,i+side,strips-i-side)*incidence;
          colors.push(weight,weight,weight);
        }
      }
    }
  }
  if(!points.length)return null;
  const geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute(points,3));
  geo.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  const mat=new T.MeshBasicMaterial({vertexColors:true,transparent:true,depthWrite:false,
    side:T.DoubleSide,blending:T.AdditiveBlending,fog:false});
  mat.forceSinglePass=true;
  const beam=new T.Mesh(geo,mat);
  beam.raycast=()=>{};
  return beam;
}
function lightRays(mesh,amount,light){
  if(!mesh)return;
  mesh.visible=!!amount&&!light.night&&light.direct>0;
  mesh.material.opacity=.03*(amount||0)*light.direct;
  mesh.material.color.setRGB(1,1-.32*light.warmth,1-.65*light.warmth);
}
function airHaze(T,scene,strength,sky){
  if(!strength)return;
  const fog=scene.fog ||= new T.Fog(0xffffff);
  fog.color.copy(sky);
  fog.near=2+13*(1-strength);
  fog.far=35/strength;
}

// Keep the branches fixed. Wind moves only foliage, bending more near the top.
// Limit updates on dense plots and share phase across the vertices of each leaf.
function gardenMotion(){
  const leaves=[];
  let time=0,budget=160000;
  function add(mesh,mat){
    const p=mesh.geometry.attributes.position;
    if(!['plants','leaves','needles','fronds'].includes(mat)||p.count>budget)return;
    budget-=p.count;
    const base=new Float32Array(p.count),phase=new Float32Array(p.count),weight=new Float32Array(p.count);
    for(let i=0;i<p.count;i++){
      base[i]=p.getX(i);
      phase[i]=p.getX(i)*.7+p.getZ(i)*.45+p.getY(i)*.28;
      weight[i]=Math.min(.085,Math.max(.002,p.getY(i)*.014));
    }
    leaves.push({p,base,phase,weight});
  }
  function move(dt,wind){
    time+=dt;
    for(const {p,base,phase,weight} of leaves){
      for(let i=0;i<p.count;i++){
        const angle=phase[i]+time*1.65;
        p.setX(i,base[i]+wind*weight[i]*(Math.sin(angle)+.25*Math.sin(2.7*angle)));
      }
      p.needsUpdate=true;
    }
  }
  return {add,move,active:()=>leaves.length>0};
}
function waterDrift(kept,time){
  kept.ripples?.offset.set(time*.03,time*.02);
  kept.shimmer?.offset.set(Math.sin(time*.5)*.05,time*.015);
}
