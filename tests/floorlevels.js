(()=>{
  // What a tour made in the editor says of a floor at several heights, beside what the build says. Then the tools that make one.
  const pick=()=>{const f=tourData().floors[0];return {uneven:f.floorLevels||null,wells:f.wells||null,treads:f.treads||null,floor:regionArea(f.floor),doors:f.doors.map(d=>d.base||0),lifts:f.items.map(i=>i.lift||0),partitions:f.partitions.map(p=>p.base||0),
    railings:(f.railings||[]).map(r=>r.base||0),laid:f.rooms.map(r=>(r.laid||[]).map(q=>q.h)),finishes:(f.wallFinishes||[]).map(w=>[...new Set(w.runs.map(r=>r[4]+' '+r[5]))].sort()),free:f.grid.runs.filter((_,i)=>i%2).reduce((a,b)=>a+b,0)};};
  syncCeilings();
  const made=pick(), first=structuredClone(all), entries=structEntries().map(o=>o.name), at=o=>structEntries().find(q=>q.id===o);
  // the level of the lounge, and steps that no longer fit it
  const low=at('st-level-0'), deeper=setStruct(low,{...low.value,level:-700}), help=levelHelp(-700);
  setStruct(low,{...low.value,level:-450});
  const refused=[setStruct(low,{...low.value,level:-4000}),structWrong,setStruct(low,{...low.value,at:[-900,600,3600,3400]}),structWrong];
  // steps turn to where the floor is higher
  const turned=stepsIn([600,1500,1200,2500],'right'), kept=stepsIn([3000,1500,3600,2500],'right'), none=stepsIn([1500,1500,2100,2500],'up');
  const m=mirrorOf(9000,0), other=mirroredPlan(plan,m), moved=movedPlan(plan,100,50);
  // everything taken out again: the floor is whole and level
  plan.levels=plan.level_steps=undefined;plan.rooms=plan.rooms.map(({level,...r})=>r);
  const level=pick();
  return JSON.stringify({made,entries,deeper,help,refused,turned,kept,none,mirrored:[other.levels,other.level_steps].map(q=>q.map(({id,...o})=>o)),moved:[moved.levels,moved.level_steps].map(q=>q.map(({id,...o})=>o)),level});
})()
