(()=>{
  const T=THREE;
  canvas.hidden=true;
  all.environment={preset:'hills'};
  $('interiorPreset').click();
  const world=makeModel(true), data=world.userData;
  assert.equal(data.windows.length,3);
  assert.ok(data.windows[0].normal.z>.99&&data.windows[2].normal.x<-.99);
  const fabrics=world.children.filter(m=>m.material?.sheen);
  assert.ok(fabrics.some(m=>m.material.transparent&&m.material.opacity===.55));
  assert.ok(fabrics.some(m=>!m.material.transparent));
  for(const m of fabrics){
    assert.equal(m.geometry.attributes.uv.count,m.geometry.attributes.position.count);
    assert.ok(m.material.normalMap.isDataTexture);
  }
  const classic=windowCasing(T,data.windows,'classic',2.7);
  const simple=windowCasing(T,data.windows,'simple',2.7);
  assert.ok(classic.geometry.attributes.position.count>simple.geometry.attributes.position.count);
  assert.equal(windowCasing(T,[],'classic',3),null);
  const lamps=world.children.filter(o=>o.isPointLight);
  assert.equal(lamps.length,3);
  assert.ok(lamps.some(l=>l.intensity>0));
  const night=previewLighting({},true);
  data.bounce(.6,data.windows,data.tints,null,night,[]);
  assert.ok(lamps.every(l=>l.intensity===0));
  data.bounce(.6,data.windows,data.tints,null,night,[{p:[1,2,3],c:[1,.8,.5],e:20}],3);
  assert.ok(lamps[0].intensity>0&&lamps[0].position.y===3.32);
  dropScene(world);
  $('interiorReset').click();
  assert.deepEqual(all.environment,{preset:'hills'});
  $('undo').click();
  assert.equal(all.environment.bounce,.55);
  $('interior-textile').value='velvet';
  $('interior-textile').onchange();
  assert.ok(textileFinish(T,'velvet')('fabric','#888888').sheen>.8);
  assert.ok(offlineTour().includes('function floorBounce('));
  return yaml();
})()
