// Exercise the generated inline scripts with real Three.js geometry and a minimal DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const nodes = {}, events = {};
function node(id) {
  return nodes[id] ??= {focus(){},setPointerCapture(){},getScreenCTM(){return {a:.1,inverse(){}};},style:{},classList:{contains:()=>false},setAttribute(){},replaceChildren(){},click(){this.onclick();}};
}
const context=vm.createContext({
  structuredClone,console,document:{getElementById:node},window:{addEventListener(k,fn){events[k]=fn;}},events,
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
