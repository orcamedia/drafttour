// Exercise the packaged editor with a minimal DOM and browser file APIs.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
const nodes={},events={};
function node(id){
  return nodes[id]??={style:{},classList:{toggle(){},contains:()=>false},
    showModal(){this.open=true;},close(){this.open=false;this.onclose();},
    getScreenCTM(){return {a:.1};},setAttribute(){},replaceChildren(){},click(){this.onclick();},checkValidity:()=>true,
    get valueAsNumber(){return Number(this.value);}};
}
const context=vm.createContext({
  structuredClone,console,assert,events,document:{getElementById:node},Option:class{},
  window:{addEventListener(k,fn){events[k]=fn;}},
  text:fs.readFileSync(process.argv[3],'utf8'),
  image:'data:image/png;base64,'+fs.readFileSync(process.argv[4],'base64'),
  Image:class{naturalWidth=800;naturalHeight=600;async decode(){}},
  Blob,FileReader:class{readAsDataURL(){this.result=context.image;this.onload();}},
});
for(const [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(script,context);
vm.runInContext(`(async()=>{
  const originalDraft=yaml();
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
  draw();assert.ok(drawing.innerHTML.includes('data:image/png'));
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
  return {cadDraft,tracing,upstairs};
})()`,context).then(result=>process.stdout.write(JSON.stringify(result))).catch(e=>{console.error(e);process.exitCode=1;});
