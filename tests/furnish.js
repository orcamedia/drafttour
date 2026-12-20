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
