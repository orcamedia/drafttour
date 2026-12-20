// Both the offline parser and Studio produce a short list of proposed edits.
// Never interpret model output as code, HTML, geometry or a raw plan patch.
const designColors={
  white:'#ffffff',ivory:'#fff8e7',cream:'#f6eedb',beige:'#decdb4',sand:'#d7c19e',
  sage:'#a3b59c','sage green':'#a3b59c',olive:'#818558',green:'#507962',teal:'#227d79',
  terracotta:'#bd6849',rust:'#a44f32',blue:'#567da7',navy:'#253c59','navy blue':'#253c59',
  'sky blue':'#a5cbe4',gray:'#aaaaaa',grey:'#aaaaaa',charcoal:'#383c41',black:'#202124',
  pink:'#dda4a7',blush:'#edc9c4',yellow:'#e6ba53',red:'#ae4646',brown:'#835638'
};
function designKey(s){return s.trim().toLowerCase().replace(/[-\s]+/g,' ');}
function designValue(list,key){return list.find(v=>designKey(v)===designKey(key));}
function offlineDesign(text){
  // Protect compound room names such as Kitchen and dining when splitting commands.
  const request=text.trim().toLowerCase().replace(/^(?:could you|can you|please) +/,'');
  const roomNames=plan.rooms.map(r=>String(r.name).toLowerCase()).sort((a,b)=>b.length-a.length);
  const parts=request.replace(/[.!?]+$/,'').split(/\s*(?:[,;\n]+|\band\b|\bthen\b)\s*/).filter(Boolean);
  for(let i=0;i<parts.length;i++){
    if(!parts[i].startsWith('furnish '))continue;
    const target=parts.slice(i).join(' and ').replace(/^furnish (?:the )?/,'');
    const name=roomNames.find(n=>target===n||target.startsWith(n+' as ')||target.startsWith(n+' and '));
    if(name?.includes(' and ')){
      const count=name.split(' and ').length;
      parts.splice(i,count,parts.slice(i,i+count).join(' and '));
    }
  }
  return parts.flatMap(part=>{
    const s=part.replace(/^please +/,'').replace(/^(?:make|give|set|apply|use|paint|change|switch|add|install|try|choose|go with) +/,'')
      .replace(/^(?:it |the |this |my )+/,'').replace(/\s+/g,' ');
    const style=s.replace(/^(?:(?:room|space|interior|style|theme) )?(?:to |a |an )*/,'').replace(/ (?:look|style|theme)$/,'');
    if(designValue(interiors.map(i=>i.name),style))return [['style',style]];
    const light=s.replace(/^(?:room|space|lighting|lights) (?:to )?/,'').replace(/ (?:lighting|lights|light|shadows)$/,'');
    if(['brighter','dimmer','warmer','cooler','softer','morning','noon','sunset','overcast'].includes(light))
      return [['light',light]];
    if(['cozy','cosy','cozier','cosier','more cozy','more cosy'].includes(light))
      return [['light','warmer'],['light','softer']];
    const surface='(walls?|ceiling|flooring|floors?|upholstery|fabric|rugs?|woodwork|doors?)';
    const first=s.match(new RegExp('^'+surface+' (?:to |in |with |a |an )*(.+)$'));
    const last=s.match(new RegExp('^(.+) '+surface+'$'));
    if(first||last){
      const key=(first?first[1]:last[2]).replace(/s$/,'');
      const value=(first?first[2]:last[1]).replace(/^(a|an) /,'');
      return [[{ceiling:'ceil',upholstery:'fabric',woodwork:'oak',flooring:'floor'}[key]||key,value]];
    }
    const room=s.match(/^furnish (?:the )?(.+?)(?: as (?:a |an )?(.+))?$/);
    if(room)return [['furnish',room[1]],...(room[2]?[['use',room[2]]]:[])];
    throw Error('I could not match “'+part+'”. Try the examples or separate edits with commas.');
  });
}

function designProposal(actions){
  if(!Array.isArray(actions)||!actions.length||actions.length>12)throw Error('Describe a style, finish, light or room layout.');
  const edits=new Map(),lights=[];
  for(const pair of actions){
    if(!Array.isArray(pair)||pair.length!==2||pair.some(s=>typeof s!=='string'||!s.trim()||s.length>160))
      throw Error('Invalid suggestion. Try a shorter request.');
    const [key,value]=pair;
    if(key==='light'){lights.push(value.toLowerCase());continue;}
    if(!['style','wall','ceil','floor','fabric','oak','door','rug','furnish','use'].includes(key))
      throw Error('Unsupported change. No edits applied.');
    if(edits.has(key))throw Error('Choose one value for '+key+'.');
    edits.set(key,value);
  }
  let finishes={...plan.finishes},palette={...all.palette},lighting={...all.lighting},sun=all.sun;
  let pieces=[],room,style;
  if(edits.has('style')){
    style=interiors.find(i=>designKey(i.name)===designKey(edits.get('style')));
    if(!style)throw Error('Choose a style from Interior styles.');
    finishes=structuredClone(style.finishes);
    Object.assign(palette,style.palette);
    Object.assign(lighting,style.lighting);
  }
  for(const key of ['wall','ceil','floor','fabric','oak','door','rug']){
    if(!edits.has(key))continue;
    const v=designKey(edits.get(key));
    const kind=({oak:'wood','oak wood':'wood',wooden:'wood',tiles:'tile',tiled:'tile'})[v]||v;
    if(key==='floor'&&Object.hasOwn(finishPresets,kind)){
      finishes.floor=presetFinish(kind);continue;
    }
    const color=Object.hasOwn(designColors,v)?designColors[v]:v;
    if(!/^#[0-9a-f]{6}$/.test(color))throw Error('Unknown colour or finish “'+v+'”. Try sage, navy or #c4a477.');
    if(['wall','ceil','floor'].includes(key))finishes[key]={...presetFinish('paint'),color};
    else palette[key]=color;
  }
  const lightEdits={warmer:['warmth',.2,0,1],cooler:['warmth',-.2,0,1],brighter:['exposure',.2,.5,2],
    dimmer:['exposure',-.2,.5,2],softer:['softness',.2,0,1]};
  const seen=new Set();
  for(const v of lights){
    const preset=designValue(Object.keys(lightPresets),v);
    if(preset){
      if(seen.size)throw Error('Choose one time of day before any light adjustments.');
      const [bearing,altitude,...values]=lightPresets[preset];
      sun=sunVector(bearing,altitude);
      lighting=Object.fromEntries(Object.keys(lightDefaults).map((k,i)=>[k,values[i]]));
      seen.add('preset');
    }else{
      if(!Object.hasOwn(lightEdits,v))throw Error('Try warmer, cooler, brighter, dimmer or softer lighting.');
      const [key,delta,min,max]=lightEdits[v];
      if(seen.has(key))throw Error('Choose one change for '+key+'.');
      seen.add(key);
      lighting[key]=Math.max(min,Math.min(max,Math.round(((lighting[key]??lightDefaults[key])+delta)*100)/100));
    }
  }
  if(edits.has('use')&&!edits.has('furnish'))throw Error('Name a room to furnish.');
  if(edits.has('furnish')){
    const matches=plan.rooms.filter(r=>designKey(String(r.name))===designKey(edits.get('furnish')));
    if(matches.length!==1)throw Error('Use an exact room name on this floor.');
    room=matches[0];
    const use=edits.has('use')?designValue(Object.keys(roomUses),edits.get('use')):inferUse(room.name);
    if(!use)throw Error('Specify a layout, for example “Furnish '+room.name+' as a study”.');
    pieces=furnishingOptions(room,use)[0]||[];
    if(!pieces.length)throw Error('No clear layout fits in '+room.name+'. Try another layout or move some furniture.');
  }
  const changes=[],colors=[];
  const changed=(a,b)=>JSON.stringify(a)!==JSON.stringify(b);
  const surfaces=changed(finishes,plan.finishes||{});
  const furnishings=changed(palette,all.palette||{});
  const light=changed(lighting,all.lighting||{});
  const direction=changed(sun,all.sun);
  if(style)changes.push(style.name+' style with any requested overrides');
  for(const [k,s] of Object.entries(finishes))if(changed(s,plan.finishes?.[k])){
    changes.push('This floor · '+(k==='ceil'?'ceiling':k)+' → '+finishPresets[s.kind][0]+' '+s.color);
    colors.push(s.color);
  }
  if(furnishings){
    const fields=Object.keys(palette).filter(k=>palette[k]!==all.palette?.[k]);
    changes.push('All floors · '+fields.map(k=>k+' '+palette[k]).join(', '));
    colors.push(...fields.map(k=>palette[k]));
  }
  if(light||direction){
    const values=Object.entries(lighting).filter(([k,v])=>v!==all.lighting?.[k]).map(([k,v])=>k+' '+Math.round(v*100)+'%');
    if(direction)values.unshift(lights[0]+' sun');
    changes.push('All floors · '+values.join(', '));
  }
  if(pieces.length)changes.push(room.name+' · Add '+pieces.map(p=>pieceLabel(p.item.model)).join(', '));
  if(!(surfaces||furnishings||light||direction||pieces.length))throw Error('Those settings already match your design.');
  return {changes,colors,pieces,room,apply(){
    edit(()=>{
      if(surfaces)plan.finishes=finishes;
      if(furnishings)all.palette=palette;
      if(light)all.lighting=lighting;
      if(direction)all.sun=sun;
      if(pieces.length)(plan.items??=[]).push(...pieces.map(p=>p.item));
      finishGesture=lightGesture=null;
    });
  }};
}

function setupDesignAssistant(){
  const dialog=$('designDialog'),input=$('designText'),useAI=$('designAI');
  const preview=$('designPreview'),apply=$('designApply'),status=$('designStatus'),drawing=$('designLayout');
  let pending,version=0;
  function clear(){
    version++;pending=null;apply.disabled=true;preview.disabled=false;drawing.setAttribute('hidden','');
    $('designChanges').textContent=$('designColors').textContent=status.textContent='';
  }
  $('askDesign').onclick=()=>{
    clear();
    $('designModel').hidden=!DATA.studio?.assistant;
    $('designRooms').textContent='Rooms on this floor · '+plan.rooms.map(r=>r.name).join(', ');
    dialog.showModal();input.focus();
  };
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=clear;
  $('designCancel').onclick=()=>dialog.close();
  input.oninput=useAI.onchange=clear;
  for(const id of ['designLook','designLight','designPaint'])$(id).onclick=()=>{
    clear();input.value=$(id).textContent;input.focus();
  };
  preview.onclick=async()=>{
    clear();
    const request=input.value.trim(),ticket=version,target=plan,original=JSON.stringify(all);
    if(!request||request.length>600){status.textContent='Enter a request of up to 600 characters.';return;}
    preview.disabled=true;
    try{
      let actions;
      if(useAI.checked&&DATA.studio?.assistant){
        status.textContent='Waiting for the local model…';
        const response=await studioRequest('design',JSON.stringify({request,rooms:plan.rooms.map(r=>r.name)}));
        actions=await response.json();
      }else actions=offlineDesign(request);
      if(ticket!==version)return;
      if(target!==plan||original!==JSON.stringify(all))throw Error('The draft changed. Preview again.');
      const proposal=designProposal(actions);
      $('designChanges').textContent=proposal.changes.join('\n');
      $('designColors').innerHTML=[...new Set(proposal.colors)].map(c=>'<span style="background:'+c+'"></span>').join('');
      if(proposal.room){
        const rings=roomRings(proposal.room),[x,y,b,d]=bounds(rings.flat());
        drawing.setAttribute('viewBox',[x-200,y-200,b-x+400,d-y+400].join(' '));
        drawing.innerHTML=rings.map(r=>'<polygon fill="white" points="'+r.join(' ')+'"/>').join('')+
          records().map(symbol).join('')+proposal.pieces.map(({box:[a,t,r,h]})=>
            '<rect x="'+a+'" y="'+t+'" width="'+(r-a)+'" height="'+(h-t)+'" fill="#28ae9788" stroke="#007769" stroke-width="20"/>').join('');
        drawing.removeAttribute('hidden');
      }
      pending={proposal,target,original};
      status.textContent='Review these edits before applying. Undo restores them together.';
      apply.disabled=false;
    }catch(e){if(ticket===version)status.textContent=e.message;}
    finally{if(ticket===version)preview.disabled=false;}
  };
  apply.onclick=()=>{
    if(!pending)return;
    if(pending.target!==plan||pending.original!==JSON.stringify(all)){clear();status.textContent='The draft changed. Preview again.';return;}
    pending.proposal.apply();
    clear();dialog.close();
    $('hint').textContent='Design updated · Undo to restore the previous design';
  };
}
