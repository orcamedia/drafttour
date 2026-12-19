// Exercise the generated inline scripts with real Three.js geometry and a minimal DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const nodes = {};
function node(id) {
  return nodes[id] ??= {style:{},classList:{contains:()=>false},setAttribute(){},replaceChildren(){},click(){this.onclick();}};
}
const context=vm.createContext({
  structuredClone,atob,console,document:{getElementById:node},window:{addEventListener(name,fn){if(name==='beforeunload') context.leave=fn;}},Option:class{},assert
});
const html=fs.readFileSync(process.argv[2],'utf8');
for(const [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script,context);
const draft=vm.runInContext(`
  const original=yaml();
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
    const sceneTest=makeModel();
    assert.ok(sceneTest.children.length>20);
    for(const obj of sceneTest.children) if(obj.geometry) assert.ok(obj.geometry.attributes.position.array.every(Number.isFinite));
  }
  assert.equal(yaml(),original);
  leave(beforeLeaving);assert.ok(!beforeLeaving.stopped);
  const turning=records().find(o=>o.key==='doors'&&!o.points);
  selected=turning.id; refresh();
  $('rotate').click();
  assert.notEqual(yaml(),original);
  leave(beforeLeaving);assert.ok(beforeLeaving.stopped);
  $('floor').onchange({target:{value:0}});
  $('undo').click();assert.equal(yaml(),original);assert.equal(floor,models.length-1);
  $('redo').click();assert.notEqual(yaml(),original);
  $('undo').click();
  $('library').value='rug';$('add').click();
  assert.equal(current().obj.type,'rug');
  $('x').valueAsNumber=1000;$('x').onchange();
  assert.equal(current().x,1000);
  yaml()
`,context);
process.stdout.write(draft);

// Run the viewer's real router and tour-stop logic without a graphics context.
const viewer=fs.readFileSync(require.resolve('../plan2tour/viewer/app.js'),'utf8');
const section=(start,end)=>{
  const a=viewer.indexOf(start), b=viewer.indexOf(end,a);
  assert.ok(a>=0&&b>a,'viewer/app.js no longer has the part from "'+start+'" to "'+end+'"');
  return viewer.slice(a,b);
};
vm.runInContext(`{
  const FL=models.map((P,i)=>({P,i,rooms:P.rooms})); let F=FL[0];
  const PLAN={floors:models}, ROOMS=FL.flatMap(f=>f.rooms.map(r=>({...r,f})));
  const start=DATA.start, me={x:start.at[0],d:start.at[1]};
  let tour, path, look, settle, todo, climb, message;
  const say=text=>message=text, esc=text=>text, apply=()=>{}, ft=String;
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
  F=FL[0];F.free.fill(0);
  F.free[0]=F.free[F.free.length-1]=1;
  me.x=me.d=CELL/2;
  const {nx,ny}=F.P.grid;
  tour={i:0,stops:[{name:'Closed',f:F,spot:[(nx-.5)*CELL,(ny-.5)*CELL]}]};
  nextStop();
  assert.equal(tour,null);
  assert.match(message,/No walking route to Closed/);
  assert.deepEqual([me.x,me.d],[CELL/2,CELL/2]);
}`,context);
