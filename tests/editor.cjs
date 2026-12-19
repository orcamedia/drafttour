// Exercise the generated inline scripts with real Three.js geometry and a minimal DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const nodes = {}, events = {};
function node(id) {
  return nodes[id] ??= {insertAdjacentHTML(_,s){this.innerHTML+=s;},focus(){},setPointerCapture(){},getScreenCTM(){return {a:.1,inverse(){}};},style:{},classList:{contains:()=>false,toggle(){}},setAttribute(){},replaceChildren(){},click(){this.onclick();}};
}
const context=vm.createContext({
  performance:{now:()=>0},requestAnimationFrame:cb=>{events.frame=cb;return 1;},cancelAnimationFrame(){},
  structuredClone,console,setTimeout:()=>1,clearTimeout(){},document:{getElementById:node},window:{addEventListener(k,fn){const old=events[k];events[k]=e=>{old?.(e);fn(e);};}},events,
  DOMPoint:class{constructor(x,y){this.x=x;this.y=y;}matrixTransform(){return this;}},
  Option:class{},assert
});
const html=fs.readFileSync(process.argv[2],'utf8');
for(const [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script,context);
const draft=vm.runInContext(`
  assert.ok(drawing.innerHTML.includes('data-id="items-0"'));
  selected='doors-0'; refresh();
  const original=yaml();
  $('rotate').click();
  assert.notEqual(yaml(),original);
  $('undo').click();assert.equal(yaml(),original);
  $('redo').click();assert.notEqual(yaml(),original);
  $('undo').click();
  $('library').value='rug';$('add').click();
  assert.equal(current().obj.type,'rug');
  $('x').valueAsNumber=1000;$('x').onchange();
  assert.equal(current().x,1000);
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
  setView(M.start.at,M.start.look);
  moveView(1,0,10000);
  assert.ok(canStand(view.x,view.y));
  $('plan').click();
  assert.ok(!walking);
  assert.equal(yaml(),exported);
  const sceneTest=makeModel();
  assert.ok(sceneTest.children.length>20);
  for(const obj of sceneTest.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  yaml()
`,context);
process.stdout.write(draft);

// Run the viewer's real grid router and tour-stop logic without a graphics context.
const viewer=fs.readFileSync(require.resolve('../plan2tour/viewer/app.js'),'utf8');
const section=(start,end)=>viewer.slice(viewer.indexOf(start),viewer.indexOf(end,viewer.indexOf(start)));
vm.runInContext(`{
  const PLAN=M, me={x:PLAN.start.at[0],d:PLAN.start.at[1]};
  let tour, path, look, message;
  const say=text=>message=text, esc=text=>text, apply=()=>{}, ft=String;
  ${section('const { cell: CELL','// ---------- camera state')}
  ${section("let routeError =","const stopTour =")}
  for(const name of M.tour){
    const room=M.rooms.find(r=>r.name===name);
    tour={i:0,stops:[room]};
    nextStop();
    assert.ok(path,routeError);
    [me.x,me.d]=path.at(-1);
  }
  free.fill(0);
  free[0]=free[free.length-1]=1;
  me.x=me.d=CELL/2;
  tour={i:0,stops:[{name:'Closed',spot:[X-CELL/2,Y-CELL/2]}]};
  nextStop();
  assert.equal(tour,null);
  assert.match(message,/No walking route to Closed/);
  assert.deepEqual([me.x,me.d],[CELL/2,CELL/2]);
}`,context);
