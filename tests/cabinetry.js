(()=>{
  const plain=v=>JSON.parse(JSON.stringify(v));
  const dialog=$('cabDialog'),rows=$('cabRows');
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>dialog.open=false;
  const submit=()=>$('cabForm').onsubmit({preventDefault(){}});
  const change=(dataset,value)=>rows.onchange({target:{dataset,value}});
  const click=dataset=>rows.onclick({target:{dataset}});
  const before=yaml();
  $('cabNew').click();
  assert.equal($('cabWidth').value,2400);
  $('cabWidth').value=200;
  submit();assert.equal(dialog.open,true);
  $('cabFit').click();
  change({base:3},'fridge');
  assert.equal($('cabWidth').value,2700);
  click({left:3});
  submit();
  assert.equal(current().obj.model.join(),'drawer_unit,sink_unit,fridge,oven_unit');
  assert.equal(current().obj.above.join(),'wall_unit,1500,cooker_hood');
  assert.ok(symbol(current()).includes('a66'));
  $('undo').click();assert.equal(yaml(),before);
  $('redo').click();$('rotate').click();
  assert.equal(current().w,600);assert.equal(current().h,2700);
  $('cabEdit').click();click({remove:2});
  $('cabCancel').click();assert.equal(current().obj.model.length,4);
  $('cabEdit').click();click({remove:2});submit();
  assert.equal(current().h,1800);assert.equal(current().obj.face,'right');
  $('x').valueAsNumber=150;$('x').onchange();
  $('y').valueAsNumber=300;$('y').onchange();
  $('cabNew').click();
  $('cabKind').value='cabinet';$('cabKind').onchange();
  click({remove:1});submit();
  assert.equal(current().obj.model.length,1);
  assert.equal(current().name.split(' ')[0],'Cabinet');
  $('cabEdit').click();
  $('cabMore').click();change({base:1},'drawer_unit');
  $('cabMore').click();
  change({base:2},'sink_unit');change({top:2},'arched_mirror');
  submit();
  assert.equal(current().obj.above.join(),'57,arched_mirror,714,arched_mirror');
  $('x').valueAsNumber=5200;$('x').onchange();
  $('y').valueAsNumber=150;$('y').onchange();
  $('cabEdit').click();submit();
  // units with sizes and colours of their own
  const sized=yaml();
  $('cabNew').click();
  change({wide:0},'450');change({fronts:0},'2');change({wide:3},'1000');change({base:1},'tower');
  assert.equal(+$('cabWidth').value,2950);
  $('cabTop').value=1000;$('cabTop').oninput();submit();assert.equal(dialog.open,true);
  $('cabCeil').click();
  change({wide:0},'50');submit();assert.equal(dialog.open,true);change({wide:0},'450');
  $('cab-wall').value='#efe9dd';$('cab-wall').oninput();
  submit();assert.equal(dialog.open,false);
  const run=current().obj,tall=M.ceil;
  assert.deepEqual(plain(run.model),[{unit:'drawer_unit',width:450,drawers:2},{unit:'fridge',height:tall},'oven_unit',{unit:'base_unit',width:1000}]);
  assert.deepEqual(plain(run.above),[{unit:'wall_unit',width:450,height:tall-1500},900,'cooker_hood',{unit:'wall_unit',width:1000,height:tall-1500}]);
  assert.deepEqual(plain(run.fronts),{wall:'#efe9dd'});
  const kept=yaml();$('cabEdit').click();submit();assert.equal(yaml(),kept); // opened and saved again, nothing changes
  const drawn=buildThings(THREE,{items:tourData().floors[0].items.slice(-1),palette:{}},library);
  assert.ok(drawn.some(t=>t.p.c==='#efe9dd'));assert.ok(drawn.every(t=>t.p.n===t.geo.attributes.position.count));
  while(yaml()!==sized)$('undo').click();
  // what a unit is made with
  $('cabNew').click();
  change({base:0},'drawer_unit+gas_hob');change({top:0},'wall_unit+hood');change({base:2},'tower+black_doors');change({top:1},'wall_unit+glass_doors');change({top:3},'wall_unit+open_shelves');
  assert.ok(rows.innerHTML.includes('value="drawer_unit+gas_hob" selected'));
  change({wide:0},'450');submit();assert.equal(dialog.open,true);change({wide:0},'900'); // too narrow for a hob
  submit();assert.equal(dialog.open,false);
  const made=current().obj;
  assert.deepEqual(plain(made.model),[{unit:'drawer_unit',width:900,with:'gas_hob'},'sink_unit',{unit:'fridge',height:2220,with:'black_doors'},'base_unit']);
  assert.deepEqual(plain(made.above),[{unit:'wall_unit',width:900,with:'hood'},{unit:'wall_unit',with:'glass_doors'},900,{unit:'wall_unit',with:'open_shelves'}]);
  assert.ok(symbol(current()).includes('a66'));
  const same=yaml();$('cabEdit').click();submit();assert.equal(yaml(),same);
  while(yaml()!==sized)$('undo').click();
  // the details a joiner draws
  $('cabNew').click();
  change({base:0},'base_unit+2_over');change({top:0},'wall_unit+framed_glass+niche');change({base:2},'tall_oven+black_oven');change({base:3},'filler');
  assert.ok(rows.innerHTML.includes('value="base_unit+2_over" selected')&&rows.innerHTML.includes('value="wall_unit+framed_glass+niche" selected'));
  change({top:3},'wall_filler');$('cabMore').click();change({base:4},'side_panel');
  $('cabPanel').value=5;$('cabPanel').oninput();submit();assert.equal(dialog.open,true);
  $('cabPanel').value=80;$('cabPanel').oninput();$('cabCeil').click();assert.equal(+$('cabTop').value,M.ceil-80);
  submit();assert.equal(dialog.open,false);
  const joiner=current().obj,line=M.ceil-80;
  assert.deepEqual(plain(joiner.model),[{unit:'base_unit',drawers:2},'sink_unit',{unit:'tall_oven',height:line,with:'black_oven'},'filler',{unit:'side_panel',height:line}]);
  assert.deepEqual(plain(joiner.above),[{unit:'wall_unit',height:line-1500,niche:200,with:'framed_glass'},1400-200,{unit:'wall_filler',height:line-1500}]);
  assert.equal(joiner.top_panel,80);
  const crafted=yaml();$('cabEdit').click();submit();assert.equal(yaml(),crafted);
  $('cabEdit').click();change({base:3},'base_unit');$('cabPanel').value='';$('cabPanel').oninput();submit(); // a wall filler hangs above a filler only
  assert.equal(current().obj.above.length,1);assert.equal(current().obj.top_panel,undefined);
  while(yaml()!==sized)$('undo').click();
  // joined around corners
  const shape=v=>{$('cabShape').value=v;$('cabShape').onchange();},tab=side=>$('cabSides').onclick({target:{dataset:{side}}}),type=(id,v)=>{$(id).value=v;$(id).oninput();};
  $('cabNew').click();shape('both');
  assert.equal(+$('cabWidth').value,2400+650*2);assert.equal(+$('cabLong').value,650+1500);
  tab('right');change({wide:0},'900');type('cabFree','300');
  assert.equal(+$('cabWidth').value,2400+650*2+300);assert.equal(+$('cabLong').value,650+1500);
  type('cabFree','900');submit();assert.equal(dialog.open,true);type('cabFree','300');
  change({top:0},'wall_unit');submit();assert.equal(dialog.open,true);change({top:0},''); // nothing hangs above a side that stands free
  type('cabCorner','900');type('cabSplash','500');$('cab-splashback').value='#dcd6ca';$('cab-splashback').oninput();
  submit();assert.equal(dialog.open,false);
  const u=current();
  assert.deepEqual(plain(u.obj.left),{model:['fridge','base_unit'],above:[900,'wall_unit']});
  assert.deepEqual(plain(u.obj.right),{model:[{unit:'base_unit',width:900},'drawer_unit'],overhang:300});
  assert.deepEqual([u.obj.corner,u.obj.splashback,u.obj.fronts.splashback,u.w,u.h],[900,500,'#dcd6ca',4500,2400]);
  const once=yaml();$('cabEdit').click();submit();assert.equal(yaml(),once);
  const ground=walkObstacles(true).find(q=>Array.isArray(q[0])&&q.length===8);
  assert.ok(ground&&insideRing(ground,[u.x+300,u.y+2300])&&!insideRing(ground,[u.x+2000,u.y+1500])); // the floor inside the U is free
  $('rotate').click();assert.equal(current().w,2400);
  const saved=yaml();$('cabEdit').click();submit();assert.equal(yaml(),saved);
  // a slim side, deeper tall cabinets and how the run is finished
  $('cabEdit').click();type('cabCorner','');tab('right');type('cabSideDepth','200');submit();assert.equal(dialog.open,true);type('cabSideDepth','420');type('cabTall','650');type('cabPlinth','140');
  $('cabHandles').value='channel';$('cabHandles').onchange();$('cabLights').value='on';$('cabLights').onchange();
  assert.equal(+$('cabWidth').value,2400+650+470+300);assert.equal(+$('cabLong').value,650+1500);submit();assert.equal(dialog.open,false);
  const neat=current().obj;
  assert.deepEqual([neat.right.depth,neat.left.depth,neat.tall_depth,neat.plinth,neat.handles,neat.under_lights],[420,undefined,650,140,'channel',true]);
  const tidy=yaml();$('cabEdit').click();submit();assert.equal(yaml(),tidy);
  $('cabEdit').click();type('cabPlinth','');type('cabTall','');$('cabHandles').value='';$('cabHandles').onchange();$('cabLights').value='';$('cabLights').onchange();submit();
  assert.deepEqual([current().obj.plinth,current().obj.tall_depth,current().obj.handles,current().obj.under_lights],[undefined,undefined,undefined,undefined]);
  $('cabEdit').click();shape('left');submit();assert.equal(current().obj.right,undefined);
  $('cabEdit').click();shape('');submit();assert.equal(current().obj.left,undefined);assert.equal(current().obj.corner,undefined);assert.equal(current().w,600);
  while(yaml()!==sized)$('undo').click();
  // wall units that start lower, and one of them higher
  $('cabNew').click();change({top:0},'wall_unit+hood');type('cabStart','900');submit();assert.equal(dialog.open,true);type('cabStart','1400');
  $('cabEach').checked=true;$('cabEach').onchange();assert.ok(rows.innerHTML.includes('data-from="0"')&&!rows.innerHTML.includes('data-from="1"'));
  change({from:0},'2100');submit();assert.equal(dialog.open,true);change({from:0},'1650');submit();assert.equal(dialog.open,false); // less than 300 would be left
  const low=current().obj;
  assert.equal(low.wall_start,1400);
  assert.deepEqual(plain(low.above),[{unit:'wall_unit',height:570,start:1650,with:'hood'},1500-600,'cooker_hood',{unit:'wall_unit',height:820}].map((v,i)=>i===1?low.above[1]:v));
  assert.deepEqual(rowOf(low,current().w,600).above.filter(u=>u[0]).map(u=>u[2].start),[1650,1400,1400]);
  const lower=yaml();$('cabEdit').click();assert.equal($('cabEach').checked,true);submit();assert.equal(yaml(),lower);
  $('cabEdit').click();$('cabEach').checked=false;$('cabEach').onchange();type('cabStart','');submit();
  assert.equal(current().obj.wall_start,undefined);assert.ok(!JSON.stringify(current().obj.above).includes('start'));
  while(yaml()!==sized)$('undo').click();
  // a gap that only keeps a corner open is not lost: such a kitchen is edited in the YAML
  assert.ok(cabinetRun({type:'kitchen',model:['base_unit'],above:['wall_unit']}));
  assert.equal(cabinetRun({type:'kitchen',model:['base_unit'],above:['wall_unit',0]}),null);
  const items=tourData().floors[0].items;
  const vanity=items.at(-1);
  assert.equal(vanity.units.length,3);assert.ok(vanity.detail);
  assert.equal(placed(vanity,library).length,5);
  assert.equal(placed(vanity,library)[3].x,-.6);
  assert.equal(items.at(-2).turn,1);
  const parts=buildThings(THREE,{items:items.slice(-2),palette:{}},library);
  assert.ok(parts.length>5);
  assert.ok(parts.every(p=>p.matrix.elements.every(Number.isFinite)));
  assert.ok(offlineTour().includes('arched_mirror'));
  return yaml();
})()
