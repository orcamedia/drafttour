// Case-based planning. Infer the room use by nearest neighbour, then search
// over rotations and offsets in the room's actual geometry. All units are mm.
const roomUses={
  Bedroom:['bedroom','bed room','bed','guest suite','nursery'],
  Lounge:['living room','living','lounge','family room','studio','sitting room'],
  Dining:['dining room','dining','breakfast nook'],
  Study:['study','home office','office','workroom'],
  Kitchen:['kitchen','kitchenette'],
  Reading:['library','reading nook','den']
};
function inferUse(name){
  const words=name.toLowerCase().match(/[a-z]+/g)||[];
  let best='',score=.55;
  // Compare character trigrams over word spans, so qualifiers and small
  // spelling mistakes don't require a separate example for every variant.
  const grams=s=>new Set(Array.from(s,(_,i)=>(' '+s+' ').slice(i,i+3)));
  for(const [use,examples] of Object.entries(roomUses)) for(const example of examples){
    const a=grams(example),n=example.split(' ').length;
    for(let i=0;i+n<=words.length;i++){
      const b=grams(words.slice(i,i+n).join(' '));
      const similarity=2*[...a].filter(g=>b.has(g)).length/(a.size+b.size);
      if(similarity>score){score=similarity;best=use;}
    }
  }
  return best;
}

// Where people arrive on this floor: the start of the tour, the stairs and the lifts.
const arrivals=()=>[startOf(floor)?.at,...M.stairs.map(s=>s.foot),...(models[floor-1]?.stairs||[]).map(s=>s.head),...liftsOn().flatMap(l=>l.used.map(s=>s.front))].filter(Boolean);

function furnishingBlocks(room){
  const blocks=[...walkObstacles(true),...liftsOn().map(l=>l.at)];
  // Reserve both approaches, including space for a swinging leaf.
  for(const door of allDoors()){
    const {at:[x,y,b,d],pose,v}=doorGeometry(door);
    const depth=Math.max(800,door.slide?0:(v?d-y:b-x)/(door.double?2:1));
    const approach=v?[x-depth,y-100,b+depth,d+100]:[x-100,y-depth,b+100,d+depth];
    blocks.push(pose?posedBox(pose,approach):approach);
  }
  for(const window of plan.windows||[]){
    const {at:[x,y,b,d],pose}=upright(window);
    const margin=[x-150,y-150,b+150,d+150];
    blocks.push(pose?posedBox(pose,margin):margin);
  }
  for(const p of [room.stand,...arrivals()]){
    if(p) blocks.push([p[0]-300,p[1]-300,p[0]+300,p[1]+300]);
  }
  return blocks;
}

// The beds from the widest down. A room is offered those that take up to a third of its floor, and always the single bed.
const furnishingBeds=['king_bed','queen_bed','double_bed','small_double_bed','single_bed'];
// A group is expressed relative to the centre of its main piece, facing down.
// Required companions (e.g. a desk chair) must fit for the group to be useful.
function furnishingGroups(use,room){
  const group=(model,...extras)=>[[model,0,0,0,true],...extras];
  switch(use){
    case 'Bedroom':return furnishingBeds.filter(model=>{
      const [w,,l]=planSize(model);
      return !room||model==='single_bed'||w*l/1e6<=areaOf(room)/3;
    }).map(model=>{
      // The nightstands stand clear of the covers, which hang past the place of a newer bed, and as far from its head as ever.
      const [wide,,long]=library[model].size,offset=wide/2+310,back=(long-planSize(model)[2])/2-900;
      return group(model,['nightstand',-offset,back],['nightstand',offset,back]);
    });
    case 'Lounge':return ['sofa_3','sofa_2'].map(model=>
      group(model,['stone_coffee_table',0,1200],['side_table',library[model].size[0]/2+350,0]));
    case 'Study':return [group('wooden_table',['dining_chair',0,800,2,true],['cube_shelf',1200,-130])];
    case 'Dining':return [group('wooden_table',['dining_chair',0,800,2,true],['dining_chair',0,-800,0,true],
      ['dining_chair',1020,0,3],['dining_chair',-1020,0,1])];
    case 'Kitchen':return [group('sink_unit',['drawer_unit',-600,0],['oven_unit',600,0],['fridge',1350,50])];
    case 'Reading':return [group('armchair',['side_table',750,0],['cube_shelf',-1030,-290])];
    default:return [];
  }
}

// Learn anchor position, orientation and model from up to three similarly
// sized furnished rooms in this draft. This is a soft preference only.
function furnishingPrior(room,use,groups){
  const examples=[];
  const anchors=groups.map(g=>g[0][0]);
  const area=areaOf(room);
  for(const level of all.floors||[all]){
    for(const other of level.rooms){
      if(room===other||inferUse(other.name)!==use) continue;
      const [x,y,b,d]=bounds(roomRings(other).flat());
      for(const item of level.items||[]){
        if(!anchors.includes(item.model)) continue;
        const at=item.at.length===2?item.at:middle(item.at);
        if(!inRoom(other,at)) continue;
        const distance=Math.abs(Math.log(areaOf(other)/area));
        examples.push({item,u:(at[0]-x)/(b-x),v:(at[1]-y)/(d-y),distance});
        break;
      }
    }
  }
  const neighbours=examples.sort((a,b)=>a.distance-b.distance).slice(0,3);
  const [x,y,b,d]=bounds(roomRings(room).flat());
  return ({at,model,face})=>{
    const u=(at[0]-x)/(b-x),v=(at[1]-y)/(d-y);
    let score=0;
    for(const example of neighbours){
      const similarity=Math.max(0,1-Math.hypot(u-example.u,v-example.v));
      const sameFace=(example.item.face||'down')===face;
      const sameModel=example.item.model===model;
      score+=(similarity+Number(sameFace)+Number(sameModel))/(1+example.distance);
    }
    return score/Math.max(1,neighbours.length);
  };
}

// Tells whether pieces leave a way to everything that can be reached now, with every door standing open.
function furnishingRoutes(){
  const saved=obstacles, fixed=walkObstacles();
  const reach=(at,boxes=[])=>{
    obstacles=[...fixed,...boxes];
    try{return reachFrom(at);}finally{obstacles=saved;}
  };
  const places=[...arrivals(),...entrances()];
  const groups=[]; // parts of the floor that are already separate are checked one by one
  obstacles=fixed;
  const spots=plan.rooms.map(r=>freeSpot(r.stand||roomCentre(r),r)).filter(Boolean);
  obstacles=saved;
  for(const at of [...places,...spots]){
    if(groups.some(g=>g.open.point(at))) continue;
    const open=reach(at),rooms=plan.rooms.filter(open.room);
    if(rooms.length) groups.push({at,open,rooms,points:places.filter(open.point)});
  }
  return pieces=>{
    const boxes=pieces.map(({box:[x,y,b,d]})=>[x-10,y-10,b+10,d+10]); // a gap that only just fits does not count
    return groups.every(({at,rooms,points})=>{
      const now=reach(at,boxes);
      return rooms.every(now.room)&&points.every(now.point);
    });
  };
}

function furnishingOptions(room,use,groups=furnishingGroups(use,room),limit=6,staged=[],routes=null){
  const blocks=furnishingBlocks(room).concat(staged.map(p=>p.box)),options=[];
  const hits=(box,at)=>blocks.some(q=>Array.isArray(q[0])?
    insideRing(q,at)||crossesFootprint(q,box):overlaps(box,q));
  const prior=furnishingPrior(room,use,groups);
  for(const ring of roomRings(room)){
    const [x,y,b,d]=bounds(ring),cx=(x+b)/2,cy=(y+d)/2;
    for(const [rank,group] of groups.entries()) for(let turn=0;turn<4;turn++){
      const [fx,fy]=unit[faces[turn]];
      const width=fx?d-y:b-x,depth=fx?b-x:d-y;
      const [w,,l]=planSize(group[0][0]);
      const side=(width-w)/2-60,back=(depth-l)/2-60;
      if(side<0||back<0) continue;
      const centre=use==='Dining';
      for(const across of [0,-.5,.5,-1,1,-.25,.25,-.75,.75]){
        for(const offset of centre?[0,-.25,.25]:[0,150,350,600]){
          const along=centre?offset*depth:offset-back;
          const pieces=[];
          let failed=false;
          for(const [model,u,v,rotation=0,required] of group){
            const a=side*across+u,t=along+v;
            const at=[Math.round(cx+fy*a+fx*t),Math.round(cy-fx*a+fy*t)];
            const facing=(turn+rotation)%4;
            const [wide,height,long]=planSize(model).map(Math.round);
            const [rx,ry]=facing%2?[long/2,wide/2]:[wide/2,long/2];
            const box=[at[0]-rx,at[1]-ry,at[0]+rx,at[1]+ry];
            if(height>ceilingOver(at)||!insideRing(ring,at)||crossesFootprint(ring,box)||
               !insideRing(M.outline,at)||crossesFootprint(M.outline,box)||
               hits(box,at)||pieces.some(p=>overlaps(p.box,box))){
              if(required){failed=true;break;}
              continue;
            }
            pieces.push({box,item:{model,type:furnitureTypes[model],at,face:faces[facing]}});
          }
          if(failed) continue;
          // Reward complete sets, a centred anchor and usable space in front.
          const clearance=depth/2-along-l/2;
          if(clearance<500) continue;
          // Check for a place to stand in front of the primary piece, or
          // on either side of a bed. A chair occupies the centre at a desk.
          const [ax,ay]=pieces[0].item.at;
          const access=use==='Bedroom'?[[0,l/2+220],[-w/2-220,0],[w/2+220,0]]:
            use==='Study'||use==='Dining'?[[0,1320],[w/2+240,0],[-w/2-240,0]]:[[0,l/2+210]];
          if(!access.some(([u,v])=>{
            const i=ax+fy*u+fx*v,j=ay-fx*u+fy*v;
            const pad=[i-bodyRadius,j-bodyRadius,i+bodyRadius,j+bodyRadius];
            return insideRing(ring,[i,j])&&!crossesFootprint(ring,pad)&&
              !hits(pad,[i,j])&&!pieces.some(p=>overlaps(p.box,pad));
          })) continue;
          const score=prior(pieces[0].item)+pieces.length*3-rank-Math.abs(across)-Math.abs(offset)/(centre?1:500)+Math.min(clearance,1200)/1500;
          options.push({pieces,score});
        }
      }
    }
  }
  const choices=[],passes=options.length?(routes||furnishingRoutes()):null;
  for(const option of options.sort((a,b)=>b.score-a.score)){
    const {at,face}=option.pieces[0].item;
    if(choices.some(([{item}])=>item.face===face&&Math.hypot(item.at[0]-at[0],item.at[1]-at[1])<700)) continue;
    if(!passes(staged.concat(option.pieces))) continue;
    choices.push(option.pieces);
    if(choices.length===limit) break;
  }
  return choices;
}

function setupFurnishing(){
  const dialog=$('furnishDialog'),rooms=$('furnishRoom'),use=$('furnishUse'),preview=$('furnishPlan');
  // Keep editor and walkthrough shortcuts out of the modal. Escape still closes it.
  dialog.onkeydown=e=>e.stopPropagation();
  let choices=[],index=0,target;
  const room=()=>plan.rooms[Number(rooms.value)];
  function display(){
    const pieces=choices[index]||[],rings=roomRings(room());
    const [x,y,b,d]=bounds(rings.flat());
    preview.setAttribute('viewBox',[x-250,y-250,b-x+500,d-y+500].join(' '));
    preview.innerHTML=rings.map(r=>'<polygon fill="white" points="'+r.join(' ')+'"/>').join('')+
      structureSymbols()+liftSymbols()+records().filter(o=>overlaps([x-200,y-200,b+200,d+200],[o.x,o.y,o.x+o.w,o.y+o.h])).map(symbol).join('')+
      pieces.map(({item,box:[x,y,b,d]})=>symbol({key:'items',obj:item,x,y,w:b-x,h:d-y})+
        '<rect fill="#c97f4e4d" stroke="#96532c" stroke-width="24" x="'+x+'" y="'+y+'" width="'+(b-x)+'" height="'+(d-y)+'"/>').join('');
    $('furnishSummary').textContent=pieces.length?
      'Option '+(index+1)+' of '+choices.length+' · '+pieces.map(p=>pieceLabel(p.item.model)).join(', '):
      use.value?'No clear layout fits. Try another use or move existing pieces.':'Choose how you want to use this room.';
    $('nextLayout').disabled=choices.length<2;
    $('applyLayout').disabled=!pieces.length;
  }
  function suggest(){
    index=0;
    target=room();
    choices=furnishingOptions(target,use.value);
    display();
  }
  use.replaceChildren(new Option('Choose a use',''),...Object.keys(roomUses).map(k=>new Option(k,k)));
  rooms.onchange=()=>{use.value=inferUse(room().name);suggest();};
  use.onchange=suggest;
  $('autoFurnish').onclick=()=>{
    if(!plan.rooms.length){$('hint').textContent='Draw a room first';return;}
    rooms.replaceChildren(...plan.rooms.map((r,i)=>new Option(r.name,i)));
    rooms.value=String(current()?.room?current().i:0);
    rooms.onchange();
    dialog.showModal();
  };
  $('cancelLayout').onclick=()=>dialog.close();
  $('nextLayout').onclick=()=>{index=(index+1)%choices.length;display();};
  $('applyLayout').onclick=()=>{
    const pieces=choices[index];
    if(!pieces?.length)return;
    dialog.close();
    if(target!==room()||!furnishingOptions(target,use.value).some(o=>JSON.stringify(o)===JSON.stringify(pieces))){
      $('hint').textContent='Plan changed · Open Auto-furnish again';
      return;
    }
    edit(()=>{
      layer='objects';tracing=false;firstPoint=null;
      const list=plan.items??=[];
      selected='items-'+list.length;
      list.push(...pieces.map(p=>p.item));
    });
    $('hint').textContent='Added '+pieces.length+' pieces · Undo removes this layout';
  };
}
