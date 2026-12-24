(()=>{
  const dialog=$('pfDialog'),preset=$('pfPreset'), start=yaml();
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>dialog.open=false;
  const submit=()=>$('pfForm').onsubmit({preventDefault(){}});
  const load=name=>{preset.value=name;preset.onchange();};
  const field=k=>$('pf-'+k);
  $('pfNew').click();
  for(const [key,piece] of Object.entries(furniturePresets)){
    load(key);
    assert.equal($('pfApply').disabled,false);
    assert.ok($('pfView').innerHTML.includes('polygon'));
    for(const {a,b,c,d,e,f} of furnitureBoards(piece)){
      assert.ok(-piece.w/2<=a&&a<b&&b<=piece.w/2);
      assert.ok(0<=c&&c<d&&d<=piece.height);
      assert.ok(-piece.l/2<=e&&e<f&&f<=piece.l/2);
    }
  }
  load('console');
  field('doors').value=8;submit();
  assert.ok(dialog.open);assert.equal(yaml(),start);
  field('doors').value=2;field('rows').value=1.5;submit();
  assert.ok(dialog.open);
  field('rows').value=2;field('width').value=1500;submit();
  assert.equal(current().w,1500);
  $('undo').click();assert.equal(yaml(),start);$('redo').click();
  $('rotate').click();assert.equal(current().w,420);
  $('pfEdit').click();assert.equal(+field('width').value,1500);
  field('height').value=800;submit();
  assert.equal(current().obj.height,800);
  assert.equal(current().obj.face,'right');
  $('h').valueAsNumber=300;$('h').onchange();assert.equal(current().h,1500);
  $('pfEdit').click();load('coffee');$('pfCancel').click();
  assert.equal(current().obj.type,'cabinet');
  $('pfNew').click();load('dining');field('inset').value=400;submit();
  assert.ok(dialog.open);field('inset').value=70;submit();
  const [cab,table]=tourData().floors[0].items.slice(-2);
  assert.equal(cab.w,1500);assert.equal(cab.turn,1);
  assert.equal(cab.detail.split('M').length,4);
  assert.equal(table.detail,'');
  assert.equal(furnitureBoards(table).length,5);
  const empty=buildScene(THREE,{...M,items:[]}).parts.length;
  for(const item of [cab,table]){
    const scene=buildScene(THREE,{...M,items:ownItems([item])});
    assert.equal(scene.parts.length-empty,furnitureBoards(item).length);
    assert.ok(scene.parts.every(p=>p.geo.attributes.position.array.every(Number.isFinite)));
  }
  const desk=computer=>buildScene(THREE,{...M,items:ownItems([{type:'desk',x:3000,d:3000,w:1200,l:600,turn:0,angle:0,computer}])});
  const tops=[undefined,'laptop'].map(c=>{ // how high the screen reaches: a laptop is lower than a monitor
    const high=desk(c).parts.filter(p=>p.mat==='screen').flatMap(p=>[...p.geo.attributes.position.array].filter((_,k)=>k%3===1));
    return Math.max(...high);
  });
  assert.ok(tops[0]>1.2&&tops[1]>.9&&tops[1]<1,tops.join());
  assert.ok(offlineTour().includes('"parametric":{"panel":36'));
  $('pfNew').click();load('wardrobe');
  assert.equal($('pfRowsBox').hidden,true);assert.equal($('pfColumnsName').textContent,'Doors');
  field('columns').value=1;submit();assert.ok(dialog.open);                 // one door 1350 wide is not a door
  field('columns').value=3;field('width').value=1500;submit();
  assert.equal(current().obj.type,'cupboard');assert.equal(current().w,1500);
  assert.deepEqual(current().obj.parametric,{panel:18,columns:3,feet:70});
  const robe=tourData().floors[0].items.at(-1), doors=furnitureBoards(robe).filter(b=>b.mat==='oak'&&b.f===robe.l/2-24);
  assert.equal(doors.length,3);assert.ok(doors.every(b=>Math.abs(b.b-b.a-497)<1));
  assert.equal(furnitureBoards(robe).filter(b=>b.mat==='black').length,5);   // the plinth, the dark board behind the doors, and three handles
  assert.equal(robe.detail.split('M').length,3);                             // crossed on the plan
  $('pfEdit').click();assert.equal($('pfRowsBox').hidden,true);load('grid');assert.equal($('pfRowsBox').hidden,false);assert.equal($('pfColumnsName').textContent,'Columns');$('pfCancel').click();
  return yaml();
})()
