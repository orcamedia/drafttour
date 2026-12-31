// Run the viewer's navigation and animation against a right-angle walking route.
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const viewer=fs.readFileSync(require.resolve('../drafttour/viewer/app.js'),'utf8');
const part=(a,b)=>viewer.slice(viewer.indexOf(a),viewer.indexOf(b,viewer.indexOf(a)));
const nodes={},noop=()=>{},floor={i:0,y:0};
const room={name:'Study',f:floor,rects:[[0,0,10000,3000]],spot:[2000,1000],look:[2000,0]};
const ctx=vm.createContext({assert,ROOMS:[room,{...room,name:'Bedroom'}],F:floor,M:v=>v/1000,
  $:id=>nodes[id]??={setAttribute:noop},sel:null,called:s=>s,tr:s=>s,esc:s=>s,MANY:false,
  me:{x:0,d:0,yaw:0,pitch:0},mode:'walk',still:false,goal:null,climb:null,ride:null,settle:null,
  tour:null,look:null,todo:[],path:null,keys:new Set(),stick:[0,0],gaze:[0,0],doorsTurned:false,
  OUT:null,UNEVEN:false,DOORS:{advance:()=>true,step:()=>false},roomAt:()=>room,
  say:noop,apply:noop,adapt:noop,redraw:noop,releaseInputs:noop,journey:()=>[{walk:[[1000,0],[1000,1000],[2000,1000]]}],
  enter:r=>{ctx.direct=r;},routeError:'',W:390,Hh:700});
vm.runInContext([
  part('const halt =','const homeOf ='),part('const face =','const enter ='),
  part('const nextStop =','// ---------- measuring'),part('const roomFrame =','if (MANY)'),
  part('const step = dt','// waits until the graphics'),`
  updateRooms();
  assert.ok($('roomForward').title.includes('Bedroom'));
  $('roomForward').onclick();
  let max=0;
  for(let i=0;i<300&&tour;i++){
    const {x,d}=me;
    step(.05);
    max=Math.max(max,Math.hypot(me.x-x,me.d-d));
    assert.ok(me.d===0||me.x===1000||me.d===1000);
  }
  assert.ok(max>60&&max<=75.01);
  assert.ok(!tour&&me.x===2000&&me.d===1000&&Math.abs(me.yaw)<.06);
  showRoom(ROOMS[0]);step(.05);stopTour();
  assert.ok(!tour&&!path&&!todo.length&&!look);
  still=true;showRoom(ROOMS[1]);assert.equal(direct,ROOMS[1]);
  mode='over';
  const frame=aspect=>roomFrame(ROOMS[0],{az:0,el:1,fov:32},aspect);
  assert.equal(frame(1).x,5);
  assert.ok(frame(.5).span>=20&&frame(2).span<10);
  const poly=roomFrame({...ROOMS[0],poly:[[0,0],[2000,0],[0,1000]]},{az:.3,el:1,fov:32},1);
  assert.ok(poly.x===1&&poly.z===.5&&Number.isFinite(poly.span));
  `].join('\n'),ctx);

const range={setAttribute:noop},buttons=[{},{}],stage={style:{setProperty:(k,v)=>stage.split=v},
  getBoundingClientRect:()=>({left:25,width:300}),setPointerCapture:id=>stage.pointer=id,
  hasPointerCapture:id=>id===stage.pointer};
const reveal=fs.readFileSync(require.resolve('../drafttour/editor/reveal.js'),'utf8');
vm.runInNewContext(reveal+'\nrevealControls();',{document:{querySelector:s=>s==='main'?stage:range,querySelectorAll:()=>buttons}});
stage.onpointerdown({isPrimary:true,button:0,pointerId:1,clientX:100});
assert.equal(stage.split,'25%');
stage.onpointermove({pointerId:1,clientX:400});
assert.equal(stage.split,'100%');
buttons[1].onclick();assert.equal(stage.split,'0%');
range.value='67';range.oninput();assert.equal(stage.split,'67%');
