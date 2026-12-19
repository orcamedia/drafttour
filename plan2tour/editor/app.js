'use strict';
const $ = id => document.getElementById(id);
const {raw, models, shapes, source, library} = DATA;
const X = Math.max(...models.map(m => m.X)), Y = Math.max(...models.map(m => m.Y)), span = Math.max(X, Y);
let floor = 0, M = models[0]; // the floor on screen
const types = {walls:'Wall', doors:'Door', windows:'Window', items:'Furniture'};
const faces = ['down','right','up','left'];
const title = s => s.replaceAll('_',' ').replace(/^./, c => c.toUpperCase());
const escapeText = s => String(s).replace(/[&<>"]/g, c => '&#'+c.charCodeAt(0)+';');
const drawing = $('drawing');
// all is the whole document, plan the part that describes the floor on screen
let all = structuredClone(raw), plan = all.floors?.[0] || all, selected = '', zoom = 1, cx = X/2, cy = Y/2, drag;
const past = [], future = [];
const records = () => Object.keys(types).flatMap(key => (plan[key] || []).map((obj,i) => {
  const id = key+'-'+i, name = (obj.type ? title(obj.type) : types[key])+' '+(i+1);
  const points = obj.path || (obj.line && [obj.line.slice(0,2),obj.line.slice(2)]);
  if(points){ // at an angle: placed by its points, shown by the box around them
    const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys);
    return {id,key,i,obj,name,points,x,y,w:Math.max(...xs)-x,h:Math.max(...ys)-y};
  }
  const pos = Array.isArray(obj.at) ? obj.at : obj;
  const real = obj.model && library[obj.model].size, side = ['left','right'].includes(obj.face); // a model at a point has its own size
  const [rx,ry] = real ? (side?[real[2],real[0]]:[real[0],real[2]]).map(v=>v/2) : [240*(obj.size||1),240*(obj.size||1)];
  const [x,y,b,d] = pos.length===2 ? [pos[0]-rx,pos[1]-ry,pos[0]+rx,pos[1]+ry] : pos;
  return {id,key,i,obj,name,x,y,w:b-x,h:d-y};
}));
const current = () => records().find(o => o.id===selected);
function place(o,x,y,w=o.w,h=o.h) {
  const box = [x,y,x+w,y+h];
  if(o.points){
    const moved=o.points.map(p=>[p[0]+x-o.x,p[1]+y-o.y]);
    if(o.obj.path) o.obj.path=moved; else o.obj.line=moved.flat();
  }
  else if(o.key==='walls') plan.walls[o.i]=box;
  else if(o.obj.at.length===2) o.obj.at=[x+w/2,y+h/2];
  else o.obj.at=box;
}
function snapshot(){return {all:structuredClone(all),floor,selected};}
function remember(state=snapshot()){
  past.push(state);
  if(past.length>100) past.shift();
  future.length=0;
}
function restore(from,to){
  if(!from.length) return;
  to.push(snapshot());
  ({all,floor,selected}=from.pop());
  show();
}
function show(){ // after all or floor changed
  plan=all.floors?.[floor]||all; M=models[floor];
  $('floor').value=floor;
  refresh();
}
function edit(fn){remember();fn();refresh();}
function fields(){
  const o=current();
  $('fields').replaceChildren();
  if(!o) return;
  const point=o.points||o.obj.at?.length===2;
  const numeric=(key,text)=>'<label>'+text+'<input type="number" id="'+key+'" value="'+o[key]+'" step="any"></label>';
  $('fields').innerHTML='<div class="row">'+numeric('x','Left')+numeric('y','Top')+'</div>'+
    (point?'':'<div class="row">'+numeric('w','Width')+numeric('h','Depth')+'</div>')+
    '<div class="row">'+(['items','doors'].includes(o.key)&&!o.points?'<button id="rotate">Rotate</button>':'')+
    '<button id="remove">Delete</button></div>';
  for(const k of ['x','y','w','h']) if($(k)) $(k).onchange=()=>{
    const v={...o,[k]:$(k).valueAsNumber};
    if(![v.x,v.y,v.w,v.h].every(Number.isFinite)||v.w<=0||v.h<=0){
      $('hint').textContent='Use numbers and positive sizes.';fields();return;
    }
    edit(()=>place(o,v.x,v.y,v.w,v.h));
  };
  if($('rotate')) $('rotate').onclick=()=>edit(()=>{
    const a=o.obj;
    if(o.key==='doors'){
      a.swing=faces[(faces.indexOf(a.swing)+1)%4];
      if(!a.double) a.hinge=({left:'bottom',bottom:'right',right:'top',top:'left'})[a.hinge];
    } else a.face=faces[(faces.indexOf(a.face||'down')+1)%4];
    place(o,o.x+(o.w-o.h)/2,o.y+(o.h-o.w)/2,o.h,o.w);
  });
  $('remove').onclick=()=>edit(()=>{plan[o.key].splice(o.i,1);selected='';});
}
function refresh(){
  $('undo').disabled=!past.length;
  $('redo').disabled=!future.length;
  $('objects').replaceChildren(new Option('Select an object',''),...records().map(o=>new Option(o.name,o.id)));
  $('objects').value=selected;
  fields();
  draw();
}
// How far a point lies from a straight piece of wall, and how far along it.
function beside([x,y],[a,b],[c,d]){
  const l=Math.hypot(c-a,d-b)||1, along=((x-a)*(c-a)+(y-b)*(d-b))/l;
  return {l,along,off:Math.abs((x-a)*(d-b)-(y-b)*(c-a))/l};
}
const pieces = w => (w.path||[]).slice(1).map((q,i)=>[w.path[i],q]);
// A wall has its own thickness. An opening given as a line takes it from the wall it sits in.
function thickness(o){
  if(o.key==='walls') return o.obj.thickness||100;
  if(o.obj.thickness) return o.obj.thickness;
  const mid=[o.x+o.w/2,o.y+o.h/2];
  let best=250,t=100;
  for(const w of plan.walls){
    if(Array.isArray(w)){
      const off=Math.hypot(Math.max(w[0]-mid[0],0,mid[0]-w[2]),Math.max(w[1]-mid[1],0,mid[1]-w[3]));
      if(off<best){best=off;t=Math.min(w[2]-w[0],w[3]-w[1]);}
    }else for(const [p,q] of pieces(w)){
      const {l,along,off}=beside(mid,p,q);
      if(along>-1&&along<l+1&&off<best){best=off;t=w.thickness||100;}
    }
  }
  return t;
}
function symbol(o){
  const {key,obj:a,x,y,w,h}=o;
  if(o.points){
    const line=(color,width)=>`<polyline points="${o.points.join(' ')}" fill="none" stroke="${color}" stroke-width="${width}"/>`, t=thickness(o);
    return key==='walls'?line('#203c50',t):key==='windows'?line('#a6e1f8',t)+line('#297da1',16):line('#49687b',t+30)+line('#fff',t+32)+line('#49687b',18);
  }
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
  return `<g transform="rotate(${a.angle||0} ${x+w/2} ${y+h/2})">`+rect(a.type==='plant'?'#d6ecde':a.type==='rug'?'#f2e9da':'#e1e9ec')+
    `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${-90*turn}) scale(${sx} ${sy})" d="${exact?original.svg+original.detail:shapes[a.type]}" fill="none" stroke="#446273" stroke-width="15"/></g>`;
}
function draw(){
  if(drawing.hidden===true || $('preview').classList.contains('active')) return renderModel();
  const pad=span*.12, W=(X+2*pad)/zoom,H=(Y+2*pad)/zoom;
  drawing.setAttribute('viewBox',[cx-W/2,cy-H/2,W,H].join(' '));
  const list=records().sort((a,b)=>(a.obj.type==='rug'?-1:0)-(b.obj.type==='rug'?-1:0));
  const o=current();
  const label=(x,y,s)=>`<text x="${x}" y="${y}" pointer-events="none" text-anchor="middle" fill="#29465a" font-family="Menlo,monospace" font-size="${span*.017}" stroke="white" stroke-width="50" paint-order="stroke">${escapeText(s)}</text>`;
  drawing.innerHTML=`<defs><pattern id="grid" width="500" height="500" patternUnits="userSpaceOnUse"><path d="M500 0H0V500" stroke="#b8cbd6" stroke-width="9" fill="none"/></pattern></defs>
    <polygon points="${M.outline.join(' ')}" fill="white" stroke="#9badb9" stroke-width="12"/>
    <rect x="${-span*5}" y="${-span*5}" width="${span*11}" height="${span*11}" fill="url(#grid)"/>`+
    M.columns.map(([x,y,w,h])=>`<rect x="${x-w/2}" y="${y-h/2}" width="${w}" height="${h}" fill="#516475"/>`).join('')+
    M.partitions.map(({pose,line:[x,y],v,segs})=>`<g transform="${pose?`translate(${pose[0]} ${pose[1]}) rotate(${pose[2]})`:''}">`+segs.map(([a,b])=>`<path d="M${v?x:a} ${v?a:y}L${v?x:b} ${v?b:y}" stroke="#6198ac" stroke-width="34"/>`).join('')+'</g>').join('')+
    M.stairs.map(q=>`<path d="${q.symbol.map(([a,b,c,d])=>`M${a} ${b}L${c} ${d}`).join('')}" stroke="#8fa3b0" stroke-width="18" fill="none"/>`).join('')+
    M.voids.map(q=>`<polygon points="${q.ring.join(' ')}" fill="#dfe7ec" stroke="#8fa3b0" stroke-width="18" stroke-dasharray="90 60"/>`).join('')+
    list.map(q=>`<g data-id="${q.id}"><title>${q.name}</title>${symbol(q)}</g>`).join('')+
    M.rooms.map(r=>label(...r.pin,r.name)).join('')+
    label(X/2,-span*.034,X+' mm')+label(-span*.059,Y/2,Y+' mm')+
    (o?`<rect pointer-events="none" x="${o.x}" y="${o.y}" width="${o.w}" height="${o.h}" fill="#00ae9726" stroke="#008977" stroke-width="3" vector-effect="non-scaling-stroke"/>`:'');
  $('scale').textContent=Math.round(zoom*100)+'% · 500 mm grid';
}
const point=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(drawing.getScreenCTM().inverse());
drawing.onpointerdown=e=>{
  if(drag||e.button!==0) return;
  selected=e.target.closest('[data-id]')?.dataset.id||'';
  drag={id:e.pointerId,p:point(e),o:current(),before:snapshot(),cx,cy};
  drawing.setPointerCapture(e.pointerId);
  refresh();
};
drawing.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId) return;
  const p=point(e), {o}=drag, step=+$('snap').value;
  const dx=p.x-drag.p.x,dy=p.y-drag.p.y;
  if(o){
    const x=o.x+Math.round(dx/step)*step,y=o.y+Math.round(dy/step)*step;
    if(x===o.x&&y===o.y&&!drag.moved) return;
    place(o,x,y);drag.moved=true;fields();
  }else{cx-=dx;cy-=dy;}
  draw();
};
drawing.onlostpointercapture=()=>{if(drag?.moved) remember(drag.before);drag=null;refresh();};
$('objects').onchange=e=>{selected=e.target.value;refresh();};
$('undo').onclick=()=>restore(past,future);
$('redo').onclick=()=>restore(future,past);
$('library').replaceChildren(...['walls','doors','windows',...Object.keys(shapes).filter(k=>k!=='chair').sort()].map(k=>new Option(types[k]||title(k),k)));
$('library').value='sofa';
$('add').onclick=()=>edit(()=>{
  const t=$('library').value, key=types[t]?t:'items';
  const [w,h]=({walls:[2000,150],doors:[900,150],windows:[1200,150],sofa:[2000,850],bed:[1600,2000],plant:[480,480]})[t]||[1000,700];
  const x=Math.round((cx-w/2)/10)*10,y=Math.round((cy-h/2)/10)*10,at=[x,y,x+w,y+h];
  const list=plan[key]??=[];
  selected=key+'-'+list.length;
  list.push(key==='walls'?at:key==='doors'?{at,swing:'down',hinge:'left'}:key==='windows'?{at}:{type:t,at});
});
function section(now,before,text){ // the settings of a plan or of one floor, rewriting only the lists that changed
  const parts={...text};
  for(const key of Object.keys(types)){
    if(JSON.stringify(now[key])===JSON.stringify(before[key])) continue;
    const rows=now[key].map(o=>'  - '+JSON.stringify(o));
    parts[key]=key+':'+(rows.length?'\n'+rows.join('\n'):' []')+'\n';
  }
  return Object.values(parts);
}
function yaml(){
  if(!all.floors) return section(all,raw,source.plan).join('\n');
  const floors='floors:\n'+all.floors.map((f,i)=>'  - '+section(f,raw.floors[i],source.floors[i]).join('').trimEnd().replaceAll('\n','\n    ')+'\n').join('\n');
  return Object.values({...source.plan,floors}).join('\n');
}
let saved=yaml();
window.addEventListener('beforeunload',e=>{if(yaml()!==saved){e.preventDefault();e.returnValue='';}});
$('export').onclick=()=>{
  const a=document.createElement('a');
  saved=yaml();
  a.href=URL.createObjectURL(new Blob([saved],{type:'text/yaml'}));
  a.download='draft.yaml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  $('hint').textContent='Draft exported · Build with --draft to validate';
};

// Low-wall study model. Split walls at each opening before drawing the cutaway.
function cut([x,y,b,d],[l,t,r,f]){
  if(l>=b||t>=d||r<=x||f<=y) return [[x,y,b,d]];
  const a=Math.max(y,t),z=Math.min(d,f);
  return [[x,y,b,a],[x,z,b,d],[x,a,l,z],[r,a,b,z]].filter(([i,j,k,h])=>i<k&&j<h);
}
// An opening that runs straight across or down, also when it is given as a line.
function flat(o){
  if(o.at) return o.at;
  const [a,b,c,d]=o.line;
  if(a!==c&&b!==d) return null;
  const t=thickness(records().find(q=>q.obj===o))/2;
  return a===c?[a-t,Math.min(b,d),a+t,Math.max(b,d)]:[Math.min(a,c),b-t,Math.max(a,c),b+t];
}
// The parts of one straight piece of an angled wall that are left beside its openings, measured along it.
function solidParts(p,q,t,openings){
  const {l}=beside(p,p,q), gaps=[];
  for(const o of openings){
    const [a,b,c,d]=o.at||o.line;
    const mid=beside([(a+c)/2,(b+d)/2],p,q);
    if(mid.off>t/2+60||mid.along<0||mid.along>l) continue;
    const ends=(o.at?[[a,b],[c,b],[c,d],[a,d]]:[[a,b],[c,d]]).map(e=>beside(e,p,q).along);
    gaps.push([Math.min(...ends),Math.max(...ends)]);
  }
  const parts=[];
  let from=-t/2;
  for(const [a,b] of gaps.sort((a,b)=>a[0]-b[0])){if(a>from) parts.push([from,a]);from=Math.max(from,b);}
  if(l+t/2>from) parts.push([from,l+t/2]);
  return parts;
}
function makeModel(){
  const T=THREE, scene=new T.Scene();
  const items=records().filter(o=>o.key==='items').map(({obj,x,y,w,h})=>{
    const turn=faces.indexOf(obj.face||'down');
    return {angle:0,...obj,x:x+w/2,d:y+h/2,turn,w:turn%2?h:w,l:turn%2?w:h};
  });
  const windows=(plan.windows||[]).map(o=>{
    const at=flat(o);
    if(at) return {...o,at};
    const [a,b,c,d]=o.line, l=Math.hypot(c-a,d-b)/2, t=thickness(records().find(q=>q.obj===o))/2;
    return {...o,pose:[(a+c)/2,(b+d)/2,Math.atan2(d-b,c-a)*180/Math.PI],at:[-l,-t,l,t]};
  }).map(o=>({...o,z0:o.sill??(o.glazed?100:900),z1:o.head??M.doorH,v:o.at[3]-o.at[1]>o.at[2]-o.at[0]}));
  const building=buildScene(T,{...M,items:ownItems(items),plan:[],doors:[],windows,solid:plan.walls.filter(Array.isArray),fittings:[],hoods:[],slab:null});
  const mats=new Map();
  function mesh(geo,mat){
    if(!mats.has(mat)) mats.set(mat,new T.MeshStandardMaterial({color:building.MATS[mat]?.c||mat,side:T.DoubleSide}));
    scene.add(new T.Mesh(geo,mats.get(mat)));
  }
  for(const {geo,mat} of building.parts) mesh(geo,mat);
  for(const {geo,p,matrix} of buildThings(T,{items},library)) mesh(geo.clone().applyMatrix4(matrix),p.mean);
  for(const {o,u,v,mat} of building.panels){
    const points=[[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]].flatMap(([i,j])=>o.map((p,k)=>p+u[k]*i+v[k]*j));
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));g.computeVertexNormals();mesh(g,mat);
  }
  const ring=points=>points.map(([x,y])=>new T.Vector2(x/1000,-y/1000));
  for(const [outer,...holes] of M.floor){ // the floor is open where stairs come up
    const shape=new T.Shape(ring(outer));
    shape.holes=holes.map(h=>new T.Path(ring(h)));
    mesh(new T.ShapeGeometry(shape).rotateX(-Math.PI/2),'floor');
  }
  const openings=[...(plan.doors||[]),...(plan.windows||[])];
  let walls=plan.walls.filter(Array.isArray);
  for(const o of openings){const at=flat(o);if(at) walls=walls.flatMap(w=>cut(w,at));}
  for(const w of plan.walls) for(const [p,q] of pieces(w)){
    const t=w.thickness||100, turn=Math.atan2(q[1]-p[1],q[0]-p[0]);
    for(const [a,b] of solidParts(p,q,t,openings)){
      mesh(new T.BoxGeometry((b-a)/1000,1.05,t/1000).translate((a+b)/2000,.525,0).rotateY(-turn).translate(p[0]/1000,0,p[1]/1000),'wall');
    }
  }
  for(const [x,y,b,d] of walls){
    mesh(new T.BoxGeometry((b-x)/1000,1.05,(d-y)/1000).translate((x+b)/2000,.525,(y+d)/2000),'wall');
  }
  scene.add(new T.HemisphereLight(0xffffff,0xb1bbc4,2));
  const sun=new T.DirectionalLight(0xfff5df,2);sun.position.set(4,9,6);scene.add(sun);
  return scene;
}
let renderer,scene,angle=-.35,orbit;
const canvas=$('model');
function renderModel(){
  try{
    renderer??=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true});
    scene?.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});
    scene=makeModel();paint();
  }catch(e){mode(false);$('hint').textContent='3D preview unavailable. Check WebGL support.';console.error(e);}
}
function paint(){
  if(!scene||canvas.hidden) return;
  const w=canvas.clientWidth,h=canvas.clientHeight,aspect=w/h;
  const range=span*.00078/zoom*Math.max(1,1/aspect);
  const camera=new THREE.OrthographicCamera(-range*aspect,range*aspect,range,-range,.01,span/100);
  const dist=span/500;
  camera.position.set(cx/1000+dist*Math.sin(angle),dist*1.5,cy/1000+dist*Math.cos(angle));
  camera.lookAt(cx/1000,0,cy/1000);
  renderer.setPixelRatio(Math.min(2,devicePixelRatio));renderer.setSize(w,h,false);renderer.render(scene,camera);
  $('scale').textContent=Math.round(zoom*100)+'% · Cutaway';
}
canvas.onpointerdown=e=>{orbit=[e.clientX,angle];canvas.setPointerCapture(e.pointerId);};
canvas.onpointermove=e=>{if(orbit){angle=orbit[1]+(e.clientX-orbit[0])*.01;paint();}};
canvas.onlostpointercapture=()=>orbit=null;
function mode(preview){
  canvas.hidden=!preview;
  drawing.style.display=preview?'none':'';
  $('plan').classList.toggle('active',!preview);
  $('preview').classList.toggle('active',preview);
  $('hint').textContent=preview?'Drag to orbit · Doors shown as openings':'Drag an object to move · Drag empty space to pan';
  draw();
}
function magnify(n){
  zoom=Math.min(8,Math.max(.3,zoom*n));
  canvas.hidden?draw():paint();
}
$('fit').onclick=()=>{cx=X/2;cy=Y/2;angle=-.35;zoom=1;magnify(1);};
$('plus').onclick=()=>magnify(1.25);
$('minus').onclick=()=>magnify(.8);
$('plan').onclick=()=>mode(false);
$('preview').onclick=()=>mode(true);
$('stage').onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.1:1/1.1);};
window.addEventListener('resize',paint);
window.addEventListener('keydown',e=>{
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();$(e.shiftKey?'redo':'undo').click();
  }
  if(e.key==='Delete'&&selected) $('remove').click();
});
$('floor').onchange=e=>{floor=+e.target.value;selected='';show();};
$('floor').replaceChildren(...models.map((m,i)=>new Option(m.title||'Floor '+(i+1),i)));
$('floor').hidden=models.length<2;
$('title').textContent=DATA.name;
show();
