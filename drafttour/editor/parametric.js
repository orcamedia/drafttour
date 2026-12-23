// A preset is just a starting point. Saved items contain dimensions and
// settings, never a reference to the preset or a copy of the mesh.
const furniturePresets={
  grid:     {type:'cabinet',w:1200,l:380,height:1200,material:'oak',parametric:{panel:22,rows:3,columns:3,doors:0,drawers:0,feet:0}},
  bookcase: {type:'cabinet',w:900,l:320,height:2000,material:'white',parametric:{panel:18,rows:5,columns:2,doors:2,drawers:0,feet:60}},
  console:  {type:'cabinet',w:1600,l:420,height:650,material:'oakD',parametric:{panel:22,rows:2,columns:4,doors:2,drawers:2,feet:120}},
  dining:   {type:'table',w:1800,l:900,height:750,material:'oak',parametric:{panel:36,leg:65,inset:80}},
  coffee:   {type:'table',w:1000,l:600,height:420,material:'char',parametric:{panel:28,leg:45,inset:40}},
  wardrobe: {type:'cupboard',w:1350,l:600,height:2200,material:'oak',parametric:{panel:18,columns:3,feet:70}}
};
function furnitureProblem({type,w,l,height,above_floor=0,parametric:p},ceil){
  const {limits,families}=DATA.furnitureRules;
  const values={...p,width:w,depth:l,height};
  for(const [key,[min,max]] of Object.entries({...limits,...families[type]})){
    const n=values[key];
    if(!Number.isFinite(n)||n<min||n>max)return title(key)+' must be between '+min+' and '+max+'.';
    if(key in p&&!Number.isInteger(n))return title(key)+' must be a whole number.';
  }
  if(height+above_floor>ceil)return 'This piece is taller than the available height.';
  if(type==='table'){
    if(2*(p.inset+p.leg)+40>Math.min(w,l))return 'Leave at least 40 mm between table legs.';
  }else if(type==='cupboard'){
    const [least,most]=DATA.furnitureRules.door;
    if(w/p.columns<least||w/p.columns>most)return 'Each door must be '+least+' to '+most+' mm wide. Change their number.';
    if(height-p.feet<600)return 'The doors need at least 600 mm above the plinth.';
  }else{
    if(p.doors+p.drawers>p.rows*p.columns)return 'There are more inserts than compartments.';
    if(w<p.columns*100+(p.columns+1)*p.panel||height-p.feet<p.rows*100+(p.rows+1)*p.panel)
      return 'Each opening needs at least 100 mm of clear width and height.';
  }
  return '';
}
function furniturePlan(type,w,l,p){
  let detail='';
  if(type==='cabinet')for(let i=1;i<p.columns;i++)detail+='M'+(w*(i/p.columns-.5))+' '+(-l/2)+'v'+l;
  if(type==='cupboard')detail='M'+(-w/2)+' '+(-l/2)+'l'+w+' '+l+'M'+(-w/2)+' '+(l/2)+'l'+w+' '+(-l);     // crossed, as every cupboard is on the drawing
  return {svg:'M'+(-w/2)+' '+(-l/2)+'h'+w+'v'+l+'h'+(-w)+'Z',detail};
}
function furniturePreview(piece){
  const colors={oak:'#c2a37d',oakD:'#a5835c',white:'#f3f1ec',char:'#3b3a38',black:'#1d1d1e'};
  const {w,l,height}=piece;
  const project=(x,y,z)=>[x+w/2+(l/2-z)*.48,height-y+(z+l/2)*.32].join(',');
  let art='';
  for(const {mat,a,b,c,d,e,f} of furnitureBoards(piece)){
    const color=escapeText(all.palette?.[mat]||colors[mat]);
    const top=[project(a,d,e),project(b,d,e),project(b,d,f),project(a,d,f)];
    const side=[project(b,c,e),project(b,c,f),project(b,d,f),project(b,d,e)];
    const front=[project(a,c,f),project(b,c,f),project(b,d,f),project(a,d,f)];
    const face=(pts,fill)=>'<polygon points="'+pts.join(' ')+'" fill="'+fill+'"/>';
    art+=face(top,color)+face(top,'#ffffff40')+face(side,color)+face(side,'#00000035')+face(front,color);
  }
  return '<svg aria-hidden="true" viewBox="-30 -30 '+(w+l*.48+60)+' '+(height+l*.32+60)+'" stroke="#1c303533" stroke-width="1.5">'+art+'</svg>';
}
function setupParametric(){
  const dialog=$('pfDialog'), preset=$('pfPreset'), rules=DATA.furnitureRules;
  const input=k=>$('pf-'+k);
  for(const [k,[min,max]] of Object.entries({...rules.limits,...rules.families.cabinet,...rules.families.table})){
    input(k).min=min;input(k).max=max;
  }
  $('pfFinish').innerHTML=Object.entries(rules.finishes).map(([key,label])=>'<option value="'+key+'">'+label+'</option>').join('');
  let target,type;
  dialog.onkeydown=e=>e.stopPropagation();
  function read(){
    const parametric={};
    for(const key of ['panel',...Object.keys(rules.families[type])])parametric[key]=input(key).value===''?NaN:Number(input(key).value);
    return {type,parametric,material:$('pfFinish').value,w:+input('width').value,l:+input('depth').value,
      height:+input('height').value,above_floor:target?.obj.above_floor||0};
  }
  function preview(){
    const piece=read(),error=furnitureProblem(piece,M.ceil),p=piece.parametric;
    $('pfApply').disabled=!!error;
    $('pfError').textContent=error;
    if(!error)$('pfView').innerHTML=furniturePreview(piece);
    $('pfView').style.opacity=error ? .35 : 1;
    $('pfInfo').textContent=error?'':type==='table'?
      Math.round(piece.height-p.panel)+' mm clear under top':type==='cupboard'?
      p.columns+(p.columns>1?' doors · ':' door · ')+Math.round(piece.w/p.columns)+' mm wide each':
      p.rows*p.columns+' compartments · '+Math.floor((piece.w-p.panel)/p.columns-p.panel)+' × '+
      Math.floor((piece.height-p.feet-p.panel)/p.rows-p.panel)+' mm clear each';
    return !error;
  }
  function load(piece){
    type=piece.type;
    $('pfStorage').hidden=type==='table';
    $('pfTable').hidden=type!=='table';
    const robe=type==='cupboard';                        // a wardrobe has a door in each column and a plinth, so the other boxes go
    for(const key of ['Rows','Doors','Drawers'])$('pf'+key+'Box').hidden=robe;
    $('pfColumnsName').textContent=robe?'Doors':'Columns';
    $('pfFeetName').textContent=robe?'Plinth height (mm)':'Foot height (mm)';
    $('pfStorageHint').textContent=robe?'A door in each column, with long handles where two doors meet. Set the plinth to 0 for doors down to the floor.':'Doors fill the bottom row first, then drawers. Set feet to 0 for a flush base.';
    $('pfFinish').value=piece.material||'oak';
    for(const [k,v] of Object.entries({width:piece.w,depth:piece.l,height:piece.height,...piece.parametric}))input(k).value=v;
    preview();
  }
  function open(o){
    target=o;
    preset.value=o?'': 'grid';
    $('pfApply').textContent=o?'Apply changes':'Add to plan';
    if(!o)load(furniturePresets.grid);
    else{
      const side=['left','right'].includes(o.obj.face);
      load({...o.obj,w:side?o.h:o.w,l:side?o.w:o.h});
    }
    dialog.showModal();
  }
  $('pfNew').onclick=()=>open(null);
  $('pfCancel').onclick=()=>dialog.close();
  preset.onchange=()=>load(furniturePresets[preset.value]);
  $('pfForm').oninput=preview;
  $('pfForm').onsubmit=e=>{
    e.preventDefault();
    if(!preview())return;
    const {w,l,type,parametric,material,height}=read();
    const side=['left','right'].includes(target?.obj.face);
    const [wide,deep]=side?[l,w]:[w,l];
    const {x,y,occupied}=target||cabinetPosition(wide,deep);
    const item={...target?.obj,type,parametric,material,height,at:[x,y,x+wide,y+deep]};
    dialog.close();
    if(layer!=='objects')chooseLayer('objects');
    edit(()=>{
      const items=plan.items??=[],i=target?target.i:items.length;
      items[i]=item;selected='items-'+i;
    });
    $('hint').textContent=occupied?'No clear spot nearby · Drag the piece into free space':'Furniture saved · Drag to move or rotate in the inspector';
  };
  return open;
}
