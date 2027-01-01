// The roof and the garden in the 3D view, in a tour made here and in its 3D file. outsideshape.js works out their shapes from the draft,
// as a build does, and viewer/outside.js draws them. The 3D view shows the rooms with the garden around them, or the whole house from outside.
let fromOutside=false, outsideSeen=null, gardenSeen=null, roomsSeen=null;
const outsideOn=()=>fromOutside&&!!all.outside&&modelView();
const gardenDrop=o=>{                                               // the ground of the garden lies lower than the floor, and the floor of a pool lower still
  if(floor||!all.outside||o.type==='wall_light'||insideRing(M.outline,[o.x,o.d])) return 0;
  const parts=outsideParts(), pool=parts?.pools.find(p=>p.level===undefined&&regionHas(p.water,o.x,o.d));
  if(parts?.sea&&!pool&&!parts.areas.some(q=>regionHas(q.polys,o.x,o.d))) return parts.drop+parts.sea.below;      // it floats
  return (all.outside.drop??150)-levelOver((parts?.levels||[]).map(q=>({level:q.level,shape:q.polys})),o.x,o.d)-shoreFall(parts?.shore)(o.x,o.d)+(pool?poolUnder(pool,o.x,o.d):0);
};
const inTheGarden=items=>items.map(o=>{const by=gardenDrop(o);return by?{...o,above_floor:tenth((o.above_floor||0)-by)}:o;});
// The data of the outside, as drafttour/outside.py makes it. ways: with where one can walk, which only a tour needs
function outsideData(ways=true){
  const saved={floor,M,plan,obstacles};
  try{
    const levels=all.floors||[all], floors=models.map((m,i)=>{
      const rooms=levels[i].rooms||[], skies=skiesOf(levels[i],m.outline,m.ceil), open=rooms.filter(r=>balconyOf(r)||openToSky(r)).map(r=>roomRings(r).map(q=>[leftTurning(q)]));
      const shell=[[leftTurning(m.outline)]];
      return {shell,covered:skies.length?cutRegion(shell,skies.map(q=>[[leftTurning(q)]])):shell,outdoor:open.length?joinRegions(open):[],holes:m.voids.length?joinRegions(m.voids.map(v=>[[leftTurning(v.ring)]])):[],y:m.y,ceil:m.ceil,lets:atticOf(i)?.lets};
    });
    let ground=null;
    if(ways){
      floor=0;M=models[0];plan=levels[0];
      const stands=uneven()?.base, doors=(plan.doors||[]).map((d,i)=>{
        const {pose,v,at}=doorGeometry(d), ring=pose?posedBox(pose,at):boxRing(at);
        return {ring,outside:!!d.outside,v,turn:pose?pose[2]:0,wide:v?at[3]-at[1]:at[2]-at[0],base:stands?.[i]||0};
      });
      ground={doors,blocks:walkObstacles(false,null,true),start:startOf(0).at};
    }
    return skyThroughRoof(outsideShapes(all.outside,floors,ground));
  }finally{({floor,M,plan,obstacles}=saved);}
}
// The same for a tour or a file, which is not made when the draft has a mistake there
function outsideForTour(){
  if(!all.outside) return null;
  const problem=outsideProblem(all.outside);
  if(problem) throw Error('Outside: '+problem+'.');
  return outsideData();
}
// What the 3D view draws of it, or null. It is worked out again only when something changed that it depends on
function outsideParts(){
  if(!all.outside) return null;
  const levels=all.floors||[all], key=JSON.stringify([all.outside,models.map((m,i)=>[m.skyholes?.map(q=>q.ring),m.outline,m.y,m.ceil,(levels[i].rooms||[]).filter(r=>balconyOf(r)||openToSky(r)||r.ceiling==='roof')]),levels[roofLevel(all.outside,levels.length)].walls,levels[0].doors,levels[0].walls]);
  if(outsideSeen?.key!==key){
    let data=null;
    try{data=outsideProblem(all.outside)?null:outsideData(false);}catch(error){console.warn('The outside could not be drawn.',error);}
    for(const seen of [gardenSeen,roomsSeen]) if(seen) forgetGarden(seen.group);
    gardenSeen=roomsSeen=null;outsideSeen={key,data};
  }
  return outsideSeen.data;
}
function forgetGarden(group){
  group.userData.drop?.();
  group.traverse(o=>{o.geometry?.dispose();if(o.material!==groundPictures.shine) o.material?.dispose();});
}
const groundPictures={};                                            // kept for as long as the page is open
// low: without trees and what else would hide the rooms from above
function gardenGroup(data,low){
  const seen=low?roomsSeen:gardenSeen, look=JSON.stringify([plan.finishes?.wall,all.palette,all.environment?.breeze,all.environment?.ripples]);
  if(seen?.look===look) return seen.group;
  if(seen) forgetGarden(seen.group);
  const T=THREE, group=new T.Group(), {parts,mats}=buildOutside(T,low?{...data,roof:null,bands:data.bands.filter(b=>b.z0<=0),plants:data.plants.filter(p=>p.type==='shrub')}:data,data.planting==='realistic'), made={}, glow=gardenGlow(T,data,models[0].outline), night=[];
  mats.outerwall.c=data.walls?.color||laidFinish(plan.finishes?.wall)?.color||'#ede6d9';
  const foliage=gardenMotion();
  let water=false;
  for(const {name,mat,geo,level} of parts){
    const d=mats[mat];
    if(!made[mat]){
      const finish=mat==='outerwall'&&data.walls;
      made[mat]=new T.MeshStandardMaterial({...(finish?finishOptions(T,data.walls,paint):outsideLook(T,d,{photos:DATA.ground,sharp:8,done:paint,kept:groundPictures})),envMapIntensity:.4});
      const m=made[mat], map=glow?.of(name,mat);
      if(map){m.lightMap=map;night.push(on=>{m.lightMapIntensity=on?3.2:0;});}
      if(d.glow){m.emissive.set(d.c);night.push(on=>{m.emissiveIntensity=on?2.4:.3;});}
      if(d.lit&&m.emissiveMap) night.push(on=>{m.emissive.set(on?'#58c4d6':'#ffffff');m.emissiveIntensity=on?.4:.3;});
    }
    if(glow?.of(name,mat)) glow.lay(geo);
    if(mat==='outerwall'&&made[mat].map) finishUV(T,geo);
    if(d.under!==undefined) underWater(T,geo,d.under);
    const mesh=new T.Mesh(geo,made[mat]);
    mesh.castShadow=!d.clear&&!/^(ground|pool|seabed)/.test(mat);mesh.receiveShadow=!d.clear;mesh.userData={garden:true,part:name,level};
    group.add(mesh);
    if(!low&&all.environment?.breeze)foliage.add(mesh,mat);
    if(d.waves){water=true;const shine=new T.Mesh(geo,waterShine(T,groundPictures,8,renderer));shine.renderOrder=3;shine.userData=mesh.userData;group.add(shine);}
  }
  if(!data.sea){
  // The edge of the land, like the side of a scale model, so that nobody looks under the ground into a pool
  const deep=data.drop+Math.max(300,(data.shore?.below||0)+300,...data.pools.filter(p=>p.level===undefined).map(p=>p.depth[1]+250)), side=[];
  const low=shoreFall(data.shore), q=data.shore, along=q&&['left','right'].includes(q.side)?0:1, ring=!q?data.plot:data.plot.flatMap((p,i)=>{const n=data.plot[(i+1)%data.plot.length];return (p[along]-q.start)*(n[along]-q.start)<0?[p,along?[p[0],q.start]:[q.start,p[1]]]:[p];});
  ring.forEach(([x,y],i)=>{const [u,v]=ring[(i+1)%ring.length],P=[[x,-data.drop+low(x,y),y],[u,-data.drop+low(u,v),v],[u,-deep,v],[x,-deep,y]].map(q=>q.map(n=>n/1000));side.push(...[0,1,2,0,2,3].flatMap(k=>P[k]));});
  const edge=new T.BufferGeometry();edge.setAttribute('position',new T.Float32BufferAttribute(side,3));edge.computeVertexNormals();
  const land=new T.Mesh(edge,new T.MeshStandardMaterial({color:'#8b7355',roughness:1,side:T.DoubleSide,envMapIntensity:.4}));
  land.userData={garden:true,part:'Land'};group.add(land);
  }
  group.userData={night:on=>night.forEach(f=>f(on)),drop:()=>glow?.drop()};
  if(!low&&(foliage.active()||water&&all.environment?.ripples)){
    let drift=0;
    group.userData.motion=dt=>{
      if(foliage.active())foliage.move(dt,all.environment?.breeze||0);
      if(water&&all.environment?.ripples){
        drift+=dt*(.3+2*all.environment.ripples);
        waterDrift(groundPictures,drift);
      }
    };
  }
  const kept={look,group};
  if(low) roomsSeen=kept;else gardenSeen=kept;
  return group;
}
// Around the rooms of the floor on screen: the garden, seen from the height of this floor, and the pools that stand on it
function animateOutside(world){
  const move=world.children.find(o=>o.userData.motion)?.userData.motion;
  if(!move||globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
  let last=performance.now();
  const tick=now=>{
    if(scene!==world||canvas.hidden)return;
    const q=previewGraphics.state();
    if(!document.hidden&&!q.simple&&!q.saving&&now-last>=(q.level?100:50)){
      move(Math.min(.1,(now-last)/1000));last=now;previewGraphics.repaint();
    }
    world.userData.natureFrame=requestAnimationFrame(tick);
  };
  world.userData.natureFrame=requestAnimationFrame(tick);
}
function addGarden(scene,live){
  const data=outsideParts();
  if(!data) return;
  const group=gardenGroup(data,!live);
  group.position.y=-M.y/1000;
  for(const mesh of group.children) mesh.visible=mesh.userData.level!==undefined?mesh.userData.level===floor:(live||!floor)&&mesh.userData.part!=='Roof';
  scene.add(group);
}
// The house as one sees it from the garden: every floor with its walls up to the ceiling, the roof and the garden
function outsideScene(shut=true){                            // shut: with every door closed. For somebody who walks there they are open
  const data=outsideParts();
  if(!data) return null;
  const T=THREE, scene=new T.Scene(), saved={floor,M,plan,obstacles}, materials=[], rest=[];
  const facade=data.walls&&new T.MeshStandardMaterial({...finishOptions(T,data.walls,paint),side:T.DoubleSide});
  try{
    (all.floors||[all]).forEach((level,i)=>{
      floor=i;M=models[i];plan=level;
      const one=makeModel(true,null,shut,true), up=M.y/1000;
      materials.push(...one.userData.materials);rest.push(one.userData.daylight);
      for(const mesh of one.children.filter(o=>o.isMesh&&o.material!==one.userData.halo)){
        mesh.position.y+=up;scene.add(mesh);
        if(facade&&mesh.material.userData.surface==='wall') outerFaces(mesh,data.open[i],facade);
      }
      one.userData.halo?.dispose();
    });
    floor=0;M=models[0];plan=(all.floors||[all])[0];
    const group=gardenGroup(data,false);
    group.position.y=0;
    for(const mesh of group.children) mesh.visible=true;
    scene.add(group);
  }finally{({floor,M,plan,obstacles}=saved);for(const d of rest) d.sun.shadow.dispose();}
  const top=Math.max(data.top,data.roof?.top||0)/1000;
  scene.userData.daylight=createDaylight(T,scene,X/1000,Y/1000,top,Math.min(2048,textureLimit(renderer)));
  scene.userData.daylight.reach([...data.bounds.map(v=>v/1000),top]);
  Object.assign(scene.userData,{fittings:[],shades:[],materials:[...materials,...(facade?[facade]:[])]});
  updateLighting(scene,true);
  return scene;
}
// The faces of the walls that look out get the finish of the outside: they become a mesh of their own
function outerFaces(mesh,open,facade){
  const g=mesh.geometry.index?mesh.geometry.toNonIndexed():mesh.geometry, p=g.attributes.position, n=g.attributes.normal, inner=[[],[]], outer=[[],[]];
  for(let i=0;i<p.count;i+=3){
    const x=(p.getX(i)+p.getX(i+1)+p.getX(i+2))/3*1000+n.getX(i)*60, z=(p.getZ(i)+p.getZ(i+1)+p.getZ(i+2))/3*1000+n.getZ(i)*60;
    const to=Math.abs(n.getY(i))<.5&&(!insideRing(M.outline,[x,z])||open.some(([ring])=>insideRing(ring,[x,z])))?outer:inner;
    for(const k of [i,i+1,i+2]){to[0].push(p.getX(k),p.getY(k),p.getZ(k));to[1].push(n.getX(k),n.getY(k),n.getZ(k));}
  }
  const shape=([at,way])=>{const q=new THREE.BufferGeometry();q.setAttribute('position',new THREE.Float32BufferAttribute(at,3));q.setAttribute('normal',new THREE.Float32BufferAttribute(way,3));return q;};
  if(!outer[0].length) return;
  mesh.geometry.dispose();mesh.geometry=shape(inner);
  if(mesh.material.map) finishUV(THREE,mesh.geometry);
  const more=new THREE.Mesh(shape(outer),facade);
  if(facade.map) finishUV(THREE,more.geometry);
  more.position.copy(mesh.position);more.castShadow=more.receiveShadow=true;
  mesh.parent.add(more);
}
// Seen from outside the camera stands lower, and the whole plot is in view
function outsideCamera(aspect){
  const b=outsideParts()?.bounds||[0,0,X,Y], wide=Math.hypot(b[2]-b[0],b[3]-b[1])/1000, range=wide*.36/zoom*Math.max(1,1.35/aspect), dist=wide*2;
  const camera=new THREE.OrthographicCamera(-range*aspect,range*aspect,range,-range,.01,dist*4), [x,z]=viewCentre().map(v=>v/1000);
  camera.position.set(x+dist*Math.sin(angle),dist*.52,z+dist*Math.cos(angle));
  camera.lookAt(x,1,z);
  return camera;
}
function outsideButtons(){
  const shown=!!all.outside&&modelView();
  $('modelUI').hidden=!modelView()||!!decorating;
  $('justRooms').hidden=$('fromOutside').hidden=!shown;
  $('cutEdit').hidden=outsideOn();
  $('fromOutside').setAttribute('aria-pressed',String(fromOutside));$('fromOutside').classList.toggle('active',fromOutside);
  $('justRooms').setAttribute('aria-pressed',String(!fromOutside));$('justRooms').classList.toggle('active',!fromOutside);
}
function lookFromOutside(on){
  if(on===fromOutside) return;
  if(insideEdit)insideMode(false);
  if(on){modelUp(true);if(directTool){directTool=null;directUI();}if(libraryOpen) showFurniture(false);cancelPiece();}
  fromOutside=on;zoom=1;viewShift=[0,0];
  $('hint').textContent=on?'Drag to turn the house · Choose Rooms to move things':modelHint;
  outsideButtons();
  if(modelView()) renderModel();
}
function setupOutsideView(){
  $('fromOutside').onclick=()=>lookFromOutside(true);
  $('justRooms').onclick=()=>lookFromOutside(false);
}
