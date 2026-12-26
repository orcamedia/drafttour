(()=>{
  const COUNT=ID_KINDS.reduce((n,kind)=>n+(plan[kind]||[]).length,0);
  assert.ok(['partitions','items','rooms'].every(kind=>plan[kind].length));
  // Every object of these kinds has an id from the moment the plan is open, and the plan says which format it is in.
  const ids=(level=plan)=>ID_KINDS.flatMap(kind=>(level[kind]||[]).map(o=>o.id)), first=ids(), opened=yaml();
  assert.equal(first.length,COUNT);
  assert.equal(new Set(first).size,COUNT);
  assert.ok(ID_KINDS.every(kind=>(plan[kind]||[]).every(o=>RegExp("^"+ID_WORDS[kind]+"-[a-z0-9]{6}$").test(o.id))),first.join());
  assert.equal(all.schema,PLAN_SCHEMA);
  assert.ok(opened.includes('  - {"at":[0,0,8000,150],"id":"'+plan.walls[0].id+'"}\n'));
  assert.ok(opened.endsWith('schema: '+PLAN_SCHEMA+'\n'));
  assert.equal(window.unsavedWork(),false);                   // ids alone are no reason to ask about unsaved work
  assert.deepEqual(ids(structuredClone(all)),first);          // the copies made for undo keep them
  const wall=plan.walls[4].id, door=plan.doors[0].id, light=plan.windows[1].id;

  // Reordered lists: each id is still with its object, and undo and redo keep it there.
  edit(()=>{plan.walls.reverse();plan.doors.push(plan.doors.shift());});
  assert.deepEqual([withId(wall).i,withId(door).i,withId(wall).obj.join(),withId(door).obj.at.join()],[1,2,'4900,150,5000,5850','4900,1200,5000,2000']);
  assert.deepEqual(ids().sort(),[...first].sort());
  $('undo').click();assert.deepEqual(ids(),first);
  $('redo').click();assert.deepEqual([withId(wall).i,withId(door).i],[1,2]);
  $('undo').click();

  // A script that knows nothing of ids puts a new list of numbers in a wall's place, and a new door in a door's: the same wall, the same door.
  edit(()=>{plan.walls[4]=[4800,150,4900,5850];plan.doors[0]={at:[4800,1200,4900,1900],swing:'right',hinge:'top'};});
  assert.deepEqual(ids(),first);
  assert.equal(withId(wall).obj.join(),'4800,150,4900,5850');
  $('undo').click();assert.equal(yaml(),opened);

  // The tools of the editor: moved, turned, split, joined, bent and straightened, a wall is the wall it was.
  selected='walls-4';refresh();
  $('s-splitAt').valueAsNumber=2500;$('s-split').click();
  assert.equal(plan.walls.length,7);
  assert.equal(plan.walls[4].id,wall);                       // the first part is the wall it was, the second a new wall
  assert.ok(!first.includes(plan.walls[5].id)&&/^wall-/.test(plan.walls[5].id));
  $('undo').click();assert.equal(yaml(),opened);
  assert.deepEqual(movedPlan(plan,100,50).walls.map(w=>w.id),plan.walls.map(w=>w.id));
  assert.deepEqual(scaledPlan(plan,1.1).walls.map(w=>w.id),plan.walls.map(w=>w.id));
  assert.equal(wallBox(wallAxis(plan.walls[4])).id,wall);
  assert.equal(movedObject('walls',plan.walls[4],300,0).id,wall);
  assert.equal(turnedObject('walls',plan.walls[4],[4000,3000]).id,wall);

  // A copy gets an id of its own, wherever it lands in the list, and on whichever floor.
  edit(()=>{plan.doors.unshift(structuredClone(plan.doors[0]));plan.walls.push(movedObject('walls',plan.walls[4],-900,0));});
  assert.deepEqual([withId(door).i,withId(wall).i],[1,4]);    // the originals kept theirs
  const copies=[plan.doors[0].id,plan.walls[6].id];
  assert.ok(/^door-/.test(copies[0])&&/^wall-/.test(copies[1])&&!copies.some(id=>first.includes(id)),copies.join());
  assert.equal(new Set(ids()).size,COUNT+2);
  edit(()=>{plan.walls.splice(0,1);});                        // one goes: the others move up a place and stay who they were
  assert.equal(withId(wall).i,3);
  assert.equal(withId(first[0]),undefined);
  $('undo').click();$('undo').click();assert.equal(yaml(),opened);

  // A design option starts as a copy of the design: the same objects, so the same ids. In the file the version is said once.
  assert.deepEqual(ids(keepDesign().plan),first);
  alternatives=[{label:'Option B',plan:structuredClone(all)}];
  const both=yaml();
  assert.equal(both.split('schema:').length,2);
  assert.equal(both.split('"id":"'+wall+'"').length,3);
  alternatives=[];
  assert.equal(yaml(),opened);
  // An option saved before there were ids: the door it has unchanged is the design's door, the wall it moved is not found, and gets an id of its own.
  const older=JSON.parse(JSON.stringify({...all,walls:plan.walls.map(w=>[...w]),doors:plan.doors.map(({id,...o})=>o),windows:plan.windows.map(({id,...o})=>o)}));
  older.walls[5]=[5000,2600,7850,2700];
  sameIds(older,all);
  assert.equal(JSON.stringify(ids(older)),JSON.stringify(first.map((id,i)=>i===5?undefined:id)));
  stampIds(older);
  assert.ok(/^wall-[a-z0-9]{6}$/.test(older.walls[5].id)&&!first.includes(older.walls[5].id));
  assert.equal(new Set(ids(older)).size,COUNT);

  // Furniture, partitions and rooms: a piece rebuilt in its place, a renamed and reshaped room, and a copy.
  const sofa=plan.items[0].id, room=plan.rooms[0].id, screen=plan.partitions[0].id;
  edit(()=>{const {id,...bare}=plan.items[0];plan.items[0]={...bare,face:'up'};plan.rooms[0]={...plan.rooms[0],name:'Lounge'};plan.partitions[0]=partitionWith(plan.partitions[0],[3200,3700],[4900,3700],[]);});
  assert.deepEqual([withId(sofa).i,withId(room).obj.name,withId(screen).obj.line.join()],[0,'Lounge','3200,3700,4900,3700']);
  assert.equal(movedObject('items',plan.items[0],100,0).id,sofa);
  assert.equal(turnedObject('partitions',plan.partitions[0],[4000,3000]).id,screen);
  assert.deepEqual(movedPlan(plan,100,50).items.map(o=>o.id),plan.items.map(o=>o.id));
  assert.deepEqual(scaledPlan(plan,1.1).rooms.map(o=>o.id),plan.rooms.map(o=>o.id));
  edit(()=>{plan.items.unshift(structuredClone(plan.items[0]));});
  assert.equal(withId(sofa).i,1);assert.notEqual(plan.items[0].id,sofa);
  $('undo').click();$('undo').click();assert.equal(yaml(),opened);
  assert.ok(!JSON.stringify(sceneObjects(true).items).includes(sofa));   // nothing that is drawn knows of them
  // An option from before: a room is known by its name, a piece by being the same, one that moved is not found.
  const past3=JSON.parse(JSON.stringify({...all,walls:plan.walls.map(w=>[...w]),items:plan.items.map(({id,...o},i)=>i?o:{...o,at:o.at.map(v=>v+50)}),rooms:plan.rooms.map(({id,...o})=>({...o,rects:o.rects?.slice(0,1)}))}));
  sameIds(past3,all);
  assert.equal(JSON.stringify(past3.rooms.map(o=>o.id)),JSON.stringify(plan.rooms.map(o=>o.id)));
  assert.equal(past3.items[0].id,undefined);assert.equal(past3.items[1].id,plan.items[1].id);

  // The file's way of writing a straight wall with an id, and back.
  const written=fileDoc(all), read=readIds(JSON.parse(JSON.stringify(written)));
  assert.deepEqual(written.walls[4],{at:[4900,150,5000,5850],id:wall});
  assert.ok(Array.isArray(plan.walls[4])&&Array.isArray(read.walls[4]));
  assert.deepEqual(ids(read),first);
  assert.equal(JSON.stringify(read.walls),JSON.stringify(plan.walls));   // the numbers; an id on a list is not in such text

  // A plan drawn anew has ids as soon as it has walls.
  applyImport({fresh:true,name:'Draft',width:6000,height:4000,walls:[[0,0,6000,150],[0,0,150,4000]],left:0,top:0});
  assert.ok(plan.walls.length>=2&&plan.walls.every(w=>/^wall-[a-z0-9]{6}$/.test(w.id)));
  assert.ok(!plan.walls.some(w=>first.includes(w.id)));
  return JSON.stringify({opened,ids:first,drawn:yaml(),light});
})()
