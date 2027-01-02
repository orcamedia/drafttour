(()=>{
  // Where the editor works out that each finish runs, beside what the build worked out. Then what the cutaway and a tour made here get.
  const build=M.wallFinishes||[], tour=tourData().floors[0], own=wallFinishData(), found=wallFinishRuns();
  return JSON.stringify({own,build,notes:found.map(q=>q.note),areas:found.map(q=>Math.round(q.area*100)/100),
    cutaway:Math.max(...wallFinishData(1050).flatMap(f=>f.runs.map(r=>r[5]))),tour:tour.wallFinishes?.length,items:tour.items.map(i=>[i.x,i.d]),kept:(plan.items||[]).map(i=>i.at),names:wallFinishEntries().map(o=>o.name)});
})()
