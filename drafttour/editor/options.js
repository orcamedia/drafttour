// The active design is always the ordinary editor document. Inactive designs
// are immutable so undo states can share them, including their embedded assets.
function keepDesign(){
  return structuredClone({label:designName,plan:all,models,imported:!!sheetModel});
}
function checkDesignName(value){
  const name=value.trim();
  if(!name||[...name].length>48||/[\p{C}\p{Zl}\p{Zp}]/u.test(name))throw Error('Enter a name of 1–48 printable characters.');
  if([designName,...alternatives.map(o=>o.label)].some(s=>s.trim().toLowerCase()===name.toLowerCase()))
    throw Error('Choose a different name for this option.');
  return name;
}
function manageDesign(action,index,value){
  if(dragging()||saving)throw Error('Finish the current edit or save first.');
  const other=alternatives[index];
  if(action==='duplicate'||action==='rename'){
    const name=checkDesignName(value);
    if(action==='duplicate'&&alternatives.length>=7)throw Error('This project already has eight options.');
    const previous=action==='duplicate'?keepDesign():null;
    remember();
    if(previous)alternatives=[previous,...alternatives];
    designName=name;
  }else{
    if(!other)throw Error('Choose an option.');
    if(action==='switch'){
      const previous=keepDesign(),next=structuredClone(other);
      remember();
      alternatives=alternatives.map(o=>o===other?previous:o);
      designName=next.label;
      all=next.plan; models=next.models; sheetModel=next.imported?models[0]:null;
      floor=Math.min(floor,models.length-1);
      selected='';layer='objects';tracing=false;firstPoint=null;
      lightGesture=finishGesture=null;
      walkVersion='';
    }else if(action==='delete'){
      remember();
      alternatives=alternatives.filter(o=>o!==other);
    }else throw Error('Unknown design action.');
  }
  show();
  if(action==='switch')$('fit').click();
}

// Use the same symbols, room areas and prices as the editor. Only the
// synchronous drawing pass needs a different floor context.
function designView(doc,scenes,index){
  if(!scenes[index])return null;
  const previous={all,models,plan,M,floor};
  try{
    all=doc;models=scenes;floor=index;M=models[floor];plan=planAt(floor);
    const objects=records(),rooms=plan.rooms.map(r=>({name:r.name,at:roomCentre(r),area:areaOf(r)}));
    const estimate=all.pricing?estimateCosts(all.pricing,costPlacements()):null;
    const colors={Floor:plan.finishes?.floor?.color,Wall:plan.finishes?.wall?.color,Wood:all.palette?.oak,Fabric:all.palette?.fabric};
    const swatches=Object.entries(colors).filter(([,v])=>/^#[0-9a-f]{6}$/i.test(v))
      .map(([k,v])=>`<span><i style="background:${v}"></i>${k}</span>`).join('');
    return {outline:M.outline,rooms,estimate,swatches,items:plan.items?.length||0,
      structure:structureSymbols()+liftSymbols(),
      objects:objects.map(o=>({key:o.key+':'+JSON.stringify(Array.isArray(o.obj)?o.obj:{...o.obj,id:undefined}),svg:symbol(o)}))};
  }finally{({all,models,plan,M,floor}=previous);}
}
function designCard(label,view,other,w,h,highlight){
  const heading='<h3>'+escapeText(label)+'</h3>';
  if(!view)return heading+'<p>This option has no matching floor.</p>';
  const scale=Math.max(w,h)/600,margin=scale*20;
  const matches=new Map();
  for(const {key} of other?.objects||[])matches.set(key,(matches.get(key)||0)+1);
  let different=0;
  const symbols=view.objects.map(({key,svg})=>{
    const count=matches.get(key)||0;
    if(count)matches.set(key,count-1);else different++;
    return count&&highlight?'<g opacity=".22">'+svg+'</g>':svg;
  }).join('');
  const names=view.rooms.map(({name,at:[x,y]})=>
    `<text x="${x}" y="${y}" text-anchor="middle" fill="#143346" stroke="white" stroke-width="${scale*4}" paint-order="stroke" font-size="${scale*15}">${escapeText(name)}</text>`).join('');
  const area=view.rooms.reduce((n,r)=>n+r.area,0);
  const cost=view.estimate;
  return heading+`<svg viewBox="${-margin} ${-margin} ${w+2*margin} ${h+2*margin}" role="img" aria-label="Floor plan">
    <polygon points="${view.outline.join(' ')}" fill="white" stroke="#66818b" stroke-width="${scale*2}"/>
    ${view.structure}${symbols}${names}</svg>
    <div class="designStats"><b>${area.toFixed(1)} m²</b> room area · ${view.rooms.length} rooms · ${view.items} furniture items</div>
    <div class="designColors">${view.swatches}</div>
    <p>${cost?'Project estimate '+escapeText(cost.currency)+' '+costText(cost.total)+(cost.missing?' · partial':''):'No project estimate'}</p>`+
    (other?'<small>'+different+' unmatched plan objects</small>':'')+
    '<ul>'+view.rooms.map(r=>'<li>'+escapeText(r.name)+'<b>'+r.area.toFixed(1)+' m²</b></li>').join('')+'</ul>';
}
function setupOptions(){
  const dialog=$('optionsDialog'),select=$('designOther'),level=$('designFloor'),name=$('designName');
  function compare(){
    const other=alternatives[+select.value],index=+level.value;
    const left=designView(all,models,index),right=other&&designView(other.plan,other.models,index);
    const [,,w,h]=bounds([...(left?.outline||[]),...(right?.outline||[])]);
    const highlight=!!(left&&right&&$('optionsChanges').checked);
    $('designLeft').innerHTML=designCard(designName,left,right,w,h,highlight);
    $('designRight').innerHTML=other?designCard(other.label,right,left,w,h,highlight):
      '<h3>Explore another layout</h3><p>Duplicate this design and edit the copy. The original stays available here for comparison.</p>';
  }
  function choose(){
    const other=alternatives[+select.value];
    const n=Math.max(models.length,other?.models.length||0);
    level.replaceChildren(...Array.from({length:n},(_,i)=>new Option('Floor '+(i+1),i)));
    level.value=String(floor);level.hidden=n===1;
    $('designDelete').textContent='Delete alternative';
    compare();
  }
  function open(){
    if(dragging()||saving)return;
    if(walking)stopSteps();
    select.replaceChildren(...alternatives.map((o,i)=>new Option(o.label,i)));
    select.value='0';
    for(const k of ['designCompare','designSwitch','designDelete','designFilter'])$(k).hidden=!alternatives.length;
    $('designDuplicate').disabled=alternatives.length>=7;
    $('designError').textContent='';
    let n=1;
    while([designName,...alternatives.map(o=>o.label)].includes('Option '+String.fromCharCode(65+n)))n++;
    name.value='Option '+String.fromCharCode(65+n);
    $('designCurrent').textContent=designName;
    choose();
    if(!dialog.open)dialog.showModal();
  }
  $('openDesigns').onclick=open;
  dialog.onkeydown=e=>e.stopPropagation();
  $('designClose').onclick=()=>dialog.close();
  select.onchange=choose;
  level.onchange=$('optionsChanges').onchange=compare;
  for(const action of ['duplicate','rename','switch','delete']){
    const button=$('design'+title(action));
    button.onclick=()=>{
      if(action==='delete'&&button.textContent!=='Confirm delete'){
        button.textContent='Confirm delete';return;
      }
      try{
        manageDesign(action,+select.value,name.value);
        if(action==='delete'||action==='rename')open();
        else dialog.close();
        $('hint').textContent='Editing '+designName;
      }catch(error){$('designError').textContent=error.message;}
    };
  }
}
