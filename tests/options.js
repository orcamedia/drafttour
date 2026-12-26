(()=>{
  const dialog=$('optionsDialog');
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>dialog.open=false;
  const open=()=>$('openDesigns').click();
  const duplicate=name=>{open();$('designName').value=name;$('designDuplicate').click();};
  const change=()=>{open();$('designSwitch').click();};
  if(reopen){
    assert.equal(designName,'Study');
    assert.equal(alternatives[0].label,'Option A');
    const count=plan.items.length;
    change();
    assert.equal(plan.items.length,count-1);
    assert.ok(!yaml(false).includes('design_options'));
    return yaml();
  }
  const before=yaml(),count=plan.items.length;
  duplicate('  option A ');
  assert.ok($('designError').textContent);assert.equal(yaml(),before);
  duplicate('B <copy>');
  assert.equal(alternatives.length,1);
  assert.equal(designName,'B <copy>');
  $('library').value='desk';$('add').click();
  assert.equal(alternatives[0].plan.items.length,count);
  const draft=yaml();
  open();
  assert.equal(yaml(),draft);
  assert.ok($('designLeft').innerHTML.includes('B &#60;copy&#62;'));
  assert.ok($('designLeft').innerHTML.includes('1 unmatched'));
  assert.ok($('designRight').innerHTML.includes('0 unmatched'));
  const told=()=>$('optionsDifferent').innerHTML;
  assert.ok(told().includes('Only in B &#60;copy&#62; (1)')&&told().includes('<li>Desk'),told());assert.ok(!told().includes('Changed in'),told());
  {                                                        // moved, turned, made wider, taken away and put in another room
    const now=designView(all,models,0),was=structuredClone(alternatives[0].plan),shapes=alternatives[0].models,set=(type,to)=>Object.assign(was.items.find(q=>q.type===type),to),saw=()=>designChanges(now,designView(was,shapes,0));
    const sofa=was.items.find(q=>q.type==='sofa').at;
    set('sofa',{at:sofa.map((v,k)=>k%2?v+300:v)});assert.deepEqual(saw().changed,['Sofa in Living room: moved 300 mm']);
    set('sofa',{at:[sofa[0],sofa[1],sofa[2],sofa[3]+400]});assert.deepEqual(saw().changed,['Sofa in Living room: 900 mm × 2400 mm → 900 mm × 2000 mm']);
    set('sofa',{at:sofa,face:'up'});assert.deepEqual(saw().changed,['Sofa in Living room: turned']);
    set('sofa',{face:'right'});assert.deepEqual([saw().changed,saw().theirs,saw().rest],[[],[],[]]);
    was.items.splice(was.items.findIndex(q=>q.type==='wc'),1);was.rooms[0].name='Lounge';was.finishes={...was.finishes,floor:{color:'#112233'}};
    assert.deepEqual([saw().mine.includes('Wc in Bathroom')||saw().mine.some(s=>s.endsWith('in Bathroom')),saw().changed.some(s=>s.endsWith('was Lounge')),saw().rest],[true,true,['floor and wall finishes']]);
  }
  $('optionsChanges').checked=true;$('optionsChanges').onchange();
  assert.ok($('designRight').innerHTML.includes('opacity=".22"'));
  $('designName').value='Study';$('designRename').click();
  change();
  assert.equal(plan.items.length,count);
  $('undo').click();assert.equal(designName,'Study');
  $('redo').click();assert.equal(designName,'Option A');
  change();
  const savedDraft=yaml();
  open();$('designDelete').click();$('designDelete').click();
  assert.equal(alternatives.length,0);
  $('designClose').click();$('undo').click();
  assert.equal(yaml(),savedDraft);
  addLevel(true);
  open();$('designFloor').value='1';$('designFloor').onchange();
  assert.ok($('designRight').innerHTML.includes('no matching floor'));
  change();assert.equal(models.length,1);
  change();assert.equal(models.length,2);
  return savedDraft;
})()
