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
    const objects=records(),rooms=plan.rooms.map(r=>({id:r.id,name:r.name,at:roomCentre(r),area:areaOf(r)}));
    const estimate=all.pricing?estimateCosts(all.pricing,costPlacements()):null;
    const colors={Floor:plan.finishes?.floor?.color,Wall:plan.finishes?.wall?.color,Wood:all.palette?.oak,Fabric:all.palette?.fabric};
    const swatches=Object.entries(colors).filter(([,v])=>/^#[0-9a-f]{6}$/i.test(v))
      .map(([k,v])=>`<span><i style="background:${v}"></i>${k}</span>`).join('');
    const floors=plan.rooms.map(r=>{
      const color=floorFinish(r)?.color||colors.Floor;
      return /^#[0-9a-f]{6}$/i.test(color)?roomRings(r).map(ring=>
        `<polygon points="${ring.join(' ')}" fill="${color}"/>`).join(''):'';
    }).join('');
    return {outline:M.outline,rooms,estimate,swatches,floors,items:plan.items?.length||0,
      structure:structureSymbols()+liftSymbols(),
      rest:Object.fromEntries(DESIGN_REST.map(k=>[k,JSON.stringify(plan[k]||null,(k,v)=>k==='id'?undefined:v)])),
      objects:objects.map(o=>({...designObject(o),key:o.key+':'+JSON.stringify(Array.isArray(o.obj)?o.obj:{...o.obj,id:undefined}),svg:symbol(o)}))};
  }finally{({all,models,plan,M,floor}=previous);}
}
// What the list of changes tells of an object, and the other parts of a floor, which it only names
const DESIGN_REST=['stairs','lifts','railings','columns','fittings','lighting','finishes','wall_finishes','services','levels','level_steps'];
const DESIGN_WORDS={stairs:'stairs',lifts:'lifts',railings:'railings',columns:'columns',fittings:'ceiling lights',lighting:'lighting',finishes:'floor and wall finishes',wall_finishes:'finishes on parts of walls',services:'sockets and water points',levels:'levels of the floor',level_steps:'steps within a floor'};
function designObject(o){
  const {id,at,line,path,x,y,w,h,...set}=Array.isArray(o.obj)?{}:o.obj,mid=[o.x+o.w/2,o.y+o.h/2],room=['walls','partitions'].includes(o.key)?null:plan.rooms.find(r=>inRoom(r,mid));
  return {id:o.obj.id,kind:o.key,name:o.name.replace(/ \d+$/,''),mid,size:[o.w,o.h],points:JSON.stringify(o.points||null),set:JSON.stringify(set),turn:JSON.stringify([set.face,set.angle||0]),room:room?.name||''};
}
// The changes between two designs on one floor. An object keeps its id in every option, so that it is known after it moved.
function designChanges(view,other){
  const mine=[],theirs=[],changed=[],left=new Map(other.objects.filter(o=>o.id).map(o=>[o.id,o])),spare=other.objects.filter(o=>!o.id);
  const says=o=>o.name+(o.room?' in '+o.room:'');
  for(const o of view.objects){
    const same=o.id?left.get(o.id):spare.splice(spare.findIndex(q=>q.key===o.key)>>>0,1)[0];
    if(!same||same.kind!==o.kind){mine.push(says(o));continue;}
    left.delete(o.id);
    const far=gapTo(o.mid,same.mid),what=[],wall=['walls','partitions'].includes(o.kind);
    if(o.name!==same.name) what.push('was '+same.name.toLowerCase());
    if(o.size.some((n,k)=>Math.abs(n-same.size[k])>=1)&&o.name===same.name){
      const of=q=>q.size.map(n=>lengthText(Math.round(n))).join(' × ');
      what.push(wall&&o.points==='null'?'length '+lengthText(Math.round(Math.max(...same.size)))+' → '+lengthText(Math.round(Math.max(...o.size))):of(same)+' → '+of(o));
    }
    const grown=o.name===same.name?Math.hypot(...o.size.map((n,k)=>(n-same.size[k])/2)):0; // pulled at one side, its middle moves too
    if(far>=1&&far>grown+1&&!(wall&&what.length)) what.push('moved '+lengthText(Math.round(far))+(o.room!==same.room&&same.room?' from '+same.room:''));
    if(o.turn!==same.turn) what.push('turned');
    if(!what.length&&(o.set!==same.set||o.points!==same.points)) what.push('other settings');
    if(what.length) changed.push(says(o)+': '+what.join(', '));
  }
  theirs.push(...[...left.values(),...spare].map(says));
  const rooms=new Map(other.rooms.map(r=>[r.id||r.name,r]));
  for(const r of view.rooms){
    const same=rooms.get(r.id||r.name);
    if(!same){mine.push('Room '+r.name);continue;}
    rooms.delete(r.id||r.name);
    const what=[...(r.name!==same.name?['was '+same.name]:[]),...(Math.abs(r.area-same.area)>=.05?[same.area.toFixed(1)+' → '+r.area.toFixed(1)+' m²']:[])];
    if(what.length) changed.push('Room '+r.name+': '+what.join(', '));
  }
  theirs.push(...[...rooms.values()].map(r=>'Room '+r.name));
  return {mine,theirs,changed,rest:DESIGN_REST.filter(k=>view.rest[k]!==other.rest[k]).map(k=>DESIGN_WORDS[k])};
}
function designList(label,otherLabel,{mine,theirs,changed,rest}){
  const count=list=>{const n=new Map();for(const s of list) n.set(s,(n.get(s)||0)+1);return [...n].map(([s,k])=>'<li>'+escapeText(s)+(k>1?' × '+k:'')+'</li>').join('');};
  const part=(name,list)=>list.length?'<section><h4>'+escapeText(name)+' ('+list.length+')</h4><ul>'+count(list)+'</ul></section>':'';
  const parts=part('Changed in '+label,changed)+part('Only in '+label,mine)+part('Only in '+otherLabel,theirs);
  return '<h3>What is different on this floor</h3>'+(parts?'<div class="designParts">'+parts+'</div>':rest.length?'':'<p>Nothing. The two are the same here.</p>')+(rest.length?'<p>'+(parts?'Also different: ':'Different: ')+rest.join(', ')+'.</p>':'');
}
function designDrawing(view,other,w,h,highlight,translate=s=>s){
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
    `<text x="${x}" y="${y}" text-anchor="middle" fill="#143346" stroke="white" stroke-width="${scale*4}" paint-order="stroke" font-size="${scale*15}">${escapeText(translate(name))}</text>`).join('');
  return {different,svg:`<svg viewBox="${-margin} ${-margin} ${w+2*margin} ${h+2*margin}" role="img" aria-label="${escapeText(translate('Floor plan'))}">
    <polygon points="${view.outline.join(' ')}" fill="white" stroke="#66818b" stroke-width="${scale*2}"/>
    ${view.floors}${view.structure}${symbols}${names}</svg>`};
}
function designCard(label,view,other,w,h,highlight){
  const heading='<h3 translate="no" dir="auto">'+escapeText(label)+'</h3>';
  if(!view)return heading+'<p>This option has no matching floor.</p>';
  const {different,svg}=designDrawing(view,other,w,h,highlight);
  const area=view.rooms.reduce((n,r)=>n+r.area,0);
  const cost=view.estimate;
  return heading+svg+`
    <div class="designStats"><b>${area.toFixed(1)} m²</b> room area · ${view.rooms.length} rooms · ${view.items} furniture items</div>
    <div class="designColors">${view.swatches}</div>
    <p>${cost?'Project estimate '+escapeText(cost.currency)+' '+costText(cost.total)+(cost.missing?' · partial':''):'No project estimate'}</p>`+
    (other?'<small>'+different+' unmatched plan objects</small>':'')+
    '<ul>'+view.rooms.map(r=>'<li>'+escapeText(r.name)+'<b>'+r.area.toFixed(1)+' m²</b></li>').join('')+'</ul>';
}
function setupOptions(){
  const dialog=$('optionsDialog'),select=$('designOther'),level=$('designFloor'),name=$('designName');
  const reveal=$('designReveal'),preview=$('comparisonFrame');
  let page='';
  function present(){
    preview.hidden=!reveal.checked||!page;
    if(!preview.hidden)preview.srcdoc=page;
    else preview.srcdoc='';
    $('designPair').hidden=!preview.hidden;
    $('designFilter').hidden=!preview.hidden||!alternatives.length;
  }
  reveal.onchange=present;
  $('designDownload').onclick=()=>{
    if(!page)return;
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([page],{type:'text/html;charset=utf-8'}));
    link.download='comparison-floor-'+(+level.value+1)+'.html';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  };
  function compare(){
    const other=alternatives[+select.value],index=+level.value;
    const left=designView(all,models,index),right=other&&designView(other.plan,other.models,index);
    const [,,w,h]=bounds([...(left?.outline||[]),...(right?.outline||[])]);
    const highlight=!!(left&&right&&$('optionsChanges').checked);
    $('designRevealTools').hidden=!(left&&right);
    page=left&&right?revealPage({label:other.label,view:right,share:other.plan.pricing?.share},
      {label:designName,view:left,share:all.pricing?.share},w,h,index):'';
    present();
    $('optionsDifferent').innerHTML=left&&right?designList(designName,other.label,designChanges(left,right)):'';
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
    select.replaceChildren(...alternatives.map((o,i)=>Object.assign(new Option(o.label,i),{translate:false,dir:'auto'})));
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
      if(action==='delete'&&TALK.written(button)!=='Confirm delete'){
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
