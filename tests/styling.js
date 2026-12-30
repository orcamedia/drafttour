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
  const initial=yaml(),room=plan.rooms[0];
  for(const [i,key] of Object.keys(roomCollections).entries()){
    const use=[...Object.keys(roomUses),'General','Bathroom'][i];
    const {rows,staged}=styleProposal(room,use,key);
    assert.ok(staged.length>=3,use);
    assert.ok(staged.every(p=>p.item.model.startsWith(key+'_')));
    assert.ok(furnishingRoutes()(staged));
    staged.forEach((p,j)=>assert.ok(!staged.slice(j+1).some(q=>overlaps(q.box,p.box))));
    assert.ok(rows.every(r=>r.have===0));
  }
  assert.equal(yaml(),initial);
  const tiny={name:'Alcove',rects:[[500,500,600,600]]};
  assert.equal(styleProposal(tiny,'Bedroom','reed').staged.length,0);
  const dialog=$('roomStyling');
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>dialog.open=false;
  $('styleSurfaces').checked=true;
  $('decorate').click();
  $('decorStyle').click();
  assert.ok(dialog.open);
  $('collection-reed').click();
  assert.equal(yaml(),initial);
  $('styleAdd-0').click();
  assert.ok(!dialog.open);
  assert.equal(plan.items.length,1);
  assert.equal(plan.items[0].model,'reed_loveseat');
  assert.equal(plan.wall_finishes?.length||0,0);
  const one=yaml();
  $('decorStyle').click();
  assert.ok($('styleProgress').textContent.startsWith('1 of 4'));
  $('styleAdd-1').click();
  assert.equal(plan.items[1].model,'reed_coffee_table');
  $('decorUndo').click();
  assert.equal(yaml(),one);
  $('decorStyle').click();
  $('styleApply').click();
  assert.equal(plan.items.length,4);
  assert.equal(plan.rooms[0].floor.color,collectionTheme('reed').finishes.floor.color);
  $('decorStyle').click();
  assert.ok($('styleProgress').textContent.startsWith('4 of 4'));
  assert.ok($('styleApply').disabled);
  $('styleClose').click();
  $('decorUndo').click();
  assert.equal(yaml(),one);
  $('decorUndo').click();
  assert.equal(yaml(),initial);
  $('decorStyle').click();
  $('styleSurfaces').checked=false;
  $('styleSurfaces').onchange();
  $('styleApply').click();
  assert.equal(plan.wall_finishes?.length||0,0);
  assert.equal(plan.items.length,4);
  $('decorUndo').click();
  assert.equal(yaml(),initial);
  $('decorStyle').click();
  $('styleSurfaces').checked=true;
  $('styleSurfaces').onchange();
  $('styleApply').click();
  $('decorDone').click();
  return yaml();
})()
