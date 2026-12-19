// Exercise the generated inline scripts with real Three.js geometry and a minimal DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const nodes = {};
function node(id) {
  return nodes[id] ??= {style:{},classList:{contains:()=>false},setAttribute(){},replaceChildren(){},click(){this.onclick();}};
}
const context=vm.createContext({
  structuredClone,console,document:{getElementById:node},window:{addEventListener(){}},Option:class{},assert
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
