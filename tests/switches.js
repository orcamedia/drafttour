(()=>{
  const evt=(clientX,clientY,id)=>({button:0,pointerId:1,clientX,clientY,target:{dataset:{},closest:()=>({dataset:{id}})}});
  const tool=type=>$('serviceButtons').onclick({target:{closest:()=>({dataset:{tool:type}})}});
  const tap=(x,y)=>drawing.onpointerdown(evt(x,y));
  const choose=id=>{selected=id;refresh();}, set=(id,v)=>{$(id).value=v;$(id).valueAsNumber=Number(v);$(id).onchange();};
  $('snap').value='10';
  $('layer-services').click();
  const routes=switchRoutes(),sheet=serviceSheet();
  assert.ok(drawing.innerHTML.includes('data-switch="a"'));
  $('serviceGroup').value='Plumbing';$('serviceGroup').onchange();
  assert.ok(!drawing.innerHTML.includes('data-switch=')&&!serviceSheet().includes('Switch a'));
  $('serviceGroup').value='';$('serviceGroup').onchange();
  // a switch with fewer buttons works fewer lights
  choose('services-0');set('svcCount',1);
  assert.equal(plan.services[0].lights.join(),'a');
  $('undo').click();
  assert.equal(plan.services[0].lights.join(),'a,b');
  // take the name off one
  choose('services-2');set('swSet0','');
  assert.equal('lights' in plan.services[2],false);
  assert.ok($('serviceCount').textContent.includes('1 light without a switch'));
  // a new switch gets the next free name with the first light it is given
  tool('switch');tap(3000,4350);
  $('swPick0').onclick();
  assert.ok(linking&&drawing.innerHTML.includes('data-lamp="items-0"')&&$('serviceStop').textContent==='Done'&&$('hint').textContent===linkPrompt());
  tap(2500,2200);                                           // no light is near
  assert.equal('lights' in plan.services[3],false);
  tap(1450,1350);
  assert.deepEqual([plan.services[3].lights.join(),plan.fittings[0].switch],['d','d']);
  tap(1400,1300);
  assert.equal('switch' in plan.fittings[0],false);
  tap(3600,1300);tap(205,1530);
  assert.deepEqual([plan.fittings[1].switch,plan.items[0].switch],['d','d']);
  $('serviceStop').onclick();
  assert.equal(linking,null);
  // from the side of the light
  choose('fittings-2');set('lampSwitch','b');
  assert.equal(plan.fittings[2].switch,'b');set('lampSwitch','a');
  assert.ok(hangFittings().every(f=>!('switch' in f)));
  // the button stops when its switch is deleted
  tool('switch');tap(4000,4350);$('swPick0').onclick();$('remove').onclick();
  assert.equal(linking,null);assert.equal(plan.services.length,4);
  const saved=yaml(),made=freeSwitch();
  // automatic lights are written into the plan when one of them gets a switch
  delete plan.fittings;refresh();
  const many=automaticLights().length,[x,y]=automaticLights()[0].at;
  choose('services-3');$('swPick0').onclick();tap(x,y);
  assert.deepEqual([plan.fittings.length,plan.fittings[0].switch,made],[many,'d','e']);
  return JSON.stringify({saved,sheet,routes});
})()
