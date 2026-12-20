(async()=>{
const oldPlan=yaml();
const project=([x,y])=>[(200+x/10)/(1+y/5000),(100+y/6)/(1+y/5000)];
const ref=[[0,0],[2000,0],[2000,1000],[0,1000]];
const outline=[[0,0],[4300,0],[4300,3100],[2400,4000],[0,4000]];
const restored=photoFloor([...ref,...outline].map(project),2000,1000);
assert.equal(JSON.stringify(restored),JSON.stringify(outline));
assert.throws(()=>photoFloor([...ref,...outline],0,300));
assert.throws(()=>photoFloor([ref[0],ref[2],ref[1],ref[3],...outline],2000,1000));
const scan=scanDraft(sourceScan,'Lounge',100,sourceScan.ceiling);
assert.equal(scan.doc.doors.length,1);
assert.equal(scan.doc.windows.length,1);
assert.equal(scan.doc.windows[0].head,2200);
assert.equal(scan.model.ceil,2750);
assert.equal(scan.model.X,4600);
assert.equal(scan.model.Y,3800);
assert.equal(ringArea(scan.doc.rooms[0].shape),15.84);
assert.equal(scan.skipped,0);
assert.equal(yaml(),oldPlan);
const bad=outline=>scanDraft({...sourceScan,outline},'Example',100,2700);
assert.throws(()=>bad([[0,0],[5000,3000],[0,3000],[5000,0]]));
assert.throws(()=>bad([[0,0],[5000,0],[1,NaN]]));
assert.throws(()=>bad(Array(65).fill([0,0])));
assert.throws(()=>scanDraft({},'Example',100,2700));
const missed=scanDraft({...sourceScan,openings:[...sourceScan.openings,...sourceScan.openings]},'Example',100,2700);
assert.equal(missed.skipped,2);
const angled=scanDraft({...sourceScan,outline:restored,openings:[{type:'opening',width:800,center:[2000,0]}]},'Study',150,2600);
assert.equal(angled.doc.walls.length,6);
applyScan(angled);
assert.equal(tourData().floors[0].rooms[0].name,'Study');
const angledYaml=yaml();
$('undo').click();
assert.equal(yaml(),oldPlan);
applyScan(scan);
const output=yaml();
assert.equal(tourData().floors[0].doors.length,1);
assert.ok(offlineTour().includes('Lounge'));
$('undo').click();
assert.equal(yaml(),oldPlan);
$('redo').click();
assert.equal(yaml(),output);

// Exercise both import paths through the dialog controls.
$('scanDialog').close=()=>$('scanDialog').onclose();
$('scanThickness').value='100';
$('scanName').value='Kitchen';
async function choose(id,file){
  const target=$(id);
  Object.assign(target,{id,files:[file]});
  await target.onchange({target});
}
await choose('scanJSON',{size:300,text:async()=>JSON.stringify(sourceScan)});
assert.ok($('scanMessage').textContent.includes('15.84 m²'));
assert.equal($('scanApply').disabled,false);
await choose('scanJSON',{size:20,text:async()=>'{}'});
assert.equal($('scanApply').disabled,true);
await choose('scanCamera',{size:200,type:'image/jpeg'});
$('refWidth').value='2000';
$('refDepth').value='1000';
for(const [clientX,clientY] of [...ref,...outline].map(project))$('scanImage').onclick({clientX,clientY});
assert.equal($('scanApply').disabled,false);
$('undoPoint').click();
assert.ok($('scanMessage').textContent.includes('4 sides'));
$('scanApply').click();
assert.equal(plan.rooms[0].name,'Kitchen');
assert.equal(plan.rooms[0].shape.length,4);
assert.ok(!yaml().includes('blob:photo'));
return JSON.stringify([output,angledYaml]);
})()
