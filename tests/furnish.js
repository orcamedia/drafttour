// Run in the generated editor context from editor.cjs.
assert.equal(inferUse('Guest bedroom 2'),'Bedroom');
assert.equal(inferUse('Living Room'),'Lounge');
assert.equal(inferUse('Unassigned'),'');
const room={name:'Living room',rects:[[0,0,8000,6000]]};
const savedPlan=plan;
plan={rooms:[room],items:[],walls:[]};
for(const use of Object.keys(roomUses)){
  const options=furnishingOptions(room,use);
  assert.ok(options.length>1,use);
  for(const pieces of options){
    for(const [i,{box,item}] of pieces.entries()){
      assert.ok(inRoom(room,item.at));
      assert.ok(!pieces.slice(0,i).some(p=>overlaps(p.box,box)));
    }
  }
}
// A bedroom gets the widest bed that takes up to a third of its floor, with a nightstand on each side, clear of its covers.
assert.deepEqual(furnishingGroups('Bedroom').map(g=>g[0][0]),furnishingBeds);
{
  const living=plan;
  for(const [wide,deep,bed] of [[2400,3000,'single_bed'],[2700,3000,'small_double_bed'],[3000,3600,'queen_bed'],[4000,4000,'king_bed']]){
    const bedroom={name:'Bedroom',rects:[[0,0,wide,deep]]};
    plan={rooms:[bedroom],items:[],walls:[]};
    const [first]=furnishingOptions(bedroom,'Bedroom');
    assert.deepEqual(first.map(p=>p.item.model),[bed,'nightstand','nightstand'],bed);
    const [x,y,b,d]=first[0].box,[w,,l]=planSize(bed),turned=['left','right'].includes(first[0].item.face);
    assert.deepEqual([b-x,d-y].map(Math.round),(turned?[l,w]:[w,l]).map(Math.round),bed+' is as large as its place on the plan');
    for(const {item} of first.slice(1)){
      const apart=Math.max(Math.abs(item.at[0]-first[0].item.at[0]),Math.abs(item.at[1]-first[0].item.at[1]));
      assert.ok(Math.abs(apart-library[bed].size[0]/2-310)<=1,bed+' has its nightstands clear of its covers');
    }
  }
  plan=living;
}
// A lift must stay empty on every served floor, including its approach.
const shaft={at:[2800,0,5200,2000],door:'down'};
all.floors=[{...plan,lifts:[shaft]}, {rooms:[],walls:[]}];
const byLift=furnishingOptions(room,'Lounge');
assert.ok(byLift.length);
for(const option of byLift) for(const piece of option){
  assert.ok(!overlaps(piece.box,shaft.at));
  assert.ok(!overlaps(piece.box,[3550,2000,4450,2800]));
}
delete all.floors;
room.ceiling=1700;
assert.equal(furnishingOptions(room,'Lounge').length,0);
delete room.ceiling;
const sample={...room,name:'Lounge'};
const sofa={type:'sofa',model:'sofa_2',at:[4000,5400],face:'up'};
all.rooms.push(sample);all.items.push(sofa);
const prior=furnishingPrior(room,'Lounge',furnishingGroups('Lounge'));
assert.ok(prior(sofa)>prior({...sofa,at:[4000,600],face:'down'}));
all.rooms.pop();all.items.pop();
const notch={name:'Study',shape:[[0,0],[8000,0],[8000,6000],[4100,6000],[4100,300],[3900,300],[3900,6000],[0,6000]]};
plan.doors=[{at:[0,2200,150,3200],swing:'right',hinge:'top'}];
const layouts=furnishingOptions(notch,'Study');
assert.ok(layouts.length);
for(const option of layouts) for(const p of option){
  assert.ok(!overlaps(p.box,[3900,300,4100,6000]));
  assert.ok(!overlaps(p.box,[0,2100,1150,3300]));
}
plan.items=[{type:'box',at:[0,0,8000,6000]}];
assert.equal(furnishingOptions(room,'Lounge').length,0);
// No layout may cut a room off, stand on the start of the tour, or reach through a sloped ceiling.
{
  const saved={M,X,Y,floor,obstacles,models,all};
  const wide=[[0,0],[9000,0],[9000,3000],[0,3000]];
  const hall={name:'Hall',rects:[[3000,0,6000,3000]]};
  plan={rooms:[{name:'West',rects:[[0,0,3000,3000]]},hall,{name:'East',rects:[[6000,0,9000,3000]]}],items:[],walls:[]};
  all=plan;X=9000;Y=3000;floor=0;
  M={...M,X,Y,outline:wide,columns:[],stairs:[],voids:[],partitions:[],start:{at:[1500,1500]}};models=[M];
  let count=0;
  for(const use of Object.keys(roomUses)) for(const pieces of furnishingOptions(hall,use)){
    obstacles=[...walkObstacles(),...pieces.map(p=>p.box)];
    assert.ok(reachFrom([1500,1500]).room(plan.rooms[2]),use+' blocks the hall');
    count++;
  }
  assert.ok(count>3);
  M.start=null; // without a start, the rooms themselves are checked
  for(const use of Object.keys(roomUses)) for(const pieces of furnishingOptions(hall,use)){
    obstacles=[...walkObstacles(),...pieces.map(p=>p.box)];
    assert.ok(reachFrom([1500,1500]).room(plan.rooms[2]),use+' blocks the hall without a start');
  }
  M.start={at:[4500,1500]};
  for(const use of Object.keys(roomUses)) for(const pieces of furnishingOptions(hall,use))
    assert.ok(!pieces.some(p=>overlaps(p.box,[4200,1200,4800,1800])),use+' stands on the start');
  for(const rise of ['up','down','left','right']) for(const low of [900,1200,1500,1800]){
    hall.ceiling={low,high:3000,rise};
    for(const use of Object.keys(roomUses)) for(const pieces of furnishingOptions(hall,use)) for(const {box:[x,y,b,d],item} of pieces)
      for(const p of [[x+2,y+2],[b-2,y+2],[b-2,d-2],[x+2,d-2]]) assert.ok(ceilingOver(p)>=library[item.model].size[1]-5,use+' reaches through the ceiling');
  }
  ({M,X,Y,floor,obstacles,models,all}=saved);
}
plan=savedPlan;
const dialog=$('furnishDialog');
dialog.showModal=()=>dialog.open=true;
dialog.close=()=>dialog.open=false;
const before=yaml();
$('autoFurnish').click();
assert.equal($('furnishUse').value,'Lounge');
const firstPreview=$("furnishPlan").innerHTML;
$('nextLayout').click();
assert.notEqual(firstPreview,$('furnishPlan').innerHTML);
$('cancelLayout').click();
assert.equal(yaml(),before);
$('autoFurnish').click();
$('applyLayout').click();
const after=yaml();
assert.notEqual(after,before);
assert.ok(tourData().floors[0].items.length);
$('undo').click();assert.equal(yaml(),before);
$('redo').click();assert.equal(yaml(),after);
after;
