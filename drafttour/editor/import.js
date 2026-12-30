let placedByHand=false; // the offsets were typed
let pendingFile=null, importTicket=0, calibration=[], tracing=false, firstPoint=null;
const imageCache=new Map();
const isRaster=s=>typeof s==='string'&&/^data:image\/(png|jpeg|webp);base64,/.test(s);
const dimensionsLabel=(w,h)=>Math.round(w)+' × '+Math.round(h)+' mm';
function numeric(id){
  const field=$(id), n=field.valueAsNumber;
  if(!Number.isFinite(n)||!field.checkValidity()) throw Error('Check '+TALK.written(field.labels[0]).trim()+'.');
  return n;
}
function referenceLayer(){
  const ref=plan.reference;
  if(!isRaster(ref?.image)) return '';
  const img=imageCache.get(ref.image);
  if(!img){
    const asset=new Image();
    for(const old of imageCache.values()) if(old.previewURL) URL.revokeObjectURL(old.previewURL);
    imageCache.clear();
    imageCache.set(ref.image,asset);
    asset.onload=()=>{if(plan.reference?.image===ref.image) draw();};
    asset.onerror=()=>{$('hint').textContent='Could not read the tracing image.';};
    asset.src=ref.image;
    return '';
  }
  if(!img.naturalWidth) return '';
  // Keep the large base64 string out of the SVG markup on every pointer move.
  if(!img.previewURL && typeof URL!=='undefined'){
    const [header,payload]=ref.image.split(',');
    const data=Uint8Array.from(atob(payload),c=>c.charCodeAt(0));
    img.previewURL=URL.createObjectURL(new Blob([data],{type:header.slice(5,-7)}));
  }
  const scale=Number(ref.mm_per_px),[ox,oy]=ref.origin_px;
  return `<image pointer-events="none" x="${-ox*scale}" y="${-oy*scale}" width="${img.naturalWidth*scale}" height="${img.naturalHeight*scale}" opacity="${+$('opacity').value/100}" href="${escapeText(img.previewURL||ref.image)}"/>`;
}
function newSheet(name,width,height,shape=null){ // shape: the outline when it is not a rectangle
  const outline=shape||[[0,0],[width,0],[width,height],[0,height]], center=pointInside(outline,[width/2,height/2]);
  const doc={name,outline,walls:[],rooms:[shape?{name:'Room 1',shape}:{name:'Room 1',rects:[[0,0,width,height]]}]};
  const model={X:width,Y:height,level:0,title:'',outline,floor:[[outline]],roof:[[outline]],stairs:[],voids:[],
    columns:[],partitions:[],items:[],windows:[],doors:[],hoods:[],fittings:[],leans:[],palette:{},
    rooms:[{pin:center,spot:center}],ceil:2700,doorH:2100,start:{at:center,look:[width/2,0]}};
  return {doc,model};
}
// A point in the shape, as close to the given one as can be.
function pointInside(ring,p){
  if(insideRing(ring,p)) return p;
  let best=null, far=Infinity;
  const [x0,y0,x1,y1]=bounds(ring), step=Math.max(x1-x0,y1-y0)/40;
  for(let y=y0+step/2;y<y1;y+=step) for(let x=x0+step/2;x<x1;x+=step){
    const d=Math.hypot(x-p[0],y-p[1])-edgeDistance(ring,[x,y]);
    if(d<far&&insideRing(ring,[x,y])){far=d;best=[x,y];}
  }
  return best||p;
}
// The box around walls and openings, or null.
function spread(g){
  const boxes=[...g.walls.map(w=>Array.isArray(w)?w:bounds(w.path)),...[...(g.doors||[]),...(g.windows||[])].map(o=>o.at||bounds([o.line.slice(0,2),o.line.slice(2)]))];
  return boxes.length?bounds(boxes.flatMap(([a,b,c,d])=>[[a,b],[c,d]])):null;
}
// A new draft starts as large as the whole image. Cut it down to the walls and move everything along.
function fitPlan(){
  const [x,y,b,d]=spread(plan).map(Math.round), width=b-x, height=d-y;
  if(width<500||height<500) return $('hint').textContent='Trace walls on at least two sides first';
  edit(()=>{
    const moved=movedPlan(all,-x,-y), shape=footprint(moved.walls), fits=shape&&bounds(shape).every((v,i)=>Math.abs(v-[0,0,width,height][i])<=1);
    const {doc,model}=newSheet(all.name,width,height,fits?shape:null);
    const whole=moved.rooms.length===1&&!moved.rooms[0].shape&&moved.rooms[0].rects.length===1&&moved.rooms[0].rects[0][2]-moved.rooms[0].rects[0][0]>=width;
    const rooms=whole?[]:moved.rooms.flatMap(r=>{
      if(r.shape) return [r];
      const rects=r.rects.map(([i,j,k,l])=>[Math.max(i,0),Math.max(j,0),Math.min(k,width),Math.min(l,height)]).filter(([i,j,k,l])=>k-i>1&&l-j>1);
      return rects.length?[{...r,rects}]:[];
    });
    if(M.found) model.found=M.found.map(s=>({...s,at:slide(s.at,-x,-y)}));
    all={...moved,outline:doc.outline,rooms:rooms.length?rooms:doc.rooms};
    plan=all;sheetModel=model;models=[model];selected='';tracing=false;firstPoint=null;
    show();
  });
  $('fit').click();
  $('hint').textContent='The plan is now '+dimensionsLabel(width,height)+(all.outline.length>4?', with the shape of its walls':'');
}
// A draft from a picture, made larger or smaller about its top left corner: for a scale that was set a little off.
// What came from the picture takes the new scale. Furniture and columns move with it and keep their size.
function scaledPlan(level,f){
  const by=p=>p.map(v=>tenth(v*f)), out={...level};
  const each=(key,fn)=>{if(level[key]) out[key]=level[key].map(fn);};
  const centre=at=>{if(at.length===2) return by(at);const [x,y,b,d]=at, u=(x+b)/2*(f-1), v=(y+d)/2*(f-1);return [x+u,y+v,b+u,d+v].map(tenth);};
  out.outline=level.outline.map(by);
  each('walls',w=>Array.isArray(w)?keepWallId(w,by(w)):{...w,path:w.path.map(by),...(w.bow?{bow:tenth(w.bow*f)}:{})});
  each('columns',c=>{const [x,y,...size]=c;return keepWallId(c,[tenth(x*f),tenth(y*f),...size]);});
  for(const key of ['doors','windows','hoods','canopies','signs','niches','ceiling_openings','stairs','lifts']) each(key,o=>({...o,...(o.at?{at:by(o.at)}:{}),...(o.line?{line:by(o.line)}:{})}));
  for(const key of ['items','labels','fittings','services']) each(key,o=>({...o,...(o.at?{at:centre(o.at)}:{}),...(o.line?{line:by(o.line)}:{}),...(key==='labels'&&o.to?{to:by(o.to)}:{})}));
  each('wall_finishes',o=>o.line?{...o,line:by(o.line)}:o);
  each('partitions',o=>({...o,line:by(o.line),...(o.gaps?{gaps:o.gaps.map(by)}:{})}));
  each('cladding',points=>keepWallId(points,points.map(by)));
  each('railings',o=>({...o,...(o.line?{line:by(o.line)}:{}),...(o.path?{path:o.path.map(by)}:{})}));
  each('rooms',r=>({...r,...(r.rects?{rects:r.rects.map(by)}:{}),...(r.shape?{shape:r.shape.map(by)}:{}),...(r.ceiling?.over?{ceiling:{...r.ceiling,over:by(r.ceiling.over)}}:{}),...Object.fromEntries(['pin','stand','look'].filter(k=>r[k]).map(k=>[k,by(r[k])])),...movedCamera(r,by)}));
  each('dimensions',o=>{
    if(o.between){const between=by(o.between);return {...o,between,mm:Math.round(Math.hypot(between[2]-between[0],between[3]-between[1]))};}
    const key=o.down?'down':'across', pair=by(o[key]);
    return {...o,[key]:pair,mm:lengthOf(pair),line:tenth(o.line*f),...(o.from===undefined?{}:{from:Array.isArray(o.from)?by(o.from):tenth(o.from*f)})};
  });
  if(level.start) out.start={...level.start,...Object.fromEntries(['at','look'].filter(k=>level.start[k]).map(k=>[k,by(level.start[k])]))};
  if(level.reference) out.reference={...level.reference,mm_per_px:level.reference.mm_per_px*f}; // the image stays where the plan starts
  if(level.context) out.context=Object.fromEntries(Object.entries(level.context).map(([key,list])=>[key,list.map(v=>key==='arcs'?[...by(v.slice(0,2)),...v.slice(2)]:by(v))]));
  return out;
}
// Type the true length of the selected wall to correct the scale of the whole draft.
function correctScale(){
  const o=current(), want=$('trueLength').valueAsNumber;
  if(o?.key!=='walls') return $('hint').textContent='Select a wall whose length you know first';
  const now=o.points?o.points.slice(1).reduce((n,p,i)=>n+Math.hypot(p[0]-o.points[i][0],p[1]-o.points[i][1]),0):Math.max(o.w,o.h);
  if(!(want>0)) return $('hint').textContent='Type the true length of the selected wall in mm';
  const f=want/now;
  if(f<.5||f>2) return $('hint').textContent='That would change the scale more than twice: import the picture again and set the scale there';
  edit(()=>{
    const scaled=scaledPlan(all,f), width=tenth(M.X*f), height=tenth(M.Y*f), {doc,model}=newSheet(all.name,width,height,scaled.outline);
    if(M.found) model.found=M.found.map(s=>({...s,at:s.at.map(v=>tenth(v*f))}));
    all={...scaled,outline:doc.outline};
    plan=all;sheetModel=model;models=[model];selected=o.id;
    show();
  });
  $('fit').click();
  $('hint').textContent='Scale corrected by '+((f-1)*100).toFixed(1).replace(/^(?!-)/,'+')+'% · the plan is now '+dimensionsLabel(tenth(M.X),tenth(M.Y));
}
const UNSURE_NOTE='Sizes marked * are marked as not sure on the original drawing. Check them on site.';
// The sizes read from a picture, moved with its walls. A line outside the building is led to the side it is
// beside, also in the corner of an L; one inside it stays as it is, without lines across the rooms.
function placedDims(dims,left,top){
  return dims.map(o=>{
    const down=!!o.down, key=down?'down':'across', line=o.line+(down?left:top), pair=o[key].map(v=>v+(down?top:left)), mid=(pair[0]+pair[1])/2;
    const side=down?0:1, ring=plan.outline; // which coordinate the line keeps
    if(insideRing(ring,down?[line,mid]:[mid,line])) return {...o,[key]:pair,line,from:line};
    const beside=ring.map((p,i)=>[p,ring[(i+1)%ring.length]]).filter(([p,q])=>p[side]===q[side]&&(p[1-side]-mid)*(q[1-side]-mid)<=0).map(([p])=>p[side]);
    return {...o,[key]:pair,line,...(beside.length?{from:beside.reduce((m,v)=>Math.abs(v-line)<Math.abs(m-line)?v:m)}:{})};
  });
}
function applyImport(spec){
  const {fresh,name,walls,reference,width,height,left,top,shape}=spec;
  if(fresh&&(width<500||height<500||width>200000||height>200000||width*height>2e9))
    throw Error('Choose a drawing between 0.5 and 200 m per side, up to 2,000 m², or add it to this floor.');
  let shifted=walls.map(w=>Array.isArray(w)?slide(w,left,top):{...w,path:w.path.map(([x,y])=>[x+left,y+top])});
  const partitions=(spec.partitions||[]).map(o=>({...o,line:slide(o.line,left,top)}));
  const openings=Object.fromEntries(['doors','windows'].map(key=>[key,(spec[key]||[]).map(o=>o.line?{...o,line:slide(o.line,left,top)}:{...o,at:slide(o.at,left,top)})]));
  if(walls.length&&(!fresh||shape)){
    // Only the walls have to fit, not the margin of the image. Measuring from pixels can be a little off: trim that.
    const X=fresh?width:M.X, Y=fresh?height:M.Y, [a,b,c,d]=spread({walls:shifted,...openings}), over=Math.round(Math.max(-a,-b,c-X,d-Y));
    if(over>100&&!fresh) throw Error('The walls extend '+over+' mm past this floor. Adjust the scale, units or offsets, or choose a new draft.');
    const trim=([i,j,k,l])=>[Math.max(i,0),Math.max(j,0),Math.min(k,X),Math.min(l,Y)];
    if(over>0){
      shifted=shifted.map(w=>Array.isArray(w)?trim(w):w).filter(w=>!Array.isArray(w)||w[2]-w[0]>1&&w[3]-w[1]>1);
      for(const key in openings) openings[key]=openings[key].map(o=>o.line?o:{...o,at:trim(o.at)}).filter(({at})=>!at||at[2]-at[0]>1&&at[3]-at[1]>1);
    }
  }
  if(spec.update) return applyRevision({...spec,walls:shifted,partitions,...openings});
  mode(false);
  remember();
  if(fresh){
    const sheet=newSheet(name,width,height,shape||null);
    if(all.brand) sheet.doc.brand=all.brand; // the firm stays the same on a new drawing
    all=sheet.doc;sheetModel=sheet.model;models=[sheetModel];floor=0;plan=all;
  }
  if(reference) plan.reference=reference;
  plan.walls.push(...shifted);
  for(const key of ['doors','windows']){
    if(openings[key].length) (plan[key]??=[]).push(...openings[key]);
  }
  if(partitions.length) (plan.partitions??=[]).push(...partitions);
  const dims=placedDims(spec.dims||[],left,top);
  if(dims.length) (plan.dimensions??=[]).push(...dims);
  if(dims.some(o=>o.suffix)&&!(all.notes||[]).includes(UNSURE_NOTE)) all.notes=[...(all.notes||[]),UNSURE_NOTE];
  const rooms=fresh&&walls.length?findRooms(plan,spec.labels):[];
  if(rooms.length) plan.rooms=rooms;
  const stairs=(spec.stairs||[]).map(({excluded,...s})=>({...s,at:slide(s.at,left,top)}));
  if(stairs.length||M?.found&&!fresh&&walls.length){ // they wait for a floor to lead to
    models=models.map((m,i)=>i===floor?{...m,found:stairs}:m);
    if(sheetModel&&floor===0) sheetModel=models[0];
  }
  selected='';layer='objects';tracing=!!reference&&!walls.length;firstPoint=null;
  show();$('fit').click();
  $('hint').textContent=tracing?'Pick two points to trace a wall · Escape to stop':walls.length+' editable wall objects imported'+(spec.fitted?' · fitted to '+spec.fitted+' written size'+(spec.fitted>1?'s':''):'')+(dims.length?' · '+dims.length+(dims.length>1?' dimensions':' dimension')+' drawn':'')+(rooms.length?' · '+rooms.length+(rooms.length>1?' rooms':' room'):'')+(stairs.length?' · '+foundWord(stairs)+' found, see Floors & stairs':'');
}
function previewImage(){
  const {image}=pendingFile,w=image.naturalWidth,h=image.naturalHeight;
  const corner=cropping?.[0]&&[cropping[0][0]*w,cropping[0][1]*h];
  const markers=(corner?[corner]:calibration).map(([x,y])=>`<circle cx="${x}" cy="${y}" r="${Math.max(w,h)/90}" fill="#96532c" stroke="white" stroke-width="2"/>`).join('');
  const line=calibration.length===2?`<line x1="${calibration[0][0]}" y1="${calibration[0][1]}" x2="${calibration[1][0]}" y2="${calibration[1][1]}" stroke="#96532c" stroke-width="3" vector-effect="non-scaling-stroke"/>`:'';
  $('paper').setAttribute('viewBox','0 0 '+w+' '+h);
  $('paper').innerHTML=`<image href="${image.src}" width="${w}" height="${h}"/>`+(pendingFile.matches?'':sizeMarks())+line+markers;
}
function imageScale(w,h,points,mm){
  if(points.length===1) throw Error('Pick the second point on the image.');
  const [dx,dy]=points.length?[0,1].map(k=>Math.abs(points[1][k]-points[0][k])):[w,0], level=Math.tan(2*Math.PI/180);
  const pixels=dy<=dx*level?dx:dx<=dy*level?dy:Math.hypot(dx,dy); // a size drawn across or upright is measured straight
  if(pixels<1) throw Error('Choose two different points.');
  return mm/pixels;
}
// Studio reads every layer with the Python importer. A standalone editor has only the one-layer reader above.
const pdfLines=()=>!!pendingFile?.pdf?.lines&&$('pdfMode').value==='lines';
const allLayers=()=>pdfLines()?!cropping&&calibration.length!==1&&$('known').valueAsNumber>0:!!DATA.studio&&!!pendingFile?.cad&&$('cadMode').value==='all';
const unitNames={1:'mm',10:'cm',100:'dm',1000:'m',25.4:'in',304.8:'ft'};
const layerTypes={wall:'Walls',door:'Doors',window:'Windows',column:'Columns',partition:'Partitions',stair:'Stairs',furniture:'Furniture',ignore:'Leave out'};
let layerTicket=0;
const asBase64=file=>new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result.split(',')[1]);
  reader.onerror=()=>reject(Error('Unable to read the drawing.'));
  reader.readAsDataURL(file);
});
async function readLayers(){
  const file=pendingFile,ticket=++layerTicket;
  const late=()=>file!==pendingFile||ticket!==layerTicket;
  file.whole={layers:file.whole?.layers||[],busy:true};
  previewImport();
  let whole;
  try{
    const job={name:file.name,layers:file.kinds,units:file.units};
    if(file.pdf){
      job.page={number:file.pdf.page,clip:file.pdf.clip,scale:importSpec().reference.mm_per_px/file.pdf.step};
      await new Promise(done=>setTimeout(done,350)); // the scale may still be typed
      if(late()) return;
      job.data=file.pdf.data;
    }else job.data=file.data??=await asBase64(file.cad);
    const response=await studioRequest('import',JSON.stringify(job));
    whole=await response.json();
  }catch(e){whole={error:e.message,layers:file.whole.layers};}
  if(late()) return;
  file.whole=whole;
  previewImport();
}
function layerList(layers){
  const focus=[...$('layerKinds').children].findIndex(row=>row.contains?.(document.activeElement));
  $('layerKinds').replaceChildren(...layers.map(({name,kind,count})=>{
    const row=document.createElement('label'),text=document.createElement('span'),pick=document.createElement('select');
    text.textContent=name+' · '+count;
    const other=kind==='other'?[new Option('Not recognised','other')]:[];
    pick.replaceChildren(...other,...Object.entries(layerTypes).map(([value,label])=>new Option(label,value)));
    pick.value=kind;
    pick.onchange=()=>{
      pendingFile.kinds={...pendingFile.kinds,[name]:pick.value};
      readLayers();
    };
    row.append(text,pick);
    return row;
  }));
  if(focus>=0) $('layerKinds').children[focus]?.querySelector('select').focus();
}
function previewLayers(){
  const {whole}=pendingFile;
  $('paper').replaceChildren();
  $('cadChecks').replaceChildren();
  $('cadChecks').hidden=true;
  if(!whole) return readLayers();
  if(whole.busy){$('summary').textContent='Reading every layer…';return;}
  layerList(whole.layers);
  $('cadLayers').hidden=!whole.layers.length;
  if(whole.error){
    $('importError').textContent=whole.error;
    $('cadLayers').open=!!whole.layers.length;
    return;
  }
  const {doc,model}=whole,ref=doc.reference,k=ref.mm_per_px,pad=Math.max(model.X,model.Y)*.04+100;
  if(!pendingFile.units) $('units').value=Object.keys(unitNames).find(n=>unitNames[n]===whole.unit);
  const shape=(o,colour,wide)=>o.path||o.line?
    `<polyline fill="none" stroke="${colour}" stroke-width="${o.thickness||wide}" points="${(o.path||[o.line]).join(' ')}"/>`:
    (([a,b,c,d])=>`<rect fill="${colour}" x="${a}" y="${b}" width="${c-a}" height="${d-b}"/>`)(Array.isArray(o)?o:o.at);
  const all=(list,colour,wide=60)=>(list||[]).map(o=>shape(o,colour,wide)).join('');
  $('paper').setAttribute('viewBox',[-pad,-pad,model.X+pad*2,model.Y+pad*2].join(' '));
  $('paper').innerHTML=`<image href="${ref.image}" opacity=".45" transform="translate(${-ref.origin_px[0]*k} ${-ref.origin_px[1]*k}) scale(${k})"/>`+
    all(doc.walls,'#1d1b19')+all((doc.columns||[]).map(([x,y,w,d])=>[x-w/2,y-d/2,x+w/2,y+d/2]),'#5b554d')+
    all(doc.partitions,'#8b3fc6')+all(doc.windows,'#245bff')+all(doc.doors,'#ec6500');
  const counts=[['walls','wall'],['doors','door'],['windows','window'],['columns','column'],['partitions','partition'],['rooms','room'],['items','furniture item'],['dimensions','dimension']]
    .map(([key,word])=>[(doc[key]||[]).length,word]).concat([[(model.found||[]).filter(s=>s.shape!=='lift').length,'staircase'],[(model.found||[]).filter(s=>s.shape==='lift').length,'lift']]).filter(([n])=>n).map(([n,word])=>n+' '+word+(n>1?'s':''));
  $('summary').textContent=dimensionsLabel(model.X,model.Y)+' · '+counts.join(' · ');
  const checks=[...whole.checks,...(whole.unknown?[whole.unknown+' drawn object(s), such as furniture, were not recognised. They stay visible in the tracing image, so you can add them from the library.']:[])];
  $('cadChecks').replaceChildren(...checks.map(text=>{const line=document.createElement('li');line.textContent=text;return line;}));
  $('cadChecks').hidden=!checks.length;
  $('importNow').disabled=false;
}
function applyLayers({doc,model}){
  mode(false);
  remember();
  all=doc;sheetModel=model;models=[model];floor=0;plan=all;
  selected='';layer='objects';tracing=false;firstPoint=null;
  show();$('fit').click();
  $('hint').textContent='All layers imported · Compare the draft with the drawing underneath';
}
function importSpec(){
  const fresh=$('destination').value!=='current', update=$('destination').value==='update';
  const left=fresh?0:numeric('offsetX'),top=fresh?0:numeric('offsetY');
  const spec={fresh,update,name:pendingFile.name,left,top,walls:[]};
  const {image,dxf}=pendingFile;
  if(image){
    const k=imageScale(image.naturalWidth,image.naturalHeight,calibration,numeric('known'));
    if(pendingFile.scale!==k) delete pendingFile.matches;
    const read=pendingFile.words?.src===image.src; // read before a scan was turned level, the words and sizes no longer fit
    const fit=read&&(pendingFile.sizes?.lines?.length||pendingFile.sizes?.doubtful?.length)?fitSizes(selectedGeometry(pendingFile.matches||[]),pendingFile.sizes.lines,k,pendingFile.sizes.doubtful):{fitted:0,dims:[],move:p=>p};
    const found=fit.found||selectedGeometry(pendingFile.matches||[]), box=spread(found);
    const size={left,top,width:Math.round(image.naturalWidth*k),height:Math.round(image.naturalHeight*k)};
    let shape=null;
    if(fresh&&box&&box[2]-box[0]>=500&&box[3]-box[1]>=500){ // the building is what the walls enclose, not the whole sheet
      shape=footprint(found.walls);
      const edge=shape&&bounds(shape);
      if(edge&&edge.every((v,i)=>Math.abs(v-box[i])<=1000)) shape=shape.map(([x,y])=>[x-edge[0],y-edge[1]]); // bits of line that stick out are cut off
      else shape=null;
      const [a,b,c,d]=edge&&shape?edge:box;
      Object.assign(size,{left:-a,top:-b,width:c-a,height:d-b});
    }
    const labels=(read?pendingFile.words.list:[]).map(({text,box:[a,b,c,d]})=>{
      const [x,y]=fit.move([(a+c)/2*k,(b+d)/2*k]);
      return {text,at:[x+size.left,y+size.top],tall:Math.min(c-a,d-b)*k};
    });
    return {...spec,...found,...size,shape,labels,fitted:fit.fitted,dims:fit.dims,reference:{image:image.src,mm_per_px:k,origin_px:[-size.left/k,-size.top/k]}};
  }
  return {...spec,...drawingWalls(dxf,$('cadLayer').value,+$('units').value,numeric('thickness'),$('styleMode').value==='fill')};
}
function previewImport(){
  if(!pendingFile) return;
  const isImage=!!pendingFile.image;
  $('offsets').hidden=$('destination').value!=='current';
  $('importNow').disabled=true;
  $('importError').textContent='';
  $('summary').textContent='';
  $('knownText').textContent=calibration.length?'Known distance (mm)':'Width of the whole picture, margins included (mm)';
  $('detect').disabled=true;
  $('reviewDetection').hidden=true;
  $('scaleCheck').hidden=true;
  $('importNow').textContent=isImage&&!pdfLines()&&!pendingFile.matches?'Import without walls':'Import plan';
  const whole=allLayers();
  $('cadAll').hidden=!whole;
  $('cadOne').hidden=whole;
  $('pictureHelp').hidden=$('detectRow').hidden=pdfLines();
  if(pendingFile.pdf) pdfNote();
  $('destinationField').hidden=whole;
  if(whole){$('offsets').hidden=true;return previewLayers();}
  if(isImage) previewImage();
  else $('paper').replaceChildren();
  try{
    const box=pendingFile.matches&&spread(selectedGeometry(pendingFile.matches));
    if(box&&!placedByHand&&$('destination').value==='current'){ // start with the walls in the corner of the floor
      $('offsetX').value=String(-box[0]);$('offsetY').value=String(-box[1]);
    }
    if(pendingFile.cad&&!pendingFile.dxf) throw Error(pendingFile.unread);
    if(isImage&&!$('known').value&&(!pendingFile.pdf||!calibration.length)){ // no scale yet
      if(pendingFile.sizes&&!calibration.length) $('summary').textContent=sizesNote();
      else if(!pendingFile.pdf) $('summary').textContent=calibration.length===1?'Now click the other end.':calibration.length?(calibration.same===false?scaleNote()+'.':(calibration.same?scaleNote()+'. ':'')+'Enter the length between the two points.'):'Set the scale first: click both ends of a size that is written in the drawing, then enter that size.';
      return;
    }
    const {width,height,walls}=importSpec();
    if(pdfLines()) return; // cropping
    if(isImage){
      $('detect').disabled=false;
      reviewDetection();
    }else{
      const pad=Math.max(width,height)*.04+100;
      $('paper').setAttribute('viewBox',[-pad,-pad,width+pad*2,height+pad*2].join(' '));
      $('paper').innerHTML=walls.map(w=>w.path?
        `<polyline fill="none" stroke="#1d1b19" stroke-width="${w.thickness}" points="${w.path.join(' ')}"/>`:
        `<rect fill="#1d1b19" x="${w[0]}" y="${w[1]}" width="${w[2]-w[0]}" height="${w[3]-w[1]}"/>`).join('');
    }
    $('summary').textContent=dimensionsLabel(width,height)+(isImage?(pendingFile.tilt?' · scan turned by '+Math.abs(pendingFile.tilt).toFixed(1)+'° to level it':'')+' · image included in YAML':' · '+walls.length+' walls · '+pendingFile.dxf.skipped+' unsupported or skipped entities')+(calibration.same===false?' · '+scaleNote():'')+(pendingFile.sizes?.agree?.length?' · '+sizesNote():'');
    $('importNow').disabled=false;
  }catch(e){$('importError').textContent=e.message;}
}
// A PDF page is drawn by Studio. Cropping draws that part again, so thin lines get sharper.
let cropping=null; // the corners picked so far, or null
async function readPage(source,page=1,clip=[0,0,1,1]){
  source.data??=await asBase64(source.file);
  const answer=await(await studioRequest('page',JSON.stringify({data:source.data,page,clip}))).json(),image=new Image();
  image.src=answer.image;
  await image.decode();
  delete answer.image;
  return {image,pdf:{...source,...answer},level:false,tilt:0};
}
function showPage(scale){
  const {pdf}=pendingFile;
  cropping=null;calibration=[];delete pendingFile.matches;delete pendingFile.whole;
  $('pdfModeField').hidden=!pdf.lines;
  $('pdfPage').replaceChildren(...Array.from({length:pdf.pages},(_,i)=>new Option((i+1)+' of '+pdf.pages,i+1)));
  $('pdfPage').value=String(pdf.page);
  $('pdfPageField').hidden=pdf.pages<2;
  $('pdfScale').value=scale||'';
  if(scale) $('known').value=Number((pdf.width*scale).toFixed(1));
  else $('known').value='';
  previewImport();
}
async function turnPage(page,clip){
  const file=pendingFile,ticket=++layerTicket,scale=page===file.pdf.page&&$('pdfScale').value;
  let per=0; // mm in the building for each mm on paper, however it was set
  if(page===file.pdf.page) try{per=importSpec().reference.mm_per_px/file.pdf.step;}catch{}
  for(const id of ['importNow','detect','pdfCrop','pdfWhole']) $(id).disabled=true;
  $('summary').textContent='Reading the page…';$('importError').textContent='';
  let next,problem;
  try{next=await readPage(file.pdf,page,clip);}catch(e){problem=e.message;}
  if(file!==pendingFile||ticket!==layerTicket) return;
  $('pdfCrop').disabled=$('pdfWhole').disabled=false;
  if(problem){cropping=null;$('pdfPage').value=String(file.pdf.page);previewImport();$('importError').textContent=problem;return;}
  if(page!==file.pdf.page) file.kinds={};
  Object.assign(file,next);
  showPage(scale||(next.pdf.scales.length===1?next.pdf.scales[0]:''));
  if(!scale&&per>0){$('pdfScale').value='';$('known').value=Number((per*next.pdf.width).toFixed(1));previewImport();}
}
function pdfNote(){
  const {paper,scales}=pendingFile.pdf,sheet=paper[0]+' × '+paper[1]+' mm sheet. ';
  $('pdfCrop').setAttribute('aria-pressed',String(!!cropping));
  $('pdfNote').textContent=cropping?'Click two opposite corners around the plan. Leave out the title block and the frame.':
    sheet+(scales.length===1?'The sheet says 1:'+scales[0]+'. ':scales.length?'The sheet names several scales: '+scales.map(n=>'1:'+n).join(', ')+'. ':'Enter the scale if the sheet names one, or click two points on a known span. ')+
    'Check the result against a written dimension, because a PDF may have been resized.';
}
async function loadImport(files){
  const ticket=++importTicket;
  const dialog=$('importDialog');
  if(!dialog.open) dialog.showModal();
  pendingFile=null;calibration=[];cropping=null;placedByHand=false;
  $('settings').hidden=true;$('importError').textContent='';
  $('importNow').disabled=true;$('drop').textContent='Reading drawing…';
  try{
    if(files.length!==1) throw Error('Choose one file at a time.');
    const file=files[0],name=file.name.replace(/\.[^.]+$/,'')||'Untitled';
    if(file.size>16*1024*1024) throw Error('Choose a file smaller than 16 MB.');
    const result={name};
    const dwg=/\.dwg$/i.test(file.name);
    if(dwg){ // only the Python importer can have it converted
      if(!DATA.studio) throw Error('A DWG can only be read in local Studio. Save it as DXF, or open the project with build.py PROJECT --studio.');
      result.cad=file;result.kinds={};
    }else if(/\.pdf$/i.test(file.name)){
      if(!DATA.studio) throw Error('A PDF can only be read in local Studio. Save the page as PNG, or open the project with build.py PROJECT --studio.');
      Object.assign(result,await readPage({file}),{kinds:{}});
      $('pdfMode').value='lines';
    }else if(/\.dxf$/i.test(file.name)){
      result.cad=file;result.kinds={};
      try{result.dxf=parseDrawing(await file.text());}
      catch(e){if(!DATA.studio) throw e;result.unread=e.message;} // the Python importer reads more kinds of drawing
    }else{
      if(!/\.(png|jpe?g|webp)$/i.test(file.name)) throw Error('Choose a PDF, PNG, JPEG, WebP, DWG or text DXF file.');
      const image=new Image();
      const bytes=new Uint8Array(await file.slice(0,12).arrayBuffer());
      const mime=bytes[0]===137&&bytes[1]===80?'png':bytes[0]===255&&bytes[1]===216?'jpeg':
        String.fromCharCode(...bytes.slice(8,12))==='WEBP'?'webp':null;
      if(!mime) throw Error('Unrecognized image format.');
      image.src=await new Promise((resolve,reject)=>{
        const reader=new FileReader();
        reader.onload=()=>resolve(reader.result);
        reader.onerror=()=>reject(Error('Unable to read the image.'));
        reader.readAsDataURL(new Blob([file],{type:'image/'+mime}));
      });
      await image.decode();
      if(image.naturalWidth*image.naturalHeight>16000000) throw Error('Choose an image up to 16 megapixels.');
      result.image=image;
    }
    if(ticket!==importTicket) return;
    pendingFile=result;
    $('drop').textContent=file.name+' · Choose another';
    $('settings').hidden=false;
    $('imageOptions').hidden=!result.image;
    $('cadOptions').hidden=!result.cad;
    $('cadMode').value=DATA.studio?'all':'one';
    $('cadMode').disabled=!DATA.studio||dwg;
    $('cadOffline').hidden=!!DATA.studio;
    $('cadLayers').open=false;
    $('destination').value='new';
    $('offsetX').value=$('offsetY').value='0';
    $('known').value=''; // nothing in a picture tells its scale
    $('pdfOptions').hidden=!result.pdf;
    $('readSizes').hidden=!DATA.studio||!result.image;
    if(result.pdf){showPage(result.pdf.scales.length===1?result.pdf.scales[0]:'');if(!$('known').value) readSizes();return;}
    if(result.dxf){
      const layers=[...new Set(result.dxf.paths.map(p=>p.layer))];
      const preferred=layers.find(k=>/^A-WALL$/i.test(k))||layers.find(k=>/wall/i.test(k))||layers[0];
      $('cadLayer').replaceChildren(...layers.map(k=>new Option(k,k)));
      $('cadLayer').value=preferred;
      $('units').value=String(dxfUnits[result.dxf.unit]||1);
      $('styleMode').value=/^A-WALL$/i.test(preferred)?'fill':'line';
    }
    previewImport();
    if(result.image&&DATA.studio) readSizes();
  }catch(e){
    if(ticket!==importTicket)return;
    $('drop').textContent='Choose another file';$('importError').textContent=e.message;
  }
}
function setupImport(){
  const dialog=$('importDialog');
  $('importFile').onclick=()=>dialog.showModal();
  $('drop').onclick=()=>$('file').click();
  if(DATA.studio?.team) $('importPlace').textContent='Processed here and on your team’s server';
  $('file').onchange=e=>{if(e.target.files.length) loadImport([...e.target.files]);e.target.value='';};
  window.addEventListener('dragover',e=>{e.preventDefault();if(e.dataTransfer.types.includes('Files')) $('dropShade').hidden=false;});
  window.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('dropShade').hidden=true;});
  window.addEventListener('drop',e=>{
    e.preventDefault();$('dropShade').hidden=true;
    if([...e.dataTransfer.files].some(f=>DATA.studio?.library?isModelFile(f.name):/\.gl(?:b|tf)$/i.test(f.name))) return importFurniture([...e.dataTransfer.files]);
    if(e.dataTransfer.files.length) return loadImport([...e.dataTransfer.files]);
  });
  dialog.onclose=()=>{
    importTicket++; pendingFile=null;calibration=[];
    $('paper').replaceChildren();$('settings').hidden=true;$('importNow').disabled=true;
    $('importError').textContent='';$('drop').textContent='Drop a drawing here or choose a file';
  };
  $('cancelImport').onclick=()=>dialog.close();
  setupDetection();
  $('settings').oninput=e=>{
    if(e.target.id==='pdfPage') return;
    if(e.target.id==='pdfScale'){
      const n=$('pdfScale').valueAsNumber;
      calibration=[];
      $('known').value=n>0?Number((pendingFile.pdf.width*n).toFixed(1)):'';
    }
    if(e.target.id==='known') $('pdfScale').value='';
    if(pendingFile&&['known','ink','pdfScale'].includes(e.target.id)){delete pendingFile.matches;delete pendingFile.whole;}
    if(['offsetX','offsetY'].includes(e.target.id)) placedByHand=true;
    if(e.target.id==='units'&&allLayers()){
      pendingFile.units=unitNames[$('units').value];
      return readLayers();
    }
    if(e.target.closest?.('#layerKinds')) return; // each layer reads the drawing again itself
    previewImport();
  };
  $('pdfPage').onchange=()=>turnPage(+$('pdfPage').value,[0,0,1,1]);
  $('pdfWhole').onclick=()=>turnPage(pendingFile.pdf.page,[0,0,1,1]);
  $('pdfCrop').onclick=async()=>{
    if(cropping){cropping=null;return previewImport();}
    const file=pendingFile;
    if(file.level) await turnPage(file.pdf.page,file.pdf.clip); // it was turned to level it, and the corners belong to the page
    if(file!==pendingFile) return;
    delete file.matches;cropping=[];
    previewImport();
  };
  $('readSizes').onclick=()=>{calibration=[];$('known').value='';$('pdfScale').value='';readSizes();};
  $('resetPoints').onclick=()=>{delete pendingFile.matches;calibration=[];$('known').value='';$('pdfScale').value='';delete pendingFile.whole;previewImport();};
  $('paper').onclick=e=>{
    const img=pendingFile?.image;
    if(!img||pdfLines()&&allLayers())return; // it shows the plan that was read
    if(pendingFile.matches&&!cropping){
      const id=e.target.dataset.match;
      if(id===undefined)return;
      const [i,j]=id.split(':');
      const {matches}=pendingFile;
      const mark=i==='s'?matches.stairs[j]:j===undefined?matches[i]:matches[i].openings[j];
      if(mark.unknown) return;
      mark.excluded=!mark.excluded;
      previewImport();
      return;
    }
    const [x,y]=pickPoint(e);
    if(cropping){
      cropping.push([Math.min(1,Math.max(0,x/img.naturalWidth)),Math.min(1,Math.max(0,y/img.naturalHeight))]);
      if(cropping.length<2) return previewImport();
      const [[a,b],[c,d]]=cropping,[l,t,r,u]=pendingFile.pdf.clip,at=(from,to,f)=>from+(to-from)*f;
      return turnPage(pendingFile.pdf.page,[at(l,r,Math.min(a,c)),at(t,u,Math.min(b,d)),at(l,r,Math.max(a,c)),at(t,u,Math.max(b,d))]);
    }
    if(x<0||y<0||x>img.naturalWidth||y>img.naturalHeight)return;
    delete pendingFile.whole;
    addScalePoint(e);
    if(calibration.length===2) $('known').value=$('pdfScale').value='';
    previewImport();
    if(calibration.length===2) $('known').focus();
  };
  $('paper').onpointermove=drawLoupe;
  $('paper').onpointerleave=()=>drawLoupe(null);
  $('importNow').onclick=()=>{
    try{
      if(allLayers()) applyLayers(pendingFile.whole);
      else applyImport(importSpec());
      dialog.close();
    }
    catch(e){$('importError').textContent=e.message;}
  };
  $('opacity').oninput=draw;
  $('fitPlan').onclick=fitPlan;
  $('findRooms').onclick=findRoomsAgain;
  $('correctScale').onclick=correctScale;
  $('removeRef').onclick=()=>edit(()=>{delete plan.reference;tracing=false;firstPoint=null;});
  $('trace').onclick=()=>{
    tracing=!tracing;firstPoint=null;selected='';layer='objects';mode(false);refresh();
    if(tracing) $('hint').textContent='Pick two endpoints · Escape to stop tracing';
  };
}
function tracePoint(p){
  const step=+$('snap').value;
  const q=[p.x,p.y].map(v=>Math.round(v/step)*step);
  if(!firstPoint){firstPoint=q;$('hint').textContent='Choose the other end of the wall';draw();return;}
  const [a,b]=firstPoint,[c,d]=q,t=+$('pen').value;
  if(a===c&&b===d) return;
  const wall=a===c?[a-t/2,Math.min(b,d),a+t/2,Math.max(b,d)]:b===d?
    [Math.min(a,c),b-t/2,Math.max(a,c),b+t/2]:{path:[firstPoint,q],thickness:t};
  firstPoint=null;
  edit(()=>{selected='walls-'+plan.walls.length;plan.walls.push(wall);});
  $('hint').textContent='Wall added · Pick another pair or press Escape';
}
