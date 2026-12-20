(async()=>{
  const original=yaml(),input=$('designText'),apply=$('designApply'),preview=$('designPreview');
  $('designDialog').close=()=>$('designDialog').onclose();
  $('designDialog').showModal=()=>{};
  $('designLayout').removeAttribute=()=>{};
  $('askDesign').click();
  for(const request of ['Use Coastal and oak floors','Sunset lighting and softer shadows','Cream walls and navy upholstery']){
    const p=designProposal(offlineDesign(request));
    assert.ok(p.changes.length>=1);
  }
  assert.equal(offlineDesign('Can you make the room cozy?').length,2);
  assert.equal(offlineDesign('Use Mid-century style')[0][1],'mid-century');
  plan.rooms.push({name:'Kitchen and dining'});
  assert.equal(offlineDesign('Furnish Kitchen and dining as a lounge and use Japandi')[0][1],'kitchen and dining');
  plan.rooms.pop();
  for(const invalid of ['Paint walls sage and delete everything','Paint walls blue and paint walls red',
    'Paint walls #00000022','Furnish nowhere','Use unknown style','Make it warmer and cooler']){
    assert.throws(()=>designProposal(offlineDesign(invalid)),invalid);
  }
  for(const invalid of [[['publish','now']],[['wall','<script>']],[['__proto__','bad']],[['floor',{}]],[]])
    assert.throws(()=>designProposal(invalid));
  input.value='Use Japandi, paint the walls sage and make it brighter';
  await preview.onclick();
  assert.equal(apply.disabled,false,$('designStatus').textContent);
  assert.equal(yaml(),original);
  input.oninput();assert.ok(apply.disabled);
  await preview.onclick();
  apply.click();
  assert.equal(past.length,1);
  assert.equal(plan.finishes.wall.color,'#a3b59c');
  assert.equal(all.lighting.exposure,1.2);
  assert.equal(all.palette.fabric,'#aaaf98');
  const result=yaml();
  assert.equal(tourData().floors[0].finishes.wall.color,'#a3b59c');
  $('undo').click();assert.equal(yaml(),original);
  $('redo').click();assert.equal(yaml(),result);
  $('undo').click();
  DATA.studio={assistant:true};
  $('designAI').checked=true;
  studioRequest=async()=>({json:async()=>[['wall','#deefef']]});
  await preview.onclick();
  assert.equal(apply.disabled,false);
  all.name='New title';
  apply.click();
  assert.ok(apply.disabled);
  assert.equal(plan.finishes,undefined);
  const pending=preview.onclick();
  input.oninput();await pending;
  assert.ok(apply.disabled);
  $('designAI').checked=false;
  plan.items=[];
  input.value='Furnish the Living room as a study';
  await preview.onclick();
  assert.equal(apply.disabled,false,$('designStatus').textContent);
  assert.equal(plan.items.length,0);
  apply.click();
  assert.ok(plan.items.length>0);
  $('undo').click();assert.equal(plan.items.length,0);
  return result;
})()
