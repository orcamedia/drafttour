// Colours of a piece of its own: this sofa in green, while the others keep the colours of the plan. Kept in the plan as
// colors: {fabric: "#..."}, by the material a part is made of, or as part1, part2 ... for the parts of a model with colours of its own.
const PIECE_PARTS={fabric:'Fabric',linen:'Linen',leather:'Leather',oak:'Wood',oakD:'Dark wood',oakP:'Plain wood',door:'Door wood',box:'Storage boxes',char:'Charcoal parts',stone:'Stone',
  white:'White parts',black:'Black parts',silver:'Silver metal',steel:'Steel',brass:'Brass',mesh:'Mesh',rug:'Rug',pot:'Pot',shelf:'Shelving',locker:'Doors',china:'China',paper:'Paper',clad:'Cladding',frame:'Frame',col:'Column'};
// What a part can be covered with: finishes: {fabric: "boucle"}, by the same names as colors. As cloth in photofinish.py
const photosLike=like=>Object.keys(DATA.photos).filter(kind=>DATA.photos[kind].like===like&&kind!=='herringbone');
const COVERS=[['Fabric',photosLike('carpet')],['Wood',photosLike('wood')],['Stone',photosLike('marble')]];
const CLOTH_PARTS=/^(fabric|linen|leather|white|rug|mesh)$/, HARD_PARTS=/^(oak|oakD|oakP|door|box|char|stone|shelf|locker|clad|paper)$/;
const clothOf=({finishes,colors})=>finishes?Object.fromEntries(Object.entries(finishes).map(([part,kind])=>[part,{kind,color:colors?.[part]||DATA.photos[kind].color,scale:DATA.photos[kind].size,rotation:0,...(DATA.photos[kind].like==='wood'?{grain:1}:{})}])):undefined;
// The list of wood and stone for a cabinet. plain: what it is without. tiled: a worktop or a splashback, which can have tiles too
const madeOptions=(plain,tiled)=>'<option value="">'+plain+'</option>'+[...COVERS.filter(([group])=>group!=='Fabric'),...(tiled?[['Tiles',photosLike('tile')]]:[])].map(([group,kinds])=>'<optgroup label="'+group+'">'+kinds.map(kind=>'<option value="'+kind+'">'+escapeText(DATA.photos[kind].name)+'</option>').join('')+'</optgroup>').join('');
// The same for a cabinet with round ends, which names them in parametric. As settings() and finishes() in parametric.py
function roundFinish({parametric:{finish,top_finish,...p}}){
  const made={...(finish&&{body:finish}),...(top_finish&&{top:top_finish})},photo=kind=>DATA.photos[kind].color;
  const parametric={...DATA.furnitureRules.look,...(finish&&{color:photo(finish)}),...(top_finish&&{top_color:photo(top_finish)}),...p};
  return {parametric,...((finish||top_finish)&&{cloth:clothOf({finishes:made,colors:{body:parametric.color,top:parametric.top_color}})})};
}
// What a door is made of, with its frame. As door() in photofinish.py
const doorLook=({finish,color})=>finish?{cloth:clothOf({finishes:{door:finish},colors:{door:color}}).door}:color?{paint:color}:{};
// In one word, for the list Made of: a finish, wood for a door as it comes, or its glass
const doorMade=a=>typeof a.glass==='string'?a.glass:glassDoor(a)?'clear':a.finish||'wood';
const doorColour=a=>a.color||(a.finish?DATA.photos[a.finish].color:all.palette?.door||'#bd9d78');
function makeDoor(a,kind){
  delete a.glass;delete a.finish;delete a.color;
  if(kind in GLAZING)delete a.relief;       // glass is not carved
  else{delete a.bars;delete a.solid_below;} // and wood has no panes
  if(DATA.photos[kind])a.finish=kind;
  if(kind==='wood'&&(all.door_style?.finish||all.door_style?.color))a.color=all.palette?.door||'#bd9d78';       // not what the plan has for its doors
  if(kind in GLAZING){if(kind!=='clear')a.glass=kind;else if(!glassDoor(a))a.glass=true;}
  else if(glassDoor(a))a.glass=false;
  if(!glassDoor(a)){delete a.frame;delete a.frame_width;}
}
function plainDoor(a){delete a.color;if(glassDoor(a))a.glass=false;} // without its colour it is still no glass door
const doorChoices=(kind,solid=true)=>{
  const option=(k,t)=>'<option value="'+k+'"'+(k===kind?' selected':'')+'>'+escapeText(t)+'</option>';
  return (kind===null?'<option value="?" selected disabled>Mixed</option>':'')+(solid?option('wood','Wood or paint')+
    COVERS.filter(([group])=>group!=='Fabric').map(([group,kinds])=>'<optgroup label="'+group+'">'+kinds.map(k=>option(k,DATA.photos[k].name)).join('')+'</optgroup>').join(''):'')+
    '<optgroup label="Glass">'+Object.entries(GLAZING).map(([k,t])=>option(k,t+' glass')).join('')+'</optgroup>';
};
// The same for a run of cabinets, by the names of its fronts, with the colours that go with it. As finished() in cabinets.py
function runFinish(obj){
  if(!obj.finishes) return {};
  const made={...obj.finishes},own=obj.fronts||{};
  if(obj.splashback&&made.worktop&&!made.splashback&&!own.splashback) made.splashback=made.worktop;
  const fronts={...Object.fromEntries(Object.entries(made).map(([k,kind])=>[k,DATA.photos[kind].color])),...own};
  return {fronts,cloth:clothOf({finishes:made,colors:fronts})};
}
const PLAIN_LOOK=new Set(['lamp','mirror','screen','glass','leaf','leaf2','amber','sheer','frosted','tinted','ribbed']); // what these are made of says how they look
const canColour=obj=>!Array.isArray(obj.model)&&!cabinetRun(obj)&&!obj.parametric?.fronts&&obj.type!=='wall_light';
const colourKind=obj=>typeof obj.model==='string'?'model:'+obj.model:obj.type+':'+(obj.material||'')+(obj.design||'');
const drawnMaterials=new Map();
// What the parts of a piece are called and the colour each has now: [key, name, colour]
function pieceColours(o){
  const {colors={},...obj}=o.obj,cloth=clothOf(o.obj)||{};
  if(typeof obj.model==='string'){
    const found=new Map();
    let other=0;
    (library[obj.model]?.prims||[]).forEach((p,k)=>{
      if(p.diffuser||p.clear) return;
      const key=p.dye||'part'+(k+1);
      if(!found.has(key)) found.set(key,[key,p.dye?PIECE_PARTS[p.dye]||title(p.dye):'Part '+(++other),colors['part'+(k+1)]||cloth['part'+(k+1)]?.color||colors[p.dye]||cloth[p.dye]?.color||dyed(p,all.palette).mean]);
    });
    const list=[...found.values()].toSorted((a,b)=>/^part/.test(a[0])-/^part/.test(b[0]));
    if(list.length===1) list[0][1]='Colour';
    return list;
  }
  const item=sceneObjects(true).items[o.i],id=JSON.stringify({...item,x:0,d:0,colors:0,cloth:0,angle:0,turn:0});
  if(!drawnMaterials.has(id)){
    const empty=Object.fromEntries(BUILDING.map(k=>[k,[]])),{colors,cloth,...plain}=item;
    const built=buildScene(THREE,{...M,...empty,palette:{},items:ownItems([plain],[],M.doorH),slab:null});
    const names=[...new Set([...built.panels,...built.parts].map(p=>p.mat))].filter(n=>/^[a-zA-Z]+2?$/.test(n)&&!PLAIN_LOOK.has(n));
    for(const {geo} of built.parts) geo.dispose();
    if(drawnMaterials.size>400) drawnMaterials.clear();
    drawnMaterials.set(id,names.map(n=>[n,built.MATS[n].c]));
  }
  return drawnMaterials.get(id).map(([key,usual])=>[key,PIECE_PARTS[key]||title(key),colors[key]||cloth[key]?.color||all.palette?.[key]||usual]);
}
const sameColours=list=>list.length&&list.every(o=>o.key==='items'&&canColour(o.obj)&&colourKind(o.obj)===colourKind(list[0].obj))?pieceColours(list[0]):[]; // for pieces that are alike
// The numbered parts of a model are its legs and handles when it names its materials, and may be anything when it names nothing
const coverable=(obj,key)=>CLOTH_PARTS.test(key)||HARD_PARTS.test(key)||/^part/.test(key)&&!(library[obj.model]?.prims||[]).some(p=>p.dye);
function clothField(list,key,name){
  if(!coverable(list[0].obj,key)) return '';
  const now=new Set(list.map(o=>o.obj.finishes?.[key]||'')), option=(value,label,on)=>'<option value="'+value+'"'+(on?' selected':'')+'>'+escapeText(label)+'</option>';
  return '<label>'+escapeText(name==='Colour'?'Material':name+' material')+'<select id="pm-'+key+'">'+(now.size>1?'<option value="?" selected disabled>Mixed</option>':'')+
    option('','As it comes',now.size===1&&now.has(''))+COVERS.filter(([group])=>group==='Fabric'||!CLOTH_PARTS.test(key)).map(([group,kinds])=>'<optgroup label="'+group+'">'+kinds.map(kind=>option(kind,DATA.photos[kind].name,now.size===1&&now.has(kind))).join('')+'</optgroup>').join('')+'</select></label>';
}
function colourFields(list){
  const parts=sameColours(list);
  if(!parts.length) return '';
  return '<div id="pieceColours"><small>'+(list.length>1?'Colours of all '+list.length:'Colours')+'</small>'+parts.map(([key,name,colour])=>
    '<label>'+escapeText(name)+'<input type="color" id="pc-'+key+'" value="'+escapeText(colour)+'"></label>'+clothField(list,key,name)).join('')+
    (list.some(o=>o.obj.colors||o.obj.finishes)?'<button id="pieceColoursOff">Back to the usual look</button>':'')+'</div>';
}
function wireColours(list){
  const parts=sameColours(list);
  if(!parts.length) return;
  const ids=list.map(o=>o.id), pieces=()=>records().filter(o=>ids.includes(o.id)), what=list.length>1?countOf(list.length):pieceLabel(list[0].obj.model||list[0].obj.type);
  // pickedAs: they stay chosen, for the next change
  for(const [key,name] of parts) if(coverable(list[0].obj,key)) $('pm-'+key).onchange=()=>{
    const kind=$('pm-'+key).value;
    edit(()=>{for(const o of pieces()){
      const {[key]:was,...rest}=plan.items[o.i].finishes||{},finishes=kind?{...rest,[key]:kind}:rest;
      if(Object.keys(finishes).length) plan.items[o.i].finishes=finishes;else delete plan.items[o.i].finishes;
    }pickedAs=null;});
    $('hint').textContent=what+' · '+name+(kind?' in '+DATA.photos[kind].name.toLowerCase():' as it comes');
  };
  for(const [key,name] of parts) $('pc-'+key).onchange=()=>{
    const colour=$('pc-'+key).value;
    edit(()=>{for(const o of pieces()) plan.items[o.i].colors={...plan.items[o.i].colors,[key]:colour};pickedAs=null;});
    $('hint').textContent=what+' · '+name+' in a colour of its own';
  };
  if($('pieceColoursOff')) $('pieceColoursOff').onclick=()=>{
    edit(()=>{for(const o of pieces()){delete plan.items[o.i].colors;delete plan.items[o.i].finishes;}pickedAs=null;});
    $('hint').textContent=what+' · Back to the usual look';
  };
}
// The colours, or the cloths, that a new model can take over from the piece it replaces: those of the same material.
function keptColours(colors,name,as='colors'){
  const has=new Set((library[name]?.prims||[]).map(p=>p.dye)),kept=Object.entries(colors||{}).filter(([key])=>has.has(key));
  return kept.length?{[as]:Object.fromEntries(kept)}:{};
}
