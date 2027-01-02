// Exercise the packaged editor with a minimal DOM and browser file APIs.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
const nodes={},events={};
function node(id){
  return nodes[id]??={style:{},dataset:{},children:[],parts:{},querySelector(q){return this.parts[q]??={};},focus(){},shown:{},toggleAttribute(k,on){this.shown[k]=on;},setPointerCapture(){},append(item){this.children.push(item);item.parentElement=this;},
    getBoundingClientRect(){return {left:0,top:0,right:800,bottom:600,width:800,height:600};},classList:{toggle(){},contains:()=>false},
    insertAdjacentHTML(_,s){this.innerHTML+=s;},
    showModal(){this.open=true;},close(){this.open=false;this.onclose?.();},
    getScreenCTM(){return {a:.1,inverse(){return {a:10};}};},setAttribute(){},replaceChildren(){},click(){this.onclick();},checkValidity:()=>true,
    get valueAsNumber(){return Number(this.value);}};
}
node('catalogShelves').children=['All','Originals','Favourites','Recent'].map(textContent=>({textContent,setAttribute(){}}));
const pixels=fs.readFileSync(process.argv[4].replace('.png','.rgba'));
const canvas={getContext:()=>({fillRect(){},drawImage(){},getImageData:()=>({data:pixels})})};
const context=vm.createContext({AbortController,
  localStorage:{getItem(k){return this[k]??null;},setItem(k,v){this[k]=v;}},
  IntersectionObserver:class{
    constructor(callback){this.callback=callback;this.targets=new Set();}
    observe(card){this.targets.add(card);}
    unobserve(card){this.targets.delete(card);}
  },
  sample:new Uint8Array(fs.readFileSync(process.env.SAMPLE_MODEL)),
  pixels,DOMPoint:class{constructor(x,y){this.x=x;this.y=y;}matrixTransform(m){return {x:this.x*m.a,y:this.y*m.a};}},
  atob,btoa,TextDecoder,setTimeout,clearTimeout,navigator:{},URL:{createObjectURL:()=> 'blob:test',revokeObjectURL(){}},
  structuredClone,console,assert,events,document:{getElementById:node,createElement:tag=>tag==='button'||tag==='div'?node(Symbol()):canvas},Option:class{},
  window:{addEventListener(k,fn){events[k]=fn;}},
  text:fs.readFileSync(process.argv[3],'utf8'),
  image:'data:image/png;base64,'+fs.readFileSync(process.argv[4],'base64'),
  Image:class{naturalWidth=800;naturalHeight=600;async decode(){}},
  Blob,FileReader:class{readAsDataURL(){this.result=context.image;this.onload();}},
});
for(const [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script,context);
vm.runInContext(`(async()=>{
  const originalDraft=yaml();
  // Use real Three.js texture transforms and geometry with a tiny canvas stub.
  const mockCanvas=document.createElement('canvas'),oldContext=mockCanvas.getContext;
  mockCanvas.getContext=()=>({fillRect(){},strokeRect(){},drawImage(){},beginPath(){},moveTo(){},bezierCurveTo(){},stroke(){},lineTo(){},fill(){},
    createImageData(w,h){return {data:new Uint8ClampedArray(4*w*h)};},putImageData(){}});
  mockCanvas.toDataURL=()=>'data:image/png;base64,tiles';
  buildSwatches();
  assert.equal($('swatches').children.length,41);
  scene=new THREE.Scene();
  const testPlane=new THREE.Mesh(new THREE.PlaneGeometry(30,30).rotateX(-Math.PI/2),new THREE.MeshStandardMaterial());
  testPlane.material.userData.surface='floor';
  scene.add(testPlane);
  canvas.hidden=false;
  assert.equal(surfaceAt({clientX:400,clientY:300}).surface,'floor');
  canvas.hidden=true;
  scene=null;
  $('swatches').children.find(card=>card.dataset.kind==='tile').ondragstart({dataTransfer:{setData(){}}});
  $('targetFloor').ondrop({preventDefault(){},stopPropagation(){}});
  const slider=$('finishRotation');
  for(const degrees of [30,90]){
    slider.value=degrees;slider.oninput({target:slider});
  }
  slider.onchange();
  $('undo').click();
  assert.equal(plan.finishes.floor.rotation,0);
  $('redo').click();
  assert.equal(plan.finishes.floor.rotation,90);
  applyFinish('floor',{...plan.finishes.floor,scale:2});
  applyFinish('wall',presetFinish('paint'));
  applyFinish('ceil',presetFinish('concrete'));
  const finished=makeModel(true);
  for(const key of ['floor','wall','ceil']){
    const mesh=finished.children.find(o=>o.material?.userData.surface===key);
    assert.ok(mesh);
    if(key!=='wall') assert.equal(mesh.geometry.attributes.uv.count,mesh.geometry.attributes.position.count);
    if(key==='floor'){
      assert.equal(mesh.material.map.repeat.x,.5);
      assert.equal(mesh.material.map.rotation,Math.PI/2);
    }
  }
  mockCanvas.getContext=oldContext;
  const withFinishes=tourData().floors;
  assert.equal(withFinishes[0].finishes.floor.kind,'tile');
  assert.equal(withFinishes[1].finishes.floor,undefined);
  assert.ok(offlineTour().includes('"rotation":90'));
  applyFinish('floor',undefined);
  assert.equal(tourData().floors[0].finishes.floor,undefined);
  for(let i=0;i<6;i++) $('undo').click();
  assert.equal(yaml(),originalDraft);

  // Editing the packaged house must preserve its existing U-shaped stair.
  $('browseLevels').click();
  $('saveStair').click();
  assert.match($('floorNote').textContent,/Connected/);
  $('undo').click();
  $('closeLevels').click();
  assert.equal(yaml(),originalDraft);
  assert.throws(()=>parseDrawing('not a drawing'));
  assert.throws(()=>parseDrawing('AutoCAD Binary DXF\\0'));
  const file={name:'Demo.dxf',size:text.length,text:async()=>text};
  const drop=files=>events.drop({preventDefault(){},dataTransfer:{files}});
  await drop([{name:'invalid.dwg',size:7}]);
  assert.ok($('importError').textContent.includes('DXF'));
  assert.equal(yaml(),originalDraft);
  await drop([file]);
  assert.equal(pendingFile.dxf.unit,4);
  assert.equal($('cadLayer').value,'A-WALL');
  $('thickness').value=150;
  previewImport();
  assert.equal($('importNow').disabled,false);
  const spec=importSpec();
  assert.equal(spec.width,8000);assert.equal(spec.height,6000);
  assert.ok(spec.walls.length>4);
  $('importNow').click();
  assert.equal(all.name,'Demo');
  assert.equal(makeModel().isScene,true);
  assert.equal(makeModel(true).isScene,true);
  const cadDraft=yaml();
  $('undo').click();assert.equal(yaml(),originalDraft);
  $('redo').click();assert.equal(yaml(),cadDraft);
  $('undo').click();
  const k=imageScale(800,600,[[50,50],[350,450]],5000);
  assert.equal(k,10);
  assert.throws(()=>imageScale(800,600,[[1,1],[1,1]],1000));
  const raster={name:'Traced',width:8000,height:6000,left:0,top:0,walls:[],
    reference:{image,mm_per_px:k,origin_px:[0,0]}};
  $('opacity').value=50;
  const beforeLevels=past.length;
  applyImport({...raster,fresh:true});
  $('browseLevels').click();
  $('addLevel').click();
  assert.equal(floor,1);
  assert.equal(M.y,3000);
  assert.equal(plan.reference,undefined);
  $('levelName').value='Gallery';
  $('saveLevel').click();
  const goLevel=i=>$('floor').onchange({target:{value:i}});
  goLevel(0);
  $('levelHeight').value=2500;
  $('saveLevel').click();
  assert.equal(models[1].y,3000);
  $('levelHeight').value=3200;
  $('saveLevel').click();
  assert.equal(models[1].y,3200);
  centreStair({x:500,y:500});
  $('saveStair').click();
  assert.equal(M.stairs.length,0);
  centreStair({x:2500,y:3000});
  $('saveStair').click();
  assert.equal(M.stairs.length,1,$('floorNote').textContent);
  assert.equal(models[1].floor[0].length,2);
  assert.equal(models[1].slab.drop,500);
  assert.ok(makeModel(true).isScene);
  for(const shape of ['l','u']){
    $('stairShape').value=shape;
    $('stairW').value=shape==='l'?3500:2100;
    $('stairD').value=3200;
    $('saveStair').click();
    assert.equal(M.stairs[0].hole.length,shape==='l'?6:4);
    assert.equal(M.stairs[0].flights.length,2);
    assert.ok(makeModel(true).isScene);
  }
  const levels=yaml(),multi=tourData();
  assert.equal(multi.floors[1].title,'Gallery');
  assert.equal(multi.floors[1].voids.length,1);
  assert.equal(multi.tour.length,2);
  assert.ok(offlineTour().includes('Gallery'));
  $('deleteStair').click();
  assert.equal(models[1].floor[0].length,1);
  $('undo').click();assert.equal(yaml(),levels);
  $('closeLevels').click();
  syncFloor();
  setView(M.stairs[0].foot);
  crossLevel();assert.equal(floor,1);
  assert.ok(makeModel(true).isScene);
  crossLevel();assert.equal(floor,0);
  goLevel(1);
  $('copyLevel').click();
  assert.equal(floor,2);
  assert.notEqual(plan.rooms[0].name,all.floors[1].rooms[0].name);
  goLevel(1);
  const stacked=all.floors[0].stairs[0];
  validateLanding(staircase(stacked,levelRise(1)),0);
  goLevel(2);
  removeLevel();removeLevel();
  assert.equal(models.length,1);
  assert.equal(M.stairs.length,0);
  while(past.length>beforeLevels) $('undo').click();
  assert.equal(yaml(),originalDraft);
  const png={name:'Traced.png',size:100,slice:()=>new Blob([new Uint8Array([137,80])])};
  await drop([png]);
  assert.ok(pendingFile.image);
  calibration=[[50,50],[350,450]];
  $('known').value=5000;previewImport();
  assert.equal($('importNow').disabled,false);
  $('importNow').click();
  assert.equal(plan.reference.mm_per_px,k);
  syncFloor();
  assert.equal(view.x,4000);assert.equal(view.y,3000);
  $('pen').value=150;$('snap').value=50;
  tracePoint({x:500,y:500});tracePoint({x:500,y:3500});
  assert.equal(JSON.stringify(plan.walls), '[[425,500,575,3500]]');
  draw();assert.ok(drawing.innerHTML.includes('blob:test'));
  const tracing=yaml();
  $('undo').click();$('undo').click();assert.equal(yaml(),originalDraft);
  $('floor').onchange({target:{value:1}});
  applyImport({...raster,fresh:false});
  const upstairs=yaml();
  $('undo').click();assert.equal(yaml(),originalDraft);
  assert.ok(!plan.reference);
  const simple=parseDrawing('0\\nSECTION\\n2\\nENTITIES\\n0\\nLINE\\n8\\nWall\\n10\\n0\\n20\\n0\\n11\\n3\\n21\\n4\\n0\\nENDSEC\\n0\\nEOF');
  const angled=drawingWalls(simple,'Wall',1000,120,false);
  assert.equal(JSON.stringify(angled.walls[0].path),'[[0,4000],[3000,0]]');
  await drop([png]);
  $('known').value=8000;$('ink').value=155;
  $('detect').click();
  assert.equal($('importError').textContent,'');
  assert.equal(pendingFile.matches.length,1);
  assert.ok($('paper').innerHTML.includes('data-match="0:1"'));
  const toggle=match=>$('paper').onclick({target:{dataset:{match}}});
  toggle('0:0');assert.equal(importSpec().doors.length,0);
  toggle('0');assert.equal(importSpec().windows.length,0);
  toggle('0');toggle('0:0');
  assert.equal(yaml(),originalDraft);
  $('importNow').click();
  assert.equal(JSON.stringify(plan.walls),'[[400,2000,7600,2150]]');
  assert.equal(JSON.stringify(plan.doors[0].at),'[2000,2000,2900,2150]');
  assert.equal(plan.doors[0].swing,'down');assert.equal(plan.doors[0].hinge,'left');
  assert.equal(JSON.stringify(plan.windows[0].at),'[4700,2000,5900,2150]');
  assert.ok(makeModel(true).isScene);
  const detected=yaml();
  // Only the final GPU draw is stubbed. Use real geometry, lighting and camera setup.
  let previews=0;
  catalogRenderer={setSize(){},render(){previews++;},domElement:{toDataURL:()=>image}};
  const openShelf=label=>$('catalogShelves').children.find(b=>b.textContent===label).onclick();
  $('catalogSearch').value='';
  $('browseFurniture').click();
  const cards=$('catalogList').children.map(t=>t.children[0]);
  assert.equal(cards.length,Object.keys(library).length);
  for(const card of cards){
    const model=library[card.dataset.model];
    assert.ok(shapes[furnitureTypes[card.dataset.model]]);
    const parts=modelParts(THREE,model);
    assert.equal(parts.reduce((n,p)=>n+p.geo.index.count/3,0),model.triangles);
  }
  openShelf('Originals');
  assert.equal($('catalogCount').textContent,'368 models');
  for(const term of ['wall sconce','vanity light','flush ceiling','chandelier']){
    $('catalogSearch').value=term;$('catalogSearch').oninput();
    assert.equal($('catalogCount').textContent,'8 models',term);
  }
  $('catalogSearch').value='lounger tropical';$('catalogSearch').oninput();
  assert.equal($('catalogCount').textContent,'1 model');
  const [lounger,star]=$('catalogList').children.find(t=>!t.hidden).children;
  assert.equal(previews,0);
  assert.equal(catalogObserver.targets.size,cards.length);
  let thumbnail;
  lounger.querySelector('.pieceArt').replaceChildren=img=>{thumbnail=img.src;};
  catalogObserver.callback([{target:lounger,isIntersecting:true}]);
  assert.equal(previews,1);
  await new Promise(done=>setTimeout(done)); // the picture arrives a moment after it is drawn
  assert.equal(thumbnail,image);
  assert.ok(!catalogObserver.targets.has(lounger));
  star.click();openShelf('Favourites');
  assert.equal(readShelf('stars').join(),'atoll_sun_lounger');
  assert.equal(lounger.dataset.model,'atoll_sun_lounger');
  assert.equal($('catalogCount').textContent,'1 model');
  star.click();assert.ok(!$('catalogEmpty').hidden);
  $('catalogReset').click();
  $('catalogSearch').value='arm';$('catalogSearch').oninput();
  assert.equal($('catalogList').children.filter(t=>!t.hidden).map(t=>t.children[0]).map(c=>c.dataset.model).join(),'armchair,classic_armchair');
  const chair=cards.find(c=>c.dataset.model==='armchair');
  const start={button:0,pointerId:3,isPrimary:true,clientX:900,clientY:400};
  const end={...start,clientX:304,clientY:399};
  mockCanvas.toDataURL=()=>image;
  const textured=await readFurniture([{name:'sample.glb',size:sample.length,arrayBuffer:async()=>sample.buffer}]);
  assert.equal(textured.triangles,library.armchair.triangles);
  assert.ok(textured.prims.some(p=>p.map===image));
  const coords=new Float32Array([0,0,0,1,0,0,0,1,0,0,0,.5]);
  const bin=new Uint8Array(60);
  bin.set(new Uint8Array(coords.buffer));
  bin.set([0,2,1,0,1,3,0,3,2,1,2,3],48);
  const doc={asset:{version:'2.0'},scenes:[{nodes:[0]}],nodes:[{mesh:0,translation:[3,2,1],scale:[-.5,1,1]}],
    meshes:[{primitives:[{attributes:{POSITION:0},indices:1}]}],buffers:[{uri:'mesh.bin',byteLength:60}],
    bufferViews:[{buffer:0,byteLength:48},{buffer:0,byteOffset:48,byteLength:12}],
    accessors:[{bufferView:0,type:'VEC3',count:4,componentType:5126},{bufferView:1,type:'SCALAR',count:12,componentType:5121}]};
  const meshFile=(name,data)=>({name,size:data.length,arrayBuffer:async()=>data.buffer});
  const jsonFile=()=>meshFile('Wedge.gltf',Uint8Array.from(JSON.stringify(doc),c=>c.charCodeAt(0)));
  await assert.rejects(readFurniture([jsonFile()]),/mesh.bin/);
  openShelf('Originals');$('catalogStyle').value='Japandi';
  await events.drop({preventDefault(){},dataTransfer:{files:[jsonFile(),meshFile('mesh.bin',bin)]}});
  assert.equal($('catalogCount').textContent,'1 model');
  assert.equal(JSON.stringify(library.custom_wedge.size),'[500,1000,500]');
  assert.equal(yaml(),detected);
  doc.buffers[0].uri='https://example.org/file';
  await assert.rejects(readFurniture([jsonFile()]),/local companion/);
  doc.buffers[0].uri='data:application/octet-stream;base64,'+modelBase64(bin);
  assert.equal((await readFurniture([jsonFile()])).triangles,4);
  delete doc.buffers[0].uri;
  const json=JSON.stringify(doc),len=Math.ceil(json.length/4)*4,glb=new Uint8Array(28+len+60);
  new Uint32Array(glb.buffer,0,5).set([0x46546c67,2,glb.length,len,0x4e4f534a]);
  glb.set(Uint8Array.from(json.padEnd(len),c=>c.charCodeAt(0)),20);
  new Uint32Array(glb.buffer,20+len,2).set([60,0x004e4942]);
  glb.set(bin,28+len);
  await $('modelFiles').onchange({target:{files:[meshFile('Wedge.GLB',glb)]}});
  doc.buffers[0].uri='mesh.bin';
  doc.nodes[0].children=[0];
  await assert.rejects(readFurniture([jsonFile(),meshFile('mesh.bin',bin)]));
  const customCard=$('catalogList').children.map(t=>t.children[0]).find(c=>c.dataset.model==='custom_wedge_2');
  customCard.onpointerdown(start);
  customCard.onpointermove(end);
  customCard.onpointerup(end);
  assert.equal(current().obj.model,'custom_wedge_2');
  $('configureModel').click();
  $('modelWidth').value=380;$('modelHeight').value=600;
  $('modelForm').onsubmit({preventDefault(){}});
  assert.equal(current().w,380,$('modelError').textContent);
  assert.equal(current().obj.height,600);
  assert.equal(library.custom_wedge_2.size[0],500);
  $('undo').click();
  const custom=yaml();
  assert.ok(custom.includes('custom_models:'));
  assert.ok(!custom.includes('"custom_wedge"'));
  assert.ok(offlineTour().includes('custom_wedge_2'));
  assert.ok(makeModel(true).isScene);
  $('undo').click();assert.equal(yaml(),detected);
  $('browseFurniture').click();
  chair.onpointerdown(start);
  assert.ok(!piecePosition(-300,1000).clear);
  assert.ok(!piecePosition(2500,2050).clear,'cannot put a chair inside the door');
  assert.ok(!piecePosition(3500,2000).clear,'wall crosses footprint');
  chair.onpointermove(end);
  assert.equal($('pieceGhost').shown.hidden,false);
  assert.equal(yaml(),detected,'preview is non-destructive');
  $('turnPiece').click();
  chair.onpointerup(end);
  assert.equal(current().obj.model,'armchair');
  assert.equal(recentPieces.join(),'armchair,custom_wedge_2');
  assert.equal(readShelf('recent').join(),'armchair');
  assert.equal(current().obj.face,'right');
  assert.equal(current().w,987);
  assert.equal(JSON.stringify(current().obj.at),'[3050,4000]');
  assert.ok(!libraryOpen);
  applyFinish('wall',presetFinish('wood'));
  const decorated=yaml();
  $('undo').click();
  const furnished=yaml();
  assert.equal(tourData().floors[0].items[0].model,'armchair');
  assert.ok(makeModel(true).isScene);
  const standalone=offlineTour();
  assert.ok(standalone.includes('armchair')&&!standalone.includes('stone_coffee_table'));
  $('browseFurniture').click();
  chair.onpointerdown(start);chair.onpointerup(start);
  assert.ok(!piecePosition(3050,4000).clear,'existing chair occupies floor space');
  $('cancelPiece').click();assert.equal(yaml(),furnished);
  $('closeCatalog').click();
  $('rotate').click();assert.equal(current().w,820);
  $('undo').click();assert.equal(yaml(),furnished);
  $('undo').click();assert.equal(yaml(),detected);
  $('redo').click();assert.equal(yaml(),furnished);
  $('remove').click();assert.equal(plan.items.length,0);
  $('undo').click();$('undo').click();assert.equal(yaml(),detected);
  $('browseFurniture').click();
  chair.onpointerdown(start);chair.onpointerup(start);
  drawing.style.display='none';canvas.hidden=false;
  const middleTarget=pieceTarget({clientX:400,clientY:300});
  assert.equal(JSON.stringify(middleTarget.at),JSON.stringify([cx,cy]));
  assert.ok(middleTarget.volume);
  scene=makeModel();
  const realPaint=paint;
  paint=()=>{};
  const originalCount=scene.children.length;
  previewPiece({clientX:400,clientY:300});
  assert.equal(scene.children.length,originalCount+1);
  assert.equal(piece.ghost.children.length,library.armchair.prims.length);
  turnPiece();assert.equal(piece.ghost.rotation.y,Math.PI/2);
  previewMesh(null);
  assert.equal(scene.children.length,originalCount);
  walking=true;view={x:4000,y:4500,yaw:0,pitch:-Math.PI/4};
  const walkTarget=pieceTarget({clientX:400,clientY:300});
  assert.equal(JSON.stringify(walkTarget.at),'[4000,2900]');
  walking=false;view=null;scene=null;paint=realPaint;
  drawing.style.display='';canvas.hidden=true;
  drawing.onpointerdown({...end,clientX:550});
  assert.equal(current().obj.model,'armchair');
  $('undo').click();assert.equal(yaml(),detected);

  await $('generateTour').onclick();
  assert.equal($('tourReady').hidden,false,$('tourStatus').textContent);
  const generatedResult=tourResult;
  $('closeTour').click();
  let downloads=0;
  $('saveTour').onclick=()=>downloads++;
  await $('generateTour').onclick();                       // asked for again with nothing changed, it is the tour that was made
  $('saveTour').click();
  assert.equal(downloads,1);
  assert.equal(tourResult,generatedResult);
  assert.equal($('saveTour').download,'traced-tour.html');
  $('closeTour').click();
  await $('publishTour').onclick();
  assert.equal($('confirmPublish').hidden,true);
  assert.equal($('offlineShare').hidden,false);
  $('closeTour').click();
  const tourHTML=await generatedResult.blob.text();
  assert.ok(!tourHTML.includes('data:image/png;base64,')&&!tourHTML.includes('const DATA='));
  const generated=tourData();
  assert.equal(generated.floors[0].doors.length,1);
  assert.equal(generated.floors[0].windows.length,1);
  assert.equal(generated.tour[0],'Room 1');
  $('undo').click();assert.equal(yaml(),originalDraft);
  $('redo').click();assert.equal(yaml(),detected);
  $('undo').click();
  const rotated=new Uint8Array(800*600);
  for(let y=0;y<600;y++) for(let x=0;x<800;x++) rotated[x*600+599-y]=pixels[(y*800+x)*4]<155;
  const turned=selectedGeometry(detectPlan(rotated,600,800,10));
  assert.equal(turned.doors[0].swing,'left');assert.equal(turned.doors[0].hinge,'top');
  assert.equal(JSON.stringify(turned.windows[0].at),'[3850,4700,4000,5900]');
  const plain=new Uint8Array(800*600);
  assert.equal(detectPlan(plain,800,600,10).length,0);
  for(let y=10;y<25;y++){
    plain.fill(1,y*800,y*800+200);plain.fill(1,y*800+290,y*800+550);
  }
  const gap=selectedGeometry(detectPlan(plain,800,600,10));
  assert.equal(gap.walls.length,2);assert.equal(gap.doors.length,0);
  const outline=new Uint8Array(800*600);
  for(const y of [50,64,535,549]) outline.fill(1,y*800+50,y*800+750);
  for(const x of [50,64,735,749]) for(let y=50;y<550;y++) outline[y*800+x]=1;
  const edges=selectedGeometry(detectPlan(outline,800,600,10));
  assert.equal(edges.walls.length,4);
  assert.equal(JSON.stringify(edges.walls[0]),'[500,500,7500,650]');
  await drop([png]);
  $('known').value=8000;$('detect').click();
  $('destination').value='current';$('offsetX').value=100;$('offsetY').value=200;
  const moved=importSpec();
  applyImport(moved);
  assert.equal(JSON.stringify(plan.doors.at(-1).at),'[2100,2200,3000,2350]');
  $('undo').click();assert.equal(yaml(),originalDraft);
  $('settings').oninput({target:{id:'known'}});
  assert.equal(importSpec().walls.length,0);
  $('cancelImport').click();
  DATA.studio={repo:'example/plans',token:'session-id'};
  const calls=[];
  globalThis.fetch=async(path,options)=>{
    assert.equal(options.headers['X-Studio'],'session-id');
    calls.push(path);
    if(path==='/generate'){
      assert.equal(options.body,yaml());
      return {ok:true,blob:async()=>new Blob(['preview']),headers:{get:()=> 'tour-key'}};
    }
    assert.equal(options.body,'tour-key');
    return {ok:true,json:async()=>({url:'https://example.org/tour/'})};
  };
  await $('generateTour').onclick();
  assert.equal(calls.join(','),'/generate');
  assert.equal($('confirmPublish').hidden,true);
  $('publishTour').onclick();                              // asked for in the window of the tour, it sends nothing until it is confirmed
  assert.equal(calls.join(','),'/generate');
  assert.equal($('confirmPublish').hidden,false);
  assert.equal($('publishTarget').textContent,'example/plans');
  await $('confirmPublish').onclick();
  assert.equal(calls.join(','),'/generate,/publish');
  assert.equal($('publicLink').href,'https://example.org/tour/');
  $('closeTour').click();
  await $('generateTour').onclick();
  assert.equal($('sharedTour').hidden,true);
  $('publishTour').onclick();                              // published before: its link is there at once
  assert.equal($('confirmPublish').hidden,true);
  assert.equal($('sharedTour').hidden,false);
  assert.equal(calls.length,2);
  $('closeTour').click();
  DATA.studio.repo=null;tourResult=null;
  await $('generateTour').onclick();
  $('publishTour').onclick();
  assert.equal($('confirmPublish').hidden,true);
  assert.ok($('tourStatus').textContent.includes('Publishing is not set up'));
  assert.equal(calls.join(','),'/generate,/publish,/generate');
  $('closeTour').click();
  $('roomImages').click();
  $('renderQuality').value='draft';$('renderKind').value='both';
  globalThis.fetch=async(path,options)=>{
    if(path==='/job') return {ok:true,json:async()=>({kind:'render',title:'Pictures',state:'done',text:'',part:1,seconds:3,result:{count:2}})};
    if(path==='/gallery') return {ok:true,blob:async()=>new Blob(['gallery'])};
    assert.equal(path,'/render');
    const job=JSON.parse(options.body);
    assert.equal(job.room,plan.rooms[0].name);
    assert.equal(job.draft,yaml());
    assert.equal(job.kind,'both');
    return {ok:true,json:async()=>({kind:'render',title:'Pictures',state:'running',text:'Hall',part:.1,seconds:1,result:{}})};
  };
  await $('renderNow').onclick();
  assert.equal($('jobPill').hidden,false);
  await $('jobStop').onclick();
  await new Promise(resolve=>setTimeout(resolve,700));
  assert.equal($('jobGallery').hidden,false);
  assert.equal($('openGallery').href,'blob:test');
  return {custom,levels,cadDraft,tracing,upstairs,detected,furnished,decorated};
})()`,context).then(result=>process.stdout.write(JSON.stringify(result))).catch(e=>{console.error(e);process.exitCode=1;});
