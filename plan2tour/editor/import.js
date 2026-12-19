let pendingFile=null, importTicket=0, calibration=[], tracing=false, firstPoint=null;
const imageCache=new Map();
const isRaster=s=>typeof s==='string'&&/^data:image\/(png|jpeg|webp);base64,/.test(s);
const dimensionsLabel=(w,h)=>Math.round(w)+' × '+Math.round(h)+' mm';
function numeric(id){
  const field=$(id), n=field.valueAsNumber;
  if(!Number.isFinite(n)||!field.checkValidity()) throw Error('Check '+field.labels[0].textContent.trim()+'.');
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
function newSheet(name,width,height){
  const outline=[[0,0],[width,0],[width,height],[0,height]],center=[width/2,height/2];
  const doc={name,outline,walls:[],rooms:[{name:'Room 1',rects:[[0,0,width,height]]}]};
  const model={X:width,Y:height,level:0,title:'',outline,floor:[[outline]],roof:[[outline]],stairs:[],voids:[],
    columns:[],partitions:[],items:[],windows:[],doors:[],hoods:[],fittings:[],leans:[],palette:{},
    rooms:[{pin:center,spot:center}],ceil:2700,doorH:2100,start:{at:center,look:[width/2,0]}};
  return {doc,model};
}
function applyImport(spec){
  const {fresh,name,walls,reference,width,height,left,top}=spec;
  if(fresh&&(width<500||height<500||width>200000||height>200000||width*height>2e9))
    throw Error('Choose a drawing between 0.5 and 200 m per side, up to 2,000 m², or add it to this floor.');
  const shifted=walls.map(w=>Array.isArray(w)?slide(w,left,top):{...w,path:w.path.map(([x,y])=>[x+left,y+top])});
  if(!fresh&&walls.length&&(left<0||top<0||left+width>M.X||top+height>M.Y))
    throw Error('The layer extends past this floor. Adjust the units or origin, or choose a new draft.');
  mode(false);
  remember();
  if(fresh){
    const sheet=newSheet(name,width,height);
    all=sheet.doc;sheetModel=sheet.model;floor=0;plan=all;
  }
  if(reference) plan.reference=reference;
  plan.walls.push(...shifted);
  for(const key of ['doors','windows']){
    for(const o of spec[key]||[]) (plan[key]??=[]).push({...o,at:slide(o.at,left,top)});
  }
  selected='';layer='objects';tracing=!!reference&&!walls.length;firstPoint=null;
  show();$('fit').click();
  $('hint').textContent=tracing?'Pick two points to trace a wall · Escape to stop':walls.length+' editable wall objects imported';
}
function previewImage(){
  const {image}=pendingFile,w=image.naturalWidth,h=image.naturalHeight;
  const markers=calibration.map(([x,y])=>`<circle cx="${x}" cy="${y}" r="${Math.max(w,h)/90}" fill="#008977" stroke="white" stroke-width="2"/>`).join('');
  const line=calibration.length===2?`<line x1="${calibration[0][0]}" y1="${calibration[0][1]}" x2="${calibration[1][0]}" y2="${calibration[1][1]}" stroke="#008977" stroke-width="3" vector-effect="non-scaling-stroke"/>`:'';
  $('paper').setAttribute('viewBox','0 0 '+w+' '+h);
  $('paper').innerHTML=`<image href="${image.src}" width="${w}" height="${h}"/>`+line+markers;
}
function imageScale(w,h,points,mm){
  if(points.length===1) throw Error('Pick the second point on the image.');
  const pixels=points.length?Math.hypot(points[1][0]-points[0][0],points[1][1]-points[0][1]):w;
  if(pixels<1) throw Error('Choose two different points.');
  return mm/pixels;
}
function importSpec(){
  const fresh=$('destination').value==='new';
  const left=fresh?0:numeric('offsetX'),top=fresh?0:numeric('offsetY');
  const spec={fresh,name:pendingFile.name,left,top,walls:[]};
  const {image,dxf}=pendingFile;
  if(image){
    const k=imageScale(image.naturalWidth,image.naturalHeight,calibration,numeric('known'));
    if(pendingFile.scale!==k) delete pendingFile.matches;
    return {...spec,...selectedGeometry(pendingFile.matches||[]),width:Math.round(image.naturalWidth*k),height:Math.round(image.naturalHeight*k),
      reference:{image:image.src,mm_per_px:k,origin_px:[-left/k,-top/k]}};
  }
  return {...spec,...drawingWalls(dxf,$('cadLayer').value,+$('units').value,numeric('thickness'),$('styleMode').value==='fill')};
}
function previewImport(){
  if(!pendingFile) return;
  const isImage=!!pendingFile.image;
  $('offsets').hidden=$('destination').value==='new';
  $('importNow').disabled=true;
  $('importError').textContent='';
  $('summary').textContent='';
  $('knownText').textContent=calibration.length?'Known distance (mm)':'Full image width (mm)';
  $('detect').disabled=true;
  $('reviewDetection').hidden=true;
  if(isImage) previewImage();
  else $('paper').replaceChildren();
  try{
    const {width,height,walls}=importSpec();
    if(isImage){
      $('detect').disabled=false;
      reviewDetection();
    }else{
      const pad=Math.max(width,height)*.04+100;
      $('paper').setAttribute('viewBox',[-pad,-pad,width+pad*2,height+pad*2].join(' '));
      $('paper').innerHTML=walls.map(w=>w.path?
        `<polyline fill="none" stroke="#164958" stroke-width="${w.thickness}" points="${w.path.join(' ')}"/>`:
        `<rect fill="#164958" x="${w[0]}" y="${w[1]}" width="${w[2]-w[0]}" height="${w[3]-w[1]}"/>`).join('');
    }
    $('summary').textContent=dimensionsLabel(width,height)+(isImage?' · image included in YAML':' · '+walls.length+' walls · '+pendingFile.dxf.skipped+' unsupported or skipped entities');
    $('importNow').disabled=false;
  }catch(e){$('importError').textContent=e.message;}
}
async function loadImport(files){
  const ticket=++importTicket;
  const dialog=$('importDialog');
  if(!dialog.open) dialog.showModal();
  pendingFile=null;calibration=[];
  $('settings').hidden=true;$('importError').textContent='';
  $('importNow').disabled=true;$('drop').textContent='Reading drawing…';
  try{
    if(files.length!==1) throw Error('Choose one file at a time.');
    const file=files[0],name=file.name.replace(/\.[^.]+$/,'')||'Untitled';
    if(file.size>16*1024*1024) throw Error('Choose a file smaller than 16 MB.');
    const result={name};
    if(/\.dxf$/i.test(file.name)){
      result.dxf=parseDrawing(await file.text());
    }else{
      if(!/\.(png|jpe?g|webp)$/i.test(file.name)) throw Error('Choose a PNG, JPEG, WebP or text DXF file.');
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
    $('cadOptions').hidden=!result.dxf;
    $('destination').value='new';
    $('offsetX').value=$('offsetY').value='0';
    $('known').value=Math.round(M.X);
    if(result.dxf){
      const layers=[...new Set(result.dxf.paths.map(p=>p.layer))];
      const preferred=layers.find(k=>/^A-WALL$/i.test(k))||layers.find(k=>/wall/i.test(k))||layers[0];
      $('cadLayer').replaceChildren(...layers.map(k=>new Option(k,k)));
      $('cadLayer').value=preferred;
      $('units').value=String(dxfUnits[result.dxf.unit]||1);
      $('styleMode').value=/^A-WALL$/i.test(preferred)?'fill':'line';
    }
    previewImport();
  }catch(e){
    if(ticket!==importTicket)return;
    $('drop').textContent='Choose another file';$('importError').textContent=e.message;
  }
}
function setupImport(){
  const dialog=$('importDialog');
  $('importFile').onclick=()=>dialog.showModal();
  $('drop').onclick=()=>$('file').click();
  $('file').onchange=e=>{if(e.target.files.length) loadImport([...e.target.files]);e.target.value='';};
  window.addEventListener('dragover',e=>{e.preventDefault();if(e.dataTransfer.types.includes('Files')) $('dropShade').hidden=false;});
  window.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('dropShade').hidden=true;});
  window.addEventListener('drop',e=>{
    e.preventDefault();$('dropShade').hidden=true;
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
    if(pendingFile&&['known','ink'].includes(e.target.id)) delete pendingFile.matches;
    previewImport();
  };
  $('resetPoints').onclick=()=>{delete pendingFile.matches;calibration=[];$('known').value=Math.round(M.X);previewImport();};
  $('paper').onclick=e=>{
    const img=pendingFile?.image;
    if(!img)return;
    if(pendingFile.matches){
      const id=e.target.dataset.match;
      if(id===undefined)return;
      const [i,j]=id.split(':');
      const wall=pendingFile.matches[i];
      const mark=j===undefined?wall:wall.openings[j];
      mark.excluded=!mark.excluded;
      previewImport();
      return;
    }
    const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform($('paper').getScreenCTM().inverse());
    if(x<0||y<0||x>img.naturalWidth||y>img.naturalHeight)return;
    if(calibration.length===2)calibration=[];
    calibration.push([x,y]);
    if(calibration.length===2) $('known').value='';
    previewImport();
    if(calibration.length===2) $('known').focus();
  };
  $('importNow').onclick=()=>{
    try{applyImport(importSpec());dialog.close();}
    catch(e){$('importError').textContent=e.message;}
  };
  $('opacity').oninput=draw;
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
