(()=>{
  // Where the editor works out that each finish runs, beside what the build worked out. Then what the cutaway and a tour made here get.
  const build=M.wallFinishes||[], own=wallFinishData(), found=wallFinishRuns();
  return JSON.stringify({own,build,notes:found.map(q=>q.note),areas:found.map(q=>Math.round(q.area*100)/100),
    cutaway:Math.max(...wallFinishData(1050).flatMap(f=>f.runs.map(r=>r[5]))),tour:tourData().floors[0].wallFinishes?.length,names:wallFinishEntries().map(o=>o.name)});
})()
