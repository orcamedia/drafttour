(()=>{
  const start=yaml(),places=costPlacements();
  assert.equal(places.length,(all.floors||[all]).reduce((n,f)=>n+f.items.length,0));
  const demo=[{key:'type:chair',name:'Chair',level:'Floor 1',room:'Kitchen'},
    {key:'type:chair',name:'Chair',level:'Floor 2',room:'Study'},
    {key:'model:foo',name:'=formula',level:'Floor 2',room:'Study'}];
  const costs=estimateCosts({prices:{'type:chair':12.35},delivery:1.3,installation:4,other:1,tax:7.5,contingency:10,budget:30},demo);
  assert.equal(costs.groups[0].qty,2);
  assert.equal(costs.missing,1);
  assert.equal(costs.total,3643); // 31.00 + 2.325 rounded half up + 3.10
  assert.equal(costs.balance,-643);
  assert.equal(costs.rooms[1].missing,1);
  assert.ok(costCsv(costs).includes("'=formula"));
  assert.ok(costCsv(costs).includes('"Partial estimate"'));
  assert.ok(costCsv(costs).includes('"36.43"'));
  $('costDialog').showModal=()=>{};
  $('costDialog').close=()=>{};
  $('openCosts').click();
  const groups=estimateCosts({},places).groups;
  if(all.floors){
    assert.ok(groups.find(g=>g.key==='model:ceiling_fan').qty>=2);
    assert.ok(groups.some(g=>g.key==='type:kitchen'));
  }
  const change=()=>$('costDialog').oninput();
  $('price-0').value='-10';change();assert.ok($('costSave').disabled);
  $('price-0').value='1.009';change();assert.ok($('costSave').disabled);
  $('price-0').value='0';change();assert.ok(!$('costSave').disabled);
  $('cost-tax').value='101';change();assert.ok($('costDownload').disabled);
  $('cost-tax').value='5';
  $('cost-budget').value='123456.78';
  $('costCurrency').value='mvr';
  $('cost-delivery').value='50';
  $('costShare').checked=true;
  groups.forEach((g,i)=>$('price-'+i).value='100');
  change();
  assert.equal($('costAmount').textContent,'MVR '+costText((places.length*100+50)*105));
  $('costCancel').click();assert.equal(yaml(),start);
  const spare=Object.keys(furnitureTypes).sort().find(name=>!groups.some(g=>g.key==='model:'+name));
  $('price-'+groups.length).value='75.50';
  $('costSave').click();
  const saved=yaml();
  assert.equal(all.pricing.currency,'MVR');
  assert.equal(all.pricing.prices['model:'+spare],75.5);
  assert.ok(!offlineTour().includes('123456.78'));
  $('undo').click();assert.equal(yaml(),start);
  $('redo').click();assert.equal(yaml(),saved);
  const live=$('liveCost').innerHTML;
  assert.ok(live.includes('MVR')&&live.includes(' left')&&live.includes('<progress'));
  assert.equal($('decorCost').innerHTML,live);
  liveEstimate('liveCost',estimateCosts({budget:0,delivery:20},[{key:'missing'}]));
  assert.ok($('liveCost').innerHTML.includes('20.00 over budget')&&$('liveCost').innerHTML.includes('1 unpriced'));
  const badge=$('costBadge').textContent;
  edit(()=>plan.items.pop());assert.notEqual($('costBadge').textContent,badge);
  $('undo').click();assert.equal($('costBadge').textContent,badge);
  assert.equal($('liveCost').innerHTML,live);
  assert.equal(yaml(),saved);
  return saved;
})()
