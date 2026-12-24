(()=>{
  $('costDialog').showModal=()=>{};$('costDialog').close=()=>{};
  const type=(id,v)=>{$(id).value=v;$('costDialog').oninput();};
  assert.equal(costPlacements().length,1);
  $('openCosts').click();
  assert.equal($('costByCabinet').hidden,false);
  type('price-0','9000');assert.equal($('costAmount').textContent,'USD 9,000.00');
  $('costCabinets').checked=true;$('costCabinets').onchange();
  const parts=cabinetCosts(plan.items[0]),groups=estimateCosts({},costPlacements(true)).groups;
  assert.ok($('costStatus').textContent.includes(parts.length+' of '+parts.length+' placements unpriced'));
  groups.forEach((g,i)=>type('price-'+i,'10'));
  const cents=parts.reduce((sum,{qty})=>sum+Math.round(1000*qty),0); // a worktop counts by the metre
  assert.equal($('costAmount').textContent,'USD '+costText(cents));
  $('costSave').click();
  assert.equal(all.pricing.cabinets,true);assert.equal(all.pricing.prices['type:kitchen'],9000); // the price of the whole kitchen is kept
  assert.equal($('costBadge').textContent,'USD '+costText(cents));
  assert.ok(costCsv(estimateCosts(all.pricing,costPlacements())).includes('"unit:worktop'));
  $('openCosts').click();assert.equal($('costCabinets').checked,true);
  $('costCabinets').checked=false;$('costCabinets').onchange();$('costSave').click();
  assert.equal(all.pricing.cabinets,undefined);assert.equal($('costBadge').textContent,'USD 9,000.00');
  $('undo').click();$('undo').click();
  return JSON.stringify(parts.map(p=>[p.key,p.qty]));
})()
