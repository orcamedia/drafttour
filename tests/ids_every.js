(()=>{
  // A house with every kind of object that has an id. See test_ids.py
  const kinds=Object.keys(BARE).concat('hoods','canopies','signs','niches','railings','wall_finishes','services','dimensions','labels','lifts','ceiling_openings'), opened=yaml();
  const every=()=>idLists(all).flatMap(([,kind,list])=>list.map(o=>kind+' '+o.id)).join(), first=every(), id=(kind,i=0)=>plan[kind][i].id;
  assert.equal(window.unsavedWork(),false);
  for(const [,kind,list] of idLists(all)) for(const o of list) assert.match(o.id,RegExp('^'+ID_WORDS[kind]+'-[a-z0-9]{6}$'));
  const names=idLists(all).flatMap(q=>q[2].map(o=>o.id));
  assert.equal(new Set(names).size,names.length);
  for(const one of names) assert.equal(withId(one).obj.id,one);
  assert.deepEqual(['plants','gates'].map(kind=>withId(gardenList(all,kind)[1].id)).map(o=>[o.floor,o.key,o.i]),[[0,'plants',1],[0,'gates',1]]);

  // The whole building moved, mirrored or made larger: everything is still what it was
  for(const [how,next] of [['moved',movedPlan(plan,300,200)],['mirrored',mirroredPlan(plan,mirrorOf(0,5000))],['scaled',scaledPlan(plan,1.1)]])
    for(const kind of kinds) assert.deepEqual([...next[kind]].map(o=>o.id),[...plan[kind]].map(o=>o.id),how+' '+kind);
  const all4=o=>Object.keys(GARDEN_LISTS).map(kind=>gardenList({outside:o},kind).map(q=>q.id).join());
  assert.deepEqual(all4(movedOutside(all.outside,100,50)),all4(all.outside));
  assert.deepEqual(all4(mirroredOutside(all.outside,mirrorOf(0,5000))),all4(all.outside));

  // Columns, cladding and surrounds: moved, sized, the one before deleted, a copy
  chooseLayer('structure');
  const entry=(kind,i)=>structEntries().find(o=>o.kind===kind&&o.i===i), post=id('columns',1), skin=id('cladding'), frame=id('hoods');
  edit(()=>{shiftStruct(entry('column',1),null,100,0);shiftStruct(entry('column',1),'e',200,0);shiftStruct(entry('cladding',0),'c1',50,0);shiftStruct(entry('cladding',0),'m1',50,0);shiftStruct(entry('surround',0),null,0,10);});
  assert.deepEqual([withId(post).obj[0],withId(skin).obj.length,withId(frame).obj.at[1]],[6200,5,-190]);
  edit(()=>putStruct('column',0,null));
  assert.equal(withId(post).i,0);
  edit(()=>shiftStruct({...entry('column',0),i:1},null,900,0));
  assert.equal(withId(post).i,0);assert.match(id('columns',1),/^column-/);assert.notEqual(id('columns',1),post);
  $('undo').click();$('undo').click();$('undo').click();assert.equal(yaml(),opened);

  // A lift saved from its dialog
  const lift=id('lifts'), check=validateLift;
  showLevels(true);chooseStair('l0');validateLift=()=>{};
  saveLift(false);validateLift=check;
  assert.equal(id('lifts'),lift);
  assert.equal(liftsOn().map(l=>l.id).join(),"0"); // what is drawn counts lifts, and does not know of ids
  if(yaml()!==opened) $('undo').click();
  assert.equal(every(),first);

  // A room with another name takes its finish along
  const paint=id('wall_finishes');
  edit(()=>{plan.railings[0]={...plan.railings[0],type:'bars'};plan.services.reverse();plan.labels[0]={...plan.labels[0],text:'Reading corner'};plan.dimensions.splice(0,1);});
  assert.equal(id('wall_finishes'),paint);
  assert.equal(new Set(idLists(all).flatMap(q=>q[2].map(o=>o.id))).size,names.length-1);
  $('undo').click();assert.equal(yaml(),opened);

  // Comments go along with a column, a lift, a railing, a plant and an area, and say when it is gone
  const about=one=>{const o=withId(one), from=middleOf(o.key,o.obj);return {floor:o.floor,x:from[0],d:from[1],id:one,from};};
  const garden=all.outside, notes=[post,lift,id('railings'),garden.plants[0].id,garden.areas[0].id].map(about), spots=()=>notes.map(c=>{const s=commentSpot(c);return s.gone?'gone':[s.x-c.x,s.d-c.d].map(Math.round).join();});
  assert.deepEqual(spots(),Array(5).fill('0,0'));
  edit(()=>{shiftStruct(entry('column',1),null,250,0);plan.lifts=[{...plan.lifts[0],at:slide(plan.lifts[0].at,40,30)}];all.outside={...all.outside,plants:all.outside.plants.map(p=>({...p,at:[p.at[0]+500,p.at[1]]})),areas:all.outside.areas.slice(1)};});
  assert.deepEqual(spots(),['250,0','40,30','0,0','500,0','gone']);
  $('undo').click();assert.equal(yaml(),opened);

  // A design option from before, without ids, gets those of the objects that are the same
  const bare=structuredClone(all);
  for(const [,,list] of idLists(bare)) for(const o of list) delete o.id;
  sameIds(bare,all);
  assert.equal(idLists(bare).flatMap(([,kind,list])=>list.map(o=>kind+' '+o.id)).join(),first);
  return JSON.stringify({opened});
})()
