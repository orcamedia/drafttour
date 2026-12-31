(()=>{
  // The curved ceilings of examples/curved-ceilings.yaml as Studio works them out, and its settings. See test_ceilingcurves.py
  const opened=yaml(), out={}, forget=()=>{ceilingText.delete(M);plan.rooms[0]={...plan.rooms[0]};};
  M.tops=undefined;M.rises=undefined;                      // not what the build made
  ceilingText.set(M,'anew');syncCeilings();
  out.tops=M.tops.map(({polys,plane,bend})=>({area:regionArea(polys),plane,bend:bend||null}));
  out.rises=M.rises;
  out.heights=[[1150,3000],[2100,3000],[4000,5000],[10000,2050],[10000,300],[8000,5000],[9900,5400],[11700,4100]].map(p=>ceilingOver(p));
  out.low=lowPlaces().length;
  out.lamps=hangFittings().map(f=>f.top??M.ceil);
  // Each form over the same room, for the comparison with Python
  out.forms=FORMS.map(o=>curves(o,[0,0,4000,3000]));
  function curves(o,over){return vaultMade(o,over).map(({ring,plane,bend})=>[ring,plane,bend||null]);}
  out.wrong=WRONG.map(o=>setCeiling(2,o));
  assert.equal(yaml(),opened);
  out.fields=plan.rooms.map(r=>[...ceilingFields(r).matchAll(/id="(c-[a-z]+)"/g)].map(q=>q[1]));
  out.notes=plan.rooms.map(ceilingNote);
  out.starts=Object.keys(VAULTS).map(k=>vaultStart(k,plan.rooms[2],2400,3900));
  // A mirrored, moved and larger plan keeps its curves
  out.mirrored=mirroredPlan(plan,mirrorOf(12000,0)).rooms.map(r=>r.ceiling);
  edit(()=>{assert.equal(setCeiling(0,{low:2500,high:2900,curve:'coved'}),'');});
  syncCeilings();out.changed=[ceilingOver([4000,3000]),ceilingOver([210,3000])<2600];
  $('undo').click();assert.equal(yaml(),opened);
  out.saved=opened;
  return JSON.stringify(out);
})()
