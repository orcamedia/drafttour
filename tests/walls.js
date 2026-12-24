(()=>{
  // The finishes on a room's walls follow its new name, and go with a room that goes.
  const i=plan.rooms.findIndex(r=>r.name==='Bedroom'), wrong=renameRoom(i,'Suite'), renamed=planYaml();
  plan.rooms.splice(i,1);
  all.tour=all.tour.filter(t=>t!=='Suite');
  return JSON.stringify({wrong,renamed,gone:planYaml()});
})()
