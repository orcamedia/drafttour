(()=>{
  const dialog=$('modelDialog');
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>{dialog.open=false;dialog.onclose();};
  const submit=()=>$('modelForm').onsubmit({preventDefault(){}});
  const set=(key,value)=>{
    const target=$('model'+key);
    target.value=String(value);
    $('modelForm').oninput({target});
  };
  const select=i=>{selected='items-'+i;refresh();$('configureModel').click();};
  const start=yaml();
  select(0);
  const width=+$('modelWidth').value,depth=+$('modelDepth').value;
  assert.equal(width,820);assert.equal(depth,987);
  assert.ok($('modelDiagram').innerHTML.includes('<svg'));
  $('modelLinked').checked=true;
  set('Width',410);
  assert.equal(+$('modelDepth').value,493.5);
  $('modelLarge').click();
  assert.equal(+$('modelWidth').value,451);
  $('modelCancel').click();
  assert.equal(yaml(),start);
  let rendered;
  $('modelImage').getContext=()=>({clearRect(){},drawImage(){}});
  configurationRenderer={setSize(){},domElement:{},render(world,camera){
    const group=world.children.find(o=>o.isGroup);
    rendered={parts:group.children.length,scale:group.scale.clone(),camera};
  }};
  select(0);
  assert.ok(rendered.parts&&rendered.camera.isOrthographicCamera);
  for(const [key,value] of [['Width',0],['Height',''],['Angle',361],['Base',-1],['Height',2900],['Depth',7000],['Width',3500]]){
    const before=$('model'+key).value;
    set(key,value);submit();
    assert.ok(dialog.open,key+' '+value);
    assert.ok($('modelError').textContent);
    assert.equal(yaml(),start);
    set(key,before);
  }
  set('Anchor','back');set('Depth',787);
  submit();
  assert.equal(current().x,3000-depth/2);
  assert.equal(current().w,787);
  $('undo').click();assert.equal(yaml(),start);
  select(0);
  set('Width',930);set('Depth',740);set('Height',870);set('Base',55);set('Angle',23);
  submit();
  assert.ok(!dialog.open,$('modelError').textContent);
  assert.ok(Math.abs(rendered.scale.x*library.armchair.size[0]-930)<.01);
  const draft=yaml();
  const chair=tourData().floors[0].items[0];
  assert.equal(JSON.stringify([chair.x,chair.d,chair.w,chair.l,chair.height,chair.above_floor,chair.angle,chair.turn]),'[3000,2700,930,740,870,55,23,1]');
  const [{matrix}]=buildThings(THREE,{items:[chair]},library);
  const scale=new THREE.Vector3().setFromMatrixScale(matrix);
  assert.ok(Math.abs(scale.x*library.armchair.size[0]-930)<.01);
  assert.ok(Math.abs(scale.y*library.armchair.size[1]-870)<.01);
  assert.equal(matrix.elements[13],.055);
  assert.equal(plan.items[1].at.length,2);
  $('undo').click();assert.equal(yaml(),start);
  $('redo').click();assert.equal(yaml(),draft);
  $('rotate').click();assert.equal(current().w,930);
  $('undo').click();
  select(0);$('modelReset').click();submit();
  assert.equal(current().obj.at.length,2);
  assert.ok(!('height' in current().obj));
  $('undo').click();assert.equal(yaml(),draft);
  plan.items.push({type:'table',at:[2700,4300,3700,5100]});       // the second chair stands partly under it
  select(1);
  assert.equal($('modelError').textContent,'');                   // which does not hold up a change
  set('Height',700);assert.ok(!$('modelApply').disabled);
  set('Width',4000);assert.ok($('modelError').textContent);       // but it cannot reach the wall
  $('modelCancel').click();
  plan.items.pop();assert.equal(yaml(),draft);
  select(2);set('Height',600);submit();
  assert.equal(tourData().floors[0].items[2].above_floor,2100);
  assert.ok(!('above_floor' in plan.items[2]));
  return yaml();
})()
