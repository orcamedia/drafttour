(()=>{
  // A bed whose covers hang past its place: the editor gives it the same place and size as model.py does.
  const bed=tourData().floors[0].items.find(i=>i.model==='queen_bed'), o=records().find(o=>o.obj.model==='queen_bed');
  const old=tourData().floors[0].items.find(i=>i.model==='double_bed');
  assert.equal(old.past,undefined);
  const drawn=buildThings(THREE,{items:[bed],palette:{}},library);
  assert.ok(drawn.length&&drawn.every(q=>q.geo.attributes.position.array.every(Number.isFinite)));
  return JSON.stringify({x:bed.x,d:bed.d,w:bed.w,l:bed.l,turn:bed.turn,past:bed.past,box:[o.w,o.h],old:[old.w,old.l]});
})()
