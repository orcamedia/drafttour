// A collection supplies models, a theme supplies room finishes. Neither changes the
// shared palette. Keep the plan untouched while trying a coordinated arrangement.
const roomCollections={birch:'Nordic',reed:'Japandi',atoll:'Coastal',lagoon:'Art Deco',
  arc:'Mid-century',line:'Minimal',forge:'Industrial',cove:'Mediterranean'};
const collectionTitle=key=>DATA.catalog[key+'_loveseat'].style;
const collectionTheme=key=>interiors.find(t=>t.name===roomCollections[key]);

function roomChecklist(use){
  // Match existing pieces by role, including furniture from outside the collection.
  const role=(models,label,reason,match,count=1)=>({models:models.split(' '),label,reason,match,count});
  const plant=role('potted_palm cactus','Greenery','Soften an empty edge',o=>o.type==='plant');
  const lamp=role('floor_lamp','Lighting','Add a pool of reading light',o=>o.type==='wall_light'||DATA.catalog[o.model]?.lampAt);
  const chair=role('lounge_chair','Seating','Create a spot to sit',o=>['chair','sofa','bench'].includes(o.type));
  const table=o=>o.model==='wooden_table'||o.type==='coffee_table'&&!o.model;
  switch(use){
    case 'Bedroom':return [role('platform_bed single_bed','Bed','Anchor the sleeping area',o=>o.type==='bed'),
      role('nightstand','Nightstand','Keep essentials within reach',o=>o.model==='side_table'),lamp,plant];
    case 'Lounge':return [role('loveseat sectional','Sofa','Set up a conversation area',o=>o.type==='sofa'),
      role('coffee_table','Coffee table','Leave space in front of the sofa',o=>o.type==='coffee_table'&&!/desk|dining|bistro/.test(o.model)),lamp,plant];
    case 'Dining':return [role('dining_table bistro_table','Dining table','Centre the dining area',table),
      role('dining_chair','Dining chairs','Seat two at the table',o=>o.type==='chair',2),plant];
    case 'Study':return [role('writing_desk','Desk','Create a workspace',table),
      role('task_chair','Desk chair','Face the work surface',o=>o.type==='chair'),lamp,plant];
    case 'Kitchen':return [role('serving_island','Prep space','Add a work surface',o=>o.type==='kitchen'),
      role('pantry','Storage','Store dry goods',o=>o.type==='cupboard'),plant];
    case 'Reading':return [chair,lamp,role('library_shelves','Bookshelves','Keep books nearby',o=>o.type==='shelf'),plant];
    case 'Bathroom':return [role('wash_stand','Wash stand','Provide a basin',o=>o.type==='basin'),
      role('towel_ladder','Towel rack','Hang towels to dry'),plant];
    default:return [chair,lamp,plant];
  }
}

// Offsets use the real dimensions of the anchor, including resized furniture.
function companionSlots(use,w,d,model){
  const [width,,depth]=planSize(model),front=(d+depth)/2;
  if(use==='Bedroom'){
    const u=(w+width)/2+100,v=(depth-d)/2;
    return [[model,-u,v],[model,u,v]];
  }
  if(use==='Lounge')return [[model,0,front+420]];
  if(use==='Dining')return [[model,0,front+80,2],[model,0,-front-80,0]];
  return [[model,0,front+80,2]];
}

function styleProposal(room,use,key){
  const existing=records().filter(o=>o.key==='items'&&inRoom(room,[o.x+o.w/2,o.y+o.h/2]));
  const rows=roomChecklist(use),staged=[],clear=furnishingRoutes();
  const routes=pieces=>pieces.every(({item,box})=>{
    const height=planSize(item.model)[1];
    return posedBox([0,0,0],box).every(p=>ceilingOver(p)>=height);
  })&&clear(pieces);
  for(const row of rows){
    const matches=existing.filter(({obj})=>row.match?.(obj)||row.models.some(m=>obj.model===m||obj.model?.endsWith?.('_'+m)));
    row.anchor=matches[0];
    row.have=Math.min(matches.length,row.count);
    row.names=row.models.map(m=>key+'_'+m).filter(n=>library[n]);
    row.pieces=[];
  }
  const [main,side]=rows,paired=['Bedroom','Lounge','Study','Dining'].includes(use);
  const missing=side.count-side.have;
  if(paired)side.dependsOn=main;
  if(paired&&main.have&&missing&&side.names.length){
    const {obj,x,y,w,h}=main.anchor,face=obj.face||'down',turn=faces.indexOf(face);
    if(turn>=0&&!obj.angle){
      const [fx,fy]=unit[face],blocks=furnishingBlocks(room);
      for(const [model,u,v,r=0] of companionSlots(use,fx?h:w,fx?w:h,side.names[0])){
        const at=[x+w/2+fy*u+fx*v,y+h/2-fx*u+fy*v].map(Math.round);
        const item={at,model,type:furnitureTypes[model],face:faces[(turn+r)%4]};
        const piece=decorFit(room,{item},model,blocks);
        if(!piece||!routes([...staged,piece]))continue;
        staged.push(piece);side.pieces.push(piece);blocks.push(piece.box);
        if(side.pieces.length===missing)break;
      }
    }
  }
  for(const row of rows){
    if(row.have===row.count||paired&&row===side)continue;
    // Try the lamp beside the seat or desk before searching the room perimeter.
    if(row.models[0]==='floor_lamp'&&row.names.length){
      const anchor=main.anchor,placed=main.pieces[0],model=row.names[0];
      const obj=anchor?.obj||placed?.item,face=obj?.face||'down';
      if(obj&&!obj.angle&&unit[face]){
        const [fx,fy]=unit[face],blocks=furnishingBlocks(room).concat(staged.map(p=>p.box));
        const [x,y]=anchor?[anchor.x+anchor.w/2,anchor.y+anchor.h/2]:obj.at;
        const width=anchor?(fx?anchor.h:anchor.w):planSize(obj.model)[0];
        const offset=(width+planSize(model)[0])/2+120;
        for(const u of [offset,-offset]){
          const at=[x+fy*u,y-fx*u].map(Math.round);
          const item={at,model,type:furnitureTypes[model],face};
          const lamp=decorFit(room,{item},model,blocks);
          if(!lamp||!routes([...staged,lamp]))continue;
          row.pieces.push(lamp);staged.push(lamp);
          break;
        }
        if(row.pieces.length)continue;
      }
    }
    const groups=[];
    for(const model of row.names){
      const first=[model,0,0,0,true];
      if(row===main&&paired&&missing&&side.names.length){
        const [w,,d]=planSize(model);
        const slots=companionSlots(use,w,d,side.names[0]);
        if(missing===1)for(const slot of slots)groups.push([first,slot]);
        else groups.push([first,...slots]);
      }
      groups.push([first]);
    }
    if(!groups.length)continue;
    const pieces=furnishingOptions(room,row===main?use:'General',groups,1,staged,routes)[0];
    if(!pieces)continue;
    staged.push(...pieces);
    row.pieces.push(pieces[0]);
    if(pieces.length>1)side.pieces.push(...pieces.slice(1));
  }
  return {rows,staged};
}

function styleSurfaces(room,key,match){
  const {floor,wall}=photoTheme(key,match).finishes;
  const list=plan.wall_finishes||[],paint={room:room.name,kind:'paint',color:wall.color};
  const base=list.find(f=>f.room===room.name&&!f.line&&!f.from&&!f.to&&!f.glow&&!wfIsBoard(f));
  const repaint=base?(base.kind||'paint')==='paint'&&base.color!==wall.color:
    wallFinishRuns(Infinity,[paint])[0].runs.length>0;
  const refloor=JSON.stringify(room.floor)!==JSON.stringify(floor);
  if(!refloor&&!repaint)return null;
  return ()=>{
    if(refloor)setRoomFloor(room,{...floor});
    if(repaint){
      if(base)base.color=wall.color;
      else (plan.wall_finishes??=[]).unshift(paint); // Keep individual accent walls on top.
    }
  };
}

function openRoomStyling(){
  if(!decorating||insideEdit||swap||isHeld('items'))return;
  const {room}=decorating,use=$('decorUse').value,dialog=$('roomStyling');
  const keys=Object.keys(roomCollections).filter(k=>library[k+'_loveseat']);
  if(!keys.length){$('decorNote').textContent='No furniture collections available.';return;}
  const counts=new Map(keys.map(k=>[k,0]));
  for(const o of decorItems(room)){
    const k=String(o.obj.model).split('_')[0];
    if(counts.has(k))counts.set(k,counts.get(k)+1);
  }
  const favourite=keys.reduce((a,b)=>counts.get(b)>counts.get(a)?b:a);
  const selected=decorating.collections??=new Map();
  let key=selected.get(room.name)||favourite;
  $('styleHeading').textContent=room.name+' · '+use;
  $('styleClose').onclick=()=>dialog.close();
  dialog.onkeydown=e=>e.stopPropagation();
  $('styleChoices').innerHTML=keys.map(k=>'<button id="collection-'+k+'">'+styleArt(collectionTheme(k))+escapeText(collectionTitle(k))+'</button>').join('');
  const reference=setupReference(keys,k=>show(k||key));
  function show(k){
    key=k;
    selected.set(room.name,key);
    for(const name of keys){
      const button=$('collection-'+name);
      button.setAttribute('aria-pressed',String(name===k));
      button.onclick=()=>show(name);
    }
    const match=reference();
    $('moodFromStyle').seed={title:String(room.name).slice(0,90),note:collectionTitle(key),tiles:moodPalette(photoTheme(key,match))};
    $('lookArt').innerHTML=match?styleArt(photoTheme(key,match)):'';
    const {rows,staged}=styleProposal(room,use,key),surfaces=styleSurfaces(room,key,match);
    const recolour=[];
    if(match){
      for(const {item} of staged)photoColours({obj:item},match)?.();
      if($('lookExisting').checked){
        for(const o of records()){
          if(o.key!=='items'||!inRoom(room,[o.x+o.w/2,o.y+o.h/2]))continue;
          const change=photoColours(o,match);
          if(change)recolour.push(change);
        }
      }
    }
    const extras=staged.map(({item})=>({key:'model:'+item.model,name:pieceLabel(item.model),room:room.name,level:'Floor '+(floor+1)}));
    liveEstimate('styleCost',all.pricing&&estimateCosts(all.pricing,[...costPlacements(),...extras]),'With makeover · ');
    const complete=rows.filter(r=>r.have===r.count).length;
    $('styleProgress').textContent=complete+' of '+rows.length+' complete · '+collectionTitle(key);
    $('styleRows').innerHTML=rows.map((r,i)=>{
      const ready=r.have===r.count,first=r.pieces[0],needsMain=r.dependsOn?.pieces.length;
      const detail=ready?decorLabel(r.anchor.obj):first?pieceLabel(first.item.model)+' · '+r.reason:'No clear position';
      const action=ready?'✓':!first?'—':needsMain?'Add set':r.pieces.length>1?'Add pair':'Add';
      return '<li><div><b>'+r.label+(r.count>1?' ('+r.have+'/'+r.count+')':'')+'</b><small>'+escapeText(detail)+'</small></div>'+
        (first?'<button id="styleAdd-'+i+'" aria-label="'+action+' · '+r.label+'">'+action+'</button>':'<strong>'+action+'</strong>')+'</li>';
    }).join('');
    function apply(pieces,finish,changes=[]){
      if(isHeld('items')||room!==decorating?.room||!pieces.length&&!finish&&!changes.length)return;
      edit(()=>{
        if(pieces.length)(plan.items??=[]).push(...pieces.map(p=>p.item));
        for(const change of changes)change();
        if(finish)finish();
      });
      dialog.close();
      decorRoom(false);
      $('decorNote').textContent=collectionTitle(key)+' · '+pieces.length+' added'+(changes.length?' · '+changes.length+' recoloured':'')+(finish?' · Finishes updated':'')+'. Undo restores the room.';
    }
    rows.forEach((r,i)=>{
      if(!r.pieces.length)return;
      const extra=r.dependsOn?.pieces||[];
      $('styleAdd-'+i).onclick=()=>apply([...extra,...r.pieces]);
    });
    const check=$('styleSurfaces'),button=$('styleApply');
    check.disabled=!surfaces;
    check.onchange=()=>{
      button.disabled=!staged.length&&!recolour.length&&!(check.checked&&surfaces);
      button.textContent=staged.length?'Make over room · Add '+staged.length:button.disabled?'No changes':recolour.length?'Apply palette':'Apply finishes';
    };
    check.onchange();
    button.onclick=()=>apply(staged,check.checked&&surfaces,recolour);
  }
  show(key);
  dialog.showModal();
}
