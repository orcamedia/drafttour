// The rooms of a new draft from a picture: the spaces its walls, glass walls and doors close off, each traced
// and laid against the faces around it, and named from the largest words written inside it. A space with two
// room names in it, as a waiting area open to a workspace, is cut in two where it is narrowest between them.
// labels: [{text, at:[x, y] in mm, tall: height of the letters in mm}]
// First the spaces themselves, on a grid laid over the plan: piece says which one each cell is in, and is -1 where
// something stands. closed is 1 there, or 2 where it is only glass. outlineOf gives the shape of one in mm, with its
// edges moved onto faces within reach. shut: whether a point is closed off for another reason.
function openSpaces(plan,shut=()=>false,reach=0){
  const ring=plan.outline, [x0,y0,x1,y1]=bounds(ring);
  const cell=Math.max(25,Math.sqrt((x1-x0)*(y1-y0)/1.2e6)), nx=Math.ceil((x1-x0)/cell)+2, ny=Math.ceil((y1-y0)/cell)+2;
  const at=(i,j)=>j*nx+i, ci=x=>Math.floor((x-x0)/cell)+1, cj=y=>Math.floor((y-y0)/cell)+1;
  const closed=new Uint8Array(nx*ny), all=nx*ny, xs=ring.map(p=>p[0]), ys=ring.map(p=>p[1]);
  const block=([a,b,c,d],kind=1)=>{ // every cell it touches
    for(let j=Math.max(0,cj(b));j<=Math.min(ny-1,cj(d-.01));j++) for(let i=Math.max(0,ci(a));i<=Math.min(nx-1,ci(c-.01));i++) closed[at(i,j)]||=kind;
    xs.push(a,c);ys.push(b,d);
  };
  const stroke=(p,q,thick,kind=1)=>{ // a line: every cell with its middle on it, and at an angle never so thin that a space leaks through
    if(p[0]===q[0]||p[1]===q[1]){
      const r=Math.max(thick/2,cell*.3);
      block([Math.min(p[0],q[0])-r,Math.min(p[1],q[1])-r,Math.max(p[0],q[0])+r,Math.max(p[1],q[1])+r],kind);xs.pop();xs.pop();ys.pop();ys.pop();
    }else{
      const r=Math.max(thick/2,cell*.75), [dx,dy]=[q[0]-p[0],q[1]-p[1]], l=dx*dx+dy*dy;
      for(let j=Math.max(0,cj(Math.min(p[1],q[1])-r));j<=Math.min(ny-1,cj(Math.max(p[1],q[1])+r));j++) for(let i=Math.max(0,ci(Math.min(p[0],q[0])-r));i<=Math.min(nx-1,ci(Math.max(p[0],q[0])+r));i++){
        const x=x0+(i-.5)*cell-p[0], y=y0+(j-.5)*cell-p[1], t=Math.max(0,Math.min(1,(x*dx+y*dy)/l));
        if(Math.hypot(x-t*dx,y-t*dy)<=r) closed[at(i,j)]||=kind;
      }
    }
    const sides=v=>thick>60?[v-thick/2,v+thick/2]:[v]; // its faces, or the middle of glass
    if(p[0]===q[0]) xs.push(...sides(p[0]));
    if(p[1]===q[1]) ys.push(...sides(p[1]));
  };
  for(const w of plan.walls) if(Array.isArray(w)) block(w); else for(let k=1;k<w.path.length;k++) stroke(w.path[k-1],w.path[k],w.thickness||150);
  for(const o of [...plan.doors||[],...plan.windows||[]]) if(o.at) block(o.at); else if(o.line) stroke(o.line.slice(0,2),o.line.slice(2),60);
  for(const o of plan.partitions||[]) stroke(o.line.slice(0,2),o.line.slice(2),40,2);
  for(let j=0;j<ny;j++) for(let i=0;i<nx;i++) {const p=[x0+(i-.5)*cell,y0+(j-.5)*cell];if(!insideRing(ring,p)||shut(p)) closed[at(i,j)]=1;}
  // Each open space, found by flooding it.
  const piece=new Int32Array(nx*ny).fill(-1), pieces=[];
  for(let k=0;k<nx*ny;k++){
    if(closed[k]||piece[k]>=0) continue;
    const id=pieces.length, queue=[k];let count=0;
    piece[k]=id;
    while(queue.length){
      const c=queue.pop(), i=c%nx, j=(c-i)/nx;count++;
      for(const [u,v] of [[i+1,j],[i-1,j],[i,j+1],[i,j-1]]) if(u>=0&&v>=0&&u<nx&&v<ny&&!closed[at(u,v)]&&piece[at(u,v)]<0){piece[at(u,v)]=id;queue.push(at(u,v));}
    }
    pieces.push({start:k,count});
  }
  const faces=[[...new Set(xs)],[...new Set(ys)]];
  const outlineOf=(id,extra=[[],[]])=>{
    const {start}=pieces[id], si=start%nx, sj=(start-si)/nx, corners=traceCells((i,j)=>i>=0&&j>=0&&i<nx&&j<ny&&piece[at(i,j)]===id,si,sj,4*all);
    if(!corners) return null;
    const edge=corners.map(([i,j])=>[x0+(i-1)*cell,y0+(j-1)*cell]), to=faces.map((f,k)=>[...f,...extra[k]]), far=Math.max(reach,1.5*cell);
    const shape=plan.walls.some(w=>!Array.isArray(w))?slopedShape(edge,...to,cell,far):onFaces(edge,...to,far);
    return shape&&simpleRing(shape)?shape:null;
  };
  const hasDoor=shape=>{
    const [a,b,c,d]=bounds(shape), m=cell*1.5;
    return (plan.doors||[]).some(o=>{const [p,q,r,t]=o.at||bounds([o.line.slice(0,2),o.line.slice(2)]);return p<=c+m&&r>=a-m&&q<=d+m&&t>=b-m;});
  };
  return {piece,pieces,closed,nx,ny,at,ci,cj,cell,x0,y0,faces,outlineOf,hasDoor};
}
// Rooms that get a tiled floor from their name. dxf.py has the same words.
const WET_ROOMS=/bath|toilet|\bwc\b|shower|en-?suite|laundry|wash|restroom|powder/i;
function findRooms(plan,labels=[]){
  const spaces=openSpaces(plan), {pieces,cell,outlineOf,hasDoor}=spaces;
  // Names: words that read as a name, not a size or a note; a name has at most three words. Reading sometimes
  // runs words together, as OPENWORKSPACE: those are parted where every part is a word known on plans.
  const named=text=>{
    const t=text.trim().replace(/([A-Za-z])(\d)/g,'$1 $2').split(/\s+/).map(planWords).join(' ');
    const letters=(t.match(/[A-Za-z]/g)||[]).length;
    if(letters<3||t.split(/\s+/).length>3||letters<t.replace(/\s/g,'').length*.6||/\d\s*[×x]\s*\d|\bmm\b|desks?\b|seats?\b|^\W/i.test(t)) return null;
    return t.toLowerCase().replace(/(^|\s)\S/g,c=>c.toUpperCase());
  };
  splitNamed(labels,named,spaces);
  const rooms=[];
  for(const [id,{count}] of pieces.entries()){
    if(count*cell*cell<1e6) continue; // under a square metre: a gap, not a room
    const shape=outlineOf(id);
    if(!shape) continue;
    const words=labels.filter(l=>insideRing(shape,l.at));
    if(!hasDoor(shape)&&!words.some(l=>named(l.text))) continue; // shut off and nameless, as a shower behind a screen: not a room
    rooms.push({shape,labels:words});
  }
  const used=new Set();
  rooms.sort((p,q)=>bounds(p.shape)[1]-bounds(q.shape)[1]||bounds(p.shape)[0]-bounds(q.shape)[0]);
  return rooms.map((r,i)=>{
    const found=r.labels.map(l=>({...l,name:named(l.text)})).filter(l=>l.name), top=Math.max(0,...found.map(l=>l.tall));
    const best=found.filter(l=>l.tall>=top*.85).sort((p,q)=>q.name.length-p.name.length)[0]; // of the largest, the longest
    let name=best?.name||'Room '+(i+1), n=2;
    while(used.has(name)) name=(best?.name||'Room')+' '+n++;
    used.add(name);
    return {name,shape:r.shape,...(WET_ROOMS.test(name)?{floor:'tile'}:{})};
  });
}
// The rooms of a plan found again after its walls changed. Each room stays with the space most like it and keeps its
// name and settings. Rooms that share an open space keep the line between them, and take in what nobody has. A
// space of its own that no room stays with becomes a new room. taken: names used on other floors. shafts: boxes of
// stairs and lifts; where one is in no room now, it stays out.
function refindRooms(plan,taken=[],shafts=[],{partitions='auto',minimum}={}){
  if(partitions==='ignore'){
    const openings=new Set((plan.partitions||[]).flatMap(o=>doorsIn(o,plan).map(d=>d.i)));
    plan={...plan,partitions:[],doors:(plan.doors||[]).filter((_,i)=>!openings.has(i))};
  }
  const {piece,pieces,closed,nx,ny,at,ci,cj,cell,x0,y0,faces,outlineOf,hasDoor}=openSpaces(plan,
    p=>shafts.some(([a,b,c,d])=>p[0]>a-250&&p[0]<c+250&&p[1]>b-250&&p[1]<d+250)&&!plan.rooms.some(r=>inRoom(r,p)),60), old=plan.rooms;
  const owner=new Int32Array(nx*ny).fill(-1), sizes=old.map(()=>0), shared=old.map(()=>new Map());
  old.forEach((room,r)=>{
    const [a,b,c,d]=bounds(writtenRings(room).flat());
    for(let j=Math.max(1,cj(b));j<=Math.min(ny-2,cj(d));j++) for(let i=Math.max(1,ci(a));i<=Math.min(nx-2,ci(c));i++){
      const k=at(i,j);
      if(!inRoom(room,[x0+(i-.5)*cell,y0+(j-.5)*cell])) continue;
      sizes[r]++;
      if(piece[k]<0) continue;
      if(owner[k]<0) owner[k]=r;
      shared[r].set(piece[k],(shared[r].get(piece[k])||0)+1);
    }
  });
  const home=old.map((_,r)=>{ // the space that is most like it
    const best=[...shared[r]].map(([id,n])=>[id,n/(sizes[r]+pieces[id].count-n),n]).sort((p,q)=>q[1]-p[1])[0];
    return best&&best[2]>=sizes[r]*.1?best[0]:-1;
  });
  const cover=pieces.map((_,id)=>shared.reduce((m,s,r)=>(s.get(id)||0)>(m<0?0:shared[m].get(id))?r:m,-1));
  const next=(k,go)=>{for(const n of [k+1,k-1,k+nx,k-nx]) if(n>=0&&n<nx*ny) go(n);};
  // A shower behind glass, with no door, stays part of the room it is in.
  if(partitions==='auto') for(const [id,{start,count}] of pieces.entries()){
    const r=cover[id];
    if(home.includes(id)||r<0||home[r]<0||shared[r].get(id)<count/2) continue;
    const shape=outlineOf(id);
    if(shape&&hasDoor(shape)) continue;
    const seen=new Set([start]), queue=[start];let meets=false;
    while(queue.length) next(queue.pop(),n=>{
      if(piece[n]===home[r]) meets=true;
      else if(!seen.has(n)&&(piece[n]===id||closed[n]===2&&piece[n]<0&&owner[n]<0&&inRoom(old[r],[x0+(n%nx-.5)*cell,y0+(Math.floor(n/nx)-.5)*cell]))){seen.add(n);queue.push(n);}
    });
    if(!meets) continue;
    for(const k of seen){piece[k]=home[r];owner[k]=r;}
    pieces[home[r]].count+=seen.size;pieces[id].count=0;
    pieces[home[r]].start=Math.min(pieces[home[r]].start,start);
  }
  // Open spaces with several rooms: each grows from the largest part of it that is left, until they meet.
  const part=old.map(()=>-1), spare=[[],[]];
  for(const id of new Set(home)){
    if(id<0) continue;
    const rooms=old.flatMap((_,r)=>home[r]===id?[r]:[]);
    if(rooms.length<2){part[rooms[0]]=id;continue;}
    const seen=new Uint8Array(nx*ny), best=new Map();
    for(let k=0;k<nx*ny;k++){
      const r=owner[k];
      if(piece[k]!==id||seen[k]||!rooms.includes(r)) continue;
      const cells=[k];seen[k]=1;
      for(let q=0;q<cells.length;q++) next(cells[q],n=>{if(!seen[n]&&piece[n]===id&&owner[n]===r){seen[n]=1;cells.push(n);}});
      if(cells.length>(best.get(r)?.length||0)) best.set(r,cells);
    }
    const queue=[], from=pieces.length;
    for(const r of rooms){
      if(!best.has(r)) continue;
      part[r]=pieces.length;pieces.push({start:0,count:0});
      for(const k of best.get(r)){piece[k]=part[r];queue.push(k);}
    }
    for(let q=0;q<queue.length;q++) next(queue[q],n=>{if(piece[n]===id){piece[n]=piece[queue[q]];queue.push(n);}});
    for(let k=nx*ny-1;k>=0;k--) if(piece[k]>=from){pieces[piece[k]].start=k;pieces[piece[k]].count++;}
    // The lines where two of them met are kept to the mm, unless a wall stands there now.
    const lines=rooms.map(r=>[0,1].map(k=>new Set(writtenRings(old[r]).flat().map(p=>p[k]))));
    lines.forEach((l,n)=>l.forEach((set,k)=>{for(const v of set) if(lines.some((m,o)=>o!==n&&m[k].has(v))&&!faces[k].some(f=>Math.abs(f-v)<=1.5*cell)) spare[k].push(v);}));
  }
  const near=Math.max(30,plan.walls.some(w=>!Array.isArray(w))?3*cell:0), changed=[], lost=[], added=[];
  const rooms=old.map((room,r)=>{
    const shape=part[r]>=0&&outlineOf(part[r],spare);
    if(!shape||ringArea(shape)<.3){lost.push(room.name);return room;}
    if(sameShape(room,shape,near)) return room;
    changed.push(room.name);
    return refitRoom(room,shape);
  });
  let skipped=0;
  const names=new Set([...taken,...old.map(r=>String(r.name))]);
  for(const [id,{count}] of pieces.entries()){
    if(part.includes(id)||home.includes(id)||!count||minimum===undefined&&count*cell*cell<1e6) continue;
    const shape=outlineOf(id), from=cover[id]>=0&&shared[cover[id]].get(id)>=count/2?old[cover[id]]:null;
    if(!shape||!from&&!hasDoor(shape)) continue; // shut off and never part of a room: a shaft
    // Imports and revisions retain the original grid threshold. In review, compare the area shown.
    if(minimum!==undefined&&areaOf({shape})<minimum){skipped++;continue;}
    let n=1;
    while(names.has('Room '+n)) n++;
    names.add('Room '+n);added.push('Room '+n);
    rooms.push({name:'Room '+n,shape,...(from?.floor?{floor:from.floor}:{}),...(typeof from?.ceiling==='number'||from?.ceiling==='sky'?{ceiling:from.ceiling}:{}),
      ...Object.fromEntries(['balcony','railing_height'].filter(k=>from?.[k]!==undefined).map(k=>[k,from[k]]))});       // a balcony stays one
  }
  return {rooms,changed,added,lost,skipped};
}
// Whether a room already has this shape: every corner of one lies on the edge of the other. The sharp end of a room
// beside a slanted wall is traced a little short, so its corners may be further off.
function sameShape(room,shape,near){
  const rings=writtenRings(room), one=rings.length===1, box=bounds(rings.flat());
  if(one){
    const [ring]=rings, slant=i=>[i,(i+ring.length-1)%ring.length].some(k=>!isLevel([ring[k],ring[(k+1)%ring.length]]));
    return shape.every(p=>edgeDistance(ring,p)<=near)&&ring.every((p,i)=>edgeDistance(shape,p)<=(slant(i)?near*2:near));
  }
  const edge=shape.reduce((n,p,i)=>n+gapTo(p,shape[(i+1)%shape.length]),0), on=(r,p)=>insideRing(r,p)||edgeDistance(r,p)<=near;
  return bounds(shape).every((v,k)=>Math.abs(v-box[k])<=near)&&Math.abs(ringArea(shape)-roomArea(room.rects))<=edge*near/2e6&&
    shape.every(p=>rings.some(r=>on(r,p)))&&rings.flat().every(p=>on(shape,p));
}
// A room with a new shape. A plain rectangle stays one, so it can still get parts.
function refitRoom(before,shape){
  const {rects,shape:was,...room}=before, box=bounds(shape), old=bounds(writtenRings(before).flat());
  if(rects&&shape.length===4&&shape.every((p,i)=>isLevel([p,shape[(i+1)%4]]))) room.rects=[box];
  else room.shape=shape;
  if(room.size) room.size=room.size.map((s,k)=>{
    const from=old[k+2]-old[k], to=Math.round(box[k+2]-box[k]), value=parseInt(String(s).replace('~',''),10);
    return Math.abs(from-to)<1?s:String(s).startsWith('~')||Math.abs(value-from)>1?'~'+to:to;
  });
  const middle=()=>{const mid=[0,1].map(k=>shape.reduce((n,p)=>n+p[k],0)/shape.length);return (insideRing(shape,mid)?mid:pointInside(shape,mid)).map(Math.round);};
  for(const key of ['pin','stand']) if(room[key]&&!insideRing(shape,room[key])) room[key]=middle();
  return room;
}
// Stairs and lifts that stand on a floor or come up through it.
const shaftsAt=i=>[planAt(i),...(i?[planAt(i-1)]:[])].flatMap(l=>[...l.stairs||[],...l.lifts||[]]).map(o=>o.at).filter(at=>at?.length===4);
// The rooms of the floor on screen as its walls are now.
function roomsFound(level=plan,options){
  const others=(all.floors||[]).flatMap((f,i)=>i===floor?[]:f.rooms.map(r=>r.name));
  return refindRooms(level,others,shaftsAt(floor),options);
}
// Check ceilings against the proposed geometry before showing or applying it.
function keepCeilings(rooms){
  const kept=[];
  plan.rooms.forEach((room,i)=>{
    if(room!==rooms[i]&&room.ceiling!==undefined&&setCeiling(i,room.ceiling,rooms)){
      rooms[i]=room;kept.push(room.name);
    }
  });
  return kept;
}
function takeRooms({rooms,added}){
  const kept=keepCeilings(rooms);
  plan.rooms=rooms;
  if(added.length&&all.tour?.length) all.tour=[...all.tour,...added];
  return kept;
}
function findRoomsAgain(){
  const dialog=$('roomFinder'), map=$('roomMap'), choices=$('roomChoices'), apply=$('useRooms');
  const minimum=$('roomMinimum'), partitions=$('roomPartitions'), notice=$('roomNotice'), target=plan;
  const colors=['#176960','#36598d','#9a4926','#704182','#556623','#903454'];
  const otherNames=(all.floors||[]).flatMap((f,i)=>i===floor?[]:f.rooms.map(r=>String(r.name))).concat(outsideNames());
  const drafts=new Map();
  let rows=[], found, kept;
  minimum.value='1';partitions.value='auto';
  function review(){
    const chosen=rows.filter(r=>r.keep), names=new Set(otherNames);
    let error=chosen.length?'':'Keep at least one room on this floor.';
    for(const row of chosen){
      const name=row.name.trim();
      if(!name||names.has(name)){error='Use a unique name for each room across all floors.';break;}
      names.add(name);
    }
    const removed=rows.filter(r=>!r.keep&&!r.isNew).map(r=>r.room.name);
    const warnings=[];
    if(removed.length) warnings.push('Removing '+removed.join(', ')+' also removes their tour stops and wall finishes.');
    if(found.skipped) warnings.push('Below the minimum area: '+found.skipped+'.');
    if(found.lost.length) warnings.push('No separate space found for '+found.lost.join(', ')+'. Original boundaries kept.');
    if(kept.length) warnings.push('Original boundaries kept for ceiling clearance in '+kept.join(', ')+'.');
    notice.textContent=error||warnings.join(' ')||'Only checked rooms will appear on this floor.';
    apply.disabled=!!error;
    $('roomCount').textContent=chosen.length+' room'+(chosen.length===1?'':'s')+' · '+chosen.reduce((n,r)=>n+r.area,0).toFixed(2)+' m²';
    rows.forEach((r,i)=>map.children[i+1].setAttribute('opacity',r.keep?1:.18));
  }
  function detect(){
    choices.replaceChildren();map.replaceChildren();apply.disabled=true;
    if(!minimum.checkValidity()){
      notice.textContent='Enter a minimum area from 0.1 to 100 m².';$('roomCount').textContent='';return;
    }
    found=roomsFound(plan,{minimum:minimum.valueAsNumber,partitions:partitions.value});
    kept=keepCeilings(found.rooms);
    const [a,b,c,d]=bounds(plan.outline), unit=Math.max(c-a,d-b)/360;
    map.setAttribute('viewBox',[a-14*unit,b-14*unit,c-a+28*unit,d-b+28*unit].join(' '));
    rows=found.rooms.map((room,i)=>{
      const isNew=i>=plan.rooms.length, key=isNew?JSON.stringify(room.shape):i;
      if(!drafts.has(key)) drafts.set(key,{keep:true,name:String(room.name)});
      const row=drafts.get(key);
      const status=isNew?'New':room===plan.rooms[i]?'Existing':'Changed';
      return Object.assign(row,{room,isNew,status,area:areaOf(room),color:colors[i%colors.length]});
    });
    map.innerHTML='<polygon points="'+plan.outline.join(' ')+'" fill="var(--line)"/>'+rows.map(({room,color},i)=>{
      const rings=roomRings(room), p=roomCentre(room);
      const [x,y]=rings.some(r=>insideRing(r,p))?p:pointInside(rings[0],p);
      return '<g fill="'+color+'">'+rings.map(r=>'<polygon points="'+r.join(' ')+'" stroke="var(--paper)" stroke-width="'+unit+'"/>').join('')+
        '<g transform="translate('+x+' '+y+') scale('+unit+')"><circle r="11" fill="white"/><text text-anchor="middle" y="4" font-size="12" font-weight="bold">'+(i+1)+'</text></g></g>';
    }).join('');
    rows.forEach((row,i)=>{
      const el=document.createElement('div');
      el.className='foundRoom';
      el.innerHTML='<input type="checkbox" aria-label="Keep room '+(i+1)+'"><b style="background:'+row.color+'">'+(i+1)+'</b>'+
        '<input type="text" maxlength="60" aria-label="Room '+(i+1)+' name"><small>'+row.area.toFixed(2)+' m²<br>'+row.status+'</small>';
      const [box,input]=el.querySelectorAll('input');
      box.checked=row.keep;input.value=row.name;input.disabled=!row.keep;
      box.onchange=()=>{row.keep=box.checked;input.disabled=!row.keep;review();};
      input.oninput=()=>{row.name=input.value;review();};
      choices.append(el);
    });
    review();
  }
  minimum.oninput=detect;partitions.onchange=detect;
  $('cancelRooms').onclick=()=>dialog.close();
  dialog.onkeydown=e=>e.stopPropagation();
  apply.onclick=()=>{
    if(apply.disabled||target!==plan)return;
    const changed=[],added=[],removed=[],names=new Map();
    rows.forEach(({room,isNew,keep,status,name})=>{
      if(!keep){if(!isNew) removed.push(room.name);return;}
      if(name.trim()!==String(room.name)) names.set(String(room.name),name.trim());
      if(isNew) added.push(name.trim());
      else if(status==='Changed'||names.has(String(room.name))) changed.push(name.trim());
    });
    dialog.close();
    const changes=[['Changed',changed],['New',added],['Removed',removed]].filter(([,items])=>items.length)
      .map(([label,items])=>label+': '+items.slice(0,4).join(', ')+(items.length>4?' and '+(items.length-4)+' more':''));
    if(changes.length) edit(()=>{
      takeRooms(found);
      for(let i=rows.length-1;i>=0;i--) if(!rows[i].keep) removeRoom(i);
      if(names.size) renameRooms(names);
      selected='';
    });
    $('hint').textContent=changes.join(' · ')||(found.added.length||found.lost.length||kept.length||found.skipped?'No room changes applied':'The rooms already match the walls');
  };
  detect();dialog.showModal();dialog.scrollTop=0;
}
// Spaces holding more than one room name cut in two, again and again, each time along the shortest straight run
// of the space across from one name to another. Names much smaller than the largest on the drawing, such as a
// note, do not count. Of cuts about as short, one in line with a wall face wins, then the one nearest the middle.
function splitNamed(labels,named,{piece,pieces,nx,ny,at,ci,cj,cell,x0,y0,faces}){
  const names=labels.map(l=>({...l,name:named(l.text)})).filter(l=>l.name), top=Math.max(0,...names.map(l=>l.tall));
  const seeds=names.filter(l=>l.tall>=top*.6).map(l=>({...l,i:ci(l.at[0]),j:cj(l.at[1])})).filter(l=>l.i>0&&l.j>0&&l.i<nx-1&&l.j<ny-1);
  const flood=(id,from,cut)=>{ // the cells of a piece reached from one, not crossing the cut
    const seen=new Uint8Array(nx*ny), queue=[from];seen[from]=1;
    while(queue.length){
      const c=queue.pop(), i=c%nx, j=(c-i)/nx;
      for(const n of [c+1,c-1,c+nx,c-nx]) if(!seen[n]&&!cut.has(n)&&piece[n]===id&&Math.abs(n%nx-i)<=1){seen[n]=1;queue.push(n);}
    }
    return seen;
  };
  for(let guard=0;guard<20;guard++){
    let done=true;
    for(const [id,{count}] of pieces.entries()){
      const inside=[...new Map(seeds.filter(l=>piece[at(l.i,l.j)]===id).map(l=>[l.name,l])).values()];
      if(inside.length<2) continue;
      let pair=null, apart=-1; // the two names furthest apart
      for(const p of inside) for(const q of inside){const d=Math.hypot(p.i-q.i,p.j-q.j);if(d>apart){apart=d;pair=[p,q];}}
      const [p,q]=pair, runs=[];
      for(const axis of [0,1]){ // 0: an upright cut at a column, 1: a cut across at a row
        const lo=Math.min(axis?p.j:p.i,axis?q.j:q.i)+1, hi=Math.max(axis?p.j:p.i,axis?q.j:q.i)-1;
        for(let c=lo;c<=hi;c++){
          let run=[];
          const end=()=>{if(run.length) runs.push({axis,c,cells:run});run=[];};
          for(let t=0;t<(axis?nx:ny);t++){const k=axis?at(t,c):at(c,t);if(piece[k]===id) run.push(k);else end();}
          end();
        }
      }
      runs.sort((a,b)=>a.cells.length-b.cells.length);
      const good=[], start=at(p.i,p.j), goal=at(q.i,q.j);
      for(const r of runs){
        if(good.length&&r.cells.length>good[0].cells.length+2) break;
        const cut=new Set(r.cells);
        if(cut.has(start)||cut.has(goal)) continue;
        const side=flood(id,start,cut);
        if(!side[goal]) good.push({...r,side});
        if(good.length>200) break;
      }
      if(!good.length) continue;
      const line=r=>(r.axis?y0:x0)+r.c*cell, mid=r=>Math.abs(r.c-(r.axis?(p.j+q.j):(p.i+q.i))/2); // where the two meet
      const onFace=r=>faces[r.axis].some(f=>Math.abs(f-line(r))<=cell);
      const best=good.sort((a,b)=>onFace(b)-onFace(a)||mid(a)-mid(b))[0];
      // What is reached from the far name becomes a new space. The cut joins the side before it, so the two meet
      // on a grid line.
      const far=flood(id,goal,new Set(best.cells)), back=best.axis?nx:1, fresh=pieces.length;
      for(const k of best.cells) if(far[k-back]) far[k]=1;
      let n=0, first=-1, rest=-1;
      for(let k=0;k<nx*ny;k++){
        if(piece[k]!==id) continue;
        if(far[k]){piece[k]=fresh;n++;if(first<0) first=k;}
        else if(rest<0) rest=k;
      }
      if(!n||rest<0) continue;
      pieces[id]={start:rest,count:count-n};
      pieces.push({start:first,count:n});
      done=false;
    }
    if(done) return;
  }
}
// Words that are often run together on plans, longest first where one holds another.
const PLAN_WORDS=new Set(('open workspace work space meeting conference board room bedroom bathroom restroom storeroom washroom '+
  'cloakroom showroom classroom playroom living dining kitchen kitchenette bed bath master guest store storage office reception '+
  'waiting lobby hall hallway corridor toilet pantry laundry utility family study dressing walk in closet wardrobe server break '+
  'out staff lounge area entrance entry foyer porch balcony terrace garage powder shower cabin plant electrical mechanical '+
  'copy print mail admin manager director common lift stair stairs void deck patio garden prayer nursing first aid wc').split(' '));
// One word as written, or its known parts when it is several run together. Fewest parts win.
function planWords(word){
  const w=word.toLowerCase();
  if(w.length<8||!/^[a-z]+$/.test(w)||PLAN_WORDS.has(w)) return word;
  const best=[[]];
  for(let i=1;i<=w.length;i++){
    best[i]=null;
    for(let j=Math.max(0,i-14);j<i;j++) if(best[j]&&PLAN_WORDS.has(w.slice(j,i))&&(!best[i]||best[j].length+1<best[i].length)) best[i]=[...best[j],w.slice(j,i)];
  }
  if(!best[w.length]) return word;
  let k=0;
  return best[w.length].map(part=>{const out=word.slice(k,k+part.length);k+=part.length;return out;}).join(' ');
}
// The traced edge of a space with walls at an angle. Runs of small steps become straight slopes, between the ends
// of its longer level and upright sides, and those sides are moved onto the faces within reach.
function slopedShape(ring,xs,ys,cell,reach){
  const n=ring.length, long=ring.map((p,i)=>gapTo(p,ring[(i+1)%n])>Math.max(cell*3,200)), fixed=ring.map((_,i)=>long[i]||long[(i+n-1)%n]);
  if(fixed.filter(Boolean).length<2) for(const v of [Math.min(...ring.map(p=>p[0])),Math.max(...ring.map(p=>p[0]))]) fixed[ring.findIndex(p=>p[0]===v)]=true;
  const first=fixed.indexOf(true), turned=ring.map((_,i)=>(i+first)%n), out=[];
  const thin=list=>{ // the points of a run that lie further off its line than a step
    const [a,b]=[list[0],list.at(-1)], far=gapTo(a,b)||1;let k=0, off=cell*1.1;
    list.forEach((p,i)=>{const d=Math.abs((b[0]-a[0])*(a[1]-p[1])-(a[0]-p[0])*(b[1]-a[1]))/far;if(i&&i<list.length-1&&d>off){off=d;k=i;}});
    return k?[...thin(list.slice(0,k+1)).slice(0,-1),...thin(list.slice(k))]:[a,b];
  };
  let run=[];
  for(const i of [...turned,first]){
    run.push(ring[i]);
    if(run.length>1&&fixed[i]){out.push(...thin(run).slice(0,-1));run=[ring[i]];}
  }
  const near=(list,v)=>{const best=list.reduce((p,q)=>Math.abs(q-v)<Math.abs(p-v)?q:p,Infinity);return Math.round(Math.abs(best-v)<=reach?best:v);};
  const moved=out.map((p,i)=>{
    const beside=[out.at(i-1),out[(i+1)%out.length]], side=k=>beside.some(q=>q[k]===p[k]&&gapTo(p,q)>cell*1.5);
    return [side(0)?near(xs,p[0]):Math.round(p[0]),side(1)?near(ys,p[1]):Math.round(p[1])];
  });
  return moved.filter((p,i)=>gapTo(p,moved[(i+1)%moved.length])>cell*1.5);
}
