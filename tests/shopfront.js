(()=>{
  // The canopies and signs of examples/corner-cafe.yaml as the editor hands them to the tour, then what its tools make. See test_shopfront.py
  const opened=yaml(), made=tourData().floors[0], out={canopies:made.canopies,signs:made.signs,letters:made.letters};
  const entry=(kind,i)=>structEntries().find(o=>o.kind===kind&&o.i===i), pick=(type,x,y)=>{const v=(type==='sign'?signFor:canopyFor)([x,y]);return typeof v==='string'?v:{...v,why:structProblem(type,v)};};
  out.placed=[pick('canopy',4000,4900),pick('canopy',8050,900),pick('sign',2000,-50),pick('sign',1800,5100)];
  out.names=['canopy','sign'].flatMap(kind=>structList(kind).map((_,i)=>entry(kind,i).name));

  // Kept in step with what is moved: the plan, a wall, a mirror
  const [moved,turned,larger]=[movedPlan(plan,300,200),mirroredPlan(plan,mirrorOf(8000,0)),scaledPlan(plan,2)];
  out.moved=[moved.canopies[0].at,moved.signs[0].at];out.turned=[turned.canopies[3],turned.signs[2]].map(({at,face,text})=>({at,face,text}));out.larger=[larger.canopies[0].at,larger.signs[0].at,larger.signs[0].size];
  chooseLayer('structure');
  edit(()=>{shiftStruct(entry('sign',0),null,100,0);shiftStruct(entry('canopy',0),'s',0,300);});
  out.shifted=[plan.signs[0].at,plan.canopies[0].at];
  $('undo').click();assert.equal(yaml(),opened);

  // A value that cannot be changes nothing
  const wrong=(kind,more)=>{const o=entry(kind,0);return [setStruct(o,{...o.value,...more}),structWrong];};
  out.wrong=[wrong('sign',{text:'ކެފޭ'}),wrong('sign',{text:' '}),wrong('sign',{size:10}),wrong('canopy',{height:100,drop:900}),wrong('canopy',{thickness:5}),wrong('canopy',{at:[0,0,100,1000]})];
  assert.equal(yaml(),opened);
  out.tidy=shopTidy('canopy',{at:[0,0,1,1],face:'up',height:2400,kind:'awning',thickness:200,drop:450,color:'#2f4a3c'});

  // The last one gone: the list goes too
  edit(()=>{for(let i=plan.signs.length;i--;) putStruct('sign',i,null);});
  out.gone=['signs' in plan,tourData().floors[0].signs===undefined,yaml().includes('signs:')];
  $('undo').click();assert.equal(yaml(),opened);
  out.saved=opened;
  return JSON.stringify(out);
})()
