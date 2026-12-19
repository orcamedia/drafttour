'use strict';
const $ = id => document.getElementById(id);
const {raw, model: M, shapes, source} = DATA;
const {X, Y} = M, span = Math.max(X, Y);
const types = {walls:'Wall', doors:'Door', windows:'Window', items:'Furniture'};
const faces = ['down','right','up','left'];
const title = s => s.replaceAll('_',' ').replace(/^./, c => c.toUpperCase());
const escapeText = s => String(s).replace(/[&<>"]/g, c => '&#'+c.charCodeAt(0)+';');
const drawing = $('drawing');
let plan = structuredClone(raw), selected = '', zoom = 1, cx = X/2, cy = Y/2, drag;
const past = [], future = [];
const records = () => Object.keys(types).flatMap(key => (plan[key] || []).map((obj,i) => {
  const id = key+'-'+i, name = (obj.type ? title(obj.type) : types[key])+' '+(i+1);
  const pos = Array.isArray(obj.at) ? obj.at : obj;
  const r = 240*(obj.size || 1);
  const [x,y,b,d] = pos.length===2 ? [pos[0]-r,pos[1]-r,pos[0]+r,pos[1]+r] : pos;
  return {id,key,i,obj,name,x,y,w:b-x,h:d-y};
}));
const current = () => entries().find(o => o.id===selected);
function place(o,x,y,w=o.w,h=o.h) {
  const box = [x,y,x+w,y+h];
  if(o.key==='walls') plan.walls[o.i]=box;
  else if(o.obj.at.length===2) o.obj.at=[x+w/2,y+h/2];
  else o.obj.at=box;
}
function snapshot(){return {plan:structuredClone(plan),selected,layer};}
function remember(state=snapshot()){
  past.push(state);
  if(past.length>100) past.shift();
  future.length=0;
}
function restore(from,to){
  if(!from.length) return;
  to.push(snapshot());
  ({plan,selected,layer}=from.pop());
  if(layer!=='objects'&&!canvas.hidden&&!walking) mode(false);
  $('hint').textContent=layerHint();
  refresh();
}
function edit(fn){remember();fn();refresh();}
function updateFields(){
  const o=current();
  $('selection').textContent=o?o.w+' × '+o.h+' mm':'';
  if(o) for(const k of ['x','y','w','h']) if($(k)) $(k).value=o[k];
}
function fields(){
  const o=current();
  $('fields').replaceChildren();
  if(!o) return updateFields();
  if(layer!=='objects') return measureFields(o);
  const point=o.obj.at?.length===2;
  const numeric=(key,text)=>'<label>'+text+'<input type="number" id="'+key+'" value="'+o[key]+'" step="any"></label>';
  $('fields').innerHTML='<div class="row">'+numeric('x','Left')+numeric('y','Top')+'</div>'+
    (point?'':'<div class="row">'+numeric('w','Width')+numeric('h','Depth')+'</div>')+
    '<div class="row">'+(['items','doors'].includes(o.key)?'<button id="rotate">Rotate</button>':'')+
    '<button id="remove">Delete</button></div>';
  updateFields();
  for(const k of ['x','y','w','h']) if($(k)) $(k).onchange=()=>{
    const o=current();
    const v={...o,[k]:$(k).valueAsNumber};
    if(![v.x,v.y,v.w,v.h].every(Number.isFinite)||v.w<=0||v.h<=0){
      $('hint').textContent='Use numbers and positive sizes.';updateFields();return;
    }
    if(v[k]===o[k]) return;
    remember();
    if(o.key==='walls' && (k==='x'||k==='y')) moveOnPlan(o,v.x,v.y,past.at(-1).plan,0);
    else place(o,v.x,v.y,v.w,v.h);
    $('hint').textContent=o.name+' updated';
    updateFields();
    historyButtons();
    draw();
  };
  if($('rotate')) $('rotate').onclick=()=>edit(()=>{
    const o=current();
    const a=o.obj;
    if(o.key==='doors'){
      a.swing=faces[(faces.indexOf(a.swing)+1)%4];
      if(!a.double) a.hinge=({left:'bottom',bottom:'right',right:'top',top:'left'})[a.hinge];
    } else a.face=faces[(faces.indexOf(a.face||'down')+1)%4];
    place(o,o.x+(o.w-o.h)/2,o.y+(o.h-o.w)/2,o.h,o.w);
  });
  $('remove').onclick=()=>edit(()=>{plan[o.key].splice(o.i,1);selected='';});
}
function historyButtons(){
  $('undo').disabled=!past.length;
  $('redo').disabled=!future.length;
}
function refresh(){
  historyButtons();
  layerUI();
  $('objects').replaceChildren(new Option(layer==='rooms'?'Select a room':layer==='dimensions'?'Select a dimension':'Select an object',''),...entries().map(o=>new Option(o.name,o.id)));
  $('objects').value=selected;
  fields();
  draw();
}
function symbol(o){
  const {key,obj:a,x,y,w,h}=o;
  const rect=fill=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}"/>`;
  if(key==='walls') return rect('#203c50');
  if(key==='windows') return rect('#a6e1f8')+`<path stroke="#297da1" stroke-width="16" d="M${x+(w<h?w/2:0)} ${y+(w<h?0:h/2)}${w<h?'v'+h:'h'+w}"/>`;
  if(key==='doors'){
    const v=['left','right'].includes(a.swing), sign=['left','up'].includes(a.swing)?-1:1;
    const L=(v?h:w)/(a.double?2:1);
    return rect('#fff')+(a.double?[1,-1]:[['left','top'].includes(a.hinge)?1:-1]).map(n=>{
      const u=x+(v?sign<0?0:w:n>0?0:w), t=y+(v?n>0?0:h:sign<0?0:h);
      return `<path d="M${u} ${t}l${v?sign*L:0} ${v?0:sign*L}A${L} ${L} 0 0 ${sign*n*(v?1:-1)>0?1:0} ${u+(v?0:n*L)} ${t+(v?n*L:0)}" stroke="#49687b" stroke-width="18" fill="none"/>`;
    }).join('');
  }
  const turn=faces.indexOf(a.face||'down'), original=M.items[o.i];
  const exact=original?.type===a.type;
  const sx=(turn%2?h:w)/(exact?original.w:1000), sy=(turn%2?w:h)/(exact?original.l:1000);
  return rect(a.type==='plant'?'#d6ecde':a.type==='rug'?'#f2e9da':'#e1e9ec')+
    `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${-90*turn}) scale(${sx} ${sy})" d="${exact?original.svg+original.detail:shapes[a.type]}" fill="none" stroke="#446273" stroke-width="15"/>`;
}
function draw(){
  if(drawing.hidden===true || $('preview').classList.contains('active')) return renderModel();
  const measuring=layer!=='objects';
  const pad=layer==='dimensions'?dimPadding:span*.12, W=(X+2*pad)/zoom,H=(Y+2*pad)/zoom;
  drawing.setAttribute('viewBox',[cx-W/2,cy-H/2,W,H].join(' '));
  const all=records().sort((a,b)=>(a.obj.type==='rug'?-1:0)-(b.obj.type==='rug'?-1:0));
  const o=measuring?null:current();
  const label=(x,y,s)=>`<text x="${x}" y="${y}" pointer-events="none" text-anchor="middle" fill="#29465a" font-family="Menlo,monospace" font-size="${span*.017}" stroke="white" stroke-width="50" paint-order="stroke">${escapeText(s)}</text>`;
  drawing.innerHTML=`<defs><pattern id="grid" width="500" height="500" patternUnits="userSpaceOnUse"><path d="M500 0H0V500" stroke="#b8cbd6" stroke-width="9" fill="none"/></pattern></defs>
    <polygon points="${M.outline.join(' ')}" fill="white" stroke="#9badb9" stroke-width="12"/>
    <rect x="${-span*5}" y="${-span*5}" width="${span*11}" height="${span*11}" fill="url(#grid)"/>`+
    M.columns.map(([x,y,w,h])=>`<rect x="${x-w/2}" y="${y-h/2}" width="${w}" height="${h}" fill="#516475"/>`).join('')+
    M.partitions.map(({line:[x,y],v,segs})=>segs.map(([a,b])=>`<path d="M${v?x:a} ${v?a:y}L${v?x:b} ${v?b:y}" stroke="#6198ac" stroke-width="34"/>`).join('')).join('')+
    `<g opacity="${measuring ? .38 : 1}" pointer-events="${measuring?'none':'auto'}">`+
    all.map(q=>`<g data-id="${q.id}"><title>${q.name}</title>${symbol(q)}</g>`).join('')+'</g>'+
    snapGuides(drag?.guides||[])+
    (layer==='rooms'?'':plan.rooms.map(r=>label(...(r.pin||middle(r.rects[0])),r.name)).join(''))+
    (measuring?measureOverlay():label(X/2,-span*.034,X+' mm')+label(-span*.059,Y/2,Y+' mm'))+
    (o?`<rect pointer-events="none" x="${o.x}" y="${o.y}" width="${o.w}" height="${o.h}" fill="#00ae9726" stroke="#008977" stroke-width="3" vector-effect="non-scaling-stroke"/>`:'');
  if(walking){
    drawing.insertAdjacentHTML('beforeend','<g id="walker" pointer-events="none"><path d="M0 0L-18 -28L18 -28Z" fill="#005be855"/><circle r="7" fill="#005be8" stroke="white" stroke-width="2"/><path d="M-4 -10L0 -16L4 -10Z" fill="#005be8"/></g>');
    updateWalk();
  }
  $('scale').textContent=Math.round(zoom*100)+'% · 500 mm grid';
}
const snapRadius=()=>Math.min(200,12/drawing.getScreenCTM().a);
const point=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(drawing.getScreenCTM().inverse());
drawing.onpointerdown=e=>{
  if(drag||e.button!==0) return;
  if(placing) return positionView(point(e));
  selected=e.target.closest('[data-id]')?.dataset.id||'';
  drag={handle:e.target.dataset?.handle,id:e.pointerId,p:point(e),o:current(),before:snapshot(),hint:$('hint').textContent,cx,cy};
  $('stage').focus({preventScroll:true});
  drawing.setPointerCapture(e.pointerId);
  refresh();
};
drawing.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId) return;
  const p=point(e), {o}=drag, step=+$('snap').value;
  const dx=p.x-drag.p.x,dy=p.y-drag.p.y;
  if(o){
    const tx=Math.round(dx/step)*step,ty=Math.round(dy/step)*step;
    if(!tx&&!ty&&!drag.moved) return;
    if(layer!=='objects'){
      const valid=shiftMeasure(o,drag.handle,tx,ty);
      if(valid){
        drag.moved=JSON.stringify(measureValues(current()))!==JSON.stringify(measureValues(o));
        syncMeasure(current());
        draw();
      }
      $('hint').textContent=valid?layerHint():measureError(o);
      return;
    }
    const x=o.x+tx,y=o.y+ty;
    const enabled=$('magnet').checked && !e.altKey && (x!==o.x||y!==o.y);
    const radius=enabled?snapRadius():0;
    drag.guides=moveOnPlan(o,x,y,drag.before.plan,radius);
    const guide=drag.guides[0];
    $('hint').textContent=guide?'Snapped to wall '+(guide.wall+1):drag.hint;
    const moved=current();
    drag.moved=moved.x!==o.x||moved.y!==o.y||moved.w!==o.w||moved.h!==o.h;
    updateFields();
  }else{cx-=dx;cy-=dy;}
  draw();
};
function finishDrag(cancel){
  if(!drag) return;
  if(cancel){
    plan=drag.before.plan;
    cx=drag.cx;cy=drag.cy;
  }else if(drag.moved) remember(drag.before);
  $('hint').textContent=drag.hint;
  drag=null;
  refresh();
}
drawing.onpointercancel=e=>{if(drag?.id===e.pointerId) finishDrag(true);};
drawing.onlostpointercapture=e=>{if(drag?.id===e.pointerId) finishDrag(false);};
$('objects').onchange=e=>{selected=e.target.value;refresh();};
$('undo').onclick=()=>restore(past,future);
$('redo').onclick=()=>restore(future,past);
$('library').replaceChildren(...['walls','doors','windows',...Object.keys(shapes).sort()].map(k=>new Option(types[k]||title(k),k)));
$('library').value='sofa';
$('add').onclick=()=>edit(()=>{
  const t=$('library').value, key=types[t]?t:'items';
  const [w,h]=({walls:[2000,150],doors:[900,150],windows:[1200,150],sofa:[2000,850],bed:[1600,2000],plant:[480,480]})[t]||[1000,700];
  const x=Math.round((cx-w/2)/10)*10,y=Math.round((cy-h/2)/10)*10,at=[x,y,x+w,y+h];
  const list=plan[key]??=[];
  selected=key+'-'+list.length;
  list.push(key==='walls'?at:key==='doors'?{at,swing:'down',hinge:'left'}:key==='windows'?{at}:{type:t,at});
  if($('magnet').checked && (canvas.hidden||walking) && (key==='walls'||key==='doors')){
    const guides=moveOnPlan(current(),x,y,structuredClone(plan),snapRadius());
    if(guides.length) $('hint').textContent='Snapped to wall '+(guides[0].wall+1);
  }
});
function yaml(){
  const parts={...source};
  for(const key of [...Object.keys(types),'rooms','dimensions']){
    if(JSON.stringify(plan[key])===JSON.stringify(raw[key])) continue;
    const rows=plan[key].map(o=>'  - '+JSON.stringify(o));
    parts[key]=key+':'+(rows.length?'\n'+rows.join('\n'):' []')+'\n';
  }
  return Object.values(parts).join('\n');
}
$('export').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([yaml()],{type:'text/yaml'}));
  a.download='draft.yaml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  $('hint').textContent='Draft exported · Build with --draft to validate';
};

// Low-wall study model. Split walls at each opening before drawing the cutaway.
function cut([x,y,b,d],[l,t,r,f]){
  if(l>=b||t>=d||r<=x||f<=y) return [[x,y,b,d]];
  const a=Math.max(y,t),z=Math.min(d,f);
  return [[x,y,b,a],[x,z,b,d],[x,a,l,z],[r,a,b,z]].filter(([i,j,k,h])=>i<k&&j<h);
}
function makeModel(live=walking){
  const T=THREE, scene=new T.Scene();
  const items=records().filter(o=>o.key==='items').map(({obj,x,y,w,h})=>{
    const turn=faces.indexOf(obj.face||'down');
    return {...obj,x:x+w/2,d:y+h/2,turn,w:turn%2?h:w,l:turn%2?w:h};
  });
  const windows=(plan.windows||[]).map(o=>({...o,z0:o.sill??(o.glazed?100:900),z1:o.head??(o.glazed?M.ceil-200:M.doorH),v:o.at[3]-o.at[1]>o.at[2]-o.at[0]}));
  const doors=live?(plan.doors||[]).map(doorGeometry):[];
  const building=buildScene(T,{...M,items,plan:[],doors,windows,solid:plan.walls,
    fittings:live?M.fittings:[],hoods:live?M.hoods:[]});
  const mats=new Map();
  function mesh(geo,mat){
    if(!mats.has(mat)) mats.set(mat,new T.MeshStandardMaterial({color:building.MATS[mat]?.c||mat,side:T.DoubleSide}));
    scene.add(new T.Mesh(geo,mats.get(mat)));
  }
  for(const {geo,mat} of building.parts) mesh(geo,mat);
  if(live) mats.set('lamp',new T.MeshBasicMaterial({color:0xfff3da,side:T.DoubleSide}));
  const panels=live?[...building.panels,...building.lamps.map(l=>({...l,mat:'lamp'}))]:building.panels;
  for(const {o,u,v,mat} of panels){
    const points=[[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]].flatMap(([i,j])=>o.map((p,k)=>p+u[k]*i+v[k]*j));
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));g.computeVertexNormals();mesh(g,mat);
  }
  const shape=new T.Shape(M.outline.map(([x,y])=>new T.Vector2(x/1000,-y/1000)));
  mesh(new T.ShapeGeometry(shape).rotateX(-Math.PI/2),'floor');
  if(live){
    for(const room of plan.rooms) if(room.floor==='tile'){
      for(const [x,y,b,d] of room.rects){
        mesh(new T.PlaneGeometry((b-x)/1000,(d-y)/1000).rotateX(-Math.PI/2).translate((x+b)/2000,.002,(y+d)/2000),'tile');
      }
    }
    scene.background=new T.Color('#c9e0ed');
    mesh(new T.ShapeGeometry(shape).rotateX(-Math.PI/2).translate(0,M.ceil/1000,0),'ceil');
    const glass=new T.MeshStandardMaterial({color:0x93c6d5,transparent:true,opacity:.19,side:T.DoubleSide,depthWrite:false});
    for(const {geo} of building.glass) scene.add(new T.Mesh(geo,glass));
  }
  let walls=plan.walls;
  const holes=live?doors.map(d=>d.hole):(plan.doors||[]).map(d=>d.at);
  for(const hole of [...holes,...windows.map(w=>w.at)]) walls=walls.flatMap(w=>cut(w,hole));
  const height=live?M.ceil/1000:1.05;
  for(const [x,y,b,d] of walls){
    mesh(new T.BoxGeometry((b-x)/1000,height,(d-y)/1000).translate((x+b)/2000,height/2,(y+d)/2000),'wall');
  }
  if(live) batchSurfaces(scene);
  scene.add(new T.HemisphereLight(0xffffff,0xb1bbc4,2));
  const sun=new T.DirectionalLight(0xfff5df,2);sun.position.set(4,9,6);scene.add(sun);
  return scene;
}
let renderer,scene,angle=-.35,orbit;
const canvas=$('model');
function renderModel(){
  try{
    renderer??=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true});
    const materials=new Set();
    scene?.traverse(o=>{o.geometry?.dispose();if(o.material) materials.add(o.material);});
    for(const material of materials) material.dispose();
    scene=makeModel();paint();
  }catch(e){mode(false);$('hint').textContent='3D preview unavailable. Check WebGL support.';console.error(e);}
}
function paint(){
  if(!scene||canvas.hidden) return;
  if(walking) return paintWalk();
  const w=canvas.clientWidth,h=canvas.clientHeight,aspect=w/h;
  const range=span*.00078/zoom*Math.max(1,1/aspect);
  const camera=new THREE.OrthographicCamera(-range*aspect,range*aspect,range,-range,.01,span/100);
  const dist=span/500;
  camera.position.set(cx/1000+dist*Math.sin(angle),dist*1.5,cy/1000+dist*Math.cos(angle));
  camera.lookAt(cx/1000,0,cy/1000);
  renderer.setPixelRatio(Math.min(2,devicePixelRatio));renderer.setSize(w,h,false);renderer.render(scene,camera);
  $('scale').textContent=Math.round(zoom*100)+'% · Cutaway';
}
canvas.onpointerdown=e=>{
  if(orbit||(!view&&walking)) return;
  canvas.focus({preventScroll:true});
  orbit={id:e.pointerId,x:e.clientX,y:e.clientY,angle,yaw:view?.yaw,pitch:view?.pitch};
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove=e=>{
  if(!orbit||orbit.id!==e.pointerId) return;
  if(walking&&view){
    view.yaw=orbit.yaw+(e.clientX-orbit.x)*.006;
    view.pitch=Math.max(-1.3,Math.min(1.3,orbit.pitch-(e.clientY-orbit.y)*.006));
  }else angle=orbit.angle+(e.clientX-orbit.x)*.01;
  paint();
};
canvas.onlostpointercapture=()=>orbit=null;
function mode(preview,live=false){
  if(walking){
    stopSteps();
    clearTimeout(walkTimer);walkTimer=null;
    togglePlacement(false);
  }
  walking=live;
  orbit=null;
  walkVersion='';
  $('stage').classList.toggle('split',live);
  $('walkUI').hidden=!live;
  canvas.hidden=!preview&&!live;
  canvas.setAttribute('aria-label',live?'Live walkthrough, drag to look around':'3D cutaway, drag to orbit');
  drawing.style.display=preview?'none':'';
  if(preview && layer!=='objects'){
    layer='objects';selected='';layerUI();fields();
    $('objects').replaceChildren(new Option('Select an object',''),...records().map(o=>new Option(o.name,o.id)));
  }
  for(const [id,active] of [['plan',!preview&&!live],['preview',preview],['walk',live]]){
    $(id).setAttribute('aria-pressed',String(active));
    $(id).classList.toggle('active',active);
  }
  $('hint').textContent=live?'Drag to look · WASD or arrows on screen to walk':preview?'Drag to orbit · Doors shown as openings':layerHint();
  draw();
}
function magnify(n){
  zoom=Math.min(8,Math.max(.3,zoom*n));
  canvas.hidden||walking?draw():paint();
}
$('fit').onclick=()=>{fitDimensions();cx=X/2;cy=Y/2;angle=-.35;zoom=1;magnify(1);};
$('plus').onclick=()=>magnify(1.25);
$('minus').onclick=()=>magnify(.8);
$('plan').onclick=()=>mode(false);
$('preview').onclick=()=>mode(true);
$('stage').onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.1:1/1.1);};
window.addEventListener('resize',()=>{if(canvas.hidden||walking) draw();if(!canvas.hidden) paint();});
window.addEventListener('keydown',e=>{
  if(drag){
    if(e.key==='Escape') finishDrag(true);
    return;
  }
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();$(e.shiftKey?'redo':'undo').click();
  }
  if(e.key==='Escape'){selected='';refresh();return;}
  const direction={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(direction&&selected&&(canvas.hidden||walking)&&!e.ctrlKey&&!e.altKey&&!e.metaKey){
    e.preventDefault();
    const o=current(),step=e.shiftKey?1:+$('snap').value;
    if(layer!=='objects'){
      const before=snapshot();
      if(shiftMeasure(o,null,direction[0]*step,direction[1]*step)){
        remember(before);refresh();
      }else $('hint').textContent=measureError(o);
      return;
    }
    edit(()=>moveOnPlan(o,o.x+direction[0]*step,o.y+direction[1]*step,past.at(-1).plan,0));
  }
  if(e.key==='Delete'&&selected) $('remove')?.click();
});
setupLayers();
setupWalk();
$('title').textContent=M.name;
refresh();
