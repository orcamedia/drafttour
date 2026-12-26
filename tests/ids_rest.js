(()=>{
  // A house of two floors with stairs, lights of its own and pools. See test_ids.py
  const rest=()=>[all.floors.map(f=>f.id),plan.stairs.map(o=>o.id),plan.fittings.map(o=>o.id),all.outside.pools.map(o=>o.id)], first=rest(), opened=yaml();
  assert.deepEqual(first.map(q=>q.length),[2,1,3,2]);
  assert.equal(new Set(first.flat()).size,8);
  first.forEach((q,i)=>q.forEach(id=>assert.match(id,[/^floor-[a-z0-9]{6}$/,/^stair-[a-z0-9]{6}$/,/^fitting-[a-z0-9]{6}$/,/^pool-[a-z0-9]{6}$/][i])));
  const [[ground,upper],[stair],[lamp,strip],[pool,small]]=first;
  assert.deepEqual([ground,upper,stair,strip,small].map(id=>{const o=withId(id);return [o.floor,o.key,o.i,o.obj.id===id];}),[[0,'floors',0,true],[1,'floors',1,true],[0,'stairs',0,true],[0,'fittings',1,true],[0,'pools',1,true]]);
  assert.equal(window.unsavedWork(),false);

  // Lights: moved, changed, one deleted before it, a copy. What is drawn does not know of ids
  edit(()=>{setService(serviceEntries().find(o=>o.obj.id===strip),[3000,2500,5000,2500]);});
  assert.equal(withId(strip).obj.line.join(),'3000,2500,5000,2500');
  edit(()=>{plan.fittings.splice(0,1);});
  assert.deepEqual([withId(strip).i,withId(lamp)],[0,undefined]);
  edit(()=>{plan.fittings.unshift(structuredClone(plan.fittings[0]));});
  assert.equal(withId(strip).i,1);assert.match(plan.fittings[0].id,/^fitting-/);
  assert.ok(!JSON.stringify(hangFittings()).includes('"id"'));
  $('undo').click();$('undo').click();$('undo').click();assert.equal(yaml(),opened);

  // Stairs saved from their dialog with another turn are the same stairs
  showLevels(true);chooseStair(0);
  $('stairTurn').value='left';
  saveStair(false);
  assert.deepEqual([plan.stairs[0].id,plan.stairs[0].turn],[stair,'left']);
  assert.ok(yaml().includes('"id":"'+stair+'"'));
  $('undo').click();assert.deepEqual(rest(),first);

  // Floors: another name and height, a copy on top, and taken away again
  changeLevel({name:'Below',height:3300});
  assert.deepEqual([all.floors[0].id,all.floors[0].name],[ground,'Below']);
  assert.ok(yaml().includes('id: "'+ground+'"'));
  floor=1;plan=all.floors[1];M=models[1];addLevel(true);
  assert.deepEqual(all.floors.slice(0,2).map(f=>f.id),[ground,upper]);
  assert.match(all.floors[2].id,/^floor-/);assert.notEqual(all.floors[2].id,upper);
  const every=idLists(all).flatMap(q=>q[2].map(o=>o.id));
  assert.equal(new Set(every).size,every.length);
  removeLevel();assert.deepEqual(all.floors.map(f=>f.id),[ground,upper]);
  $('undo').click();$('undo').click();$('undo').click();assert.deepEqual([all.floors.map(f=>f.id),yaml()],[first[0],opened]);

  // Pools: moved with the building, mirrored, and one deleted
  assert.deepEqual(movedOutside(all.outside,100,50).pools.map(p=>p.id),first[3]);
  assert.deepEqual(mirroredOutside(all.outside,mirrorOf(0,5000)).pools.map(p=>p.id),first[3]);
  edit(()=>{all.outside={...all.outside,pools:all.outside.pools.slice(1)};});
  assert.deepEqual([withId(pool),withId(small).i],[undefined,0]);
  $('undo').click();assert.equal(yaml(),opened);

  // A comment goes along with each of them, and says when it is gone
  const about=(id,off)=>{const o=withId(id), from=middleOf(o.key,o.obj);return {floor:o.floor,x:from[0]+off[0],d:from[1]+off[1],id,from};};
  const notes=[about(pool,[300,200]),about(lamp,[20,0]),about(stair,[100,100])], spots=()=>notes.map(c=>{const s=commentSpot(c);return s.gone?'gone':[s.x-c.x,s.d-c.d].map(Math.round).join();});
  assert.deepEqual(spots(),['0,0','0,0','0,0']);
  const slid=o=>({...o,at:o.at.map((v,k)=>v+(k%2?40:200))});
  edit(()=>{all.outside={...all.outside,pools:all.outside.pools.map(slid)};plan.fittings[0]=slid(plan.fittings[0]);plan.stairs=plan.stairs.map(slid);});
  assert.deepEqual(spots(),['200,40','200,40','200,40']);
  edit(()=>{delete all.outside;plan.fittings.splice(0,1);});
  assert.deepEqual(spots(),['gone','gone','200,40']);
  $('undo').click();$('undo').click();assert.equal(yaml(),opened);

  // A review with a comment far out in the garden is read whole
  const read=cleanReview({plan:all.name,comments:notes.map(c=>({...c,text:'Yes'})).concat({floor:0,x:900000,d:0,text:'Nowhere'})});
  assert.deepEqual([read.comments.map(c=>c.id),read.lost],[notes.map(c=>c.id),1]);

  // An option from before: floors by their name, the rest by being the same
  const bare=structuredClone(all);
  for(const [,,list] of idLists(bare)) for(const o of list) delete o.id;
  bare.outside.pools[1].at[0]+=100;bare.floors[0].height=3400;
  sameIds(bare,all);
  assert.equal(JSON.stringify([bare.floors.map(f=>f.id),bare.floors[0].stairs[0].id,bare.floors[0].fittings.map(o=>o.id),bare.outside.pools.map(p=>p.id)]),JSON.stringify([first[0],stair,first[2],[pool,undefined]]));
  return JSON.stringify({opened,first});
})()
