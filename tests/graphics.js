// Drive the shared quality controller with repeatable display timestamps.
(async()=>{
  const saved=yaml(),storage=new Map();
  globalThis.devicePixelRatio=2;
  globalThis.localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,String(v))};
  let touch=false,now=0;
  globalThis.matchMedia=()=>({matches:touch});
  const display={clientWidth:800,clientHeight:600};
  const select={},sizes=[],ratios=[];
  const options={select,daylight:{detail:s=>sizes.push(s)},redraw(){},
    rend:{domElement:display,setPixelRatio:r=>ratios.push(r)}};
  const q=setupQuality(options);
  const run=(count,gap,dirty=true)=>{while(count--)q.frame(now+=gap,dirty);};
  run(42,75);
  assert.equal(q.state().step,3);
  assert.equal(q.state().simple,true);
  assert.equal(sizes.at(-1),1024);
  assert.equal(ratios.at(-1),1);
  run(20,16,false);
  assert.equal(ratios.at(-1),2);
  run(90,16);
  assert.equal(q.state().step,3); // a short fast burst is not enough
  run(1,4000);
  run(110,16);
  assert.equal(q.state().step,3);
  run(470,16);
  assert.equal(q.state().step,0);
  assert.equal(q.state().simple,false);
  assert.equal(sizes.at(-1),4096);
  assert.equal(storage.get('plan2tour-quality-found'),'0');
  run(46,33.4,false);
  run(40,33.4);
  assert.equal(q.state().saving,true);
  assert.equal(q.state().ratio,1.5);
  select.value='high';select.onchange();
  run(60,90);
  assert.equal(q.state().ratio,2);
  select.value='fast';select.onchange();
  run(240,16);
  assert.equal(q.state().ratio,1);
  assert.equal(q.state().simple,true);
  // A remembered low setting has no full-resolution baseline. It must
  // not mistake a smooth 60 Hz display for a phone capped at 24 Hz.
  storage.clear();
  storage.set('plan2tour-quality-found','2');
  const resume=setupQuality(options);
  for(let i=1;i<60;i++)resume.frame(i*16,true);
  assert.equal(resume.state().limited,false);
  assert.equal(resume.state().step,2);
  storage.clear();
  touch=true;
  const phone=setupQuality(options);
  phone.frame(16,true);
  assert.ok(phone.state().ratio<2&&phone.state().ratio>1);
  display.clientWidth=380;
  phone.frame(32,true);
  assert.equal(phone.state().ratio,2);
  touch=false;
  Object.assign(display,{clientWidth:3840,clientHeight:2160});
  const desktop=setupQuality(options);
  desktop.frame(16,true);
  assert.ok(desktop.state().ratio<1&&desktop.state().low<desktop.state().ratio);
  desktop.frame(300,false);
  assert.equal(desktop.state().ratio,2);
  globalThis.devicePixelRatio=1;
  desktop.resize();
  assert.equal(desktop.state().ratio,1);
  globalThis.devicePixelRatio=2;
  Object.assign(display,{clientWidth:800,clientHeight:600});
  // A manual choice made during the async GPU benchmark takes priority.
  const trial=setupQuality({...options,finished:async()=>{select.value='fast';select.onchange();}});
  await trial.trial(()=>{});
  assert.equal(trial.state().mode,'fast');
  assert.equal(trial.state().ratio,1);
  assert.ok(!storage.has('plan2tour-quality-found'));

  // The generated Studio page has its own controls and remembers a separate choice.
  scene=makeModel(true);
  Object.assign(canvas,{hidden:false,clientWidth:800,clientHeight:600});
  let ratio=1;
  renderer={shadowMap:{},getPixelRatio:()=>ratio,setPixelRatio:r=>{ratio=r;},
    setSize(w,h){canvas.width=Math.floor(w*ratio);canvas.height=Math.floor(h*ratio);}};
  const mode=$('previewQuality');
  paint=()=>previewGraphics.size(800,600);
  mode.value='fast';mode.onchange();
  assert.equal(scene.userData.daylight.sun.shadow.mapSize.x,1024);
  assert.equal(renderer.shadowMap.needsUpdate,true);
  mode.value='high';mode.onchange();
  assert.equal(scene.userData.daylight.sun.shadow.mapSize.x,2048);
  assert.equal(storage.get('drafttour-preview-quality'),'high');
  assert.equal(storage.get('plan2tour-quality'),'fast');
  mode.value='auto';mode.onchange();
  for(let i=0;i<42;i++){paint();events.frame(now+=75);}
  assert.equal(previewGraphics.state().simple,true);
  for(let i=0;i<42;i++)events.frame(now+=16);
  assert.equal(previewGraphics.state().ratio,previewGraphics.state().sharp);
  assert.equal(yaml(),saved);
  assert.ok(offlineTour().includes('function setupQuality('));
  dropScene(scene);
  return 'ok';
})()
