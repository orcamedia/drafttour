(()=>{
  // Exercise the actual catalogue buttons, mode transitions and history with
  // the generated plan. Headless tests skip only drawing to the GPU.
  const element=()=>({
    children:[],dataset:{},style:{},append(...nodes){this.children.push(...nodes);},
    setAttribute(key,value){this[key]=value;},focus(){}
  });
  document.createElement=element;
  for(const id of ['catalogList','catalogFilters','catalogStyle','catalogShelves','decorTray','decorPins']){
    Object.assign($(id),element());
  }
  $('decorDialog').showModal=()=>{};
  $('decorDialog').append=$('stage').append=()=>{};
  $('decorDialog').close=()=>{};
  $('decorScene').prepend=$('modelInk').before=$('catalogEmpty').before=()=>{};
  $('catalogSearch').value=$('catalogStyle').value='';
  canvas.hidden=true;
  canvas.clientWidth=390;
  canvas.clientHeight=412;
  renderModel=()=>{};
  draw=()=>{};
  const cards=()=>$('catalogList').children.filter(tile=>!tile.hidden).map(tile=>tile.children[0]);
  const choose=name=>{
    const card=cards().find(card=>card.dataset.model===name);
    assert.ok(card,'Visible model '+name);
    card.onclick({detail:1});
  };
  const [room,,bedroom]=plan.rooms;
  assert.equal(decorModels('bed').every(n=>furnitureTypes[n]==='bed'),true);
  assert.ok(decorSuggestions(bedroom,'Bedroom').length);
  lockedKinds.furniture=true;
  $('decorate').click();
  assert.ok(!decorating);
  lockedKinds.furniture=false;
  $('decorate').click();
  assert.equal(decorating.room,room);
  assert.equal($('decorUse').value,'Lounge');
  assert.ok(decorating.pins.length);
  assert.ok(decorating.pins.every(p=>Number.isFinite(parseFloat(p.button.style.left))));
  assert.ok(cards().every(c=>furnitureTypes[c.dataset.model]==='sofa'));
  const first=decorating.slot;
  $('decorNext').click();
  assert.notEqual(decorating.slot,first);
  const slot=decorating.slot;
  assert.ok(!decorFit(room,slot,slot.item.model,[slot.box]));
  const model=slot.item.model;
  $('decorSearch').value='impossible query';
  $('decorSearch').oninput();
  assert.equal(cards().length,0);
  $('decorSearch').value='';
  $('decorSearch').oninput();
  const history=past.length;
  choose(model);
  assert.equal(plan.items.length,1);
  assert.ok(inRoom(room,plan.items[0].at));
  assert.equal(past.length,history+1);
  // A suggestion right over a piece leaves both buttons in reach.
  const pins=decorating.pins,over=pins.find(p=>p.button.className.endsWith('replace')),from=over.at;
  over.at=pins[0].at;
  decorProject(decorCamera(390/412));
  assert.ok(!over.button.hidden&&!pins[0].button.hidden);
  assert.ok(Math.hypot(...['left','top'].map(side=>parseFloat(over.button.style[side])-parseFloat(pins[0].button.style[side])))>=42);
  over.at=from;
  decorProject(decorCamera(390/412));
  const added=structuredClone(plan.items);
  const extra=decorating.layouts[0]?.[0];
  assert.ok(extra&&extra.item.type==='coffee_table');
  assert.ok(!overlaps(slot.box,extra.box));
  const hit=decorating.pins.find(p=>p.button.className.endsWith('add'));
  hit.button.onclick();
  assert.equal(decorating.slot,extra);
  assert.ok(cards().every(card=>furnitureTypes[card.dataset.model]==='coffee_table'));
  decorating.pins.find(p=>p.button.className.endsWith('replace')).button.onclick();
  choose('sofa_2');
  choose('sofa_3');
  assert.equal(past.length,history+2);
  assert.equal(plan.items[0].model,'sofa_3');
  $('decorRevert').click();
  assert.deepEqual(plan.items,added);
  assert.equal(past.length,history+1);
  decorSwap('items-0');
  choose('sofa_2');
  $('decorKeep').click();
  assert.equal(swap,null);
  assert.equal(plan.items[0].model,'sofa_2');
  $('decorUndo').click();
  assert.deepEqual(plan.items,added);
  $('decorUndo').click();
  assert.equal(plan.items.length,0);
  $('decorRoom').value='1';
  $('decorRoom').onchange();
  assert.equal($('decorUse').value,'Bathroom');
  assert.equal(decorating.room,plan.rooms[1]);
  $('decorRoom').value='2';
  $('decorRoom').onchange();
  assert.equal($('decorUse').value,'Bedroom');
  const bed=decorating.slot.item.model;
  choose(bed);
  assert.equal(plan.items[0].type,'bed');
  $('decorType').value='plant';
  $('decorType').onchange();
  assert.ok(cards().length);
  choose(cards()[0].dataset.model);
  assert.equal(plan.items[1]?.type,'plant');
  assert.ok(plan.items.every(o=>inRoom(plan.rooms[2],o.at)));
  $('decorEdit').click();
  assert.ok(insideEdit&&$('decorTray').hidden&&!$('insideDock').hidden);
  $('insideClose').click();
  assert.ok(!insideEdit&&!$('decorTray').hidden&&$('insideDock').hidden);
  $('decorDone').click();
  assert.equal(decorating,null);
  assert.equal(swap,null);
  return yaml();
})()
