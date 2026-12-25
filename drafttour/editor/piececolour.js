// Colours of a piece of its own: this sofa in green, while the others keep the colours of the plan. Kept in the plan as
// colors: {fabric: "#..."}, by the material a part is made of, or as part1, part2 ... for the parts of a model with colours of its own.
const PIECE_PARTS={fabric:'Fabric',linen:'Linen',leather:'Leather',oak:'Wood',oakD:'Dark wood',oakP:'Plain wood',door:'Door wood',box:'Storage boxes',char:'Charcoal parts',stone:'Stone',
  white:'White parts',black:'Black parts',silver:'Silver metal',steel:'Steel',brass:'Brass',mesh:'Mesh',rug:'Rug',pot:'Pot',shelf:'Shelving',locker:'Doors',china:'China',paper:'Paper',clad:'Cladding',frame:'Frame',col:'Column'};
const PLAIN_LOOK=new Set(['lamp','mirror','screen','glass','leaf','leaf2','amber','sheer','frosted','tinted']); // what these are made of says how they look
const canColour=obj=>!Array.isArray(obj.model)&&!cabinetRun(obj)&&!obj.parametric?.fronts&&obj.type!=='wall_light';
const colourKind=obj=>typeof obj.model==='string'?'model:'+obj.model:obj.type+':'+(obj.material||'')+(obj.design||'');
const drawnMaterials=new Map();
// What the parts of a piece are called and the colour each has now: [key, name, colour]
function pieceColours(o){
  const {colors={},...obj}=o.obj;
  if(typeof obj.model==='string'){
    const found=new Map();
    let other=0;
    (library[obj.model]?.prims||[]).forEach((p,k)=>{
      if(p.diffuser||p.clear) return;
      const key=p.dye||'part'+(k+1);
      if(!found.has(key)) found.set(key,[key,p.dye?PIECE_PARTS[p.dye]||title(p.dye):'Part '+(++other),colors['part'+(k+1)]||colors[p.dye]||dyed(p,all.palette).mean]);
    });
    const list=[...found.values()].toSorted((a,b)=>/^part/.test(a[0])-/^part/.test(b[0]));
    if(list.length===1) list[0][1]='Colour';
    return list;
  }
  const item=sceneObjects(true).items[o.i],id=JSON.stringify({...item,x:0,d:0,colors:0,angle:0,turn:0});
  if(!drawnMaterials.has(id)){
    const empty=Object.fromEntries(BUILDING.map(k=>[k,[]])),{colors,...plain}=item;
    const built=buildScene(THREE,{...M,...empty,palette:{},items:ownItems([plain],[],M.doorH),slab:null});
    const names=[...new Set([...built.panels,...built.parts].map(p=>p.mat))].filter(n=>/^[a-zA-Z]+2?$/.test(n)&&!PLAIN_LOOK.has(n));
    for(const {geo} of built.parts) geo.dispose();
    if(drawnMaterials.size>400) drawnMaterials.clear();
    drawnMaterials.set(id,names.map(n=>[n,built.MATS[n].c]));
  }
  return drawnMaterials.get(id).map(([key,usual])=>[key,PIECE_PARTS[key]||title(key),colors[key]||all.palette?.[key]||usual]);
}
const sameColours=list=>list.length&&list.every(o=>o.key==='items'&&canColour(o.obj)&&colourKind(o.obj)===colourKind(list[0].obj))?pieceColours(list[0]):[]; // for pieces that are alike
function colourFields(list){
  const parts=sameColours(list);
  if(!parts.length) return '';
  return '<div id="pieceColours"><small>'+(list.length>1?'Colours of all '+list.length:'Colours')+'</small>'+parts.map(([key,name,colour])=>
    '<label>'+escapeText(name)+'<input type="color" id="pc-'+key+'" value="'+escapeText(colour)+'"></label>').join('')+
    (list.some(o=>o.obj.colors)?'<button id="pieceColoursOff">Back to the usual colours</button>':'')+'</div>';
}
function wireColours(list){
  const parts=sameColours(list);
  if(!parts.length) return;
  const ids=list.map(o=>o.id), pieces=()=>records().filter(o=>ids.includes(o.id)), what=list.length>1?countOf(list.length):pieceLabel(list[0].obj.model||list[0].obj.type);
  for(const [key,name] of parts) $('pc-'+key).onchange=()=>{
    const colour=$('pc-'+key).value;
    edit(()=>{for(const o of pieces()) plan.items[o.i].colors={...plan.items[o.i].colors,[key]:colour};});
    $('hint').textContent=what+' · '+name+' in a colour of its own';
  };
  if($('pieceColoursOff')) $('pieceColoursOff').onclick=()=>{
    edit(()=>{for(const o of pieces()) delete plan.items[o.i].colors;});
    $('hint').textContent=what+' · Back to the usual colours';
  };
}
// The colours that a new model can take over from the piece it replaces: those of the same material.
function keptColours(colors,name){
  const has=new Set((library[name]?.prims||[]).map(p=>p.dye)),kept=Object.entries(colors||{}).filter(([key])=>has.has(key));
  return kept.length?{colors:Object.fromEntries(kept)}:{};
}
