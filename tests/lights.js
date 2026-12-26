(()=>{ // the lights of every floor as the editor places them, in each style, and what the panel does with them
  const styles=Object.keys(DATA.ceilingLights), lights={}, own=all.lighting;
  for(const style of styles){all.lighting={...own,ceiling:style};lights[style]=tourData().floors.map(f=>f.fittings);}
  all.lighting=own;
  const before=yaml(), choose=v=>{$('ceilingLights').value=v;$('ceilingLights').onchange();};
  $('browseLighting').onclick();
  assert.equal($('ceilingLights').value,ceilingStyle());
  choose('cove');
  assert.equal(all.lighting.ceiling,'cove');
  assert.deepEqual(plan.fittings,undefined);
  assert.equal(tourData().floors[0].fittings.length,lights.cove[0].length);
  $('preset-Sunset').onclick();
  assert.equal(all.lighting.ceiling,'cove');               // a preset for the sun leaves the lights alone
  $('ceilingBeam').value='medium';$('ceilingBeam').onchange();
  assert.equal(all.lighting.beam,'medium');
  $('preset-Noon').onclick();assert.equal(all.lighting.beam,'medium');
  choose('downlights');
  assert.ok(tourData().floors[0].fittings.filter(f=>f.type==='downlight').every(f=>f.beam==='medium'));
  $('undo').click();$('undo').click();$('ceilingBeam').value='even';$('ceilingBeam').onchange();
  assert.ok(!('beam' in all.lighting));
  $('undo').click();$('undo').click();
  $('undo').click();
  choose('downlights');
  assert.ok(!all.lighting||!('ceiling' in all.lighting));
  $('undo').click();assert.equal(all.lighting.ceiling,'cove');
  $('undo').click();assert.equal(yaml(),before);
  // a lamp that hangs in the room takes the place of the downlights beside it, straight away
  const spot=lights.downlights[0].find(f=>f.type==='downlight');
  if(spot){
    edit(()=>{(plan.items??=[]).push({type:'decor',model:'arc_chandelier',at:[...spot.at]});});
    assert.ok(!automaticLights('downlights').some(f=>f.at.join()===spot.at.join()));
    $('undo').click();
  }
  edit(()=>{for(const f of all.floors||[all]) f.fittings=[{type:'downlight',at:[1000,1000]}];});
  assert.ok($('ceilingLights').disabled&&!$('ceilingNote').hidden);
  $('undo').click();
  assert.ok(!$('ceilingLights').disabled&&$('ceilingNote').hidden);
  return JSON.stringify(lights);
})()
