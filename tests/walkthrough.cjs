// Simulated phone sensors and XR input, with real Three.js camera and menu raycasts.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const T = require('../drafttour/vendor/three.min.js');
const read = name => fs.readFileSync(require.resolve('../drafttour/viewer/' + name + '.js'), 'utf8');
const win = new EventTarget(), doc = new EventTarget();
const emit = (target, type, fields = {}) => target.dispatchEvent(Object.assign(new Event(type), fields));
const nodes = {}, $ = id => nodes[id] ??= Object.assign(new EventTarget(), {
  setAttribute(name, value) { this[name] = value; },
  firstElementChild: { style: {} }, setPointerCapture(){},
  getBoundingClientRect: () => ({width:100,top:0,left:0})
});
doc.body = {classList:{toggle:(key, value) => doc[key] = value}};
doc.createElement = () => ({getContext: () => ({
  clearRect(){},beginPath(){},roundRect(){},fill(){},fillText(){}
})});
const navigator = {maxTouchPoints:2};
const context = vm.createContext({window:win, document:doc, navigator, matchMedia:()=>({matches:false}), setTimeout, clearTimeout, console});
vm.runInContext(read('languages') + '\n' + read('mobile') + '\n' + read('vr'), context);
async function phone(){
  const me = {yaw:0,pitch:0};
  let message, manual = true, value;
  win.isSecureContext = true;
  win.DeviceOrientationEvent = {requestPermission:async()=> 'denied'};
  const reset = context.bindWalkStick($('move'), v => value = v, ()=>{}, ()=>{});
  const mobile = context.setupMobileWalk({T, me, $, say:s=>message=s, redraw(){}, release:reset, manual:()=>manual});
  mobile.update(true);
  emit($('move'),'pointerdown',{pointerId:7,button:0,clientX:50,clientY:0});
  assert.equal(value[1],-1);
  emit($('move'),'pointercancel',{pointerId:9});
  assert.equal(value[1],-1);
  emit($('move'),'lostpointercapture',{pointerId:7});
  assert.equal(value[1],0);
  await $('expandWalk').onclick();
  assert.equal(doc.focusWalk,true);
  emit(win,'keydown',{key:'Escape'});
  assert.equal(doc.focusWalk,false);
  await $('motionLook').onclick();
  assert.match(message,/unavailable/);
  win.DeviceOrientationEvent.requestPermission = async()=> 'granted';
  await $('motionLook').onclick();
  const sample = (alpha,beta=90) => emit(win,'deviceorientation',{alpha,beta,gamma:0});
  sample(359);sample(1);
  assert.ok(Math.abs(me.yaw - Math.PI/90)<1e-6);
  const yaw = me.yaw;
  manual=false;sample(30);manual=true;sample(30,100);
  assert.ok(Math.abs(me.yaw-yaw)<1e-9);
  assert.ok(me.pitch>0);
  $('levelLook').onclick();assert.equal(me.pitch,0);
  doc.hidden=true;emit(doc,'visibilitychange');sample(100);sample(140);
  assert.ok(Math.abs(me.yaw-yaw)<1e-9);
  let grant;
  win.DeviceOrientationEvent.requestPermission = () => new Promise(resolve=>grant=resolve);
  const pending=$('motionLook').onclick();
  mobile.update(false);grant('granted');await pending;
  assert.equal($('motionLook')['aria-pressed'],'false');
}
async function headset(){
  const scene=new T.Scene(),cam=new T.PerspectiveCamera(),hands=[new T.Group(),new T.Group()];
  const me={x:0,d:0,yaw:0},floor={i:0,y:0},rooms=Array.from({length:10},(_,i)=>({f:floor,name:'Room '+i,spot:[i*1000,0],look:[0,-1]}));
  const button={}, axes=[0,0,0,0], buttons=[];
  let tick, space, finished=0;
  const session={visibilityState:'visible',inputSources:[{handedness:'left',gamepad:{axes,buttons}}],
    end:async()=>{xr.isPresenting=false;xr.dispatchEvent({type:'sessionend'});}};
  navigator.xr={isSessionSupported:async()=>true,requestSession:async()=>session};
  const xr=Object.assign(new T.EventDispatcher(),{
    getController:i=>hands[i],getControllerGrip:()=>new T.Group(),getSession:()=>session,
    getFrame:()=>({getViewerPose:()=>true}),getReferenceSpace(){},updateCamera(){cam.position.y=1.6;},
    setReferenceSpaceType(value){space=value;},setFoveation(){},async setSession(){xr.isPresenting=true;}
  });
  const vr=context.setupVR({T,scene,cam,me,rooms,button,rend:{xr,render(){scene.updateMatrixWorld(true);},setAnimationLoop(fn){tick=fn;}},
    doors:{pick:()=>null,walkable:()=>true,shown(){},step(){},clearPath:()=>true},sizes:{here:()=>rooms[0].name,text:()=>''},
    ok:()=>true,near:(x,d)=>[x,d],walls:()=>[],face:()=>0,stairs:[],tour:rooms,accent:'#004433',floor:()=>floor,
    showFloors(){},setFloor(){},adapt(){},begin(){},finish(){finished++;},say(){}});
  await new Promise(resolve=>setImmediate(resolve));
  await button.onclick();
  assert.equal(space,'local');
  const hand=hands[0];
  hand.dispatchEvent({type:'connected',data:session.inputSources[0]});
  axes[3]=-1;tick(10);tick(50);
  assert.equal(me.d,0,'opening the menu pauses movement');
  const panel=scene.children[0].children.find(c=>c.material?.map);
  const {width,height}=panel.material.map.image;
  function aim(i){
    const u=(270+480*(i%2))/width,v=(210+124*(Math.floor(i/2)+.5))/height;
    const target=panel.localToWorld(new T.Vector3((u-.5)*1.3,(.5-v)*1.3*height/width,0));
    hand.position.set(0,1.6,0);
    hand.quaternion.setFromUnitVectors(new T.Vector3(0,0,-1),target.sub(hand.getWorldPosition(new T.Vector3())).normalize());
    hand.updateMatrixWorld(true);
    hand.dispatchEvent({type:'selectstart'});
  }
  function select(i){aim(i);hand.dispatchEvent({type:'selectend'});}
  select(9);assert.equal(vr.state().page,1);
  select(2);assert.equal(vr.state().page,0);
  select(10);assert.equal(vr.state().teleportOnly,true);
  select(12);assert.equal(vr.state().list,false);
  tick(100);assert.equal(me.d,0);
  buttons[4]={pressed:true};tick(150);buttons[4].pressed=false;tick(200);
  aim(0);hand.dispatchEvent({type:'disconnected'});hand.dispatchEvent({type:'selectend'});
  assert.equal(vr.state().list,true);
  hand.dispatchEvent({type:'connected',data:session.inputSources[0]});
  select(10);select(12);tick(250);
  assert.ok(me.d<0);
  const d=me.d;session.visibilityState='hidden';tick(300);assert.equal(me.d,d);
  await session.end();assert.equal(finished,1);assert.equal(tick,null);
  session.requestReferenceSpace=async()=>({});
  await button.onclick();assert.equal(space,'local-floor');
  await session.end();assert.equal(finished,2);
}
phone().then(headset).catch(e=>{console.error(e);process.exitCode=1;});
