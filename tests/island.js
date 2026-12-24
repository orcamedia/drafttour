(()=>{
  const plain=v=>JSON.parse(JSON.stringify(v)),dialog=$('cabDialog'),rows=$('cabRows');
  dialog.showModal=()=>dialog.open=true;dialog.close=()=>dialog.open=false;
  const submit=()=>$('cabForm').onsubmit({preventDefault(){}}),set=(id,v,on='oninput')=>{$(id).value=v;$(id)[on]();},change=(dataset,value)=>rows.onchange({target:{dataset,value}});
  // an island opens and is saved again without a change. The first time a usual width is left out
  const first=plan.items.findIndex(i=>i.island),made=()=>{const {units,island:i}=rowOf(plan.items[first],2000,1200);return JSON.stringify([units,i.units,i.overhang,i.depth,i.ends]).replaceAll(/,\{\}/g,'');},before=made();
  assert.ok(first>=0);
  for(const o of plan.items.filter(i=>i.island))assert.ok(cabinetRun(o));
  selected='items-'+first;refresh();$('cabEdit').click();
  assert.equal($('cabShape').value,plan.items[first].island.model?'island2':'island');
  submit();assert.equal(dialog.open,false);
  assert.equal(made(),before);
  const kept=yaml();$('cabEdit').click();submit();assert.equal(yaml(),kept);
  // a new one, with a closed back
  $('cabNew').click();set('cabShape','island','onchange');
  assert.equal(+$('cabDepth').value,900);assert.equal($('cabJoin').hidden,true);assert.equal($('cabFreeRow').hidden,false);assert.equal($('cabWallRow').hidden,true);
  const wide=+$('cabWidth').value;set('cabEnds','waterfall','onchange');assert.equal(+$('cabWidth').value,wide+60);
  assert.ok(!rows.innerHTML.includes('value="fridge"'));
  submit();assert.equal(dialog.open,false);
  assert.deepEqual(plain(current().obj.island),{overhang:300,ends:'waterfall'});assert.equal(current().obj.above,undefined);
  assert.equal(current().h,900);
  // cabinets on both sides
  $('cabEdit').click();set('cabShape','island2','onchange');assert.equal(+$('cabDepth').value,1250);
  $('cabSides').onclick({target:{dataset:{side:'back'}}});change({base:0},'drawer_unit');set('cabSideDepth','100');submit();assert.equal(dialog.open,true);
  set('cabSideDepth','400');set('cabFree','0');set('cabDepth','1000');submit();assert.equal(dialog.open,false);
  const both=current().obj;assert.equal(both.island.model[0],'drawer_unit');assert.equal(both.island.depth,400);assert.equal(both.island.overhang,undefined);
  assert.ok(symbol(current()).includes('M'));
  // back to a straight run, without anything of the island
  $('cabEdit').click();set('cabShape','','onchange');assert.equal(+$('cabDepth').value,600);submit();
  assert.equal(current().obj.island,undefined);
  return yaml();
})()
