(async()=>{
  const database=new Map(),urls=new Set(),original=yaml();
  const db={transaction(){
    const tx={objectStore:()=>({
      getAll:()=>({result:structuredClone([...database.values()])}),
      put:r=>{database.set(r.id,structuredClone(r));return {};},
      delete:id=>{database.delete(id);return {};}
    })};
    Promise.resolve().then(()=>tx.oncomplete());
    return tx;
  }};
  globalThis.indexedDB={open(){
    const request={result:db};
    Promise.resolve().then(()=>request.onsuccess());
    return request;
  }};
  globalThis.URL={createObjectURL:f=>{urls.add(f.name);return f.name;},revokeObjectURL:s=>urls.delete(s)};
  globalThis.Image=class{
    naturalWidth=2000;naturalHeight=1000;
    async decode(){if(this.src==='broken.jpg')throw Error();}
  };
  const grid=$('swatches');
  function element(){
    return {children:[],dataset:{},style:{},focus(){},setAttribute(){},
      append(...items){this.children.push(...items);},replaceChildren(){this.children=[];},
      get firstElementChild(){return this.children[0];},
      getContext(){return {createImageData(w,h){return {data:new Uint8ClampedArray(w*h*4)};},putImageData(){},translate(){},rotate(){},fillRect(){},drawImage(){},strokeRect(){},beginPath(){},moveTo(){},bezierCurveTo(){},stroke(){},lineTo(){},fill(){}};},
      toDataURL(){if(this.width===512)return 'data:image/png;base64,tiles';assert.equal(this.width,1024);assert.equal(this.height,512);return textures[textureIndex];}};
  }
  Object.assign(grid,element());
  document.createElement=element;
  $('sampleDialog').showModal=()=>{};$('sampleDialog').close=()=>{};
  const file=name=>({name,type:'image/png',size:100});
  let textureIndex=0;
  // the finishes from photos: a swatch each, and a plan carries only the photos that it shows
  assert.ok(Object.keys(DATA.photos).length===13&&Object.keys(DATA.photos).every(kind=>finishPresets[kind]));
  assert.deepEqual(presetFinish('herringbone'),{kind:'herringbone',color:DATA.photos.herringbone.color,scale:3.4,rotation:0});
  assert.deepEqual(photosOf(tourData().floors),{});
  const kept=structuredClone(plan.finishes), keptRoom=structuredClone(plan.rooms[0].floor);
  plan.finishes={...plan.finishes,wall:presetFinish('limewash')};plan.rooms[0].floor=presetFinish('terrazzo');
  plan.wall_finishes=[...(plan.wall_finishes||[]),{room:plan.rooms[0].name,kind:'walnut_veneer'}];
  assert.deepEqual(Object.keys(photosOf(tourData().floors)).sort(),['limewash','terrazzo','walnut_veneer']);
  assert.equal(tourData().floors[0].wallFinishes.at(-1).finish.rotation,90);
  assert.ok(offlineTour().includes('const PHOTOS={'));
  const tint=finishColour(new THREE.Color(),{kind:'terrazzo',color:'#ffffff'});
  assert.ok(Math.abs(tint.r-DATA.photos.terrazzo.gain)<1e-6);
  plan.wall_finishes.pop();if(!plan.wall_finishes.length) delete plan.wall_finishes;
  if(kept) plan.finishes=kept;else delete plan.finishes;
  if(keptRoom===undefined) delete plan.rooms[0].floor;else plan.rooms[0].floor=keptRoom;
  assert.ok(!offlineTour().includes('const PHOTOS='));
  // tiles in two colours: a tour gets the picture of those two, and the plan keeps the colours
  plan.finishes={...plan.finishes,floor:presetFinish('checkerboard')};
  assert.equal(plan.finishes.floor.second,DATA.tilings.checkerboard.second);
  const tiles='checkerboard '+plan.finishes.floor.color+' '+plan.finishes.floor.second;
  assert.equal(tourData().floors[0].finishes.floor.kind,tiles);assert.deepEqual(Object.keys(photosOf(tourData().floors)),[tiles]);
  assert.equal(sameFinish(plan.finishes.floor,{...plan.finishes.floor,second:'#123456'}),false);
  if(kept) plan.finishes=kept;else delete plan.finishes;
  materialsOpen=true;canvas.hidden=true;
  await loadMaterials();
  await uploadTextures([file('Oak.png')]);
  assert.equal(database.size,1);assert.equal(urls.size,0);
  assert.equal(plan.finishes.floor.image,textures[0]);
  assert.equal($('materialCollection').value,'saved');
  $('undo').click();assert.equal(yaml(),original);assert.equal(savedMaterials.size,1);
  $('redo').click();
  const one=yaml();
  textureIndex=1;
  await uploadTextures([file('Blue tile.png'),file('broken.jpg'),{...file('big.png'),size:17*1024*1024}]);
  assert.equal(database.size,2);assert.equal(urls.size,0);
  assert.ok($('libraryNotice').textContent.includes('2 skipped'));
  assert.equal(yaml(),one);
  await uploadTextures([file('Blue tile.png')]);
  assert.equal(database.size,2);
  $('undo').click();assert.equal(yaml(),one);
  savedMaterials.clear();storageReady=null;
  await loadMaterials();
  assert.equal(savedMaterials.size,2);
  $('materialSearch').value='blue';buildSwatches();assert.equal(grid.children.length,1);
  const card=grid.children[0].firstElementChild;
  card.ondragstart({dataTransfer:{setData(){}}});
  $('targetWalls').ondrop({preventDefault(){},stopPropagation(){}});
  assert.equal(plan.finishes.wall.image,textures[1]);
  $('undo').click();assert.equal(yaml(),one);
  assert.ok(!offlineTour().includes(textures[1]));
  const blue=[...database.values()].find(r=>r.name==='Blue tile');
  openMaterialDialog(blue.id);$('sampleName').value='Sea';await editSample(false);
  assert.equal(database.get(blue.id).name,'Sea');
  surface='floor';
  applyFinish('floor',{...plan.finishes.floor,rotation:90,scale:2,color:'#abcdef'});
  openMaterialDialog(null);$('sampleName').value='Tinted oak';await editSample(false);
  const oak=[...database.values()].find(r=>r.name==='Tinted oak');
  assert.equal(oak.s.rotation,90);assert.equal(oak.s.scale,2);
  openMaterialDialog(oak.id);await editSample(true);assert.ok(database.has(oak.id));
  await editSample(true);assert.ok(!database.has(oak.id));assert.equal(plan.finishes.floor.rotation,90);
  selectCollection('project');assert.equal(grid.children.length,1);
  const map=new THREE.Texture({width:1024,height:512});
  finishRepeat(map,2);assert.equal(map.repeat.x,.5);assert.equal(map.repeat.y,1);
  assert.ok(offlineTour().includes(textures[0]));assert.ok(!yaml().includes(textures[1]));
  storageReady=null;materialStore=null;globalThis.indexedDB=undefined;
  await loadMaterials();assert.ok($('storageInfo').textContent.includes('unavailable'));
  await storeMaterial({id:'temporary',name:'Temporary',s:presetFinish('tile')});
  assert.ok(savedMaterials.has('temporary'));assert.ok(!database.has('temporary'));
  return yaml();
})()
