// The mirror image of what is chosen, of a floor or of every floor: for the unit on the other side of a corridor, and for
// a kitchen with its corner on the other hand. k is the way that turns around: 0 for left and right, 1 for top and bottom.
// sum is twice the line that stays where it is. Everything keeps its id, and doing it twice gives the plan back.
const OTHER_SIDE={left:'right',right:'left',slide_left:'slide_right',slide_right:'slide_left',top_left:'top_right',top_right:'top_left',bottom_left:'bottom_right',bottom_right:'bottom_left'};
const otherSide=v=>OTHER_SIDE[v]||v;
function mirrorOf(sum,k){
  const point=p=>p.map((v,n)=>n===k?tenth(sum-v):v), line=q=>[...point(q.slice(0,2)),...point(q.slice(2))];
  const box=([a,b,c,d])=>{const [x,y]=point([a,b]), [u,v]=point([c,d]);return [Math.min(x,u),Math.min(y,v),Math.max(x,u),Math.max(y,v)];};
  const turned=k?{up:'down',down:'up',top:'bottom',bottom:'top'}:{left:'right',right:'left'};
  return {sum,k,point,line,box,at:q=>q.length===2?point(q):box(q),side:v=>turned[v]||v};
}
// ---------- cabinets. A row is written from left to right as you face it, so its mirror image is written from the other end
function mirroredRows(run){
  const out={...run}, wide=row=>row.reduce((n,u)=>n+cabinetUnit(u)[1],0);
  if(Array.isArray(run.model)) out.model=[...run.model].reverse();
  if(Array.isArray(run.above)){ // it starts at the left. What it leaves free at the right end is free at the left now
    const free=Array.isArray(run.model)?tenth(wide(run.model)-wide(run.above)):0;
    out.above=[...(free>.5?[free]:[]),...[...run.above].reverse()];
    while(out.above.length>1&&typeof out.above.at(-1)==='number'&&out.above.at(-1)>0) out.above.pop(); // a 0 keeps a corner open, so it stays
  }
  return out;
}
// Whether a model differs from its own mirror image, as a corner sofa or a fridge with its handles on one side does. Seen from above, on a grid.
const handOf={};
function oneHanded(name){
  const model=library[name], n=16;
  if(!model) return false;
  if(name in handOf) return handOf[name];
  const [w,h,l]=model.size.map(v=>v/1000), tops=new Float32Array(n*n), cell=(v,all)=>Math.min(n-1,Math.max(0,Math.floor((v/all+.5)*n)));
  for(const {geo} of modelParts(THREE,model)){
    const p=geo.attributes.position.array, q=geo.index.array;
    for(let i=0;i<q.length;i+=3) for(const [u,v] of [[1/3,1/3],[.6,.2],[.2,.6],[.2,.2],[.05,.05],[.9,.05],[.05,.9]]){
      const [x,y,z]=[0,1,2].map(k=>p[q[i]*3+k]*(1-u-v)+p[q[i+1]*3+k]*u+p[q[i+2]*3+k]*v), at=cell(z,l)*n+cell(x,w);
      tops[at]=Math.max(tops[at],y/h);
    }
    geo.dispose();
  }
  let off=0;
  for(let i=0;i<n;i++) for(let j=0;j<n;j++) off+=Math.abs(tops[i*n+j]-tops[i*n+n-1-j]);
  return handOf[name]=off/n/n>(DATA.catalog[name]?.group==='Lighting'?.08:.12); // the arms of a lamp are thin
}
// The other hand of a piece of furniture, wherever it stands.
function otherHand(item){
  let {left,right,...out}=item;
  if(Array.isArray(item.model)){
    out=mirroredRows(out);
    if(right) out.left=mirroredRows(right);
    if(left) out.right=mirroredRows(left);
    if(item.island?.model) out.island=mirroredRows(item.island);
    return out;
  }
  if(item.flipped) delete out.flipped;
  else if(typeof item.model==='string'&&(item.type!=='decor'||DATA.catalog[item.model]?.group==='Lighting')&&oneHanded(item.model)) out.flipped=true; // other decor has pictures and letters on it, and nobody makes a kettle for each hand
  if(item.drawers) out.drawers=otherSide(item.drawers);
  if(item.type==='shower'&&!item.model){
    if(item.glass) out.glass=Array.isArray(item.glass)?item.glass.map(otherSide):otherSide(item.glass);
    if([item.glass??'front'].flat().includes('front')){if((item.opening||'right')==='right') out.opening='left';else delete out.opening;}
  }
  return out;
}
// A corner sofa as the drawings show it, the same as corner_sofa in symbols.py. Nothing for other furniture.
function cornerSofa(item,w,l){
  const side=item.type==='sofa'&&DATA.catalog[item.model]?.long;
  if(!side) return null;
  const k=(side==='right')!==!!item.flipped?1:-1, c=w/2-.36*w, y=-.1*l, r=Math.min(90,.15*w,.15*l), at=(u,v)=>tenth(k*u)+' '+tenth(-v), n=Math.max(1,Math.round((c+w/2-172)/700));
  const round=(u,v)=>`A${tenth(r)} ${tenth(r)} 0 0 ${k>0?0:1} ${at(u,v)}`, line=(p,q,u,v)=>'M'+at(p,q)+'L'+at(u,v);
  return {svg:'M'+at(-w/2+r,y)+'L'+at(c,y)+'L'+at(c,-l/2+r)+round(c+r,-l/2)+'L'+at(w/2-r,-l/2)+round(w/2,-l/2+r)+'L'+at(w/2,l/2-r)+round(w/2-r,l/2)+'L'+at(-w/2+r,l/2)+round(-w/2,l/2-r)+'L'+at(-w/2,y+r)+round(-w/2+r,y),
    detail:line(-w/2+172,y,-w/2+172,l/2)+line(w/2-172,y,w/2-172,l/2)+line(w/2-172,y,w/2,y)+line(-w/2+172,l/2-175,w/2-172,l/2-175)+
      Array.from({length:n},(_,i)=>c+(-w/2+172-c)*i/n).map(x=>line(x,y,x,l/2-175)).join('')};
}
// ---------- one object of a plan
const otherShape=s=>{ // the other hand of an outline
  if(!Array.isArray(s)) return Object.entries(SHAPE_FLIP).flatMap(([a,b])=>a===s?[b]:b===s?[a]:[])[0]||s;
  const xs=s.map(p=>p[0]), sum=Math.min(...xs)+Math.max(...xs);return s.map(([x,y])=>[tenth(sum-x),y]);
};
function namedShape(points,w,h){ // an outline that is one of the ready shapes goes by its name: twice mirrored is what it was
  const same=q=>q.length===points.length&&q.every(p=>points.some(r=>gapTo(p,r)<1));
  return Object.keys(WINDOW_SHAPES).find(name=>name!=='oval'&&same(shapePoints(name,w,h)))||points;
}
function mirroredSky(o,m){ // its outline and panes are written as on the plan
  const out={...o,at:m.box(o.at)}, key=m.k?'rows':'columns';
  if(Array.isArray(o[key])) out[key]=[...o[key]].reverse();
  if(o.shape&&!m.k) out.shape=otherShape(o.shape);
  if(o.shape&&m.k&&o.shape!=='oval'){const [a,b,c,d]=o.at;out.shape=namedShape(shapePoints(o.shape,c-a,d-b).map(([x,y])=>[x,tenth(d-b-y)]).reverse(),c-a,d-b);}
  return out;
}
function mirroredOpening(o,key,m){
  const out={...o,...(o.at?{at:m.box(o.at)}:{}),...(o.line?{line:m.line(o.line)}:{})};
  for(const name of ['swing','hinge','inside']) if(o[name]) out[name]=m.side(o[name]);
  if(o.curtains?.side) out.curtains={...o.curtains,side:m.side(o.curtains.side)};
  if(key==='windows'){ // its panes are written as seen from inside
    if(Array.isArray(o.columns)) out.columns=[...o.columns].reverse();
    if(Array.isArray(o.opens)) out.opens=Array.isArray(o.opens[0])?o.opens.map(r=>r.map(otherSide).reverse()):o.opens.map(otherSide).reverse();
    else if(o.opens) out.opens=otherSide(o.opens);
    if(o.shape) out.shape=otherShape(o.shape);
  }
  return out;
}
function mirroredObject(key,was,m){
  if(key==='partitions') return structuredClone(partitionWith(was,m.point(was.line.slice(0,2)),m.point(was.line.slice(2)),gapsOf(was)));
  if(key==='walls'){
    if(Array.isArray(was)) return keepWallId(was,m.box(was));
    const path=was.path.map(m.point);
    return {...structuredClone(was),path:was.bow?path.reverse():path}; // a curve stands out to the right of its direction, so it runs the other way
  }
  if(key==='doors'||key==='windows') return structuredClone(mirroredOpening(was,key,m));
  const out=otherHand({...was,at:m.at(was.at)}), face=was.face||'down', now=m.side(face);
  if(now!==face) out.face=now;
  if(was.angle) out.angle=-was.angle;
  return structuredClone(mirroredLight(out));
}
// ---------- everything a floor holds
const mirroredSections=(list,m)=>list.map(s=>({...s,at:m.line(s.at),look:m.side(s.look)})); // where the sections are cut
const mirroredStart=(s,m)=>({...s,...Object.fromEntries(['at','look'].filter(n=>s[n]).map(n=>[n,m.point(s[n])]))});
const mirroredRotation=o=>o.rotation?{rotation:tenth((360-o.rotation)%360)}:{};
function mirroredPlan(level,m){
  const out={...level}, each=(key,fn)=>{if(level[key]) out[key]=level[key].map(fn);}, turns=(o,name)=>o[name]?{[name]:m.side(o[name])}:{};
  out.outline=level.outline.map(m.point);
  for(const key of ['walls','doors','windows','partitions','items']) each(key,o=>mirroredObject(key,o,m));
  each('columns',c=>{const [x,y,...size]=c;return keepWallId(c,[...m.point([x,y]),...size]);});
  each('hoods',o=>({...o,at:m.box(o.at),...turns(o,'door')}));
  each('canopies',o=>({...o,at:m.box(o.at),face:m.side(o.face)}));
  each('niches',o=>({...o,at:m.box(o.at),face:m.side(o.face)}));
  each('signs',o=>({...o,at:m.point(o.at),face:m.side(o.face)})); // the text still reads from left to right
  each('lifts',o=>({...o,at:m.box(o.at),...turns(o,'door'),...turns(o,'second_door'),...(o.opens&&{opens:o.opens.map(s=>s==='both'?s:m.side(s))})}));
  each('ceiling_openings',o=>mirroredSky(o,m));
  each('stairs',o=>{
    const s={...o,at:m.box(o.at),up:m.side(o.up),...turns(o,'leave')};
    if((o.shape||'straight')!=='straight'||o.turn){if((o.turn||'right')==='right') s.turn='left';else delete s.turn;}
    return s;
  });
  for(const key of ['labels','services']) each(key,o=>({...o,...(o.at?{at:m.at(o.at)}:{}),...(o.line?{line:m.line(o.line)}:{}),...(key==='labels'&&o.to?{to:m.point(o.to)}:{})}));
  each('fittings',o=>{
    const f=mirroredFitting(o,m);
    if(o.type==='track'&&(o.line[0]===o.line[2]?1:0)===m.k){if(o.flipped) delete f.flipped;else f.flipped=true;} // each spot is beside its light, on the other side now
    return f;
  });
  each('cladding',points=>keepWallId(points,points.map(m.point)));
  for(const key of ['levels','level_steps']) each(key,o=>({...o,...(o.at?{at:m.box(o.at)}:{}),...(o.shape?{shape:o.shape.map(m.point)}:{}),...turns(o,'up')}));
  each('railings',o=>({...o,...(o.line?{line:m.line(o.line)}:{}),...(o.path?{path:o.path.map(m.point)}:{})}));
  each('rooms',r=>{
    const c=r.ceiling, sloped=c&&typeof c==='object';
    return {...r,...(r.rects?{rects:r.rects.map(m.box)}:{}),...(r.shape?{shape:r.shape.map(m.point)}:{}),...(sloped?{ceiling:{...c,...turns(c,'rise'),...(c.over?{over:m.box(c.over)}:{})}}:{}),
      ...(floorFinish(r)?{floor:{...r.floor,...mirroredRotation(r.floor)}}:{}),
      ...Object.fromEntries(['pin','stand','look'].filter(n=>r[n]).map(n=>[n,m.point(r[n])])),...movedCamera(r,m.point)};
  });
  const [x0,y0,x1,y1]=bounds(level.outline);
  each('dimensions',o=>{
    if(o.between){const [a,b,c,d]=m.line(o.between);return {...o,between:[c,d,a,b]};} // from its other end, so that it stays on the same side of what it measures
    const key=o.down?'down':'across', along=o.down?1:0;
    if(along===m.k) return {...o,[key]:o[key].map(v=>tenth(m.sum-v)).reverse(),...(Array.isArray(o.from)?{from:[...o.from].reverse()}:{})};
    const far=along?x1:y1, near=along?x0:y0, flip=v=>tenth(m.sum-v), from=o.from??(o.line>=near&&o.line<=far?near:undefined); // one inside the building starts at its left or top edge
    return {...o,line:flip(o.line),...(from===undefined?{}:{from:Array.isArray(from)?from.map(flip):flip(from)})};
  });
  each('wall_finishes',o=>({...o,...(o.line?{line:m.line(o.line)}:{}),...turns(o,'face'),...mirroredRotation(o),...(o.corners?{corners:Array.isArray(o.corners)?o.corners.map(otherSide):otherSide(o.corners)}:{})}));
  if(level.finishes) out.finishes=Object.fromEntries(Object.entries(level.finishes).map(([name,f])=>[name,{...f,...mirroredRotation(f)}]));
  if(level.start) out.start=mirroredStart(level.start,m);
  if(level.outside) out.outside=mirroredOutside(level.outside,m);
  if(level.sections) out.sections=mirroredSections(level.sections,m);
  if(level.context) out.context=Object.fromEntries(Object.entries(level.context).map(([key,list])=>[key,(list||[]).map(v=>{
    if(key!=='arcs') return key==='rects'?m.box(v):m.line(v);
    const turn=a=>((m.k?0:180)-a+720)%360;
    return [...m.point(v.slice(0,2)),v[2],turn(v[4]),turn(v[3])];
  })]));
  return out;
}
function mirroredFitting(o,m){ // their lines are written from left to right and from top to bottom
  return mirroredLight({...o,...(o.at?{at:m.at(o.at)}:{}),...(o.line?{line:m.box(o.line)}:{})},m.k===1);
}
// What the editor keeps of a floor beside its plan. Stairs and the openings above them are worked out again by rebuildLevels.
function mirroredModel(level,m){
  const rings=list=>list?.map(poly=>poly.map(ring=>ring.map(m.point))), outline=level.outline.map(m.point), [,,X,Y]=bounds(outline);
  return {...level,X,Y,outline,floor:rings(level.floor),roof:rings(level.roof),shellUnion:rings(level.shellUnion),slab:level.slab&&{...level.slab,polys:rings(level.slab.polys),over:rings(level.slab.over)},
    columns:level.columns.map(([x,y,...size])=>[...m.point([x,y]),...size]),hoods:level.hoods.map(o=>({...o,at:m.box(o.at)})),fittings:level.fittings.map(o=>mirroredFitting(o,m)),
    rooms:level.rooms.map(r=>({...r,...(r.rects?{rects:r.rects.map(m.box)}:{}),...(r.poly?{poly:r.poly.map(m.point)}:{}),...Object.fromEntries(['pin','spot','look'].filter(n=>r[n]).map(n=>[n,m.point(r[n])]))})),
    ...(level.found?{found:level.found.map(s=>({...s,at:m.box(s.at),...Object.fromEntries(['up','leave','door'].filter(n=>s[n]).map(n=>[n,m.side(s[n])])),...(s.turn?{turn:s.turn==='left'?'right':'left'}:{})}))}:{}),start:level.start&&mirroredStart(level.start,m)};
}
// The drawing that the plan was traced from, turned around with it. Nothing when it is not a picture that the page holds.
async function mirroredReference(ref,m){
  if(!isRaster(ref.image)) return null;
  const image=new Image();
  image.src=ref.image;
  await image.decode();
  const w=image.naturalWidth, h=image.naturalHeight, sheet=document.createElement('canvas'), ink=sheet.getContext('2d');
  sheet.width=w;sheet.height=h;
  if(m.k){ink.translate(0,h);ink.scale(1,-1);}else{ink.translate(w,0);ink.scale(-1,1);}
  ink.drawImage(image,0,0);
  return {...ref,image:sheet.toDataURL(ref.image.slice(5,ref.image.indexOf(';')),.92),origin_px:ref.origin_px.map((v,n)=>n===m.k?[w,h][n]-v-m.sum/ref.mm_per_px:v)};
}
// ---------- commands
const mirrorWord=k=>k?'top to bottom':'left to right';
// What is chosen, about its own middle. Doors and windows of a wall or a partition go along. Rooms stay, as when it is turned.
function mirrorChosen(k){
  const list=chosen();
  if(!list.length) return;
  const before=snapshot(), original=planIn(before), ids=new Set(list.map(o=>o.id)), box=spanOf(list), m=mirrorOf(box[k]+box[k+2],k);
  for(const o of list){
    if(o.key==='walls') for(const key of ['doors','windows']) (original[key]||[]).forEach((q,n)=>{if(rides(original.walls[o.i],q,original.walls)) ids.add(key+'-'+n);});
    if(o.key==='walls') ridingNiches(original.walls[o.i],original).forEach(id=>ids.add(id));
    if(o.key==='partitions') for(const {i} of doorsIn(original.partitions[o.i],original)) ids.add('doors-'+i);
  }
  for(const id of ids){
    const cut=id.lastIndexOf('-'), key=id.slice(0,cut), i=+id.slice(cut+1);
    plan[key][i]=mirroredObject(key,original[key][i],m);
  }
  pickedAs=null;
  remember(before);refresh();
  $('hint').textContent=(list.length>1?countOf(list.length)+' mirrored ':list[0].name+' mirrored ')+mirrorWord(k);
}
let mirroring=false;
// This floor, or every floor about one line, so that stairs, lifts and walls stay above each other.
async function mirrorFloor(k,every=true){
  if(mirroring) return;
  const doc=all, was=models, one=!!all.floors&&!every&&all.floors.length>1, levels=all.floors||[all], at=floor;
  const [lo,hi]=[Math.min,Math.max].map(f=>f(...(one?[levels[at]]:levels).flatMap(l=>l.outline.map(p=>p[k])))), m=mirrorOf(lo+hi,k), touched=i=>!one||i===at;
  let lost=false;
  mirroring=true;
  try{
    const refs=await Promise.all(levels.map((l,i)=>touched(i)&&l.reference?mirroredReference(l.reference,m).catch(()=>null):l.reference));
    if(all!==doc||models!==was||floor!==at) return $('hint').textContent='The plan changed meanwhile. Mirror it again';
    const next=levels.map((l,i)=>{
      if(!touched(i)) return l;
      const out=mirroredPlan(l,m);
      if(l.reference){if(refs[i]) out.reference=refs[i];else{delete out.reference;lost=true;}}
      return out;
    }), bases=models.map((b,i)=>touched(i)?mirroredModel(b,m):b);
    const rebuilt=all.floors?rebuildLevels(next,bases):bases;
    remember();
    all=all.floors?{...all,floors:next,...(all.start&&touched(0)?{start:mirroredStart(all.start,m)}:{}),...(all.outside&&!one?{outside:mirroredOutside(all.outside,m)}:{}),...(all.sections&&!one?{sections:mirroredSections(all.sections,m)}:{})}:next[0];
    models=rebuilt;selected='';picked=[];pickedAs=null;tracing=false;firstPoint=null;
    show();
    const apart=one&&(levels.some(l=>l.lifts?.length)||levels[at].stairs?.length||levels[at-1]?.stairs?.length);
    $('hint').textContent=(one||levels.length<2?'Floor':'All floors')+' mirrored '+mirrorWord(k)+(lost?' · The tracing image could not be mirrored and was taken off':'')+(apart?' · Check that stairs and lifts still meet the other floors':'');
  }catch(error){$('hint').textContent=error.message;
  }finally{mirroring=false;}
}
const mirrorButtons=()=>'<button id="mirrorAcross" title="Mirror left to right (Shift+H)" aria-label="Mirror left to right">Mirror ↔</button><button id="mirrorDown" title="Mirror top to bottom (Shift+V)" aria-label="Mirror top to bottom">Mirror ↕</button>';
function wireMirror(){
  if(!$('mirrorAcross')) return;
  $('mirrorAcross').onclick=()=>mirrorChosen(0);
  $('mirrorDown').onclick=()=>mirrorChosen(1);
}
function setupMirror(){
  $('mirrorFloorAcross').onclick=()=>mirrorFloor(0,$('mirrorEvery').checked);
  $('mirrorFloorDown').onclick=()=>mirrorFloor(1,$('mirrorEvery').checked);
}
