// Exercise the viewer's real meshes, pointer ray and WebXR trigger without a GPU.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const T = require('../drafttour/vendor/three.min.js');
const source = file => fs.readFileSync(require.resolve('../drafttour/viewer/'+file+'.js'),'utf8');
const setup = vm.runInNewContext(source('doors')+'\nsetupDoors',{Uint8Array});
const posed = vm.runInNewContext(source('app').split('\n').find(l=>l.startsWith('const posed ='))+'\nposed');
const swing = {h:[0,0],shut:[1,0],open:[0,1],w:1000};
function make(d, more = {}) {
  const scene = new T.Scene(), base = new T.Group();
  scene.add(base);
  const f = {y:0,g:{base},P:{doors:[d],doorH:2100,grid:{nx:20,ny:20,cell:100},...more},free:new Uint8Array(400).fill(1)};
  const doors = setup(T,[f],scene,{M:x=>x/1000,posed});
  const item = doors.doors[0];
  assert.equal(item.leaves[0].visible,false);
  doors.show(true);
  scene.updateMatrixWorld(true);
  return {scene,f,doors,item};
}
const {scene,f,doors,item} = make({leaves:[swing]});
const cam = new T.PerspectiveCamera(60,1,.01,20);
cam.position.set(.5,1,2);cam.updateMatrixWorld();
const canvas = {getBoundingClientRect:()=>({left:10,top:20,width:100,height:100})};
const tap = ()=>doors.tap(60,70,cam,canvas,f);
const wall = new T.Mesh(new T.BoxGeometry(2,3,.1),new T.MeshBasicMaterial());
wall.position.set(.5,1,1);f.g.base.add(wall);scene.updateMatrixWorld(true);
assert.equal(tap(),false,'cannot tap through a nearer wall');
wall.visible=false;
f.g.base.visible=false; doors.shown();
assert.equal(tap(),false,'hidden levels cannot intercept a tap');
f.g.base.visible=true; doors.shown();
assert.ok(!doors.clearPath(f,[500,900],[500,-900]));
assert.ok(tap());
doors.step(.225);
assert.ok(!doors.walkable(500,500,f),'diagonal leaf blocks actual footprint');
assert.ok(doors.walkable(900,0,f),'clear end is already passable');
doors.step(.225);
assert.ok(doors.clearPath(f,[500,900],[500,-900]));
assert.ok(!doors.walkable(0,700,f),'parked leaf still blocks');
assert.equal(doors.routeFloor(f).free[140],0);
doors.toggle(item);doors.step(.225,f,[500,500]);
assert.equal(item.to,1,'closing reverses on contact');
doors.show(false); doors.show(true);
assert.equal(doors.advance(f,[500,1000],[500,-2000]),false,'route waits even with no waypoint at door');
doors.step(.45);
assert.equal(doors.advance(f,[500,1000],[500,-2000]),true);
const slide = make({slide:'wall',leaves:[{rest:[0,0],h:[-1000,0],w:1000,open:[1,0]}]});
slide.doors.toggle(slide.item);slide.doors.step(.45*.85);
assert.ok(!slide.doors.walkable(100,0,slide.f),'still blocks after 82 percent');
assert.ok(slide.doors.walkable(900,0,slide.f));
const fold = make({pose:[2000,3000,90],fold:true,leaves:[{...swing,w:500,pair:0},{...swing,w:500,pair:1}]});
assert.ok(!fold.doors.walkable(2000,3750,fold.f));
fold.doors.toggle(fold.item);fold.doors.step(.45);
assert.ok(fold.doors.walkable(2000,3750,fold.f));
assert.ok(!fold.doors.walkable(1700,3000,fold.f));

const open = make({leaves:[swing]},{doorsOpen:true});
assert.equal(open.item.t,1,'doors_open starts with the door open');
assert.ok(open.doors.clearPath(open.f,[500,900],[500,-900]));
open.doors.toggle(open.item);open.doors.step(.45);
assert.equal(open.item.t,0,'and it can still be closed');
assert.equal(make({lift:0,leaves:[swing]},{doorsOpen:true}).item.t,0,'a lift keeps its doors closed');

// Run the actual VR trigger handler, with the controller aimed at the closed leaf.
doors.show(false);doors.show(true);scene.updateMatrixWorld(true);
const vr = source('vr'), hands = [new T.Group()];
hands[0].position.copy(cam.position);hands[0].updateMatrixWorld();
vm.runInNewContext(vr.slice(vr.indexOf('const point ='),vr.indexOf('const tick ='))+'\nchoose();',{
  T,doors,hands,active:0,held:true,aim:null,panel:{visible:false},floor:()=>f,DOTS:28,v3:(...args)=>new T.Vector3(...args)
});
assert.equal(item.to,1);

// With baked light each side of a closed leaf takes the light its frame has on that side.
const frame = new T.BoxGeometry(.05,2.1,.1).toNonIndexed().translate(-.025,1.05,0), shade = new Uint8Array(frame.attributes.position.count*3);
for (let i=0;i<frame.attributes.position.count;i++) shade.fill(frame.attributes.normal.getZ(i)>0?200:80,i*3,i*3+3);
const lit = setup(T,[{...f,VL:shade,SC:{parts:[{geo:frame,mat:'door',at:0}]},P:{...f.P,doors:[{leaves:[swing]}]}}],new T.Scene(),{M:x=>x/1000,posed,baked:true});
lit.light();
const face = lit.doors[0].leaves[0].children[0].geometry.attributes;
for (let i=0;i<face.position.count;i++) if (Math.abs(face.normal.getZ(i))>.5) assert.equal(Math.round(face.light.getX(i)*255),face.normal.getZ(i)>0?200:80);

// The frame of a glass leaf and the handles are black until the plan's palette gives frames a colour.
const colours = (opts, leaf) => { const d = setup(T,[{...f,P:{...f.P,doors:[{leaves:[leaf]}]}}],new T.Scene(),{M:x=>x/1000,posed,...opts}); return new Set(d.doors[0].leaves[0].children.map(m=>m.material.color.getHexString())); };
assert.ok(colours({},{...swing,glass:1}).has('1d1d1e'));
const brown = colours({frame:'#7a5c3e'},{...swing,glass:1});
assert.ok(brown.has('7a5c3e')&&!brown.has('1d1d1e'));
assert.ok(colours({frame:'#7a5c3e'},swing).has('7a5c3e'),'the handle of a wooden door');
// and the tour hands that colour over from the plan of the floor, where the palette is
assert.match(source('app'),/setupDoors\(T, FL, building, \{[^}]*frame: \(FL\[0\]\.P\.palette \|\| \{\}\)\.frame \}\)/);
