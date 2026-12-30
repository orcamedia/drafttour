(()=>{
  // The niches of examples/niche-cafe.yaml as the editor hands them to the tour, then what its tool makes. See test_niches.py
  const opened=yaml(), made=tourData().floors[0], out={niches:made.niches,wallFinishes:made.wallFinishes,plan:made.plan.reduce((n,rings)=>n+rings.reduce((m,r,i)=>m+(i?-1:1)*ringArea(r),0),0)};
  const entry=i=>structEntries().find(o=>o.kind==='niche'&&o.i===i);
  out.low=nicheData(1050).map(({head,cap,arch,shelves})=>({head,cap,arch:arch||null,shelves}));
  out.placed=[[7900,4500],[350,5000],[5530,2700],[5650,900],[4000,390]].map(p=>nicheFor(p));
  out.names=plan.niches.map((_,i)=>entry(i).name);

  // The same refusals as in Python
  out.tried=[{"at": [1100, 150, 1150, 400]}, {"at": [1100, 380, 4300, 400]}, {"sill": 2450}, {"sill": -10}, {"head": 2990}, {"shelves": 9}, {"shelves": [1650, 1690]}, {"arch": "round", "head": 2700, "shelves": 0}, {"arch": "shallow", "rise": 5, "shelves": 0}, {"at": [1100, 150, 4300, 390]}, {"at": [1100, 10, 4300, 400]}, {"at": [1100, 1000, 4300, 1250]}, {"at": [4900, 150, 7000, 400]}];
  out.wrong=out.tried.map(more=>{const o=entry(3);return [setStruct(o,{...o.value,...more}),structWrong];});
  assert.equal(yaml(),opened);

  // Kept in step with what is moved: the plan, a mirror, a wall, a group that turns
  const [moved,turned,larger]=[movedPlan(plan,300,200),mirroredPlan(plan,mirrorOf(8000,0)),scaledPlan(plan,2)];
  out.moved=[moved.niches[0].at,turned.niches[0].at,turned.niches[0].face,larger.niches[0].at];
  out.riding=ridingNiches(plan.walls[2],plan);
  edit(()=>{out.along=[reviseWall(2,[-50,400,300,5850],planIn(snapshot())),plan.niches[0].at,nicheData().length];});
  $('undo').click();assert.equal(yaml(),opened);
  out.quarter=turnedObject('niches',plan.niches[0],[0,0]);
  out.group=mirroredObject('niches',plan.niches[0],mirrorOf(8000,0)).face;
  chooseLayer('structure');
  edit(()=>{shiftStruct(entry(0),null,500,-200);shiftStruct(entry(5),'n',0,-50);});
  out.shifted=[plan.niches[0].at,plan.niches[5].at];
  out.blocked=[shiftStruct(entry(0),null,0,700),structWrong];
  $('undo').click();assert.equal(yaml(),opened);

  // What the panel makes of its fields: only what differs from the usual is kept, and the open side stays where it is
  const v=plan.niches[1], q=nicheValues(v);
  out.fields=[q,nicheFrom(v,{...q,deep:200}).at,nicheFrom(v,{...q,width:1000,rise:300}),nicheFrom(v,q),nicheTidy({at:[0,0,1,1],face:'up',sill:0,head:2000,shelf:'solid',shelf_color:'#f4f2ee',shelves:0,light:'',lining:undefined})];

  // A wall that has gone leaves its niches out, and says so
  edit(()=>{plan.walls.splice(2,1);});
  out.lost=[nicheData().length,nicheNote(plan.niches[0],0).includes('left out')];
  $('undo').click();
  edit(()=>{for(let i=plan.niches.length;i--;) putStruct('niche',i,null);});
  out.gone=['niches' in plan,tourData().floors[0].niches===undefined,yaml().includes('niches:')];
  $('undo').click();assert.equal(yaml(),opened);
  out.saved=opened;
  return JSON.stringify(out);
})()
