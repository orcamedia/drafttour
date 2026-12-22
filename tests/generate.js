(async()=>{
  const start=yaml(),dialog=$('generateDialog'),input=$('generateBrief'),source=$('generateSource');
  input.value='';
  dialog.showModal=()=>{dialog.open=true;};
  dialog.close=()=>{dialog.open=false;dialog.onclose();};
  const generate=()=>$('generatePreview').onclick();
  const apply=$('generateApply'),reply=$('generateReply');
  const cases=['12 × 9 m, 3 bedrooms, 2 bathrooms, open kitchen','90 m², 2 bedrooms, study, separate kitchen',
    '9 by 12 meters with three bedrooms and a laundry','40 x 30 ft two bedrooms and a study',
    '9x8 m studio','35 m² studio','5 x 6 m studio','1,200 sq ft, 2 bedrooms, dining room, office','14000 x 10500 mm, 4 bedrooms 2 bathrooms'];
  const drafts=[];
  for(const brief of cases){
    const choices=planChoices(offlineBrief(brief));
    assert.equal(choices.length,2);
    assert.notEqual(JSON.stringify(choices[0].doc),JSON.stringify(choices[1].doc));
    for(const {doc} of choices){
      assert.equal(doc.doors.length,doc.rooms.length);
      assert.equal(doc.windows.length,doc.rooms.length-1);
      drafts.push(doc);
    }
  }
  assert.equal(drafts[6].outline[1][0],12192);
  assert.equal(drafts[4].outline[2][1],12000);
  for(const brief of ['5x5 m 9 bedrooms','2 bedrooms','12x9 m two floors','12 x 9 m with pool','12x9m 2.5 bathrooms','10x9m without kitchen']){
    assert.throws(()=>planChoices(offlineBrief(brief)),brief);
  }
  const spec=offlineBrief(cases[0]);
  for(const bad of [null,[],{...spec,width:'12'},{...spec,rooms:['open','<script>']},{...spec,walls:[]},
    {...spec,rooms:['open','bathroom','kitchen']},{...spec,rooms:['open','bathroom',...Array(11).fill('study')]}])
    assert.throws(()=>planChoices(bad));
  $('generatePlan').click();
  input.value=cases[1];input.oninput();
  await generate();
  assert.equal(apply.disabled,false,$('generateStatus').textContent);
  assert.ok($('generateDrawing').innerHTML.includes('Study'));
  const a=$('generateDrawing').innerHTML;
  $('generateChoice').value='1';$('generateChoice').onchange();
  assert.notEqual($('generateDrawing').innerHTML,a);
  assert.equal(yaml(),start);
  input.oninput();assert.ok(apply.disabled);
  source.value='external';source.onchange();
  assert.ok($('generatePrompt').value.includes(input.value));
  assert.ok(!$('generatePrompt').value.includes(all.name));
  await $('generateCopy').onclick();
  assert.equal(navigator.clipboard.saved,$('generatePrompt').value);
  reply.value='{}';await generate();assert.ok(apply.disabled);
  reply.value='```json\n'+JSON.stringify(spec)+'\n```';await generate();
  assert.ok(!apply.disabled);
  $('generateCancel').click();assert.equal(yaml(),start);
  DATA.studio={assistant:true};
  $('generatePlan').click();source.value='ollama';source.onchange();
  let finish;
  studioRequest=async(path,body)=>{
    assert.equal(path,'design');
    assert.equal(body,JSON.stringify({task:'floorplan',request:input.value}));
    return {json:()=>new Promise(resolve=>{finish=resolve;})};
  };
  const stale=generate();await Promise.resolve();input.oninput();finish(spec);await stale;
  assert.ok(apply.disabled);
  studioRequest=async()=>({json:async()=>spec});
  await generate();assert.ok(!apply.disabled);
  DATA.studio=null;
  apply.click();
  assert.equal(alternatives.length,1);
  assert.equal(plan.rooms.length,7);
  assert.equal(tourData().floors[0].rooms.length,7);
  assert.ok(makeModel(true).isScene);
  const draft=yaml();
  $('undo').click();assert.equal(yaml(),start);
  $('redo').click();assert.equal(yaml(),draft);
  manageDesign('switch',0);assert.equal(all.name,raw.name);
  assert.equal(plan.rooms.length,raw.rooms.length);
  return JSON.stringify({draft,drafts});
})()
