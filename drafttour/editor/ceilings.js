// Rooms with their own ceiling: the same sums as drafttour/ceilings.py, so that a draft shows what the build will make.
const ceilingWays={right:[0,1],left:[0,-1],down:[1,1],up:[1,-1]};
const headRoom=1850;
const ceilingLow=(planes,[x,y])=>Math.min(...planes.map(([a,b,c])=>a+b*x+c*y));
const openToSky=room=>room.ceiling==='sky';               // a terrace or a yard: nothing over it
function ceilingPlanes(room){ // null without one, [] when open to the floor above or to the sky
  const o=room.ceiling;
  if(o===undefined) return null;
  if(o==='open'||o==='sky') return [];
  if(o==='roof') return roofRoom(room)?.planes||null;              // roofrooms.js. Without a sloped roof, as the floor
  if(typeof o==='number') return [[o,0,0]];
  if(o.curve) return vaultMade(o,vaultOver(room)).map(k=>k.plane);      // ceilingcurves.js. Ask its pieces for a height
  const over=o.over||bounds(roomRings(room).flat()), k=o.ridge==='across'?1:0;
  const ways=o.rise?[[ceilingWays[o.rise],1]]:[[[k,1],2],[[k,-1],2]];
  return ways.map(([[k,s],times])=>{
    const g=s*times*(o.high-o.low)/(over[k+2]-over[k]), a=o.low-g*(s>0?over[k]:over[k+2]);
    return k?[a,0,g]:[a,g,0];
  });
}
// The part of a shape without hollows where plane p is not above plane q.
function ringUnder(ring,p,q){
  const f=([x,y])=>p[0]-q[0]+(p[1]-q[1])*x+(p[2]-q[2])*y, out=[];
  ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length],u=f(a),v=f(b);
    if(u<=0) out.push(a);
    if(u*v<0) out.push([a[0]+(b[0]-a[0])*u/(u-v),a[1]+(b[1]-a[1])*u/(u-v)]);
  });
  return out.length>2?out:null;
}
// The outer edges of a room as short pieces [from, to, inside on the right], cut wherever something beside them changes.
function roomEdges(room,marks){
  const rings=roomRings(room), inside=p=>inRoom(room,p), out=[];
  for(const ring of rings) ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length],long=gapTo(a,b);
    if(long<1) return;
    const put=t=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t], n=[-(b[1]-a[1])/long,(b[0]-a[0])/long], cuts=[0,1];
    for(const p of [...rings.flat(),...marks]){
      const t=((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/long**2;
      if(t>1e-6&&t<1-1e-6) cuts.push(t);
    }
    cuts.sort((s,t)=>s-t);
    for(let j=1;j<cuts.length;j++){
      const [s,t]=[cuts[j-1],cuts[j]], [x,y]=put((s+t)/2);
      if((t-s)*long<1) continue;
      const right=inside([x+n[0]*2,y+n[1]*2]), left=inside([x-n[0]*2,y-n[1]*2]);
      if(right!==left) out.push(right?[put(s),put(t),n]:[put(t),put(s),[-n[0],-n[1]]]);
    }
  });
  return out;
}
// Upright faces between a ceiling and what is beside it: [x, y, x, y, four heights].
function ceilingFaces(room,planes,others,normal){
  const out=[], flat=[[normal,0,0]];
  for(const [a,b,n] of roomEdges(room,others.flatMap(o=>roomRings(o.room).flat()))){
    const mid=[(a[0]+b[0])/2-n[0]*2,(a[1]+b[1])/2-n[1]*2], beside=others.find(o=>inRoom(o.room,mid)), next=beside?.planes||flat;
    const all=[...planes,...next,...flat], cuts=[0,1];
    all.forEach((p,i)=>all.slice(i+1).forEach(q=>{
      const [u,v]=[a,b].map(([x,y])=>p[0]-q[0]+(p[1]-q[1])*x+(p[2]-q[2])*y);
      if(u*v<0) cuts.push(u/(u-v));
    }));
    cuts.sort((s,t)=>s-t);
    for(let j=1;j<cuts.length;j++){
      const [p,q]=[cuts[j-1],cuts[j]].map(t=>a.map((v,k)=>v+(b[k]-v)*t));
      const [h0,h1]=[p,q].map(k=>ceilingLow(planes,k)), [n0,n1]=[p,q].map(k=>ceilingLow(next,k));
      if(h0+h1>n0+n1+2) out.push([...p,...q,n0,n1,h1,h0]);
      else if(h0+h1<n0+n1-2&&!beside) out.push([...q,...p,h1,h0,n0,n1]);
    }
  }
  return out.map(f=>f.map(tenth));
}
const tallRooms=level=>level.rooms.map(room=>({room,planes:ceilingPlanes(room),curved:vaultOf(room)})).filter(o=>o.planes);
// The lowest point of a ceiling along the edge of its room
const ceilingLeast=(room,planes)=>room.ceiling?.curve?room.ceiling.low:Math.min(...roomRings(room).flatMap(q=>q.map(p=>ceilingLow(planes,p))));
// Height of the ceiling over a point on this floor. An open room reaches up to the ceiling above it.
function ceilingOver(p,i=floor){
  const o=tallRooms(planAt(i)).find(o=>inRoom(o.room,p));
  const under=o?.room.ceiling==='roof'&&roofRoom(o.room);
  return under?planeHeight(pieceAt(under.pieces,p),p):o?.curved?planeHeight(pieceAt(o.curved,p),p):!o||openToSky(o.room)?models[i].ceil:o.planes.length?ceilingLow(o.planes,p):models[i+1]?models[i+1].y-models[i].y+ceilingOver(p,i+1):models[i].ceil;
}
function guardRails(room,level,m){ // railings around an opening, where there is floor beside it and no wall
  const walls=[...level.walls.filter(Array.isArray).map(([x,y,b,d])=>[[x-80,y-80],[b+80,y-80],[b+80,d+80],[x-80,d+80]]),
    ...level.walls.filter(w=>!Array.isArray(w)).flatMap(w=>w.path.slice(1).map((q,i)=>{const p=w.path[i];return posedBox([(p[0]+q[0])/2,(p[1]+q[1])/2,heading(p,q)],[-gapTo(p,q)/2,-(w.thickness||100)/2-80,gapTo(p,q)/2,(w.thickness||100)/2+80]);}))];
  const holes=m.voids.filter(v=>!v.open).map(v=>v.ring);
  return roomEdges(room,[...walls,...holes].flat()).filter(([a,b,n])=>{
    const mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];
    return gapTo(a,b)>150&&!walls.some(r=>insideRing(r,mid))&&!holes.some(r=>insideRing(r,[mid[0]-n[0]*20,mid[1]-n[1]*20]));
  }).map(([a,b])=>[...a,...b].map(Math.round));
}
// What a room open to the sky leaves open: itself, and on to the edge of the building where it stops just short of it.
function skyRings(room,outline){
  const rings=roomRings(room), n=outline.length, out=[...rings];
  for(const ring of rings) ring.forEach((p,k)=>{
    const q=ring[(k+1)%ring.length], l=gapTo(p,q);
    for(let i=0;i<n&&l>=1;i++){
      const a=outline[i], b=outline[(i+1)%n], L=gapTo(a,b), u=L<1?[1,0]:[(b[0]-a[0])/L,(b[1]-a[1])/L], off=[p,q].map(v=>Math.abs((v[0]-a[0])*u[1]-(v[1]-a[1])*u[0]));
      if(L<1||Math.abs((q[0]-p[0])*u[1]-(q[1]-p[1])*u[0])/l>.02||Math.max(...off)>DATA.railings.near||Math.max(...off)<1) continue;
      const foot=v=>{const t=Math.min(L,Math.max(0,(v[0]-a[0])*u[0]+(v[1]-a[1])*u[1]));return [a[0]+u[0]*t,a[1]+u[1]*t];};
      out.push([p,q,foot(q),foot(p)]);
    }
  });
  return out;
}
// All that is open to the sky on a floor: those rooms, and the low walls around them, which carry no roof unless a room indoors is beside them.
function skiesOf(level,outline,ceil){
  const rooms=level.rooms||[], open=rooms.filter(openToSky), area=rs=>rs.map(r=>[leftTurning(r)]);
  if(!open.length) return [];
  const yards=open.flatMap(r=>area(roomRings(r))), indoors=rooms.filter(r=>!openToSky(r)).flatMap(r=>area(roomRings(r)));
  const low=(level.walls||[]).filter(w=>w.path&&w.height&&w.height<ceil).flatMap(w=>{
    const t=w.thickness||100, runs=pieces(w), rings=[...runs.map(([p,q])=>stretchRing(p,q,t+60)),...runs.slice(1).map(([[x,y]])=>boxRing([x-t/2-30,y-t/2-30,x+t/2+30,y+t/2+30]))], all=joinRegions(area(rings).map(r=>[r]));
    const on=rs=>rs.length?regionArea(sharedRegion(all,joinRegions(rs.map(r=>[r])))):0;
    return on(yards)>1e4&&on(indoors)<1e4?rings:[];
  });
  return [...open.flatMap(r=>skyRings(r,outline)),...low];
}
// Bring the ceilings and the openings between floors up to date with the plan. A floor that did not change keeps what the build made.
const ceilingText=new WeakMap(), skySeen=new WeakMap();     // skySeen: floors whose roof or slab was cut for a room open to the sky
const ceilingKey=i=>{const l=planAt(i),u=i?planAt(i-1):null,f=q=>q.rooms.filter(r=>r.ceiling!==undefined).map(r=>[r.ceiling,roomRings(r)]);return JSON.stringify([f(l),u&&f(u).filter(r=>r[0]==='open'||r[0]==='sky'),l.outline,l.walls,models[i].stairs.map(s=>s.hole),i&&models[i-1].stairs.map(s=>s.hole),models[i].y,...(all.outside?.roof?.floor?[all.outside.roof.floor,all.outside.roof.type]:[])]);};
function syncCeilings(){
  models.forEach(evenModel);
  models.forEach((m,i)=>{
    const roof=syncAttic(i), sky=skyKey(i), key=ceilingKey(i)+roof+sky;
    if(ceilingText.get(m)===key) return;
    const first=!ceilingText.has(m)&&DATA.models.includes(m), level=planAt(i), below=i?planAt(i-1).rooms.filter(openToSky):[], skies=level.rooms.some(openToSky)||below.length>0, hadSky=skySeen.get(m);
    ceilingText.set(m,key);
    skySeen.set(m,skies);
    if(first&&!sky) return;
    const rooms=tallRooms(level), tall=rooms.filter(o=>o.planes.length), under=i?tallRooms(planAt(i-1)).filter(o=>!o.planes.length&&!openToSky(o.room)):[], had=m.tops||m.open||m.voids.some(v=>v.open), made=atticOf(i), slopes=made&&roofLow(made,level.outline);
    if(slopes) m.under=slopes;else delete m.under;
    if(!rooms.length&&!under.length&&!had&&!skies&&!hadSky&&!sky&&!m.skyholes) return;
    const rings=list=>list.flatMap(o=>roomRings(o.room));
    const attics=(made?.attics||[]), plain=tall.filter(o=>o.room.ceiling!=='roof');
    m.tops=plain.flatMap(({room,planes,curved})=>curved?vaultTops({room,curved}):combineRings(roomRings(room),[]).flatMap(([ring])=>planes.map((p,k)=>({plane:p,ring:planes[1]?ringUnder(ring,p,planes[1-k]):ring})).filter(o=>o.ring).map(({plane,ring})=>({polys:[[ring]],plane}))));
    m.tops.push(...attics.flatMap(roofRoomTops));
    m.caps=[];
    m.rises=plain.some(o=>o.curved)?vaultFaces(plain,attics,level,m.ceil):plain.flatMap(o=>ceilingFaces(o.room,o.planes,tall.filter(q=>q!==o),m.ceil));
    if(attics.length){
      const beside=[...attics,...plain.map(({room,planes,curved})=>{const region=roomRegion(room);return {region,pieces:curved||planes.map((p,k)=>({plane:p,shape:planes[1]?regionUnder(region,p,planes[1-k]):region}))};})];
      m.rises.push(...attics.flatMap(r=>roofRoomFaces(r,beside.filter(q=>q!==r),made)));
    }
    m.open=rooms.filter(o=>!o.planes.length&&models[i+1]&&!openToSky(o.room)).map(({room})=>({polys:combineRings(roomRings(room),[]),rise:models[i+1].y-m.y,top:models[i+1].y-m.y+models[i+1].ceil}));
    m.roof=combineRings([m.outline],[...m.stairs.map(s=>s.hole),...skiesOf(level,m.outline,m.ceil),...rooms.flatMap(o=>openToSky(o.room)?[]:roomRings(o.room))]);
    if(slopes) m.roof=regionRound(regionBig(cutRegion(m.roof,made.slopes.map(k=>regionUnder(k.shape,k.plane,[m.ceil,0,0])).filter(k=>k.length))));      // nothing lies at the top of the walls where the roof is lower
    if(!m.tops.length){delete m.tops;delete m.caps;delete m.rises;}
    if(!m.open.length) delete m.open;
    syncSky(i);
    m.voids=m.voids.filter(v=>!v.open);
    const closed=m.voids;
    for(const {room} of under){const rails=guardRails(room,level,{voids:closed});roomRings(room).forEach((ring,k)=>m.voids=[...m.voids,{ring,rails:k?[]:rails,open:1}]);}
    m.floor=combineRings([m.outline],m.voids.map(v=>v.ring));
    if(i){const lower=models[i-1].outline,drop=m.slab?.drop??m.y-models[i-1].y-models[i-1].ceil;m.slab={drop,over:combineRings([m.outline],[lower,...m.voids.map(v=>v.ring)]),polys:i>roofLevel(all.outside,models.length)&&(all.outside?.roof?.type||all.outside?.roof)!=='none'?combineRings([m.outline],m.voids.map(v=>v.ring)):combineRings([m.outline,lower],[...m.voids.map(v=>v.ring),...below.flatMap(r=>skyRings(r,lower))])};}
  });
}
function hangFittings(){ // lamps follow the ceiling above them
  const shafts=liftsOn(), clear=f=>!shafts.some(({at:[x,y,b,d]})=>f.at?f.at[0]>x&&f.at[0]<b&&f.at[1]>y&&f.at[1]<d:overlaps([Math.min(f.line[0],f.line[2])-1,Math.min(f.line[1],f.line[3])-1,Math.max(f.line[0],f.line[2])+1,Math.max(f.line[1],f.line[3])+1],[x,y,b,d]));
  const lights=plan.fittings?.map(({along,switch:by,id,...f})=>({...exposedSizes(f.type,f.form),...f,...(along==='down'?{v:1}:{})}))??automaticLights();
  const cone=f=>{if(!DATA.aimed.includes(f.type)||f.light_file)return f;const {beam=all.lighting?.beam||'even',...rest}=f;return beam==='even'?rest:{...rest,beam};};
  return underLed(lights.filter(clear).map(cone).map(f=>{
    const spots=f.line?[f.line.slice(0,2),f.line.slice(2)]:f.at.length===2?[f.at]:[f.at.slice(0,2),f.at.slice(2)], {top,...rest}=f, now=tenth(Math.min(...spots.map(p=>ceilingOver(p))));
    return now===M.ceil?rest:{...rest,top:now,...(f.type==='pendant'?{height:Math.min(f.height??1950,now-150)}:{})};
  }));
}
// What hangs from the lowered part of an LED ceiling starts there. As under_led in model.py.
function underLed(lights){
  for(const q of lights.filter(f=>f.type==='led_ceiling')){
    const [a,b,c,d]=q.at,k=q.width||0,top=q.top??M.ceil,within=([x,y],i)=>x>=a+i&&x<=c-i&&y>=b+i&&y<=d-i;
    const low=p=>within(p,0)&&(q.form==='panel'||!(p[0]>a+k&&p[0]<c-k&&p[1]>b+k&&p[1]<d-k));
    lights=lights.map(f=>{
      if(['led_ceiling','cove','beam','duct','pipe','tray'].includes(f.type)||(f.top??M.ceil)!==top)return f;
      const spots=f.line?[f.line.slice(0,2),f.line.slice(2)]:f.at.length===2?[f.at]:[f.at.slice(0,2),f.at.slice(2)];
      const now=tenth(top-q.drop);
      return spots.every(low)?{...f,top:now,...(f.type==='pendant'?{height:Math.min(f.height??1950,now-150)}:{})}:f;
    });
  }
  return lights;
}
// Places where the ceiling is too low to walk under.
const lowPlaces=()=>tallRooms(plan).flatMap(({room,planes,curved})=>curved?room.ceiling.low>=headRoom?[]:curved.flatMap(k=>regionUnder(sharedRegion(k.shape,roomRegion(room)),k.plane,[headRoom,0,0]).map(q=>q[0])):room.ceiling==='roof'?roofRoom(room).pieces.flatMap(k=>regionUnder(sharedRegion(k.shape,roofRoom(room).region),k.plane,[headRoom,0,0]).map(q=>q[0])):roomRings(room).flatMap(ring=>planes.map(p=>ringUnder(ring,p,[headRoom,0,0])).filter(Boolean)));
// The walls of an open room between this floor's ceiling and the one above, for the walk on this floor.
const openShafts=()=>tallRooms(plan).filter(o=>!o.planes.length&&models[floor+1]&&!openToSky(o.room)).flatMap(({room})=>{const top=models[floor+1].y-M.y+models[floor+1].ceil;return ceilingFaces(room,[[top,0,0]],[],M.ceil);});

// ---------- settings of the selected room
const ceilingKind=o=>o===undefined?'floor':o==='open'?'open':o==='roof'?'roof':o==='sky'?'sky':typeof o==='number'?'flat':o.curve?o.curve:o.rise?'rise':'ridge';
function ceilingNote(room){
  const o=room.ceiling, kind=ceilingKind(o);
  return kind==='floor'?'':kind==='open'?'open to the floor above':kind==='sky'?'open to the sky':kind==='roof'?'follows the roof':kind==='flat'?'ceiling '+o:'ceiling '+o.low+' to '+o.high+(o.curve?' · '+vaultNote(o):o.rise?' '+{up:'↑',down:'↓',left:'←',right:'→'}[o.rise]:o.ridge==='across'?' ↔ ridge':' ↕ ridge');
}
function ceilingFields(room){
  const o=room.ceiling,kind=ceilingKind(o),option=(v,text,now)=>`<option value="${v}"${v===now?' selected':''}>${text}</option>`;
  const field=(id,text,v)=>`<label>${text}<input type="number" data-mm id="${id}" value="${v}"></label>`;
  return '<label>Ceiling<select id="c-kind">'+[['floor',`As the floor · ${M.ceil} mm`],['flat','Own height'],['rise','One slope'],['ridge','Two slopes with a ridge'],...Object.entries(VAULTS),...(models[floor+1]||kind==='open'?[['open','Open to the floor above']]:[]),...(floor===roofLevel(all.outside,models.length)&&roofSlopedOver(all.outside)||kind==='roof'?[['roof','Follows the roof']]:[]),['sky','Open to the sky']].map(([v,t])=>option(v,t,kind)).join('')+'</select></label>'+
    (kind==='flat'?field('c-flat','Height',o):kind==='rise'||kind==='ridge'||VAULTS[kind]?'<div class="row">'+field('c-low','Lowest',o.low)+field('c-high','Highest',o.high)+'</div>'+(VAULTS[kind]?vaultFields(room,option,field):'<label>'+(kind==='rise'?'Goes up to the':'Ridge runs')+'<select id="c-way">'+
      (kind==='rise'?[['up','Top of the plan'],['right','Right'],['down','Bottom of the plan'],['left','Left']]:[['across','Left to right'],['down','Top to bottom']]).map(([v,t])=>option(v,t,o.rise||o.ridge)).join('')+'</select></label>'):'');
}
function setCeiling(i,value,rooms=plan.rooms){ // returns what is wrong, or nothing
  const ok=v=>Number.isFinite(v)&&v<=30000;
  if(typeof value==='number'&&(!ok(value)||value<headRoom)) return 'Use a ceiling height from '+headRoom+' mm';
  if(value?.low!==undefined&&(!ok(value.low)||!ok(value.high)||value.low<200||value.high<=value.low||value.high<headRoom)) return 'The highest point must be above the lowest, and at least '+headRoom+' mm';
  if(value?.curve){const wrong=vaultProblem(value,vaultOver({...rooms[i],ceiling:value}));if(wrong) return wrong;}
  const {ceiling,...rest}=rooms[i], top=typeof value==='number'?value:value?.high, next=models[floor+1];
  const room=value===undefined?rest:{...rest,ceiling:value}, above=next&&roomRings(room).some(r=>combineRings([r],[]).some(([q])=>q.some(p=>insideRing(next.outline,p))));
  const under=floor===roofLevel(all.outside,models.length);
  if(value==='roof'&&(!under||!roofSlopedOver(all.outside))) return !under?'Only a room on the floor under the roof can follow it':'Choose a gable, hip or shed roof first, under Outside';
  if(value!=='roof'&&value!=='sky'&&under&&roofSlopedOver(all.outside)){
    const made=atticMade(floor), planes=made&&(typeof value==='number'?[[value,0,0]]:value?.high?ceilingPlanes(room):null), least=planes?ceilingLeast(room,planes):M.ceil;
    const low=made?Math.min(...roomRings(room).map(q=>roofDip(made,q)??Infinity)):Infinity;
    if(low<least-1) return 'The roof comes down to '+Math.round(low)+' mm here, lower than that ceiling. Let the room follow the roof, or raise the eaves under Outside';
  }
  if(value==='sky'&&above) return 'The floor above lies over this room · Choose "Open to the floor above", or draw the floor above around it';
  if(top&&above&&top>next.y-M.y-50) return 'That reaches into the floor above. Choose "Open to the floor above", or stay under '+(next.y-M.y-50)+' mm';
  if(value==='open'&&roomRings(room).some(r=>combineRings([r],[next.outline]).some(([q])=>ringArea(q)>.005))) return 'The floor above does not reach over this whole room. Give the height instead';
  rooms[i]=room;
  return '';
}
function wireCeiling(o){
  const change=(id,fn)=>{
    if(!$(id)) return;
    $(id).onchange=()=>{
      const before=snapshot(), error=setCeiling(o.i,fn($(id)));
      if(!error) remember(before);
      refresh();
      error?sayWrong(error):sayDone(plan.rooms[o.i].name+': '+(ceilingNote(plan.rooms[o.i])||'ceiling as the floor'));
    };
  };
  const now=o.room.ceiling, next=models[floor+1], most=next?next.y-M.y-60:Infinity, high=Math.max(Math.min(M.ceil+900,most),headRoom), low=Math.min(M.ceil,high-300,2400);
  change('c-kind',el=>({floor:undefined,open:'open',sky:'sky',roof:'roof',flat:M.ceil+300<most?M.ceil+300:M.ceil-300,rise:{low,high,rise:'up'},ridge:{low,high,ridge:'across'},...Object.fromEntries(Object.keys(VAULTS).map(curve=>[curve,vaultStart(curve,o.room,low,high)]))})[el.value]);
  change('c-flat',el=>el.valueAsNumber);
  change('c-low',el=>({...now,low:el.valueAsNumber}));
  change('c-high',el=>({...now,high:el.valueAsNumber}));
  change('c-waves',el=>({...now,waves:el.valueAsNumber}));
  change('c-edge',el=>({...now,edge:el.valueAsNumber}));
  change('c-runs',el=>({...now,runs:el.value}));
  change('c-way',el=>({...now,[now.rise?'rise':'ridge']:el.value}));
}
