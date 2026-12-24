(()=>{
  // Where the editor puts each railing, beside what the build made. Then what its list, its 3D view and a tour made here get.
  const build=M.railings||[], own=railingData(), made=tourData().floors[0];
  syncCeilings();
  return JSON.stringify({own,build,names:railingEntries().map(o=>o.name),tour:made.railings?.length,tiles:made.rooms.map(r=>r.tile),
    lost:plan.rooms.flatMap((r,i)=>railingOf(r)&&!balconyRails(i).length?[r.name]:[]),notes:plan.rooms.map(ceilingNote),blocked:railObstacles().length});
})()
