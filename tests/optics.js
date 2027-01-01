(()=>{
  const T=THREE;
  canvas.hidden=true;
  all.environment={preset:'hills'};
  $('filmPreset').click();
  const s=all.environment;
  assert.equal(s.preset,'hills');
  assert.equal(tourData().environment.tone,'agx');
  assert.equal(walkTone(T,s),T.AgXToneMapping);
  assert.ok(Number.isFinite(walkTone(T,{tone:'neutral'})));
  assert.equal(walkLens({},2,64),64);
  assert.equal(walkLens(s,2,64),55);
  assert.equal(walkLens(s,.6,78),69);
  const light=previewLighting({},false);
  const measure=windowMeter([{at:[-1000,0,1000,100],z0:300,z1:2200}]);
  assert.ok(measure(0,1500,0,0,light)<measure(0,1500,Math.PI,0,light));
  assert.ok(measure(0,1500,0,0,{...light,night:true})>measure(0,1500,0,0,light));
  assert.ok(eyeAdapt(1,2,.1)>1&&eyeAdapt(1,2,.1)<2);
  const created=makeModel(true);
  assert.ok(created.userData.probe&&created.userData.meter);
  const clear=created.children.filter(m=>m.material?.userData.pane);
  assert.ok(clear.length&&clear.every(m=>!m.castShadow&&m.geometry.attributes.normal&&!m.material.transmission));
  dropScene(created);
  assert.equal(walkGlass(T,{},()=>42),42);
  const classic=walkGlass(T,{reflections:true},()=>null);
  assert.ok(classic.transparent&&classic.transmission===0);
  const plain=walkGlass(T,{glass:'clear'},()=>null,{isWebGLRenderer:true});          // clear glass lays its reflections over the picture, so that nothing is drawn twice
  assert.ok(plain.transmission===0&&plain.transparent&&plain.color.getHex()===0&&plain.side===T.FrontSide&&plain.blending===T.CustomBlending);
  const smoke=walkGlass(T,{glass:'smoke',ior:1.62,thickness:18},()=>null);
  assert.equal(smoke.ior,1.62);
  assert.equal(smoke.thickness,.018);
  assert.ok(walkGlass(T,{glass:'frosted'},()=>null).roughness>smoke.roughness);
  const copies=[];                                              // one copy for every capture: a renderer may still hold on to it
  const ours=Object.create(T,{PMREMGenerator:{value:class{fromCubemap(cube,again){assert.ok(cube.isCubeTexture);if(again)return again;const copy={texture:new T.Texture(),gone:false,dispose(){this.gone=true;}};copies.push(copy);return copy;}dispose(){}}}});
  for(const coordinateSystem of [T.WebGLCoordinateSystem,T.WebGPUCoordinateSystem]){
    const world=new T.Scene(),position=new T.Vector3(0,1.6,0);
    const pane=new T.Mesh(new T.BoxGeometry(),walkGlass(T,{...s,glass:'smoke'},()=>null));
    const shiny=new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.18}));
    const matte=new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.8}));
    const water=new T.Mesh(new T.BoxGeometry(),waterShine(T,{ripples:new T.Texture()},1,{isWebGLRenderer:true}));
    assert.equal(water.material.blending,T.CustomBlending);        // light laid over a finished picture must not turn it white
    assert.equal(waterShine(T,{ripples:new T.Texture()},1,{}).blending,T.AdditiveBlending);
    const mirrored=water.material.envMap=new T.Texture();
    world.add(shiny,pane,matte,water);
    let target=null,face=0,shown=null;
    const calls=[];
    const rend={coordinateSystem,getRenderTarget:()=>target,getActiveCubeFace:()=>face,
      setRenderTarget:(a,b)=>{target=a;face=b;},
      render:(scene,camera)=>{
        calls.push(face);
        assert.ok(camera.isPerspectiveCamera&&target.texture.isCubeTexture);
        assert.ok(!pane.visible);
        assert.equal(shiny.material.envMap,shown);                // nothing changes until the new picture is there
      }};
    const camera=new T.PerspectiveCamera(65,1,.05,30);
    camera.coordinateSystem=coordinateSystem;
    camera.updateProjectionMatrix();
    camera.position.set(0,1,2);
    camera.updateMatrixWorld();
    const mirrorRenderer={...rend,isWebGLRenderer:coordinateSystem===T.WebGLCoordinateSystem,
      render:(_,eye)=>{assert.ok(target&&eye.matrixWorld.elements[14]<0);}};
    const mirrors=setupMirrors({T,rend:mirrorRenderer,scene:world,cam:camera});
    mirrors.add(world,{m:new T.Matrix4().toArray(),x:0,y0:.5,y1:1.5,z:0,r:.45});
    mirrors.draw(true,false);
    assert.equal(mirrors.count(),1);
    assert.equal(target,null);
    camera.position.z=-1;
    camera.updateMatrixWorld();
    mirrors.draw(true,true);
    assert.equal(mirrors.count(),0);
    mirrors.dispose();
    const sky=new T.Texture();
    pane.material.userData.scenery={map:sky,angle:1,strength:.6,own:1};
    showScenery(pane.material);
    const probe=walkProbe(ours,rend,world,s),made=copies.length;
    for(let i=0;i<6;i++)assert.equal(probe.draw(position,'room'),i<5);
    assert.deepEqual(calls,[0,1,2,3,4,5]);
    assert.equal(target,null);
    assert.ok(pane.visible&&pane.material.envMap===copies.at(-1).texture);
    assert.equal(shiny.material.envMap,pane.material.envMap);
    assert.equal(pane.material.envMapRotation.y,0);
    assert.equal(pane.material.envMapIntensity,1);
    assert.equal(matte.material.envMap,null);
    assert.equal(probe.draw(position,'room'),false);
    assert.equal(calls.length,6);
    showScenery(pane.material);                                 // the scenery waits while the room is shown
    assert.equal(pane.material.envMap,copies.at(-1).texture);
    shown=copies.at(-1).texture;
    for(let i=0;i<6;i++)probe.draw(position,'night');
    assert.ok(copies.length===made+1&&!copies.at(-1).gone);
    assert.equal(shiny.material.envMap,copies.at(-1).texture);
    assert.equal(probe.draw(position,'other'),true);
    probe.draw(position,'other',true);                          // a slow device: simpler glass, the same picture
    assert.equal(pane.material.envMap,copies.at(-1).texture);
    assert.equal(pane.material.transmission,0);
    probe.draw(null,'');
    shown=null;
    assert.ok(!copies.at(-1).gone);
    assert.equal(water.material.envMap,mirrored);                 // it has a picture of its own
    assert.equal(pane.material.envMap,sky);
    assert.equal(pane.material.envMapRotation.y,1);
    assert.equal(pane.material.envMapIntensity,.6);
    assert.equal(shiny.material.envMap,null);
    assert.equal(probe.draw(position,'other'),true);
    assert.equal(pane.material.transmission,1);
    const warn=console.warn;
    try{
      console.warn=()=>{};
      rend.render=()=>{throw Error('device unavailable');};
      assert.equal(probe.draw(position,'other'),false);
      assert.ok(target===null&&pane.visible&&pane.material.envMap===sky&&copies.at(-1).gone);
    }finally{console.warn=warn;}
  }
  $('filmReset').click();
  assert.deepEqual(all.environment,{preset:'hills'});
  $('undo').click();
  assert.equal(all.environment.reflections,true);
  $('envReset').click();
  assert.equal(all.environment.glass,'clear');
  assert.ok(!all.environment.preset);
  assert.ok(offlineTour().includes('function walkProbe('));
  return yaml();
})()
