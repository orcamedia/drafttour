// Exercise the generated inline scripts with real Three.js geometry and a minimal DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const nodes = {}, events = {};
function node(id) {
  return nodes[id] ??= {insertAdjacentHTML(_,s){this.innerHTML+=s;},focus(){},setPointerCapture(){},getScreenCTM(){return {a:.1,inverse(){}};},style:{},classList:{contains:()=>false,toggle(){}},setAttribute(){},replaceChildren(){},click(){this.onclick();}};
}
const context=vm.createContext({AbortController,
  performance:{now:()=>0},requestAnimationFrame:cb=>{events.frame=cb;return 1;},cancelAnimationFrame(){},
  structuredClone,atob,console,setTimeout:()=>1,clearTimeout(){},document:{getElementById:node,createElement:()=>({getContext:()=>({beginPath(){},moveTo(){},lineTo(){},fill(){}}),toDataURL:()=>'data:image/png;base64,'})},window:{addEventListener(k,fn){const old=events[k];events[k]=e=>{old?.(e);fn(e);};}},events,
  DOMPoint:class{constructor(x,y){this.x=x;this.y=y;}matrixTransform(){return this;}},
  Option:class{},assert
});
const html=fs.readFileSync(process.argv[2],'utf8');
for(const [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script,context);
if(process.argv[3]==='device-loss'){
  vm.runInContext(`(async()=>{
    const starts=[],frames=[],draft=plan,position={x:200,y:350,yaw:.3};
    walking=true;view=position;
    nextPicture=async()=>{};viewBusy=()=>{};               // nothing is drawn here to wait for
    const next={dataset:{renderer:'webgpu'},hidden:false};
    canvas.hidden=false;canvas.dataset={};
    canvas.cloneNode=()=>next;
    canvas.replaceWith=node=>assert.equal(node,next);
    createRenderer=async (surface,{webgl})=>{
      starts.push(webgl);
      surface.dataset.renderer=webgl?'webgl':'webgpu';
      const renderer={domElement:surface,backend:{isWebGPUBackend:!webgl},shadowMap:{},dispose(){this.disposed=true;}};
      return {renderer,environment:{texture:{},dispose(){}}};
    };
    paint=()=>frames.push(renderer.domElement.dataset.renderer);
    await renderModel();
    const first=renderer;
    await first.onDeviceLost({reason:'unknown'});
    await first.onDeviceLost({reason:'unknown'});
    assert.equal(first.disposed,true);
    assert.equal(canvas,next);
    assert.equal(typeof canvas.ondrop,'function');
    assert.equal(typeof canvas.onpointerdown,'function');
    assert.equal(plan,draft);
    assert.equal(view,position);
    assert.ok(walking && scene);
    assert.deepEqual(starts,[false,true]);
    assert.deepEqual(frames,['webgpu','webgl']);
  })()`,context).catch(error=>{console.error(error);process.exitCode=1;});
  return;
}
const tool=process.argv[3];
if(tool){
  // A tool's test is tests/<tool>.js, and it runs without a line here. Only what a test needs beforehand is named.
  const before={
    options(){
      for(const id of ['designDialog','designChanges','designPreview','comparisonFrame','optionsDialog','optionsChanges']){
        assert.equal(html.split('id="'+id+'"').length,2,'Expected exactly one '+id);
      }
      context.reopen=process.argv[4]==='reopen';
    },
    materials(){context.textures=process.argv.slice(4).map(path=>'data:image/jpeg;base64,'+fs.readFileSync(path,'base64'));},
    scan(){
      context.sourceScan=JSON.parse(fs.readFileSync(__dirname+'/../examples/room-scan.json','utf8'));
      Object.assign(context,{
        Image:class{width=800;height=600;async decode(){}},
        URL:{createObjectURL:()=>'blob:photo',revokeObjectURL(){}}
      });
    },
    generate(){context.navigator={clipboard:{async writeText(value){this.saved=value;}}};}
  };
  if(Object.hasOwn(before,tool)) before[tool]();
  Promise.resolve(vm.runInContext(fs.readFileSync(__dirname+'/'+tool+'.js','utf8'),context))   // some tests answer later
    .then(result=>process.stdout.write(result)).catch(error=>{console.error(error);process.exitCode=1;});
  return;
}
const draft=vm.runInContext(`
  const original=yaml();
  if(!all.floors){
    const savedItems=plan.items,savedFittings=plan.fittings,savedLighting=all.lighting;
    plan.items=[{type:'decor',model:'arc_chandelier',at:[2500,3500]},
      {type:'decor',model:'arc_vanity_light',at:[4200,3200],face:'right',above_floor:1800,added:true}];
    plan.fittings=[];
    all.lighting={sky:.6};
    const world=makeModel(true),{fittings,daylight,lamp}=world.userData;
    assert.equal(lamp.color.getHex(),0xffffff);
    assert.equal(lamp.emissiveIntensity,0);
    assert.equal(tourData().lighting.lamps,0);
    assert.ok(daylight.lamps.every(l=>!l.intensity));
    const daySky=world.background.clone(),daySun=daylight.sun.intensity,savedDay=yaml();
    $('viewNight').click();
    updateLighting(world,true);
    assert.equal(yaml(),savedDay);
    assert.equal(tourData().lighting.lamps,0);
    assert.equal(daylight.sun.intensity,0);
    assert.ok(world.background.b>world.background.r && world.background.b<daySky.b);
    assert.ok(makeModel(false).userData.daylight.lamps.some(l=>l.intensity>0));
    assert.ok(lamp.emissiveIntensity>1 && lamp.emissive.r>lamp.emissive.b);
    assert.ok(world.children.some(m=>m.isMesh && m.material!==lamp && m.material.emissive?.getHex()===0));
    assert.equal(fittings.length,2);
    assert.equal(liveFittings(fittings,false).length,1);
    assert.equal(daylight.lamps.length,2);
    assert.ok(daylight.lamps.every(l=>l.intensity>0));
    const [chandelier,vanity]=tourData().floors[0].items;
    assert.equal(chandelier.lampWatts,44);
    assert.ok(Math.abs(chandelier.above_floor+library.arc_chandelier.size[1]-ceilingOver([2500,3500]))<1);
    assert.equal(vanity.lampWatts,22);
    const source=fittings.find(l=>l.e===22);
    assert.ok(Math.abs(source.p[1]-1.788)<.001 && Math.abs(source.ax[2])>.99);
    $('viewDay').click();
    updateLighting(world,true);
    assert.ok(world.background.equals(daySky));
    assert.equal(daylight.sun.intensity,daySun);
    assert.equal(world.environmentIntensity,1);
    assert.equal(yaml(),savedDay);
    assert.equal(lamp.emissiveIntensity,0);
    assert.equal(lamp.color.getHex(),0xffffff);
    assert.ok(daylight.lamps.every(l=>!l.intensity));
    // An older lamp that stands lights from under its bulb, and its shade glows with the bulb.
    plan.items=[{type:'box',model:'cove_floor_lamp',at:[2500,3500]}];
    all.lighting={};
    const lampRoom=makeModel(true),standing=lampRoom.userData.fittings,shade=lampRoom.userData.shades[0];
    assert.equal(standing.length,1);
    assert.ok(Math.abs(standing[0].p[1]-(DATA.catalog.cove_floor_lamp.lampAt/1000-.012))<.003);
    assert.equal(lampRoom.userData.shades.length,1);
    assert.equal(shade.emissiveIntensity,0);
    $('viewNight').click();
    updateLighting(lampRoom,true);
    assert.ok(shade.emissiveIntensity>0 && shade.emissive.r>shade.emissive.b && lampRoom.userData.lamp.emissiveIntensity>1);
    $('viewDay').click();
    updateLighting(lampRoom,true);
    assert.equal(shade.emissiveIntensity,0);
    plan.items=savedItems;plan.fittings=savedFittings;all.lighting=savedLighting;
  }
  // Exercise the actual controls, shadow cameras and scene geometry on every example.
  $('preset-Sunset').click();
  const sunset=yaml();
  assert.ok(sunset.includes('lighting:')&&sunset.includes('sun:'));
  assert.equal(sunAngles(all.sun).bearing,265);
  const direction=$('light-bearing');
  direction.value=40;direction.oninput();
  direction.value=90;direction.oninput();direction.onchange();
  assert.equal(sunAngles(all.sun).bearing,90);
  const litScene=makeModel(true);
  const rig=litScene.userData.daylight;
  assert.ok(rig.sun.castShadow&&rig.sun.position.x>rig.sun.target.position.x);
  assert.ok(rig.sun.position.y>rig.sun.target.position.y);
  assert.ok(litScene.children.some(m=>m.isMesh&&m.castShadow&&m.receiveShadow));
  assert.ok(litScene.children.filter(m=>m.material?.transparent).every(m=>!m.castShadow));
  assert.ok(rig.lamps.length<=4);
  if(M.fittings.some(f=>['track','downlight'].includes(f.type))) assert.ok(rig.lamps.length);
  litScene.updateMatrixWorld(true);
  rig.sun.shadow.updateMatrices(rig.sun);
  for(const x of [0,X/1000]) for(const y of [0,M.ceil/1000]) for(const z of [0,Y/1000]){
    const p=new THREE.Vector3(x,y,z).project(rig.sun.shadow.camera);
    assert.ok(p.toArray().every(v=>Math.abs(v)<=1),'shadow camera covers all building corners');
  }
  assert.equal(rig.sun.intensity,5*.92);
  const exportedLight=tourData();
  assert.equal(exportedLight.lighting.exposure,1.08);
  assert.ok(exportedLight.floors.every(f=>f.sun===all.sun));
  assert.ok(offlineTour().includes('"warmth":0.98'));
  $('undo').click();assert.equal(yaml(),sunset);
  $('redo').click();assert.equal(sunAngles(all.sun).bearing,90);
  $('resetLighting').click();assert.equal(yaml(),original);
  $('undo').click();$('undo').click();$('undo').click();
  assert.equal(yaml(),original);
  past.length=future.length=0;
  const beforeLeaving={returnValue:null,preventDefault(){this.stopped=true;}};
  for(let i=0;i<models.length;i++){
    $('floor').onchange({target:{value:i}});
    assert.ok(drawing.innerHTML.includes('data-id="items-0"'));
    const shown=records();
    for(const o of shown){
      assert.ok([o.x,o.y,o.w,o.h].every(Number.isFinite),o.id);
      place(o,o.x+100,o.y+50);
      const moved=records().find(q=>q.id===o.id);
      assert.ok(Math.abs(moved.x-o.x-100)<1e-6&&Math.abs(moved.y-o.y-50)<1e-6&&Math.abs(moved.w-o.w)<1e-6,o.id+' moves as a whole');
      place(moved,o.x,o.y);
    }
    const modeled=(plan.items||[]).filter(item=>item.model);
    if(modeled.length){
      // The live view batches models sharing a material. Count triangles after batching.
      const triangles=scene=>scene.children.reduce((n,o)=>n+(o.isMesh?
        (o.geometry.index?.count??o.geometry.attributes.position.count)/3:0),0);
      const expected=modeled.reduce((count,item)=>count+[item.model,item.above||[]].flat().filter(n=>typeof n==='string').reduce((n,u)=>n+library[u].triangles,0),0);
      // a row of units stands in the editor where model.py puts it
      const near=list=>(list||[]).map(([n,w])=>[n,Math.round(w)]);
      sceneObjects(true).items.forEach((item,k)=>{
        if(item.units) for(const part of ['units','above']) assert.equal(JSON.stringify(near(item[part])),JSON.stringify(near(M.items[k][part])));
      });
      const live=makeModel(true);
      const saved=plan.items;
      plan.items=saved.filter(item=>!item.model);
      const empty=makeModel(true);
      plan.items=saved;
      assert.equal(triangles(live)-triangles(empty),expected,'walkthrough includes every model part');
    }
    const sceneTest=makeModel();
    assert.ok(sceneTest.children.length>20);
    for(const obj of sceneTest.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  }
  assert.equal(yaml(),original);
  events.beforeunload(beforeLeaving);assert.ok(!beforeLeaving.stopped);
  const turning=records().find(o=>o.key==='doors'&&!o.points);
  selected=turning.id; refresh();
  $('rotate').click();
  assert.notEqual(yaml(),original);
  events.beforeunload(beforeLeaving);assert.ok(beforeLeaving.stopped);
  $('floor').onchange({target:{value:0}});
  $('undo').click();assert.equal(yaml(),original);assert.equal(floor,models.length-1);
  $('redo').click();assert.notEqual(yaml(),original);
  $('undo').click();
  $('library').value='rug';$('add').click();
  assert.equal(current().obj.type,'rug');
  $('x').valueAsNumber=1000;$('x').onchange();
  assert.equal(current().x,1000);
  if(!raw.floors){
  $('snap').value='50';canvas.hidden=true;
  const pointer={target:{closest:()=>({dataset:{id:selected}})},pointerId:1,button:0,clientX:0,clientY:0};
  for(const cancel of ['Escape','pointercancel','release']){
    drawing.onpointerdown(pointer);
    drawing.onpointermove({...pointer,clientX:83});
    assert.equal(current().x,1100);
    if(cancel==='Escape') events.keydown({key:'Escape'});
    if(cancel==='pointercancel') drawing.onpointercancel(pointer);
    drawing.onlostpointercapture(pointer);
    if(cancel==='release') $('undo').click();
    assert.equal(current().x,1000);
  }
  const right={key:'ArrowRight',target:{tagName:'DIV'},preventDefault(){}};
  events.keydown(right);
  assert.equal(current().x,1050);
  events.keydown({...right,shiftKey:true});
  assert.equal(current().x,1051);
  $('undo').click();$('undo').click();
  // A door keeps its clear width and hinge when moved between wall orientations.
  const door={swing:'down',hinge:'left'};
  const wall=[1000,0,1100,3000], box=[630,800,1530,950];
  const fit=fitDoor(door,box,[wall],[],120);
  assert.equal(JSON.stringify(fit.door.at),'[1000,425,1100,1325]');
  assert.equal(fit.door.hinge,'bottom');
  assert.equal(fit.door.swing,'right');
  const back=fitDoor(fit.door,fit.door.at,[[0,800,3000,950]],[],120);
  assert.equal(back.door.swing,'down');
  assert.equal(back.door.hinge,'left');
  assert.equal(fitDoor(door,box,[wall],[],20),null);
  assert.equal(fitDoor(door,box,[wall],[[1000,500,1100,1500]],120),null);
  assert.equal(fitDoor(door,box,[[1000,0,1100,800]],[],120),null);
  const dbl=fitDoor({swing:'up',double:true},box,[wall],[],120);
  assert.equal(dbl.door.double,true);
  assert.equal(dbl.door.hinge,undefined);
  assert.equal(JSON.stringify(joinWall([1120,500,2120,650],[wall],-1,100).box),'[1100,500,2100,650]');
  assert.equal(JSON.stringify(joinWall([30,20,950,120],[wall],-1,100).box),'[80,0,1000,100]');
  assert.equal(joinWall(box,[box],0,100).guides.length,0);
  $('magnet').checked=true;
  const beforeSnap=yaml();
  selected='doors-0';
  drawing.onpointerdown(pointer);
  drawing.onpointermove({...pointer,clientX:50,clientY:50});
  assert.equal(current().x,raw.doors[0].at[0]);
  assert.equal(current().y,raw.doors[0].at[1]+50);
  assert.ok(drawing.innerHTML.includes('stroke-dasharray'));
  drawing.onpointermove({...pointer,clientX:50,clientY:50,altKey:true});
  assert.equal(current().x,raw.doors[0].at[0]+50);
  drawing.onpointercancel(pointer);
  assert.equal(yaml(),beforeSnap);
  const host=plan.walls.findIndex(w=>followsWall(w,plan.doors[0].at));
  assert.ok(host>=0);
  selected='walls-'+host;
  events.keydown(right);
  assert.equal(plan.doors[0].at[0],raw.doors[0].at[0]+50);
  assert.equal(plan.walls[host][0],raw.walls[host][0]+50);
  $('undo').click();
  assert.equal(yaml(),beforeSnap);
  selected='doors-0';
  drawing.onpointerdown(pointer);
  drawing.onpointermove({...pointer,clientX:50,clientY:50});
  drawing.onlostpointercapture(pointer);
  $('layer-rooms').click();
  selected='room-0-0';refresh();
  const beforeRoom=yaml();
  assert.equal(roomArea([[0,0,2000,1000],[1000,0,3000,2000]]),5);
  assert.ok($('selection').textContent.includes('m²'));
  assert.ok(drawing.innerHTML.includes('data-handle="se"'));
  if(M.X===15000) assert.equal(withinOutline([9000,6000,11000,8000]),false);
  const resize=(handle,dx,dy,cancel=false)=>{
    drawing.onpointerdown({...pointer,target:{...pointer.target,dataset:{handle}}});
    drawing.onpointermove({...pointer,clientX:dx,clientY:dy});
    if(cancel) drawing.onpointercancel(pointer);
    else drawing.onlostpointercapture(pointer);
  };
  resize('se',-150,-150,true);
  assert.equal(yaml(),beforeRoom);
  $('m-width').valueAsNumber=-1;$('m-width').onchange();
  assert.equal(yaml(),beforeRoom);
  $('extend').click();
  assert.equal(plan.rooms[0].rects.length,2);
  $('remove').click();assert.equal(yaml(),beforeRoom);
  resize('e',-100,0);
  assert.equal(plan.rooms[0].size[0],raw.rooms[0].size[0]-100);
  assert.equal(plan.rooms[0].size[1],raw.rooms[0].size[1]);
  $('undo').click();assert.equal(yaml(),beforeRoom);$('redo').click();
  const beforeDims=yaml();
  $('layer-dimensions').click();
  $('down').click();
  const length=current().dim.mm;
  resize('0',0,100);
  assert.equal(current().dim.mm,length-100);
  $('m-length').valueAsNumber=1200;$('m-length').onchange();
  assert.equal(current().dim.mm,1200);
  const end=current().dim.down[1];
  $('m-start').valueAsNumber=end+1300;$('m-start').onchange();
  assert.equal(current().dim.mm,1300);
  $('m-length').valueAsNumber=2000;$('m-length').onchange();
  assert.equal(current().dim.down[1],end-700);
  $('remove').click();assert.equal(yaml(),beforeDims);
  selected='dim-1';refresh();
  resize('1',-100,0);
  assert.equal(current().dim.mm,raw.dimensions[1].mm-100);
  resize(undefined,0,-50);
  assert.equal(current().dim.line,raw.dimensions[1].line-50);
  $('layer-objects').click();
  const exported=yaml();
  $('walk').click();
  assert.ok(walking&&canStand(view.x,view.y));
  assert.ok(drawing.innerHTML.includes('id="walker"'));
  const initial={...view};
  const walkKey={key:'w',code:'KeyW',target:{tagName:'CANVAS'},preventDefault(){}};
  events.keydown(walkKey);
  events.frame(40);
  assert.ok(Math.hypot(view.x-initial.x,view.y-initial.y)>0);
  events.keyup(walkKey);events.frame(80);assert.equal(frameId,0);
  canvas.onpointerdown(pointer);
  canvas.onpointermove({...pointer,clientX:120,clientY:80});
  assert.notEqual(view.yaw,initial.yaw);
  canvas.onlostpointercapture();
  $('KeyS').onpointerdown(pointer);
  events.frame(20);
  assert.ok(touches.size);
  events.blur();
  assert.equal(touches.size,0);
  $('placeView').click();
  positionView({x:0,y:0});
  assert.ok(placing);
  positionView(initial);
  assert.ok(!placing);
  view={...initial};
  const liveScene=makeModel(true);
  assert.ok(liveScene.children.length<100);
  assert.ok(liveScene.children.some(m=>m.material?.transparent));
  for(const [i,d] of raw.doors.entries()){
    const rendered=doorGeometry(d);
    assert.equal(JSON.stringify(rendered.hole),JSON.stringify(M.doors[i].hole));
    assert.equal(JSON.stringify(rendered.leaves),JSON.stringify(M.doors[i].leaves));
  }
  for(const obj of liveScene.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  const camera=walkCamera(1.6);
  assert.ok(camera.isPerspectiveCamera);
  assert.equal(camera.position.y,1.6);
  const dir=camera.getWorldDirection(new THREE.Vector3());
  assert.ok(Math.abs(dir.x-Math.sin(view.yaw)*Math.cos(view.pitch))<1e-6);
  // Obstruct the camera with a new wall. The live view should move to free floor.
  edit(()=>plan.walls.push([view.x-200,view.y-200,view.x+200,view.y+200]));
  assert.ok(!canStand(initial.x,initial.y));
  assert.ok(canStand(view.x,view.y));
  $('undo').click();
  assert.ok(canStand(initial.x,initial.y));
  $('layer-rooms').click();assert.ok(walking);
  $('layer-dimensions').click();assert.ok(walking);
  $('layer-objects').click();
  for(const room of plan.rooms){
    assert.ok(setView(room.stand||middle(room.rects[0]),room.look,room));
    assert.ok(canStand(view.x,view.y));
  }
  const open=plan.doors.find(d=>!d.outside);
  const [a,b]=middle(open.at);
  assert.ok(canStand(a,b));
  const saved=plan.doors;
  plan.doors=saved.filter(d=>d!==open);syncFloor();
  assert.ok(!canStand(a,b));
  plan.doors=saved;syncFloor();
  assert.ok(canStand(a,b));
  assert.ok(!canStand(...middle(plan.windows[0].at)));
  assert.ok(!canStand(...middle(plan.doors.find(d=>d.outside).at)));
  setView(DATA.starts[0].at,DATA.starts[0].look);
  moveView(1,0,10000);
  assert.ok(canStand(view.x,view.y));
  $('plan').click();
  assert.ok(!walking);
  assert.equal(yaml(),exported);
  const sceneTest=makeModel();
  assert.ok(sceneTest.children.length>20);
  for(const obj of sceneTest.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  }else{
  // Two floors with walls, openings, furniture and rooms at an angle.
  const near=(a,b,by=1e-6)=>{
    if(typeof a==='number') return assert.ok(Math.abs(a-b)<=by,a+' is not '+b);
    if(a&&typeof a==='object'){assert.deepEqual(Object.keys(a).sort(),Object.keys(b).sort());for(const k in a) near(a[k],b[k],by);}
    else assert.equal(a,b);
  };
  const go=i=>$('floor').onchange({target:{value:i}});
  for(let i=0;i<models.length;i++){
    go(i);
    plan.doors.forEach((d,k)=>{const got=doorGeometry(d);near(got.hole,M.doors[k].hole);near(got.leaves,JSON.parse(JSON.stringify(M.doors[k].leaves)));near(got.pose,M.doors[k].pose,.01);});
  }
  go(0);
  const base=structuredClone(all), before=yaml(), clean=()=>structuredClone(plan), leaning=plan.doors.findIndex(d=>d.line), wide=d=>Math.hypot(d.line[2]-d.line[0],d.line[3]-d.line[1]);
  const take=id=>records().find(o=>o.id===id);
  let o=take('doors-'+leaning), start=clean(), width=wide(o.obj);
  // pulled off its wall it snaps back, far away it moves freely, over a straight wall it turns into it
  assert.equal(moveOnPlan(o,o.x+40,o.y-40,start,120).length,1);near(plan.doors[leaning].line,raw.floors[0].doors[leaning].line,.2);
  assert.equal(moveOnPlan(o,o.x+900,o.y-900,start,120).length,0);near(plan.doors[leaning].line,raw.floors[0].doors[leaning].line.map((v,i)=>v+(i%2?-900:900)));
  const post=plan.walls.findIndex(w=>Array.isArray(w)&&vertical(w)&&w[0]>0&&w[3]-w[1]>2500), host=plan.walls[post];
  moveOnPlan(o,(host[0]+host[2])/2-o.w/2,(host[1]+host[3])/2-o.h/2,start,120);
  near(plan.doors[leaning].at[3]-plan.doors[leaning].at[1],width,1);assert.ok(!plan.doors[leaning].line);
  assert.ok(['left','right'].includes(plan.doors[leaning].swing)&&['top','bottom'].includes(plan.doors[leaning].hinge));
  all=structuredClone(base);show();
  // a straight door dropped on a wall at an angle follows it, and does not land on the door that is there
  const path=plan.walls.findIndex(w=>w.path&&w.path.length>2), [p,q]=pieces(plan.walls[path]).find(([p,q])=>p[0]!==q[0]&&p[1]!==q[1]);
  const straight=plan.doors.findIndex(d=>d.at&&!d.outside);
  const drop=()=>{const s=take('doors-'+straight);return moveOnPlan(s,(p[0]+q[0]-s.w)/2,(p[1]+q[1]-s.h)/2,clean(),120);};
  assert.equal(drop().length,0);
  all=structuredClone(base);show();plan.doors.splice(leaning,1);
  const was=plan.doors[straight].at;assert.equal(drop().length,1);
  near(wide(plan.doors[straight]),Math.max(was[2]-was[0],was[3]-was[1]),.2);
  assert.ok(plan.doors[straight].line&&!plan.doors[straight].at);
  all=structuredClone(base);show();
  // a wall takes its openings along
  o=take('walls-'+path);moveOnPlan(o,o.x+60,o.y-30,clean(),0);
  near(plan.doors[leaning].line,raw.floors[0].doors[leaning].line.map((v,i)=>v+(i%2?-30:60)));
  all=structuredClone(base);show();assert.equal(yaml(),before);
  // rooms with a shape and dimensions at an angle
  const study=plan.rooms.findIndex(r=>r.name==='Study'), area=areaOf(plan.rooms[study]);
  $('layer-rooms').click();selected='room-'+study+'-0';refresh();assert.ok(drawing.innerHTML.includes('data-handle="c4"'));
  assert.ok(shiftMeasure(current(),'c3',-200,0));assert.ok(areaOf(plan.rooms[study])<area);
  assert.ok(!shiftMeasure(current(),'c3',20000,0));assert.ok(!shiftMeasure(current(),'c0',4000,2500));
  all=structuredClone(base);show();
  assert.ok(shiftMeasure(current(),null,50,0));near(plan.rooms[study].stand[0],raw.floors[0].rooms[study].stand[0]+50);near(areaOf(plan.rooms[study]),area);
  all=structuredClone(base);show();$('layer-dimensions').click();
  const tilted=plan.dimensions.findIndex(d=>d.between);selected='dim-'+tilted;refresh();
  assert.ok(shiftMeasure(current(),null,100,100));near(plan.dimensions[tilted].offset,raw.floors[0].dimensions[tilted].offset-141,1);
  assert.ok(shiftMeasure(current(),'1',-500,500));near(plan.dimensions[tilted].mm,raw.floors[0].dimensions[tilted].mm+707,1);
  $('m-length').valueAsNumber=3000;$('m-length').onchange();assert.equal(current().dim.mm,3000);
  all=structuredClone(base);show();$('layer-objects').click();assert.equal(yaml(),before);
  // walking: every room on every floor, through the angled door, not over the stairs or their opening
  $('walk').click();
  for(let i=0;i<models.length;i++){
    go(i);assert.ok(view&&canStand(view.x,view.y));
    for(const room of plan.rooms){assert.ok(setView(room.stand||roomCentre(room),room.look,room),room.name);assert.equal(roomAtView(view.x,view.y).name,room.name);}
    for(const d of plan.doors.filter(d=>!d.outside)) assert.ok(canStand(...(d.at?middle(d.at):[(d.line[0]+d.line[2])/2,(d.line[1]+d.line[3])/2])));
    for(const w of plan.windows) assert.ok(!canStand(...(w.at?middle(w.at):[(w.line[0]+w.line[2])/2,(w.line[1]+w.line[3])/2])));
    for(const s of [...M.stairs.map(s=>s.hole),...M.voids.map(v=>v.ring)]) assert.ok(!canStand(...middle(bounds(s))));
    const live=makeModel(true);
    for(const obj of live.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  }
  $('plan').click();go(models.length-1);assert.equal(yaml(),before);
  }
  yaml()
`,context);
process.stdout.write(draft);
const page=vm.runInContext('offlineTour()',context);
assert.equal(vm.runInContext('yaml()',context),draft,'generation preserves the edited plan');
assert.ok(!page.includes('<script src=')&&!page.includes('const DATA='));
const embedded=[...page.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
assert.equal(embedded.length,21);
assert.ok(embedded.some(code=>code.includes('function buildOutside(')));
assert.ok(embedded.some(code=>code.includes('function setupMirrors(')));
assert.ok(embedded.some(code=>code.includes('function setupReflections(')));
assert.ok(embedded.some(code=>code.includes('function setupPerson(')));
assert.ok(embedded.some(code=>code.includes('function setupQuality(')));
assert.ok(embedded.some(code=>code.includes('function setupMobileWalk(')));
assert.ok(embedded.some(code=>code.includes('function setupVR(')));
assert.ok(embedded.some(code=>code.includes('function setupDoors(')));
assert.ok(embedded.some(code=>code.includes('function createDaylight(')));
assert.ok(embedded.some(code=>code.includes('function finishOptions(')));
for(const code of embedded) new vm.Script(code);
const exported=vm.runInNewContext(embedded[0]+';PLAN');
assert.equal(exported.floors.at(-1).items.at(-1).type,'rug');
assert.equal(exported.floors.length,vm.runInContext('models.length',context));
const expectedSlides=vm.runInContext('JSON.stringify((all.floors||[all]).flatMap(f=>(f.doors||[]).filter(d=>d.slide).map(d=>d.slide)))',context);
const sliding=exported.floors.flatMap(f=>f.doors.filter(d=>d.slide));
assert.equal(JSON.stringify(sliding.map(d=>d.slide)),expectedSlides);
assert.ok(sliding.every(d=>d.arrow.length&&d.leaves.length));
for(const floor of exported.floors){
  const {nx,ny,runs}=floor.grid;
  assert.equal(runs.reduce((a,b)=>a+b),nx*ny);
  assert.ok(floor.rooms.every(r=>r.spot.every(Number.isFinite)));
}
context.exported=exported;
vm.runInContext(fs.readFileSync(require.resolve('../drafttour/viewer/languages.js'),'utf8')+';var tr=SPEECH.say,called=SPEECH.name;',context);

// Run the viewer's real router and tour-stop logic without a graphics context.
const viewer=fs.readFileSync(require.resolve('../drafttour/viewer/app.js'),'utf8');
const section=(start,end)=>{
  const a=viewer.indexOf(start), b=viewer.indexOf(end,a);
  assert.ok(a>=0&&b>a,'viewer/app.js no longer has the part from "'+start+'" to "'+end+'"');
  return viewer.slice(a,b);
};
vm.runInContext(`{
  for(const floors of [models,exported.floors]){
  const FL=floors.map((P,i)=>({P,i,rooms:P.rooms})); let F=FL[0];
  const PLAN={floors}, ROOMS=FL.flatMap(f=>f.rooms.map(r=>({...r,f})));
  const start=DATA.starts[0], me={x:start.at[0],d:start.at[1]};
  let tour, path, look, settle, todo, climb, ride, message;
  const say=text=>message=text, esc=text=>text, apply=()=>{}, ft=String;
  ${embedded.find(code=>code.includes('function setupDoors('))}
  ${section('const posed =','\n')}
  const DOORS=setupDoors(THREE,FL,new THREE.Scene(),{M:x=>x/1000,posed});
  ${section('const CELL =','// ---------- camera state')}
  ${section('const halt =','const travel =')}
  ${section('const travel =','\n')}
  ${section('let routeError =','const stopTour =')}
  for(const name of DATA.tour){
    const room=ROOMS.find(r=>r.name===name);
    tour={i:0,stops:[room]};
    nextStop();
    assert.equal(routeError,'');assert.ok(todo.length);
    [me.x,me.d]=todo.at(-1).walk.at(-1);F=room.f;
  }
  // a straight line may not cut the corner of a blocked cell, however little
  const open={P:{grid:{nx:100,ny:100}},free:new Uint8Array(10000).fill(1)};
  assert.ok(clear([5150,9350],[4350,8900],open));
  open.free[90*100+47]=0;
  assert.ok(!clear([5150,9350],[4350,8900],open));assert.ok(!clear([4350,8900],[5150,9350],open));
  assert.ok(!clear([4650,9150],[4850,8950],open));assert.ok(clear([4650,8850],[4650,9350],open));assert.ok(clear([4750,9150],[4950,9150],open));
  F=FL[0];delete F.doorGrid;F.free.fill(0);
  F.free[0]=F.free[F.free.length-1]=1;
  me.x=me.d=CELL/2;
  const {nx,ny}=F.P.grid;
  tour={i:0,stops:[{name:'Closed',f:F,spot:[(nx-.5)*CELL,(ny-.5)*CELL]}]};
  nextStop();
  assert.equal(tour,null);
  assert.match(message,/No walking route to Closed/);
  assert.deepEqual([me.x,me.d],[CELL/2,CELL/2]);
  }
}`,context);
