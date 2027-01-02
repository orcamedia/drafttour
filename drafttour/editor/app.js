'use strict';
const $ = id => document.getElementById(id);
const {raw, shapes, source, library} = DATA;
readIds(raw);for(const option of DATA.designs?.alternatives||[]) readIds(option.plan);
let models=DATA.models, sheetModel=null;
let X = Math.max(...models.map(m => m.X)), Y = Math.max(...models.map(m => m.Y)), span = Math.max(X, Y);
let floor = 0, M = models[0]; // the floor on screen
const openings = {'':'Swings',wall:'Slides along the wall',pocket:'Slides into the wall',panel:'Sliding glass panels',fold:'Folds'};
const types = {walls:'Wall', doors:'Door', windows:'Window', partitions:'Partition', items:'Furniture'};
const faces = ['down','right','up','left'];
const title = s => s.replaceAll('_',' ').replace(/^./, c => c.toUpperCase());
const escapeText = s => String(s).replace(/[&<>"]/g, c => '&#'+c.charCodeAt(0)+';');
const drawing = $('drawing');
// all is the whole document, plan the part that describes the floor on screen
let all = structuredClone(raw), plan = all.floors?.[0] || all, selected = '', zoom = 1, cx = X/2, cy = Y/2, drag;
const past = [], future = [];
let designName=DATA.designs?.active||'Option A', alternatives=DATA.designs?.alternatives||[];
stampIds();alternatives.forEach(option=>{sameIds(option.plan,all);stampIds(option.plan);}); // a plan without ids gets them as it opens; they are written when it is saved
const records = () => Object.keys(types).flatMap(key => (plan[key] || []).map((obj,i) => {
  const id = key+'-'+i, name = (typeof obj.model==='string'&&Object.hasOwn(furnitureTypes,obj.model) ? pieceLabel(obj.model) : obj.type ? title(obj.type) : types[key])+' '+(i+1);
  const points = obj.path || (obj.line && [obj.line.slice(0,2),obj.line.slice(2)]);
  if(points){ // at an angle or curved: placed by its points, shown by the box around them
    const seen=isCurve(obj)?curvePoints(obj):points, xs=seen.map(p=>p[0]),ys=seen.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys);
    return {id,key,i,obj,name,points,x,y,w:Math.max(...xs)-x,h:Math.max(...ys)-y};
  }
  const pos = Array.isArray(obj.at) ? obj.at : obj;
  const real = typeof obj.model==='string' && planSize(obj.model), side = ['left','right'].includes(obj.face); // a model at a point has its own size
  const [rx,ry] = real ? (side?[real[2],real[0]]:[real[0],real[2]]).map(v=>Math.round(v)/2) : [240*(obj.size||1),240*(obj.size||1)];
  const [x,y,b,d] = pos.length===2 ? [pos[0]-rx,pos[1]-ry,pos[0]+rx,pos[1]+ry] : pos;
  return {id,key,i,obj,name,x,y,w:b-x,h:d-y};
}));
const current = () => entries().find(o => o.id===selected);
function place(o,x,y,w=o.w,h=o.h) {
  const box = [x,y,x+w,y+h].map(v=>+v.toFixed(3)); // sizes in inches are not whole mm, and their sums are not exact
  if(o.points){
    const moved=o.points.map(p=>[p[0]+x-o.x,p[1]+y-o.y]);
    if(o.obj.path) o.obj.path=moved;
    else if(o.key==='partitions') plan.partitions[o.i]=partitionWith(o.obj,...moved,gapsOf(o.obj));
    else o.obj.line=moved.flat();
  }
  else if(o.key==='walls') plan.walls[o.i]=keepWallId(plan.walls[o.i],box);
  else if(o.obj.at.length===2) o.obj.at=[x+w/2,y+h/2].map(v=>+v.toFixed(3));
  else o.obj.at=box;
}
// Reference images are immutable and may be large. Share them across undo states.
function cloneFloor(fields){
  const own=fields.rooms?.some(floorFinish);
  if(!fields.reference&&!fields.finishes&&!fields.environment&&!own) return structuredClone(fields);
  // Finish settings are replaced on edit, so history can share each embedded image.
  const {reference,finishes,environment,...rest}=fields;
  const copy={...fields,...structuredClone(rest)};
  if(finishes) copy.finishes={...finishes};
  if(own) copy.rooms=fields.rooms.map(room=>{const {floor,...rest}=room;return {...room,...structuredClone(rest)};});
  return copy;
}
function snapshot(){
  const copy=all.floors?{...all,floors:all.floors.map(cloneFloor)}:cloneFloor(all);
  return {all:copy,floor,selected,picked:picked.slice(),layer,sheetModel,models,designName,alternatives};
}
const planIn=state=>state.all.floors?.[state.floor]||state.all;
function remember(state=snapshot()){
  if(!repeatStays) repeat=null; // a duplicate repeats its step only while nothing but moves came after it
  repeatStays=false;
  past.push(state);
  if(past.length>100){past.shift();savedStep??={};} // undo no longer reaches the plan as it was opened
  future.length=0;
}
function restore(from,to){
  if(!from.length||dragging()) return;
  to.push(snapshot());
  const reset=sheetModel!==from.at(-1).sheetModel;
  const state=from.pop();
  ({all,floor,selected,layer,sheetModel,models,designName,alternatives}=state);
  picked=state.picked||[];pickedAs=null;repeat=null;
  letGoHeld();
  firstPoint=null;tracing=false;
  lightGesture=null;
  if(layer!=='objects'&&!canvas.hidden&&!walking&&!wallView) mode(false);
  $('hint').textContent=layerHint();
  show();
  if(reset) $('fit').click();
}
function show(){
  serviceTool=null;linking=null; // after all or floor changed
  wallFinishTool=null;wallFinishSeen=null;
  railTool=null;structTool=null;
  syncShapes();
  if(libraryOpen) showFurniture(false);
  const changed=M!==models[floor];
  X=Math.max(...models.map(m=>m.X));Y=Math.max(...models.map(m=>m.Y));span=Math.max(X,Y);
  if(changed){
    $('floor').replaceChildren(...models.map((m,i)=>new Option(m.title||'Floor '+(i+1),i)));
    $('floor').hidden=models.length<2;
  }
  plan=all.floors?.[floor]||all; M=models[floor];
  if(changed){walkVersion='';newFloor();}
  $('floor').value=floor;
  if(floorsOpen) syncLevels();
  refresh();
}
function edit(fn){remember();fn();refresh();}
function updateFields(){
  if(group().length){$('selection').textContent=countOf(picked.length)+' selected';return;}
  const o=current();
  const tidy=v=>Math.round(v*10)/10;
  $('selection').textContent=!o?'':o.points?tidy(isCurve(o.obj)?2*curveOf(o.obj).r*curveOf(o.obj).half:o.points.slice(1).reduce((n,p,i)=>n+Math.hypot(p[0]-o.points[i][0],p[1]-o.points[i][1]),0))+' mm long':tidy(o.w)+' × '+tidy(o.h)+' mm';
  if(o) for(const k of ['x','y','w','h']) if($(k)) $(k).value=o[k];
}
function fields(){
  showSelected();
  const g=group();
  if(g.length) return groupFields(g);
  const o=current();
  if(!o&&layer==='services')selected='';
  $('fields').replaceChildren();
  if(!o) return updateFields();
  if(layer!=='objects') return measureFields(o);
  const cabinetry=o.key==='items'&&cabinetRun(o.obj);
  const configurable=o.key==='items'&&typeof o.obj.model==='string';
  const point=configurable||o.points||o.obj.at?.length===2;
  const numeric=(key,text)=>'<label>'+text+'<input type="number" data-mm id="'+key+'" value="'+o[key]+'" step="any"></label>';
  $('fields').innerHTML='<div class="row">'+numeric('x','Left')+numeric('y','Top')+'</div>'+
    (point?'':'<div class="row">'+numeric('w','Width')+numeric('h','Depth')+'</div>')+
    (o.key!=='doors'||o.obj.passage?'':'<label>Opens<select id="opens">'+Object.entries(openings).map(([k,t])=>'<option value="'+k+'"'+(k===(o.obj.fold?'fold':o.obj.slide||'')?' selected':'')+'>'+t+'</option>').join('')+'</select></label>'+
      '<div class="row"><button id="side">Other side</button>'+(o.obj.double?'':'<button id="end">Other end</button>')+'</div>')+
    (configurable?'<button id="configureModel" aria-haspopup="dialog">Configure furniture</button>':'')+
    (canSwap([o])?'<button id="swapPiece">Swap for another…</button>':'')+
    (o.obj.parametric?'<button id="pfEdit" aria-haspopup="dialog">Edit custom furniture</button>':'')+
    (cabinetry?'<button id="cabEdit" aria-haspopup="dialog">Edit cabinetry</button>':'')+
    (o.key==='items'&&o.obj.type==='basin'&&!o.obj.model?basinFields(o.obj):'')+(o.key==='items'&&o.obj.type==='shower'&&!o.obj.model?showerFields(o.obj):'')+(o.key==='items'&&o.obj.type==='wall_light'?wallLightFields(o.obj):'')+tintFields(o)+
    heightField(o)+shapeFields(o)+archFields(o)+openingFields(o)+curtainFields(o)+floorDoorFields(o)+'<div class="row">'+(['items','doors'].includes(o.key)&&!o.points?'<button id="rotate">Rotate</button><button id="duplicate">Duplicate</button><button id="copyThis">Copy</button></div><div class="row">':'<button id="duplicate">Duplicate</button><button id="copyThis">Copy</button></div><div class="row">')+mirrorButtons()+
    '<button id="remove">Delete</button></div>'+basicFields([o])+(o.key==='items'?colourFields([o]):''); // below the buttons, which stay in sight
  updateFields();
  if($('swapPiece'))$('swapPiece').onclick=startSwap;
  wireColours([o]);
  wireBasics([o]);
  if(configurable)$('configureModel').onclick=()=>configureModel(current());
  if(o.obj.parametric)$('pfEdit').onclick=()=>openParametric(o);
  if(cabinetry)$('cabEdit').onclick=()=>openCabinetry(o);
  wireBasin();
  wireShower();
  wireTint();
  wireWallLight();
  wireHeight();
  wireArches();
  wireOpenings();
  wireCurtains();
  wireShape();
  wireMirror();
  for(const k of ['x','y','w','h']) if($(k)) $(k).onchange=()=>{
    const o=current();
    const v={...o,[k]:$(k).valueAsNumber};
    if(![v.x,v.y,v.w,v.h].every(Number.isFinite)||!o.points&&(v.w<=0||v.h<=0)){
      sayWrong('Use numbers and positive sizes.');updateFields();return;
    }
    if(v[k]===o[k]) return;
    if(o.obj.parametric){
      const side=['left','right'].includes(o.obj.face);
      const error=furnitureProblem({...o.obj,w:side?v.h:v.w,l:side?v.w:v.h},M.ceil);
      if(error){sayWrong(error);updateFields();return;}
    }
    if(o.key==='walls'){
      const before=snapshot(),original=planIn(before);
      const error=k==='x'||k==='y'?moveOnPlan(o,v.x,v.y,original,0).error:reviseWall(o.i,[v.x,v.y,v.x+v.w,v.y+v.h],original);
      if(!error)remember(before);
      refresh();error?sayWrong(error):sayDone(o.name+' updated');return;
    }
    remember();
    if(o.key==='partitions' && (k==='x'||k==='y')) moveOnPlan(o,v.x,v.y,planIn(past.at(-1)),0);
    else place(o,v.x,v.y,v.w,v.h);
    sayDone(o.name+' updated');
    syncShapes();
    updateFields();
    historyButtons();
    draw();
  };
  if(o.key==='doors'){
    const other={up:'down',down:'up',left:'right',right:'left',top:'bottom',bottom:'top'};
    if($('opens')) $('opens').onchange=()=>edit(()=>{const a=current().obj;delete a.slide;delete a.fold;if($('opens').value==='fold'){a.fold=true;delete a.inset;delete a.relief;}else if($('opens').value){a.slide=$('opens').value;delete a.inset;if(a.slide==='panel'){delete a.finish;delete a.color;delete a.relief;}}});
    if($('side')) $('side').onclick=()=>edit(()=>{const a=current().obj;a.swing=other[a.swing];});
    if($('end')) $('end').onclick=()=>edit(()=>{const a=current().obj;a.hinge=other[a.hinge];});
  }
  if($('rotate')) $('rotate').onclick=()=>edit(()=>{
    const o=current();
    const a=o.obj;
    if(o.key==='doors'){
      a.swing=faces[(faces.indexOf(a.swing)+1)%4];
      if(!a.double) a.hinge=({left:'bottom',bottom:'right',right:'top',top:'left'})[a.hinge];
    } else a.face=faces[(faces.indexOf(a.face||'down')+1)%4];
    place(o,o.x+(o.w-o.h)/2,o.y+(o.h-o.w)/2,o.h,o.w);
  });
  $('duplicate').onclick=duplicateChosen;
  $('copyThis').onclick=copyChosen;
  $('remove').onclick=()=>edit(()=>{plan[o.key].splice(o.i,1);selected='';});
}
const BASIN_MIRROR={washbasin:'square',vanity:'arched'};  // what each design has when the plan says nothing
// A shower as parts() in showers.py has it: its glass, its door and where you stand, in mm from the middle.
const showerGlass=a=>a.glass===undefined?['front']:a.glass==='none'?[]:[].concat(a.glass);
function showerPlan(w,l,a){
  const glass=showerGlass(a),front=glass.includes('front'),k=a.opening==='left'?-1:1,f=l/2;
  const head=w>=1200?-k*(w/2-Math.min(500,w*.32)):0,edge=k*(w/2-(w>=1200?Math.min(700,Math.max(500,w*.45)):w>800?700:w));
  const drain=Math.min(400,w/2-Math.abs(head)-60),line=(...p)=>'M'+p.slice(0,2).join(' ')+'L'+p.slice(2).join(' '),y=Math.min(450,l/2)-l/2;
  let detail='M'+(head-drain)+' '+(60-l/2)+'h'+2*drain+'v50h'+-2*drain+'ZM'+(head-125)+' '+y+'a125 125 0 1 0 250 0a125 125 0 1 0 -250 0';
  if(front&&w>800)for(const v of [12,24])detail+=line(-k*w/2,f-v,edge,f-v);
  if(front&&w<1200){const r=Math.abs(k*w/2-edge);detail+=line(edge,f-12,k*w/2,f-12)+line(k*w/2,f,k*w/2,f+r)+'A'+r+' '+r+' 0 0 '+(k>0?1:0)+' '+edge+' '+f;}
  for(const [side,s] of [['left',-1],['right',1]])if(glass.includes(side))for(const v of [12,24])detail+=line(s*(w/2-v),-f,s*(w/2-v),f);
  return {svg:'M'+-w/2+' '+-f+'h'+w+'v'+l+'h'+-w+'Z',detail};
}
function showerFields(a){
  const glass=showerGlass(a),tick=(k,t)=>`<label class="check"><input type="checkbox" data-glass="${k}"${glass.includes(k)?' checked':''}> ${t}</label>`;
  const pick=(id,text,list,value)=>`<label>${text}<select id="${id}">`+list.map(([k,t])=>`<option value="${k}"${k===value?' selected':''}>${t}</option>`).join('')+'</select></label>';
  return '<div id="showerGlass" role="group" aria-label="Glass, as you see it from the front">'+tick('front','Glass at the front')+tick('left','Glass at the left')+tick('right','Glass at the right')+'</div>'+
    (glass.includes('front')?pick('showerOpening','Way in',[['right','At the right'],['left','At the left']],a.opening||'right'):'')+
    pick('showerMetal','Taps and frame',[['chrome','Chrome'],['black','Black'],['brass','Brass']],a.metal||'chrome');
}
function wireShower(){
  if(!$('showerGlass')) return;
  const set=(k,v,usual)=>edit(()=>{const a=current().obj;if(v===usual)delete a[k];else a[k]=v;});
  $('showerGlass').onchange=()=>{
    const on=[...$('showerGlass').querySelectorAll('input:checked')].map(q=>q.dataset.glass);
    edit(()=>{const a=current().obj;if(on.join()==='front')delete a.glass;else a.glass=on.length?on:'none';if(!on.includes('front'))delete a.opening;});
  };
  if($('showerOpening'))$('showerOpening').onchange=()=>set('opening',$('showerOpening').value,'right');
  $('showerMetal').onchange=()=>set('metal',$('showerMetal').value,'chrome');
}
function basinFields(a){
  const design=a.design||'washbasin', mirror=a.mirror||BASIN_MIRROR[design];
  const pick=(id,text,list,value)=>`<label>${text}<select id="${id}">`+list.map(([k,t])=>`<option value="${k}"${k===value?' selected':''}>${t}</option>`).join('')+'</select></label>';
  return pick('basinDesign','Design',[['washbasin','Washbasin'],['vanity','Floating wooden vanity']],design)+
    pick('basinMirror','Mirror',[['square','Straight'],['arched','Arched'],['none','No mirror']],mirror)+
    (design==='vanity'?`<label class="check"><input type="checkbox" id="basinLights"${a.wall_lights===false?'':' checked'}> Wall lights, from 1000 wide</label>`:'');
}
function wireBasin(){
  if(!$('basinDesign')) return;
  $('basinDesign').onchange=()=>edit(()=>{const a=current().obj;delete a.mirror;delete a.wall_lights;if($('basinDesign').value!=='vanity'&&wideOf(current())<750)delete a.tint;if($('basinDesign').value==='vanity')a.design='vanity';else delete a.design;});
  $('basinMirror').onchange=()=>edit(()=>{const a=current().obj,v=$('basinMirror').value;if(v===BASIN_MIRROR[a.design||'washbasin'])delete a.mirror;else a.mirror=v;});
  if($('basinLights')) $('basinLights').onchange=()=>edit(()=>{const a=current().obj;if($('basinLights').checked)delete a.wall_lights;else a.wall_lights=false;});
}
function historyButtons(){
  $('undo').disabled=!past.length;
  $('redo').disabled=!future.length;
  saveButton();
}
function refresh(){
  if(insideEdit){
    if(insideEdit.floor!==floor||layer!=='objects')insideMode(false,true);
    else if(!$('insideActions').hidden)insidePiece();
    else $('insideUndo').disabled=!past.length||!!decorating&&decorating.prior.has(past.at(-1));
  }
  stampIds();
  if(ruler&&(ruler.target!==plan||layer!=='dimensions'||selected))stopRuler();
  if(directTool&&(layer!=='objects'||directTool.floor!==floor)){directTool=null;directUI();} // the tool is for this floor
  $('title').textContent=all.name;
  $('designBadge').textContent=designName;
  costSummary();
  salesSummary();
  outsideSummary();outsideButtons();
  syncShapes();
  settleWallFinishes();
  settleDoors();
  if(materialsOpen) syncMaterials();
  if(lightingOpen) syncLighting();
  if(checkOpen) checkSoon();
  if(guidesOpen) guidesSoon();
  historyButtons();
  swapStays();
  $('referenceTools').hidden=$('menuTrace').hidden=!isRaster(plan.reference?.image);
  if(flown?.hidden) fly(null);
  $('trace').classList.toggle('active',tracing);
  $('fitPlan').hidden=$('scaleFix').hidden=!sheetModel||!!M.grid||!!all.floors||!plan.walls.length;
  $('trace').setAttribute('aria-pressed',String(tracing));
  layerUI();
  settleHolds();
  holdButtons();
  $('objects').replaceChildren(new Option(layer==='structure'?'Select a column or another shape':layer==='railings'?'Select a balcony or a railing':layer==='wallfinish'?'Select a wall finish':layer==='rooms'?'Select a room':layer==='outline'?'Select an edge or corner':layer==='dimensions'?'Select a dimension':'Select an object',''),...entries().filter(o=>layer!=='objects'||!isHeld(o.key)).map(o=>new Option(o.name,o.id)));
  $('objects').value=selected;
  fields();
  draw();
}
function symbol(o){
  const {key,obj:a,x,y,w,h}=o;
  if(o.points&&key==='doors'){
    const door=upright(a), [x,y,b,d]=door.at;
    return `<g transform="translate(${door.pose[0]} ${door.pose[1]}) rotate(${door.pose[2]})">${symbol({key,obj:door,x,y,w:b-x,h:d-y})}</g>`;
  }
  if(key==='partitions'){
    const {pose,line:[x,y],v,segs,shown,thick}=partitionModel(a), path=list=>list.map(([s,t])=>`M${v?x:s} ${v?s:y}L${v?x:t} ${v?t:y}`).join(''), ends=gapsOf(a).length?`<path d="${path(shown)}" stroke="#6198ac" stroke-width="10"${gapsHidden(a)?'':' stroke-dasharray="40 50"'}/>`:'';
    return `<g transform="${pose?`translate(${pose[0]} ${pose[1]}) rotate(${pose[2]})`:''}">${ends}<path d="${path(shown)}" stroke="transparent" stroke-width="160"/><path d="${path(segs)}" stroke="${thick>=40?'#1d1b19':'#6198ac'}" stroke-width="${Math.max(34,thick)}"/></g>`;
  }
  if(o.points){
    const line=(color,width)=>`<polyline points="${(isCurve(a)?curvePoints(a):o.points).join(' ')}" fill="none" stroke="${color}" stroke-width="${width}"/>`, t=key==='walls'?a.thickness||100:thickness(a);
    return key==='walls'?line('#1d1b19',t):key==='windows'&&isHatch(a)?line('#fff',t):line('#a6e1f8',t)+line('#297da1',16);
  }
  const rect=fill=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}"/>`;
  if(key==='walls') return rect('#1d1b19');
  if(key==='windows'&&isHatch(a)) return rect('#fff')+`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="#5b554d" stroke-width="12"/>`;
  if(key==='windows') return rect('#a6e1f8')+`<path stroke="#297da1" stroke-width="16" d="M${x+(w<h?w/2:0)} ${y+(w<h?0:h/2)}${w<h?'v'+h:'h'+w}"/>`;
  if(key==='doors'&&a.passage){
    const v=['left','right'].includes(a.swing);
    return rect('#fff')+`<path fill="none" stroke="#5b554d" stroke-width="12" stroke-dasharray="100 60" d="${v?`M${x} ${y}v${h}M${x+w} ${y}v${h}`:`M${x} ${y}h${w}M${x} ${y+h}h${w}`}"/>`;
  }
  if(key==='doors'&&a.fold){
    const v=['left','right'].includes(a.swing);
    return rect('#fff')+`<path fill="none" stroke="#5b554d" stroke-width="18" d="${v?`M${x} ${y}L${x+w} ${y+h/2}L${x} ${y+h}`:`M${x} ${y}L${x+w/2} ${y+h}L${x+w} ${y}`}"/>`;
  }
  if(key==='doors'&&a.slide){
    const {leaves,arrow}=doorGeometry({...a,at:[x,y,x+w,y+h]});
    return rect('#fff')+`<path fill="none" stroke="#5b554d" stroke-width="18" d="${leaves.map(({h:[i,j],open:o,shut:t,w})=>`M${i} ${j}l${o[0]*w} ${o[1]*w}l${t[0]*40} ${t[1]*40}l${-o[0]*w} ${-o[1]*w}Z`).join('')}${arrow.map(([i,j,k,l])=>`M${i} ${j}L${k} ${l}`).join('')}"/>`;
  }
  if(key==='doors'){
    const v=['left','right'].includes(a.swing), sign=['left','up'].includes(a.swing)?-1:1;
    const L=(v?h:w)/(a.double?2:1);
    return rect('#fff')+(a.double?[1,-1]:[['left','top'].includes(a.hinge)?1:-1]).map(n=>{
      const u=x+(v?sign<0?0:w:n>0?0:w), t=y+(v?n>0?0:h:sign<0?0:h);
      return `<path d="M${u} ${t}l${v?sign*L:0} ${v?0:sign*L}A${L} ${L} 0 0 ${sign*n*(v?1:-1)>0?1:0} ${u+(v?0:n*L)} ${t+(v?n*L:0)}" stroke="#5b554d" stroke-width="18" fill="none"/>`;
    }).join('');
  }
  const turn=faces.indexOf(a.face||'down'), original=M.items[o.i];
  if(a.parametric){
    const {svg,detail}=furniturePlan(a.type,turn%2?h:w,turn%2?w:h,a.parametric);
    return `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="#f1e6d7" d="${svg+detail}"/>`;
  }
  if(Array.isArray(a.model)&&['kitchen','cabinet'].includes(a.type)){
    const wide=turn%2?h:w,deep=turn%2?w:h;
    const run={...a,...rowOf(a,wide,deep),w:wide,l:deep},detail=cabinetPlan(run);
    return `<g transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15"><path d="${cabinetOutline(run)}" fill="#e9e3d9"/><path d="${detail}" fill="none"/></g>`;
  }
  if(a.type==='shower'&&!a.model){
    const {svg,detail}=showerPlan(turn%2?h:w,turn%2?w:h,a);
    return `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="#ebe8e3" d="${svg}"/><path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="none" d="${detail}"/>`;
  }
  if(a.type==='wall_light'){
    const {svg,detail}=wallLightPlan(turn%2?h:w,turn%2?w:h);
    return `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="#f0d9a4" d="${svg+detail}"/>`;
  }
  const sofa=cornerSofa(a,turn%2?h:w,turn%2?w:h)||basicPlan(a,turn%2?h:w,turn%2?w:h);
  if(sofa) return `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="#ebe8e3" d="${sofa.svg}"/><path transform="translate(${x+w/2} ${y+h/2}) rotate(${(a.angle||0)-90*turn})" stroke="#5b554d" stroke-width="15" fill="none" d="${sofa.detail}"/>`;
  const exact=original?.type===a.type&&!DATA.catalog[original.model]?.long;
  const sx=(turn%2?h:w)/(exact?original.w:1000), sy=(turn%2?w:h)/(exact?original.l:1000);
  return `<g transform="rotate(${a.angle||0} ${x+w/2} ${y+h/2})">`+rect(a.type==='plant'?'#d6ecde':a.type==='rug'?'#f2e9da':'#ebe8e3')+
    `<path transform="translate(${x+w/2} ${y+h/2}) rotate(${-90*turn}) scale(${sx} ${sy})" d="${exact?original.svg+original.detail:shapes[a.type]}" fill="none" stroke="#5b554d" stroke-width="15"/></g>`;
}
function structureSymbols(){
  return floorColumns().map(([x,y,w,h])=>`<rect x="${x-w/2}" y="${y-h/2}" width="${w}" height="${h}" fill="#5b554d"/>`).join('')+
    M.stairs.map(q=>`<path d="${q.symbol.map(([a,b,c,d])=>`M${a} ${b}L${c} ${d}`).join('')}" stroke="#a39d94" stroke-width="18" fill="none"/>`).join('')+
    M.voids.map(q=>`<polygon points="${q.ring.join(' ')}" fill="#eae8e4" stroke="#a39d94" stroke-width="18" stroke-dasharray="90 60"/>`).join('');
}
function draw(){
  if(wallView) return drawWall();
  if(drawing.hidden===true || $('preview').classList.contains('active')) return renderModel();
  const measuring=layer!=='objects';
  const pad=layer==='dimensions'||layer==='structure'?dimPadding:(drag?.size?Math.max(...drag.size):span)*.12, [wide,deep]=drag?.size||[X,Y], W=(wide+2*pad)/zoom,H=(deep+2*pad)/zoom; // the scale holds still during a drag
  // the small map of Walk shows the whole floor, however the plan was zoomed, and the garden as far as the walk has gone into it
  drawing.setAttribute('viewBox',(walking&&walkPlan==='map'?mapBox(pad):[cx-W/2,cy-H/2,W,H]).join(' '));
  const list=records().sort((a,b)=>(a.obj.type==='rug'?-1:0)-(b.obj.type==='rug'?-1:0));
  const together=measuring?[]:group(), o=measuring||together.length?null:current();
  const label=(x,y,s)=>`<text x="${x}" y="${y}" pointer-events="none" text-anchor="middle" fill="#1d1b19" font-family="Menlo,monospace" font-size="${span*.017}" stroke="white" stroke-width="50" paint-order="stroke">${escapeText(s)}</text>`;
  drawing.innerHTML=`<defs><pattern id="grid" width="500" height="500" patternUnits="userSpaceOnUse"><path d="M500 0H0V500" stroke="#d3cec6" stroke-width="9" fill="none"/></pattern></defs>
    ${gardenInk()}<polygon points="${M.outline.join(' ')}" fill="white" stroke="#a39d94" stroke-width="12"/>
    <rect x="${-span*5}" y="${-span*5}" width="${span*11}" height="${span*11}" fill="url(#grid)"/>`+
    referenceLayer()+
    structureSymbols()+structInk()+skyInk()+railingInk()+
    `<g opacity="${measuring ? .38 : 1}" pointer-events="${measuring?'none':'auto'}">`+
    list.filter(q=>!isHidden(q.key)).map(q=>!measuring&&isLocked(q.key)?`<g opacity=".5" pointer-events="none">${symbol(q)}</g>`:`<g data-id="${q.id}"><title>${q.name}</title>${symbol(q)}</g>`).join('')+'</g>'+
    nicheInk()+sashInk()+curtainInk()+liftSymbols()+stairOverlay()+snapGuides(drag?.guides||[])+
    (firstPoint?`<circle cx="${firstPoint[0]}" cy="${firstPoint[1]}" r="${6/drawing.getScreenCTM().a}" fill="#d44d11"/>`:'')+
    (layer==='rooms'?'':plan.rooms.map(r=>label(...nameSpot(r,r.name,span*.017/1.3,true),r.name)).join(''))+(layer==='dimensions'?'':notesInk())+
    (measuring?measureOverlay():label(X/2,-span*.034,lengthText(X))+label(-span*.059,Y/2,lengthText(Y)))+
    (o?`<rect pointer-events="none" transform="rotate(${o.obj.angle||0} ${o.x+o.w/2} ${o.y+o.h/2})" x="${o.x}" y="${o.y}" width="${o.w}" height="${o.h}" fill="#c97f4e33" stroke="#96532c" stroke-width="3" vector-effect="non-scaling-stroke"/>`+shapeHandles(o):'')+groupInk(together)+reviewPins();
  if(checkOpen) drawing.insertAdjacentHTML('beforeend',layoutInk());
  if(guidesOpen) drawing.insertAdjacentHTML('beforeend',guideInk());
  if(ruler){
    drawing.insertAdjacentHTML('beforeend','<g id="rulerInk" pointer-events="none"></g>');
    rulerPaint();
  }
  if(directTool){
    drawing.insertAdjacentHTML('beforeend','<g id="directInk" pointer-events="none"></g>');
    directPaint();
  }
  if(structTool){
    drawing.insertAdjacentHTML('beforeend','<g id="structInk" pointer-events="none"></g>');
    structPaint();
  }
  if(walking){
    drawing.insertAdjacentHTML('beforeend','<g id="walker" pointer-events="none"><path d="M0 0L-18 -28L18 -28Z" fill="#005be855"/><circle r="7" fill="#005be8" stroke="white" stroke-width="2"/><path d="M-4 -10L0 -16L4 -10Z" fill="#005be8"/></g>');
    updateWalk();
  }
  $('scale').textContent=Math.round(zoom*100)+'% · 500 mm grid';
}
const planPixel=()=>modelView()?modelScale().px:1/drawing.getScreenCTM().a; // mm in a pixel
const snapRadius=()=>Math.min(200,12*planPixel());
const point=e=>modelView()?modelPoint(e):new DOMPoint(e.clientX,e.clientY).matrixTransform(drawing.getScreenCTM().inverse());
drawing.onpointerdown=e=>{
  if(drag||e.button!==0) return;
  if(floorsOpen&&floor<models.length-1&&!placing) return holdStair(e);
  if(piece) return dropPiece(e);
  if(libraryOpen) showFurniture(false);
  if(placing) return positionView(point(e));
  if(tracing) return tracePoint(point(e));
  if(serviceTool&&layer==='services')return servicePick(e);
  if(linking&&layer==='services')return linkPick(e);
  if(wallFinishTool&&layer==='wallfinish') return wallFinishPick(e);
  if(railTool&&layer==='railings') return railPick(e);
  if(structTool&&layer==='structure') return structPick(e);
  if(ruler)return rulerPick(e);
  if(directTool) return directPick(e);
  const spot=checkOpen&&e.target.closest?.('[data-finding]');
  if(spot) return showFinding(+spot.dataset.finding,false);
  const rule=guidesOpen&&e.target.closest?.('[data-guide]');
  if(rule) return showGuidePlace(+rule.dataset.guide,false);
  const pin=review&&e.target.closest?.('[data-comment]');
  if(pin) return showComment(+pin.dataset.comment);
  const handle=e.target.dataset?.handle, hit=handle?'':e.target.closest('[data-id]')?.dataset.id||'';
  if(layer==='objects'&&!handle&&(e.shiftKey||e.metaKey||e.ctrlKey||pickingSeveral)) return pickMore(e);
  const together=!handle&&group().some(o=>o.id===hit); // one of several: they move as one
  if(!handle){selected=hit;group();}
  drag={handle,id:e.pointerId,p:point(e),o:current(),before:snapshot(),hint:TALK.written($('hint')),cx,cy,size:[X,Y]};
  if(together) drag.group=group();
  if(drag.o?.dim&&drag.handle?.startsWith('anchor')){
    drag.reference={points:[],...rulerTargets()};
  }
  $('stage').focus({preventScroll:true});
  drawing.setPointerCapture(e.pointerId);
  refresh();
};
drawing.onpointermove=e=>{
  const under=point(e);
  pointerAt=[under.x,under.y];
  if(ruler){
    if(!ruler.done){ruler.hover=rulerPoint(e);rulerPaint();}
    return;
  }
  if(stairHold) return dragStair(e);
  if(directTool&&!drag) return directHover(e);
  if(structTool&&!drag) return structHover(e);
  if(!drag||drag.id!==e.pointerId) return;
  const p=point(e), {o}=drag, step=+$('snap').value;
  if(drag.box){drag.box[2]=p.x;drag.box[3]=p.y;draw();return;}
  const dx=p.x-drag.p.x,dy=p.y-drag.p.y;
  if(o){
    const tx=Math.round(dx/step)*step,ty=Math.round(dy/step)*step;
    if(!tx&&!ty&&!drag.moved) return;
    if(drag.group){
      shiftGroup(drag.group,()=>[tx,ty],planIn(drag.before));
      drag.moved=tx!==0||ty!==0;drag.dragged=true;
      draw();
      return;
    }
    if(layer!=='objects'){
      const valid=drag.reference?moveAnchor(o,Number(drag.handle.at(-1)),rulerPoint(e,drag.reference).at):shiftMeasure(o,drag.handle,tx,ty);
      if(valid){
        drag.moved=layer==='outline'||ROOM_MARKS.includes(drag.handle)?tx!==0||ty!==0:
          JSON.stringify(dragValues(current()))!==JSON.stringify(dragValues(o));
        syncMeasure(current());
        draw();
      }
      $('hint').textContent=valid?layerHint():measureError(o);
      return;
    }
    const x=o.x+tx,y=o.y+ty;
    const enabled=$('magnet').checked && !e.altKey && (x!==o.x||y!==o.y);
    const radius=enabled?snapRadius():0;
    if(drag.handle){
      const {error,guides}=reshape(o,drag.handle,tx,ty,planIn(drag.before),radius);
      if(!error) drag.moved=true;
      drag.guides=guides;
      $('hint').textContent=error||(guides[0]?'Joined to '+standsIn(guides[0].wall):drag.hint);
      updateFields();draw();
      return;
    }
    drag.guides=moveOnPlan(o,x,y,planIn(drag.before),radius);
    if(drag.guides.error){$('hint').textContent=drag.guides.error;return;}
    const guide=drag.guides[0];
    $('hint').textContent=guide?'Snapped to '+standsIn(guide.wall):drag.hint;
    const moved=current();
    drag.moved=moved.x!==o.x||moved.y!==o.y||moved.w!==o.w||moved.h!==o.h;
    updateFields();
  }else{cx-=dx;cy-=dy;}
  draw();
};
const dragValues=o=>layer==='rooms'&&o.shape||measureValues(o); // a corner of a shape can move while its left and top stay
function finishDrag(cancel){
  if(!drag) return;
  if(drag.box){
    if(!cancel) pickBox();
    $('hint').textContent=drag.hint;
    drag=null;
    return refresh();
  }
  if(cancel){
    all=drag.before.all;plan=planIn(drag.before);
    cx=drag.cx;cy=drag.cy;pickedAs=null;
  }else if(drag.moved){
    if(!drag.lifted) for(const o of drag.group?group():[current()]) if(o?.key==='items'&&DATA.catalog[o.obj.model]?.rests){
      const {above_floor,...rest}=o.obj, base=topAt([o.x+o.w/2,o.y+o.h/2],o.i);
      plan.items[o.i]=base?{...rest,above_floor:base}:rest;
    }
    pickedAs=null;repeatStays=layer==='objects'&&!drag.handle;
    remember(drag.before);
  }else if(drag.group&&!drag.dragged) picked=[]; // a plain click on one of several selects it alone
  $('hint').textContent=drag.hint;
  const settle=!cancel&&drag.moved&&layer==='outline', tapped=!cancel&&!drag.moved&&!drag.handle;
  drag=null;
  if(settle) return settleOutline(selected);
  refresh();
  if(tapped) tappedNote();
}
drawing.oncontextmenu=planMenu;
$('pickSeveral').onclick=()=>{
  setSeveral(!pickingSeveral);
  $('hint').textContent=pickingSeveral?'Tap objects to add them or take them out · Drag over open floor for a box':layerHint();
};
drawing.onpointercancel=e=>{
  stairHold=null;if(drag?.id===e.pointerId) finishDrag(true);};
drawing.onlostpointercapture=e=>{
  stairHold=null;if(drag?.id===e.pointerId) finishDrag(false);};
$('objects').onchange=e=>{selected=e.target.value;refresh();};
$('undo').onclick=()=>restore(past,future);
setupPanel();
setupNotices();
$('theme').onclick=()=>setTheme(themeNow()==='dark'?'light':'dark');
watchTheme();
$('redo').onclick=()=>restore(future,past);
$('library').replaceChildren(...['walls','angled','doors','windows','partitions',...Object.keys(shapes).filter(k=>!['chair','decor'].includes(k)).sort()].map(k=>new Option(types[k]||(k==='angled'?'Wall at an angle':title(k)),k)));
$('library').value='sofa';
$('add').onclick=()=>edit(()=>{
  const t=$('library').value, key=types[t]?t:t==='angled'?'walls':'items';
  const [w,h]=({walls:[2000,150],doors:[900,150],windows:[1200,150],sofa:[2000,850],bed:[1600,2000],shower:[1400,900],tub:[1800,950],wall_light:DATA.wallLights.place,partitions:[2000,0],angled:[1500,1500],plant:[480,480]})[t]||[1000,700];
  const x=Math.round((cx-w/2)/10)*10,y=Math.round((cy-h/2)/10)*10,at=[x,y,x+w,y+h];
  const list=plan[key]??=[];
  selected=key+'-'+list.length;
  list.push(t==='angled'?{path:[[x,y+h],[x+w,y]],thickness:150}:key==='partitions'?{line:at}:key==='walls'?at:key==='doors'?{at,swing:'down',hinge:'left'}:key==='windows'?{at}:{type:t,at});
  if($('magnet').checked && (canvas.hidden||walking) && (key==='walls'&&t!=='angled'||key==='doors')){
    const guides=moveOnPlan(current(),x,y,cloneFloor(plan),snapRadius());
    if(guides.length) sayDone('Snapped to '+standsIn(guides[0].wall));
  }
});
function section(now,before,text){ // the settings of a plan or of one floor, rewriting only the lists that changed
  const parts={...text};
  now=fileLevel(now);before=fileLevel(before);
  if(now.wall_finishes){ // a finish goes with the room whose walls it is on
    const names=now.rooms.map(r=>String(r.name)), kept=now.wall_finishes.filter(f=>names.includes(String(f.room)));
    if(kept.length!==now.wall_finishes.length) now={...now,wall_finishes:kept};
  }
  for(const key of [...Object.keys(types),'outline','rooms','dimensions','columns','hoods','canopies','signs','niches','cladding','ceiling_openings','labels','stairs','lifts','services','fittings','context','start','wall_finishes','railings','levels','level_steps']){
    if(now[key]===undefined){if(before[key]!==undefined) delete parts[key];continue;} // the last one was deleted
    if(JSON.stringify(now[key])===JSON.stringify(before[key])) continue;
    const rows=Array.isArray(now[key])&&key!=='outline'?now[key].map(o=>'  - '+JSON.stringify(o)):null;
    parts[key]=key+':'+(rows?.length?'\n'+rows.join('\n'):' '+JSON.stringify(now[key]))+'\n';
  }
  if(now.id!==before.id){ // a floor's own
    if(now.id===undefined) delete parts.id;
    else parts.id='id: '+JSON.stringify(now.id)+'\n';
  }
  if(now.door_height!==before.door_height){ // of this floor, or of a plan without floors
    if(now.door_height===undefined) delete parts.door_height;
    else parts.door_height='door_height: '+now.door_height+'\n';
  }
  if(JSON.stringify(now.finishes)!==JSON.stringify(before.finishes)){
    if(now.finishes) parts.finishes='finishes: '+JSON.stringify(now.finishes)+'\n';
    else delete parts.finishes;
  }
  if(JSON.stringify(now.reference)!==JSON.stringify(before.reference)){
    if(now.reference) parts.reference='reference: '+JSON.stringify(now.reference)+'\n';
    else delete parts.reference;
  }
  return Object.values(parts);
}
// Floors were added, removed or connected. Keep the text of everything that did not change.
function levelsYaml(){
  const lines=(now,before={},text={})=>Object.entries(now=fileLevel(now)).filter(([key,v])=>v!==undefined&&key!=='floors').map(([key,v])=>{
    before=fileLevel(before);
    if(Object.hasOwn(text,key)&&JSON.stringify(v)===JSON.stringify(before[key])) return text[key].trimEnd()+'\n';
    return key+':'+(Array.isArray(v)&&v.length&&typeof v[0]==='object'?'\n'+v.map(o=>'  - '+JSON.stringify(o)).join('\n'):' '+JSON.stringify(v))+'\n';
  });
  const was=i=>sheetModel?[]:raw.floors?[raw.floors[i],source.floors[i]]:i?[]:[raw,source.plan]; // a single floor became the ground floor
  return lines(all,...(sheetModel?[]:[raw,source.plan])).join('\n')+'\nfloors:\n'+
    all.floors.map((f,i)=>'  - '+lines(f,...was(i)).join('').trimEnd().replaceAll('\n','\n    ')+'\n').join('\n');
}
function planYaml(){
  if(all.floors&&models!==DATA.models) return levelsYaml();
  if(sheetModel) return Object.entries(fileDoc(all)).map(([k,v])=>k+': '+JSON.stringify(v)).join('\n')+'\n';
  const fields={...source.plan};
  for(const key of ['sun','lighting','environment','palette','pricing']){
    if(JSON.stringify(raw[key])===JSON.stringify(all[key])) continue;
    if(all[key]) fields[key]=key+': '+JSON.stringify(all[key])+'\n';
    else delete fields[key];
  }
  for(const key of ['name','language','date','brand','notes','tour','doors_open','window_style','door_style','north','sales_plan','outside','skirting','light_files','sections','guidelines','schema']){
    if(JSON.stringify(raw[key])===JSON.stringify(all[key])) continue;
    if(all[key]===undefined) delete fields[key];
    else fields[key]=key+':'+(key==='notes'?'\n'+all.notes.map(n=>'  - '+JSON.stringify(n)).join('\n'):' '+JSON.stringify(all[key]))+'\n';
  }
  if(all.floors&&JSON.stringify(raw.start)!==JSON.stringify(all.start)){ // where the tour starts: with floors it is not a setting of one of them
    if(all.start) fields.start='start: '+JSON.stringify(all.start)+'\n';
    else delete fields.start;
  }
  if(!all.floors) return section(all,raw,fields).join('\n');
  const floors='floors:\n'+all.floors.map((f,i)=>'  - '+section(f,raw.floors[i],source.floors[i]).join('').trimEnd().replaceAll('\n','\n    ')+'\n').join('\n');
  return Object.values({...fields,floors}).join('\n');
}
// Stairs from a scan that have no floor to lead to yet are kept as comments, as build.py --dxf does.
function yaml(includeOptions=true){
  stampIds();
  if(alternatives.length||designName!=='Option A'||DATA.designs||(!all.floors&&models!==DATA.models&&!sheetModel)){
    const doc=fileDoc(all);
    const plans=includeOptions?alternatives.map(({label,plan:{schema,...plan}})=>({label,plan:fileDoc(plan)})):[]; // the version is said once, for the whole project
    if(includeOptions)doc.design_options={active:designName,alternatives:plans};
    return Object.entries(doc).filter(([,v])=>v!==undefined).map(([k,v])=>k+': '+JSON.stringify(v)+'\n').join('')+
      placedModels([all,...plans.map(p=>p.plan)]);
  }
  const found=models.flatMap((m,i)=>foundOn(i)), notes=found.filter(s=>s.shape!=='lift').map(({sure,steps,note,...s})=>
    '#   - '+JSON.stringify(s)+(sure?'':'  # check which way is up')+(note?'  # '+note:''));
  const shafts=found.filter(s=>s.shape==='lift').map(({at,door,sure})=>'#   - '+JSON.stringify({at,door})+(sure?'':'  # check the side of the door'));
  return planYaml()+placedModels()+(notes.length?'\n# Stairs found in the scan. They need a floor to lead to: put these lines in the lower of the two floors.\n# stairs:\n'+notes.join('\n')+'\n':'')+
    (shafts.length?'\n# Lifts found in the drawing. They need several floors: put these lines in the lowest floor that the lift serves.\n# lifts:\n'+shafts.join('\n')+'\n':'');
}
const planAt=i=>all.floors?.[i]||all;
let saved=yaml();
window.addEventListener('beforeunload',e=>{if(yaml()!==saved){e.preventDefault();e.returnValue='';}});
window.unsavedWork=()=>yaml()!==saved;                    // the Mac app asks this itself: its window shows no question when a page is left
$('export').onclick=()=>{
  const a=document.createElement('a');
  saved=yaml();
  a.href=URL.createObjectURL(new Blob([saved],{type:'text/yaml'}));
  a.download='draft.yaml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  sayDone('Draft exported · Build with --draft to validate');
};

// Low-wall study model. Split walls at each opening before drawing the cutaway.
function cut([x,y,b,d],[l,t,r,f]){
  if(l>=b||t>=d||r<=x||f<=y) return [[x,y,b,d]];
  const a=Math.max(y,t),z=Math.min(d,f);
  return [[x,y,b,a],[x,z,b,d],[x,a,l,z],[r,a,b,z]].filter(([i,j,k,h])=>i<k&&j<h);
}
// How high the ceiling is above the hood of an island, from the island's floor. As hood_top in model.py.
function hoodTop(obj,[x,z]){
  const [a,b,c,d]=obj.at,X=(a+c)/2,Y=(b+d)/2,t=['down','right','up','left'].indexOf(obj.face||'down')*Math.PI/2-(obj.angle||0)*Math.PI/180;
  const spots=[-150,150].flatMap(u=>[-150,150].map(v=>[X+(x+u)*Math.cos(t)+(z+v)*Math.sin(t),Y-(x+u)*Math.sin(t)+(z+v)*Math.cos(t)]));
  return tenth(Math.min(...spots.map(p=>ceilingOver(p)))-(obj.above_floor||0));
}
// A list of units as {units, above}, [name, width] each, stretched to the place as model.py does it.
function rowOf(obj,wide,deep){
  if(!Array.isArray(obj.model)) return {};
  const read=list=>list.map(cabinetUnit);
  const units=read(obj.model), fit=(list,k)=>list.map(([n,v,...made])=>[n,v*k,...made]);
  if(obj.island){ // both sides are as wide as the island, without its closed ends
    const {model,...island}=obj.island,inner=wide-2*islandParts({l:deep,island}).end,own=model&&read(model);
    const row={model:undefined,units:fit(units,inner/reach(units)),island:{...island,...(own&&{units:fit(own,inner/reach(own))})}};
    const hood=islandHood({...row,w:wide,l:deep});
    if(hood&&obj.at)row.island.top=hoodTop(obj,hood);
    return row;
  }
  if(!obj.left&&!obj.right){
    const k=wide/reach(units);
    return {model:undefined,units:fit(units,k),above:obj.above&&fit(hungUnits(read(obj.above),obj.wall_start),k)};
  }
  const {k,k2,sides}=joinedFit(obj,wide,deep), side=s=>({units:fit(sides[s],k2),above:obj[s].above&&fit(hungUnits(read(obj[s].above),obj.wall_start),k2),overhang:obj[s].overhang,depth:obj[s].depth});
  return {model:undefined,units:fit(units,k),above:obj.above&&fit(hungUnits(read(obj.above),obj.wall_start),k),left:obj.left&&side('left'),right:obj.right&&side('right')};
}
function sceneObjects(live){
  const items=records().filter(o=>o.key==='items').map(({obj,x,y,w,h})=>{
    const turn=faces.indexOf(obj.face||'down');
    return {angle:0,above_floor:hangAt(obj,w,h),...obj,id:undefined,finishes:undefined,...(Array.isArray(obj.model)?runFinish(obj):{cloth:clothOf(obj)}),...(obj.parametric?.fronts?roundFinish(obj):{}),lampWatts:DATA.catalog[obj.model]?.lampWatts,past:typeof obj.model==='string'&&DATA.catalog[obj.model]?.past||undefined,lampAt:lampHeight(obj,w,h),...rowOf(obj,turn%2?h:w,turn%2?w:h),x:x+w/2,d:y+h/2,turn,w:turn%2?h:w,l:turn%2?w:h};
  });
  hangInFront(items);
  const designs=designsOf(plan.windows||[]), corners=windowCorners(plan.windows||[]), free=(plan.windows||[]).some(o=>o.shape)&&curtainFree();
  const windows=(plan.windows||[]).map(o=>{const at=flat(o);return at?{...o,at}:upright(o);})
    .map((o,i)=>({...o,id:undefined,design:designs[i]||undefined,hatch:isHatch(o)?1:undefined,wall:corners[i]?.wall,arch:windowArch(o),form:windowForm(o,free),z0:o.sill??(o.glazed?100:900),z1:windowHeights(o)[1],v:!o.pose&&vertical(o.at)}));
  const doors=live?[...(plan.doors||[]).map(o=>({...doorGeometry(o),height:o.height,arch:doorArch(o),look:typeof o.glass==='string'&&o.glass!=='clear'?o.glass:undefined,...doorDress(styledDoor(o))})),...liftsOn().flatMap(l=>l.used.map(s=>({...doorGeometry(s.entry),lift:l.id})))]:[];
  return {items,windows,doors};
}
function makeModel(live=walking,only=null,shut=false,part=shut){ // only: these items and no others. shut: with every door closed, for a drawing. part: of the whole house, without the garden and the air of a room
  const T=THREE, scene=new T.Scene();
  const {items:every,windows,doors}=sceneObjects(live), wallFinishes=wallFinishData(live?Infinity:1050);       // the cutaway stops at its low walls
  const pending=insideEdit?.pointer?.move;
  if(pending?.offset&&!only&&plan.items[pending.o.i]===pending.original){
    const item=every[pending.o.i];
    item.x+=pending.offset[0];item.d+=pending.offset[1];
  }
  const items=inTheGarden(only?every.filter((_,i)=>only.has(i)):every);
  const stands=levelScene(items,doors);
  const building=buildScene(T,{...M,...openSides(),...stands,wallFinishes,niches:nicheData(live?Infinity:1050),skirting:skirtingData(),lightFiles:lightFileData(),curves:curveData(plan),railings:levelRails(railingData()),curtains:live?curtainsHung():[],palette:all.palette||{},items:ownItems(items,doors,M.doorH,all.palette),plan:[],fullWalls:[],lowWalls:[],doors:shut?doors.map(shutDoor):doors,windows,solid:boxWalls(),lifts:live?liftData():[],
    rises:live?[...(M.rises||[]),...openShafts()]:[],open:[],fittings:hangFittings(),columns:floorColumns(),hoods:live?floorSurrounds():[],...(live?shopData():{canopies:undefined,signs:undefined}),slab:null});
  const mats=new Map(),textile=textileFinish(T,all.environment?.textile);
  function mesh(geo,mat,cloth=building.MATS[mat]?.cloth,dye=null){
    if(!cloth&&all.environment?.textile){
      const key=dye?'woven '+dye+' '+mat:mat;
      if(!mats.has(key)){
        const opacity=building.MATS[mat]?.clear;
        const fabric=textile(dye||mat,building.MATS[mat]?.c||mat,opacity?{transparent:true,opacity,depthWrite:false}:{});
        if(fabric)mats.set(key,fabric);
      }
      if(mats.get(key)?.isMeshPhysicalMaterial){
        scene.add(new T.Mesh(layCloth(T,geo),mats.get(key)));
        return;
      }
    }
    if(cloth&&!geo.attributes.uv) geo=layCloth(T,geo,undefined,cloth.grain);
    if(cloth&&!mats.has(mat)){
      const material=new T.MeshStandardMaterial({...finishOptions(T,cloth,paint),side:T.DoubleSide});
      material.userData.cloth=true;
      mats.set(mat,material);
    }
    if(!mats.has(mat)){
      const onWall=/^wf\d+$/.test(mat)&&wallFinishes[mat.slice(2)]?.finish, ofRoom=/^rf\d+$/.test(mat)?plan.rooms[mat.slice(2)]:null, finish=onWall||(ofRoom?floorFinish(ofRoom):plan.finishes?.[mat]);
      const options=finish?finishOptions(T,laidFinish(finish),paint):{color:mat==='lamp'?0xffffff:building.MATS[mat]?.c||mat.replace(/^(shade|clear) /,'')};
      if(all.environment?.reflections&&!finish&&building.MATS[mat]){
        const {r,m}=building.MATS[mat];
        if(r!==undefined)options.roughness=r;
        if(m!==undefined)options.metalness=m;
      }
      if(building.MATS[mat]?.clear)Object.assign(options,{transparent:true,opacity:building.MATS[mat].clear,depthWrite:false});
      if(mat.startsWith('clear '))Object.assign(options,{transparent:true,opacity:.25,depthWrite:false});
      const material=new T.MeshStandardMaterial({...options,side:T.DoubleSide});
      if(['wall','floor','ceil','tile'].includes(mat)) material.userData.surface=mat==='tile'?'floor':mat;
      if(ofRoom) Object.assign(material.userData,{surface:'floor',room:String(ofRoom.name)});
      if(/^wf\d+f?$/.test(mat))material.userData.wallCover=true;
      if(onWall) material.userData.patterned=true;
      mats.set(mat,material);
    }
    scene.add(new T.Mesh(geo,mats.get(mat)));
  }
  // Ceiling fittings illuminate the night cutaway without obscuring the floor.
  const joined={};      // the bars of a window, and the handles of one metal, are one thing to draw
  for(const {geo,mat,g} of building.parts){
    if(/^(frame\d|handle )/.test(mat)) (joined[mat]||=[]).push(geo);
    else if(live||g!=='ceil')mesh(geo,mat);
  }
  for(const mat in joined) mesh(joinShapes(T,joined[mat]),mat);
  for(const {geo,p,matrix} of buildThings(T,{items,palette:all.palette},library)){
    if(p.cloth) mesh(geo.clone().applyMatrix4(matrix),'cloth '+p.cloth.kind+' '+p.c,p.cloth);
    else mesh(geo.clone().applyMatrix4(matrix),p.diffuser?'lamp':p.clear?'clear '+p.mean:p.shade?'shade '+p.mean:p.mean,undefined,p.diffuser||p.shade||p.clear?null:p.dye);
  }
  const panels=live?[...building.panels,...building.lamps.map(l=>({...l,mat:'lamp'}))]:building.panels.filter(p=>p.g!=='ceil');
  const boards={};      // the faces of a board go together, for its grain
  for(const p of panels) if(building.MATS[p.mat]?.cloth) (boards[p.mat]||=[]).push(p);
  for(const mat in boards) mesh(panelShape(T,boards[mat]),mat);
  for(const {o,u,v,mat,cut} of panels){
    if(boards[mat]) continue;
    const [p0,p1,p2,p3]=cut||[[0,0],[1,0],[1,1],[0,1]];
    const points=[p0,p1,p2,p0,p2,p3].flatMap(([i,j])=>o.map((p,k)=>p+u[k]*i+v[k]*j));
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));g.computeVertexNormals();mesh(g,mat);
  }
  const sheet=([outer,...holes],y,mat,plane)=>{ // flat on the plan, open where the stairs are
    const ring=points=>points.map(([x,y])=>new T.Vector2(x/1000,-y/1000)), shape=new T.Shape(ring(outer));
    shape.holes=holes.map(h=>new T.Path(ring(h)));
    const g=new T.ShapeGeometry(shape).rotateX(-Math.PI/2).translate(0,y,0), p=g.attributes.position;
    if(plane){for(let i=0;i<p.count;i++) p.setY(i,plane[0]/1000+plane[1]*p.getX(i)+plane[2]*p.getZ(i));g.computeVertexNormals();}
    mesh(g,mat);
  };
  for(const part of stands.floor||M.floor) sheet(part,0,'floor');
  for(const {h,polys} of [...(stands.floorLevels||[]),...(stands.treads||[])]) for(const part of polys) sheet(part,h/1000,'floor');
  plan.rooms.forEach((room,i)=>{
    const own=floorFinish(room);
    if(own||live&&!plan.finishes?.floor&&roomTiled(room)) for(const {h,polys} of laidOf(room)||[{h:0,polys:roomRings(room).map(ring=>[ring])}]) for(const part of polys) sheet(part,h/1000+(own?2e-3+i*2e-4:2e-3),own?'rf'+i:'tile');
  });
  if(live){
    for(const part of M.roof) sheet(part,M.ceil/1000,'ceil');
    for(const {polys,plane,bend} of M.tops||[]) if(!bend) for(const part of polys) sheet(part,0,'ceil',plane);
    const curved=vaultMesh(M.tops);if(curved) mesh(curved,'ceil');
    for(const {polys,top} of M.open||[]) for(const part of polys) sheet(part,top/1000,'ceil');
    const glass=walkGlass(T,all.environment,()=>new T.MeshStandardMaterial({color:0x93c6d5,transparent:true,opacity:.19,side:T.DoubleSide,depthWrite:false}),renderer);
    const panes=building.glass.map(g=>g.geo);              // small panes are many, so they are one thing to draw
    if(panes.length) scene.add(new T.Mesh(joinShapes(T,panes),glass));
  }
  const {boxes:walls,parts}=openWalls([...allDoors().map((o,i)=>({o,grow:live?doors[i].frame:0})),...(plan.windows||[]).map(o=>({o}))],nicheData(live?Infinity:1050));
  const height=live?M.ceil/1000:1.05;
  const standing=(ring,high)=>{                                      // a stretch of wall that ends under the roof
    const {points,tops}=wallUnder(ring,M.under,high), g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));g.computeVertexNormals();mesh(g,'wall');
    for(const {polys,plane} of tops) for(const part of polys) sheet(part,0,'wall',plane);
  };
  for(const {pose:[x,y,turn],box:[a,b,c,d],height:top,curve} of parts){
    const height=Math.min((top??M.ceil)/1000,live?Infinity:1.05);
    if(M.under){standing(posedBox([x,y,turn],[a,b,c,d]),height*1000);continue;}
    const solid=new T.BoxGeometry((c-a)/1000,height,(d-b)/1000).translate((a+c)/2000,height/2,0).rotateY(-turn*Math.PI/180).translate(x/1000,0,y/1000);
    if(curve){ // its two faces are shaded as round
      const p=solid.attributes.position,n=solid.attributes.normal;
      for(let i=0;i<p.count;i++){
        const u=p.getX(i)-curve.c[0]/1000,v=p.getZ(i)-curve.c[1]/1000,far=Math.hypot(u,v),s=(n.getX(i)*u+n.getZ(i)*v)/far;
        if(Math.abs(s)>.9) n.setXYZ(i,Math.sign(s)*u/far,0,Math.sign(s)*v/far);
      }
    }
    mesh(solid,'wall');
  }
  for(const [x,y,b,d] of walls){
    if(M.under){standing([[x,y],[b,y],[b,d],[x,d]],height*1000);continue;}
    mesh(new T.BoxGeometry((b-x)/1000,height,(d-y)/1000).translate((x+b)/2000,height/2,(y+d)/2000),'wall');
  }
  if(live) batchSurfaces(scene);
  if(live&&building.halos.length){const glow=haloMesh(T,building.halos,renderer);scene.add(glow);scene.userData.halo=glow.material;}
  for(const mesh of scene.children){
    if((mesh.material?.userData.surface||mesh.material?.userData.patterned) && (mesh.material.map||mesh.material.normalMap||mesh.material.roughnessMap)) finishUV(T,mesh.geometry);
  }
  for(const mesh of scene.children){
    if(mesh.isMesh&&!mesh.material.transparent&&!mesh.material.transmission&&mesh.material.isMeshStandardMaterial){
      mesh.castShadow=mesh.receiveShadow=true;
    }
  }
  scene.userData.daylight=createDaylight(T,scene,X/1000,Y/1000,Math.max(M.ceil,...(M.rises||[]).flatMap(r=>r.slice(4)),...(M.open||[]).map(o=>o.top))/1000,Math.min(2048,textureLimit(renderer)));
  scene.userData.fittings=liveFittings(building.lights);
  scene.userData.lamp=mats.get('lamp');
  scene.userData.shades=[...mats].filter(([key])=>String(key).startsWith('shade ')).map(([,material])=>material);
  scene.userData.materials=[...mats.values()].filter(m=>m.isMeshStandardMaterial);
  if(!only&&!part){
    if(all.environment?.contact||all.environment?.occlusion){
      const map=floorShade(T,X,Y,boxWalls(),items,all.environment);
      for(const mesh of scene.children)if(mesh.material?.userData.surface==='floor')shadeFloorMesh(T,mesh,map,X,Y);
    }
    addGarden(scene,live);
  }
  if(live&&!only&&!part){
    const env=all.environment||{};
    if(env.casing||env.bounce){
      const openings=insideWindows(T,windows,M.outline);
      if(env.casing){
        const trim=windowCasing(T,openings,env.casing,M.ceil/1000);
        if(trim)scene.add(trim);
      }
      if(env.bounce)Object.assign(scene.userData,{bounce:floorBounce(T,scene),windows:openings,tints:building.MATS});
    }
    if(all.environment?.rays){
      scene.userData.openings=[windows,M.outline,boxWalls()];
      scene.userData.beamSun=null;
    }
    if(all.environment?.auto_exposure)scene.userData.meter=windowMeter(windows);
    if(all.environment?.reflections){
      scene.userData.mirrorShapes=building.mirrors;
      scene.userData.probe=walkProbe(T,renderer,scene,all.environment);
    }
  }
  updateLighting(scene,live);
  return scene;
}
let renderer,environment,scene,angle=-.35,orbit;
let canvas=$('model'),startingRenderer=false,preferWebGL=false;
function bindModelCanvas(next){
  canvas=next;
  orbit=null;
  bindOrbit();
  bindFinishDrops();
}
function disposeModel(){
  if(!scene)return;
  const previous=scene;
  scene=null;
  dropScene(previous);
}
function dropScene(previous){
  if(previous.userData.natureFrame)cancelAnimationFrame(previous.userData.natureFrame);
  previous.userData.probe?.clear();
  previous.userData.liveMirrors?.dispose();
  previous.userData.daylight.sun.shadow.dispose();
  const materials=new Set();
  previous.traverse(o=>{if(o.userData.garden) return;o.geometry?.dispose();if(o.material) materials.add(o.material);});
  const textures=new Set();
  for(const material of materials){
    for(const t of [material.map,material.normalMap,material.roughnessMap,material.aoMap])if(t)textures.add(t);
    material.dispose();
  }
  for(const t of textures)t.dispose();
}
function recoverPreview(lost,info){
  if(renderer!==lost)return;
  walkMovie.stop(false);
  console.warn('The graphics card stopped. The editor draws its preview again with WebGL 2.',info);
  preferWebGL=true;
  renderer=null;
  // The old canvas is bound to what was lost. Keep the draft, camera and
  // current mode, and rebuild only the graphics resources on a fresh canvas.
  const next=canvas.cloneNode(false);
  delete next.dataset.renderer;
  canvas.replaceWith(next);
  bindModelCanvas(next);
  try{disposeModel();editorPanorama.clear();environment?.dispose();}
  catch(error){console.warn('Could not release the old scene.',error);}
  environment=null;
  try{lost.dispose();}catch(error){console.warn('Could not release the lost device.',error);}
  modelUp(true); // the old canvas had the pointer: the end of a move does not reach the new one
  if(!canvas.hidden)return renderModel();
}
async function renderModel(){
  if(viewWait) return viewWait;                             // what waits draws the latest plan
  const kind=viewNow();
  try{
    if(kind!==viewKind||!renderer){
      disposeModel();
      viewBusy(true);
      viewWait=nextPicture();
      await viewWait;
      viewWait=null;
      if(canvas.hidden) return;
    }
    if(!renderer){
      if(startingRenderer)return;
      startingRenderer=true;
      try{({renderer,environment}=await createRenderer(canvas,{studio:true,webgl:preferWebGL}));}
      finally{startingRenderer=false;}
      if(renderer.backend?.isWebGPUBackend){
        const active=renderer;
        active.onDeviceLost=info=>recoverPreview(active,info);
      }else if(renderer.isWebGLRenderer){
        const active=renderer;                                // three.js does not bring the reflections back
        active.domElement.addEventListener('webglcontextrestored',()=>recoverPreview(active,'WebGL 2'));
      }
      if(canvas!==renderer.domElement)bindModelCanvas(renderer.domElement);
      if(canvas.hidden)return;
    }
    disposeModel();
    const yard=inYard();
    scene=wallView?(wallView.wall?.flat?rollOut(makeModel(true,wallView.items),wallView.wall):makeModel(true,wallView.items)):(outsideOn()||yard)&&outsideScene(!yard)||makeModel();
    if(walking){scene.userData.yard=yard;if(kind!==viewKind) yardData();} // ready before somebody reaches the door
    viewKind=viewNow();
    paint();animateOutside(scene);
  }catch(e){
    if(insideEdit)insideMode(false,true);
    if(decorating){
      decorating.preview=decorating.walk=false;
      decorating.wall=null;
      leaveDecorate();
    }else if(!wallView) mode(false);
    sayWrong('3D preview unavailable. Check WebGPU or WebGL 2 support.');
    console.error(e);
  }finally{
    if(!viewWait&&!startingRenderer) viewBusy(false);
  }
}
function cutawayCamera(aspect){
  if(decorating)return decorCamera(aspect);
  if(outsideOn()&&outsideParts()) return outsideCamera(aspect);
  const range=span*.00078/zoom*Math.max(1,1/aspect);
  const camera=new THREE.OrthographicCamera(-range*aspect,range*aspect,range,-range,.01,span/100);
  const dist=span/500;
  camera.position.set(cx/1000+dist*Math.sin(angle),dist*1.5,cy/1000+dist*Math.cos(angle));
  camera.lookAt(cx/1000,0,cy/1000);
  return camera;
}
function paint(){
  if(!scene||canvas.hidden) return;
  if(wallView) return paintWall();
  if(walking) return paintWalk();
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const camera=cutawayCamera(w/h);
  previewGraphics.size(w,h);
  drawWorld(renderer,scene,camera);
  $('scale').textContent=Math.round(zoom*100)+(outsideOn()?'% · From outside':'% · Cutaway');
  if(decorating)return decorProject(camera);
  if(insideEdit?.pointer?.moved){$('modelInk').style.display='none';return;}
  modelInk();
}
bindOrbit();
function bindOrbit(){
  setupPinch(canvas);
  setupLongPress(canvas,(id,at)=>viewMenuOpens(at),at=>{insideUp(null,true);modelUp(true);orbit=null;viewMenu(at);});
  canvas.onpointerdown=e=>{
    if(orbit||(!view&&walking)||walkMovie.shot()?.guided) return;
    if(piece) return dropPiece(e);
    if(libraryOpen&&!swap) showFurniture(false); // turn the model while comparing
    if(drag) return;
    canvas.focus({preventScroll:true});
    if(insideEdit?.pointer)return;
    if(!e.button&&!(e.ctrlKey&&APPLE)&&insideEdit&&insideDown(e))return canvas.setPointerCapture(e.pointerId);
    if(!(e.ctrlKey&&APPLE)&&!insideEdit&&!decorating&&modelDown(e)) return canvas.setPointerCapture(e.pointerId);
    const right=e.button===2||e.button===0&&e.ctrlKey&&APPLE;
    orbit={id:e.pointerId,x:e.clientX,y:e.clientY,angle,yaw:view?.yaw,pitch:view?.pitch,right,at:(right||e.button===1)&&modelView()?modelLevel(e,viewLevel()):null};
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove=e=>{
    if(insideMotion(e)||modelMove(e)) return;
    if(directTool&&!orbit&&modelView()) return directHover(e);
    if(!orbit||orbit.id!==e.pointerId) return;
    if(Math.hypot(e.clientX-orbit.x,e.clientY-orbit.y)>4) orbit.moved=true;
    if(orbit.at) slideView(e);
    else if(walking&&view){
      view.yaw=orbit.yaw+(e.clientX-orbit.x)*.006;
      view.pitch=Math.max(-1.3,Math.min(1.3,orbit.pitch-(e.clientY-orbit.y)*.006));
    }else angle=orbit.angle+(e.clientX-orbit.x)*.01;
    paint();
  };
  canvas.oncontextmenu=e=>e.preventDefault();               // a Mac sends this when the button goes down, so the menu waits until it is up. A finger: setupLongPress
  canvas.onpointerup=e=>{
    if(orbit?.right&&orbit.id===e.pointerId){if(!orbit.moved) viewMenu(e);return;}
    if(insideEdit)return insideUp(e);
    if(!decorating||orbit?.id!==e.pointerId||Math.hypot(e.clientX-orbit.x,e.clientY-orbit.y)>5)return;
    const o=modelAt(e)?.o;
    if(o?.key==='items')decorSwap(o.id);
  };
  canvas.onpointercancel=e=>{insideUp(e,true);modelUp(true);};
  canvas.onlostpointercapture=e=>{insideUp(e,true);orbit=null;modelUp();};
}
function mode(preview,live=false,wall=null){
  if(insideEdit)insideMode(false,true);
  wallUp(true); // a move that is not finished does not stay
  if(ruler)stopRuler();
  if(directTool&&(preview||wall)){directTool=null;directUI();}
  if(floorsOpen&&(preview||live||wall)) showLevels(false);
  cancelPiece();
  if(walking){
    walkMovie.stop(false);
    stopSteps();
    clearTimeout(walkTimer);walkTimer=null;
    togglePlacement(false);
  }
  walking=live;
  const wasWall=!!wallView;
  wallView=wall;wallDrag=null;wallVersion='';
  viewShift=[0,0];viewKind='';
  if(wasWall!==!!wall) zoom=1;
  orbit=null;
  walkVersion='';
  $('stage').classList.toggle('split',live);
  walkPlanUI();
  $('walkUI').hidden=!live;
  $('wallDrawing').style.display=wall?'':'none'; // an SVG has no hidden property
  $('wallUI').hidden=!wall;
  $('modelInk').style.display='none';
  canvas.hidden=!preview&&!live&&!wall;
  outsideButtons();
  canvas.setAttribute('aria-label',live?'Live walkthrough, drag to look around':'3D cutaway, drag to orbit');
  drawing.style.display=preview||wall?'none':'';
  if((preview||wall) && layer!=='objects'){
    layer='objects';selected='';layerUI();fields();
    $('objects').replaceChildren(new Option('Select an object',''),...records().filter(o=>!isHeld(o.key)).map(o=>new Option(o.name,o.id)));
  }
  for(const [id,active] of [['plan',!preview&&!live&&!wall],['preview',preview],['walk',live],['elevation',!!wall]]){
    $(id).setAttribute('aria-pressed',String(active));
    $(id).classList.toggle('active',active);
  }
  $('hint').textContent=wall?wallHint:live?walkHint:preview?modelHint:layerHint();
  draw();
}
function magnify(n){
  zoom=Math.min(8,Math.max(leastZoom(),zoom*n));
  canvas.hidden||walking||wallView?draw():paint();
}
// Fit shows the house. When a person asks and it is in view already, the whole plot
function fitView(again=false){
  const plot=again&&drawing.style.display!=='none'&&!walking&&zoom===1&&cx===X/2&&cy===Y/2&&wholePlot();
  viewShift=[0,0];if(wallView)wallView.pan=[0,0];fitDimensions();cx=X/2;cy=Y/2;angle=-.35;zoom=1;
  if(plot) ({cx,cy,zoom}=plot);
  magnify(1);
}
$('fit').onclick=e=>fitView(!!e?.isTrusted);
$('plus').onclick=()=>magnify(1.25);
$('minus').onclick=()=>magnify(.8);
$('plan').onclick=()=>mode(false);
$('preview').onclick=()=>mode(true);
$('stage').onwheel=wheelZoom;
window.addEventListener('resize',()=>{if(canvas.hidden||walking||wallView) draw();if(!canvas.hidden) paint();});
window.addEventListener('keydown',e=>{
  if($('movieDialog').open)return;
  if($('saveDialog').open||$('renderDialog').open||$('tourDialog').open||$('importDialog').open) return;
  if(insideEdit&&e.key==='Escape'&&!libraryOpen&&!$('modelDialog').open){if(insideEdit.pointer)insideUp(null,true);else insideMode(false);return;}
  if(floorsOpen&&e.key==='Escape'){showLevels(false);return;}
  if(checkOpen&&e.key==='Escape'&&!drag&&!selected){showLayoutCheck(false);return;}
  if(guidesOpen&&e.key==='Escape'&&!drag&&!selected){showGuidelines(false);return;}
  if(lightingOpen&&e.key==='Escape'){showLighting(false);return;}
  if(materialsOpen&&e.key==='Escape'){showMaterials(false);return;}
  if(libraryOpen){
    if(e.key==='Escape'){
      if(piece) cancelPiece(); else if(swap) cancelSwap(); else showFurniture(false);
      return;
    }
    if(e.target.tagName==='INPUT') return;
    if(piece&&e.key.toLowerCase()==='r'&&!e.ctrlKey&&!e.metaKey){turnPiece();return;}
    if(piece&&e.key==='Enter'&&e.target===piece.card){
      e.preventDefault();
      if(!addPiece(piecePosition(cx,cy))) sayWrong('Centre occupied · Choose another spot');
      return;
    }
    if(!e.ctrlKey&&!e.metaKey)return;
  }
  if(directTool&&directKey(e)) return;
  if(ruler){
    if(e.key==='Escape'){stopRuler();draw();return;}
    if(!['INPUT','SELECT','BUTTON'].includes(e.target.tagName)){
      if(e.key==='Enter'&&ruler.kind==='area'){e.preventDefault();finishArea();return;}
      if(e.key==='Backspace'||((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z')){
        e.preventDefault();$('rulerBack').click();return;
      }
    }
  }
  if(e.key==='Escape'&&(serviceTool||linking)){$('serviceStop').click();return;}
  if(e.key==='Escape'&&railTool){$('rlStop').click();return;}
  if(structTool&&!['INPUT','SELECT'].includes(e.target.tagName)){
    if(e.key==='Escape'){$('stStop').click();return;}
    if(e.key==='Enter'&&!$('stFinish').hidden&&e.target.tagName!=='BUTTON'){e.preventDefault();finishCladding();return;}
    if(e.key==='Backspace'&&structTool.points.length){e.preventDefault();structTool.points.pop();structStatus();draw();return;}
  }
  if(e.key==='Escape'&&tracing){tracing=false;firstPoint=null;refresh();$('hint').textContent=layerHint();return;}
  if(drag){
    if(e.key==='Escape') finishDrag(true);
    return;
  }
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if(planKey(e)) return;
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();$(e.shiftKey?'redo':'undo').click();
  }
  if(e.key==='Escape'){selected='';setSeveral(false);refresh();return;}
  let direction={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(direction) direction=modelWay(direction);
  if(direction&&selected&&!wallView&&!e.ctrlKey&&!e.altKey&&!e.metaKey){
    e.preventDefault();
    const o=current(),step=e.shiftKey?1:+$('snap').value;
    if(layer!=='objects'){
      if(layer==='outline') return editOutline(()=>shiftMeasure(o,null,direction[0]*step,direction[1]*step));
      const before=snapshot();
      if(shiftMeasure(o,null,direction[0]*step,direction[1]*step)){
        remember(before);refresh();
      }else sayWrong(measureError(o));
      return;
    }
    const before=snapshot(), together=group();
    if(together.length){
      shiftGroup(together,()=>[direction[0]*step,direction[1]*step],planIn(before));
      repeatStays=true;remember(before);refresh();
      return;
    }
    const result=moveOnPlan(o,o.x+direction[0]*step,o.y+direction[1]*step,planIn(before),0);
    if(result.error){sayWrong(result.error);return;}
    repeatStays=true;remember(before);refresh();
  }
  if((e.key==='Delete'||e.key==='Backspace')&&selected&&$('remove')){e.preventDefault();$('remove').click();}
});
setupLevels();
setupOutsideView();
setupSketch();
setupDirect();
setupComments();
setupPricing();
setupSales();
setupOutside();
const previewGraphics=setupPreviewGraphics();
setupLighting();
setupMaterials();setupSkirting();setupOpeningStyles();
setupFurniture();
setupSwap();
const openCabinetry=setupCabinetry();
const openParametric=setupParametric();
setupFurnishing();
setupDecorate();
setupInsideEdit();
setupDesignAssistant();
setupPlanGenerator();
setupImport();
setupRoomScan();
setupTours();
setupModelFile();
setupMirror();
setupSave();
setupVersions();
setupLayoutCheck();
setupGuidelines();
setupBuild();
setupExports();
setupDetails();
setupPhotos();
setupJobs();
setupTourTests();
setupSeat();
setupBakes();
setupRenders();
setupLayers();
setupHolds();
setupServices();
setupWallFinishes();
setupTvWall();
setupCopying();
setupRailings();
setupOptions();
setupMood();
setupRuler();
setupStructure();
TALK.setup($('talk'),DATA.speech?.names,DATA.speech?.own);
if(!(DATA.speech?.names.length>1))$('talkChoice').hidden=true;
setupUnits(()=>{draw();rulerPaint();if(current()?.dim)syncMeasure(current());});
const walkMovie=setupWalkMovie();
setupWalk();
setupWallView();
setupWallDrawing();
setupModelEdit();
setupMobile();
$('floor').onchange=e=>{floor=+e.target.value;selected='';tracing=false;firstPoint=null;show();};
$('floor').replaceChildren(...models.map((m,i)=>new Option(m.title||'Floor '+(i+1),i)));
$('floor').hidden=models.length<2;
$('title').textContent=all.name;
show();
