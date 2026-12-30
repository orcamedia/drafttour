// Balconies and railings. A room marked as a balcony gets a railing on each side that lies open at the edge of the
// building. Where they run is worked out here as drafttour/railings.py does it, so that the plan, the 3D view and a tour
// made here follow the draft. The layer marks rooms as balconies and draws railings by hand.
const RAIL=DATA.railings;                                  // types, widths on the plan, heights, how near the edge counts
let railTool=null, railLast={}, railSeen=null;
const balconyOf=room=>room.balcony===true?'glass':room.balcony||null;          // a kind of railing, none, or nothing for a room indoors
const railingOf=room=>RAIL.types[balconyOf(room)]?[balconyOf(room),room.railing_height??RAIL.height]:null;
const floorFinish=room=>room.floor&&typeof room.floor==='object'?{scale:DATA.tilings[room.floor.kind]?.size??1,rotation:0,...room.floor}:null;      // the finish that a room has for its own floor
const roomTiled=room=>(room.floor??(balconyOf(room)||room.ceiling==='sky'?'tile':''))==='tile';      // a balcony or a terrace has tiles unless the plan says otherwise
const railPath=o=>o.line?[o.line.slice(0,2),o.line.slice(2)]:o.path;
const railLength=path=>path.slice(1).reduce((n,q,i)=>n+gapTo(path[i],q),0);
const railMinus=(spans,[a,b])=>spans.flatMap(([s,e])=>b<=s||a>=e?[[s,e]]:[...(a>s?[[s,a]]:[]),...(b<e?[[b,e]]:[])]);
const railSteps=(path,every)=>path.slice(1).flatMap((b,k)=>{const a=path[k], n=Math.max(1,Math.ceil(gapTo(a,b)/every));return Array.from({length:n+1},(_,j)=>[a[0]+(b[0]-a[0])*j/n,a[1]+(b[1]-a[1])*j/n]);});

// The middle lines of the railings of a balcony, each a list of points. outline: the ring of the building.
// edges: the sides of the balcony's rooms. blockers: rings where a wall, a column, a door or a window stands.
function railOpenSides(outline,edges,blockers){
  const n=outline.length, turn=outline.reduce((s,p,i)=>{const q=outline[(i+1)%n];return s+p[0]*q[1]-q[0]*p[1];},0)>0?1:-1, sides=[], runs=[];
  for(let i=0;i<n;i++){
    const a=outline[i], b=outline[(i+1)%n], L=gapTo(a,b), u=L>=1?[(b[0]-a[0])/L,(b[1]-a[1])/L]:[1,0], inn=[-u[1]*turn,u[0]*turn];   // inn points into the building
    sides.push({a,u,inn,L});
    let spans=[];
    for(const [p,q] of L>=1?edges:[]){
      const l=gapTo(p,q);
      if(l<1||Math.abs((q[0]-p[0])*u[1]-(q[1]-p[1])*u[0])/l>.02) continue;                // not along this side
      const off=[p,q].map(v=>(v[0]-a[0])*inn[0]+(v[1]-a[1])*inn[1]);
      if(Math.min(...off)<-RAIL.near||Math.max(...off)>RAIL.near) continue;
      const t=[p,q].map(v=>(v[0]-a[0])*u[0]+(v[1]-a[1])*u[1]).sort((m,k)=>m-k), lo=t[0]<=RAIL.near?0:t[0], hi=t[1]>=L-RAIL.near?L:t[1];   // a room that stops just short of a corner of the building has its railing reach it
      if(hi-lo>1) spans.push([lo,hi]);
    }
    spans=wfMerge(spans);
    const c=[a[0]+inn[0]*RAIL.inset,a[1]+inn[1]*RAIL.inset];
    for(const ring of spans.length?blockers:[]){
      const cut=wfClip(ring,c,u,-Infinity,Infinity);
      if(cut) spans=railMinus(spans,cut);
    }
    runs.push(spans.filter(s=>s[1]-s[0]>=RAIL.short||s[0]<1&&s[1]>L-1));
  }
  const point=(i,t)=>{const {a,u,inn}=sides[i];return [a[0]+inn[0]*RAIL.inset+u[0]*t,a[1]+inn[1]*RAIL.inset+u[1]*t];};
  const corner=(i,j)=>{                                    // where the lines of two sides meet
    const u=sides[i].u, v=sides[j].u, p=point(i,0), q=point(j,0), den=u[0]*v[1]-u[1]*v[0];
    if(Math.abs(den)<1e-6) return q;
    const t=((q[0]-p[0])*v[1]-(q[1]-p[1])*v[0])/den;
    return [p[0]+u[0]*t,p[1]+u[1]*t];
  };
  const pieces=runs.flatMap((r,i)=>r.map((_,k)=>[i,k])), paths=[];
  const joins=(p,q)=>q[0]===(p[0]+1)%n&&n>1&&p[1]===runs[p[0]].length-1&&q[1]===0&&runs[p[0]].at(-1)[1]>=sides[p[0]].L-1&&runs[q[0]][0][0]<=1;
  pieces.forEach((piece,k)=>{
    const [i,r]=piece, [t0,t1]=runs[i][r], before=pieces.at(k-1), after=pieces[(k+1)%pieces.length], more=pieces.length>1;
    const start=more&&joins(before,piece)?corner(before[0],i):point(i,t0), end=more&&joins(piece,after)?corner(i,after[0]):point(i,t1);
    if(paths.length&&more&&k&&joins(before,piece)) paths.at(-1).push(end);
    else paths.push([start,end]);
  });
  if(paths.length>1&&joins(pieces.at(-1),pieces[0])) paths[0]=[...paths.pop(),...paths[0].slice(1)];       // it goes on around the first corner
  return paths.filter(p=>railLength(p)>=RAIL.short).map(p=>p.map(q=>q.map(tenth)));
}
const railStands=()=>[...wfWalls().map(w=>w.ring),...allDoors().map(o=>{const g=doorGeometry(o);return wfRing(g.pose,g.hole);}),
  ...floorColumns().map(([x,y,w,h])=>wfRing(null,[x-w/2,y-h/2,x+w/2,y+h/2])),...gableSides()];
// Every railing of this floor as the build makes them: those of the balconies first, then the ones drawn by hand.
function railingRuns(){
  if(!plan.rooms.some(railingOf)&&!plan.railings?.length){railSeen=null;return [];}
  const key=JSON.stringify([floor,plan.outline,plan.rooms,plan.walls,plan.doors,plan.windows,plan.railings,plan.columns,...(floor&&all.outside?.roof?.floor===floor?[all.outside.roof,models[floor-1].outline,models[floor-1].ceil]:[])]);
  if(railSeen?.key===key) return railSeen.runs;
  const kinds=new Map(), runs=[], own=new Map();
  plan.rooms.forEach((room,i)=>{const r=railingOf(room);if(r) (kinds.get(String(r))||kinds.set(String(r),{r,rooms:[]}).get(String(r))).rooms.push(i);});
  const stands=kinds.size?railStands():[], sides=rooms=>railOpenSides(plan.outline||M.outline,rooms.flatMap(i=>roomRings(plan.rooms[i]).flatMap(ring=>ring.map((p,k)=>[p,ring[(k+1)%ring.length]]))),stands);
  for(const {r:[type,height],rooms} of [...kinds.values()].sort((p,q)=>p.r[0]<q.r[0]?-1:p.r[0]>q.r[0]?1:p.r[1]-q.r[1])){
    for(const path of sides(rooms)) runs.push({type,height,path});     // together, so that the railing of two balconies side by side is one
    for(const i of rooms) own.set(i,sides([i]));
  }
  (plan.railings||[]).forEach((o,i)=>runs.push({type:o.type||'glass',height:o.height??RAIL.height,path:railPath(o).map(p=>p.map(Number)),i}));
  railSeen={key,runs,own};
  return runs;
}
const railingData=()=>railingRuns().map(({type,height,path})=>({type,height,path}));        // as web.py gives them
// The railings along the open sides of one balcony: none when walls stand all around it.
const balconyRails=i=>(railingRuns(),railSeen?.own.get(i)||[]).map(path=>({path}));
const railInside=path=>{const ring=plan.outline||M.outline;return railSteps(path,50).every(p=>insideRing(ring,p)||edgeDistance(ring,p)<=1);};
// What stands in the way of a walk: each straight piece as wide as it is drawn.
const railObstacles=()=>railingRuns().flatMap(({type,path})=>path.slice(1).map((q,i)=>{
  const p=path[i], half=gapTo(p,q)/2, w=RAIL.width[type]/2;
  return posedBox([(p[0]+q[0])/2,(p[1]+q[1])/2,heading(p,q)],[-half,-w,half,w]);
}));
// On the plan: two lines as wide as the railing is, with glass or a low wall between them.
function railingInk(){
  return '<g fill="none" pointer-events="none" stroke-linejoin="miter">'+railingRuns().map(({type,path})=>{
    const d='M'+path.map(p=>p.join(' ')).join('L'), w=RAIL.width[type], low=type.startsWith('parapet'), glass=type==='glass'||type==='parapet_glass';
    return `<path d="${d}" stroke="${low?'#a39d94':'#1d1b19'}" stroke-width="${w}"/>`+(type==='parapet'?'':`<path d="${d}" stroke="${glass?'#a6e1f8':'white'}" stroke-width="${low?18:w-16}"/>`);
  }).join('')+'</g>';
}

// ---------- the layer: balconies are rooms with a railing of their own, and a railing can be drawn anywhere on the floor
const railingName=o=>RAIL.types[o.type||'glass']||title(String(o.type));
const railingEntries=()=>[
  ...plan.rooms.flatMap((obj,i)=>balconyOf(obj)?[{id:'deck-'+i,i,obj,deck:true,name:obj.name+' · '+(railingOf(obj)?RAIL.types[railingOf(obj)[0]]:'No railing')+(obj.ceiling==='sky'?' · Open to the sky':'')}]:[]),
  ...(plan.railings||[]).map((obj,i)=>({id:'rail-'+i,i,obj,rail:true,name:'Railing '+(i+1)+' · '+railingName(obj)+' · '+Math.round(railLength(railPath(obj)))+' mm'}))];
const railingHint='A railing stays inside the building, with its points apart · The railing of a balcony follows its room';
const railingValues=o=>o.rail?{path:railPath(o.obj)}:{balcony:o.obj.balcony,height:o.obj.railing_height};
function shiftRailing(o,handle,dx,dy){
  if(!o.rail) return false;                                // the railing of a balcony follows its room
  const path=railPath(o.obj).map((p,i)=>handle==null||Number(handle)===i?[tenth(p[0]+dx),tenth(p[1]+dy)]:p);
  if(path.slice(1).some((q,i)=>gapTo(path[i],q)<50)||!railInside(path)) return false;
  plan.railings[o.i]=o.obj.line?{...o.obj,line:path.flat()}:{...o.obj,path};
  return true;
}
function syncRailing(o){
  if(o.deck){
    const found=balconyRails(o.i), long=found.reduce((n,q)=>n+railLength(q.path),0);
    $('selection').textContent=!railingOf(o.obj)?'A balcony without a railing':found.length?Math.round(long)+' mm of railing along its open sides':
      'None of its sides is open at the edge of the building · Draw a railing along it';
    return;
  }
  const path=railPath(o.obj);
  $('selection').textContent=Math.round(railLength(path))+' mm'+(path.length>2?' in '+(path.length-1)+' straight pieces':'');
  (o.obj.line||[]).forEach((n,i)=>{if($('rl'+i)) $('rl'+i).value=n;});
}
function railingFields(o){
  const number=(name,id,v)=>'<label>'+name+'<input id="'+id+'" type="number" data-mm step="any" value="'+v+'"></label>';
  const pick=(id,list,now)=>'<select id="'+id+'">'+list.map(([v,text])=>'<option value="'+escapeText(v)+'"'+(v===now?' selected':'')+'>'+escapeText(text)+'</option>').join('')+'</select>';
  const refuse=said=>{fields();$('hint').textContent=said;}, kinds=Object.entries(RAIL.types);
  const height=()=>{const v=$('rlHeight').valueAsNumber;return v>=RAIL.lowest&&v<=RAIL.highest?v:null;}, limits='A railing is from '+RAIL.lowest+' to '+RAIL.highest+' mm high';
  if(o.deck){
    const own=()=>plan.rooms[o.i], name=o.obj.name, update=(next,said)=>{edit(()=>{plan.rooms[o.i]=next;});$('hint').textContent=said;};
    $('fields').innerHTML='<label>Railing'+pick('rlType',[...kinds,['none','No railing']],balconyOf(o.obj))+'</label>'+
      (railingOf(o.obj)?number('Height of the railing','rlHeight',o.obj.railing_height??RAIL.height):'')+
      '<label class="magnet"><input type="checkbox" id="rlSky"'+(o.obj.ceiling==='sky'?' checked':'')+'>Open to the sky</label>'+
      '<button id="remove">Not a balcony</button>';
    syncRailing(o);
    $('rlType').onchange=()=>{
      const kind=$('rlType').value, {railing_height,...rest}=own();
      if(kind!=='none') railLast={type:kind};
      update({...(kind==='none'?rest:own()),balcony:kind},kind==='none'?name+' has no railing':name+' has a '+RAIL.words[kind]);
    };
    if($('rlHeight')) $('rlHeight').onchange=()=>{
      const v=height(), {railing_height,...rest}=own();
      if(v===null) return refuse(limits);
      update(v===RAIL.height?rest:{...rest,railing_height:v},'The railing of '+name+' is '+v+' mm high');
    };
    $('rlSky').onchange=()=>{
      const before=snapshot(), error=setCeiling(o.i,$('rlSky').checked?'sky':undefined);
      if(!error) remember(before);
      refresh();
      $('hint').textContent=error||name+($('rlSky')?.checked?' is open to the sky':' has the ceiling of the floor');
    };
    $('remove').onclick=()=>{
      const {balcony,railing_height,...rest}=own(), {ceiling,...indoors}=rest;
      edit(()=>{plan.rooms[o.i]=ceiling==='sky'?indoors:rest;selected='';});
      $('hint').textContent=name+' is a room indoors again';
    };
    return;
  }
  const f=o.obj, own=()=>plan.railings[o.i], mark=o.name.split(' · ')[0], update=(next,said)=>{edit(()=>{plan.railings[o.i]=next;});$('hint').textContent=said||mark+' updated';};
  $('fields').innerHTML='<label>Railing'+pick('rlType',kinds,f.type||'glass')+'</label>'+number('Height','rlHeight',f.height??RAIL.height)+
    (f.line?'<div class="serviceGrid">'+f.line.map((n,i)=>number(['X','Y','End X','End Y'][i],'rl'+i,n)).join('')+'</div>':'<p>Drag its points on the plan.</p>')+
    '<button id="remove">Delete railing</button>';
  syncRailing(o);
  $('rlType').onchange=()=>{railLast={type:$('rlType').value};update({...own(),type:$('rlType').value},mark+' is a '+RAIL.words[$('rlType').value]);};
  $('rlHeight').onchange=()=>{
    const v=height(), {height:had,...rest}=own();
    if(v===null) return refuse(limits);
    update(v===RAIL.height?rest:{...rest,height:v},mark+' is '+v+' mm high');
  };
  (f.line||[]).forEach((n,i)=>$('rl'+i).onchange=()=>{
    const line=own().line.slice();line[i]=$('rl'+i).valueAsNumber;
    if(!line.every(Number.isFinite)||gapTo(line.slice(0,2),line.slice(2))<50) return refuse('Use numbers, and two ends that are apart');
    if(!railInside([line.slice(0,2),line.slice(2)])) return refuse('Keep the railing inside the building');
    update({...own(),line});
  });
  $('remove').onclick=()=>{edit(()=>{plan.railings.splice(o.i,1);selected='';});$('hint').textContent=mark+' is deleted';};
}
function railStatus(){
  const runs=railingRuns(), decks=plan.rooms.filter(balconyOf).length, drawn=plan.railings?.length||0, long=runs.reduce((n,q)=>n+railLength(q.path),0);
  $('rlCount').textContent=decks||drawn?[decks&&decks+(decks>1?' balconies':' balcony'),drawn&&drawn+(drawn>1?' railings':' railing')+' drawn',(long/1000).toFixed(1)+' m of railing'].filter(Boolean).join(' · '):'No balconies or railings on this floor';
  $('rlStop').hidden=!railTool;
  for(const k of ['deck','draw']) $('rl-'+k).setAttribute('aria-pressed',String(railTool?.type===k));
  $('rlPrompt').textContent=railTool?.type==='deck'?'Tap inside a room · Its open sides at the edge of the building get a railing':railTool?.from?'Tap the other end of the railing':
    railTool?'Tap where the railing starts':'Make a room a balcony, or draw a railing where you need one.';
}
// A point that is tapped close to the edge of the building goes where the railing of a balcony would stand.
function railSettle(at){
  const ring=plan.outline||M.outline, n=ring.length, turn=ring.reduce((s,p,i)=>{const q=ring[(i+1)%n];return s+p[0]*q[1]-q[0]*p[1];},0)>0?1:-1;
  let [x,y]=at;
  ring.forEach((a,i)=>{
    const b=ring[(i+1)%n], L=gapTo(a,b);
    if(L<1) return;
    const u=[(b[0]-a[0])/L,(b[1]-a[1])/L], inn=[-u[1]*turn,u[0]*turn], off=(x-a[0])*inn[0]+(y-a[1])*inn[1], t=(x-a[0])*u[0]+(y-a[1])*u[1];
    if(t>=-1&&t<=L+1&&off<RAIL.inset&&off>-RAIL.near){x+=inn[0]*(RAIL.inset-off);y+=inn[1]*(RAIL.inset-off);}
  });
  return [tenth(x),tenth(y)];
}
function railPick(e){
  const p=point(e), step=+$('snap').value||50;
  if(railTool.type==='deck'){
    const i=plan.rooms.findIndex(r=>inRoom(r,[p.x,p.y]));
    if(i<0){$('rlPrompt').textContent='Tap inside a room.';return;}
    railTool=null;
    if(balconyOf(plan.rooms[i])){selected='deck-'+i;refresh();}
    else edit(()=>{plan.rooms[i]={...plan.rooms[i],balcony:railLast.type||'glass'};selected='deck-'+i;});
    $('hint').textContent=balconyRails(i).length?plan.rooms[i].name+' is a balcony · Choose its railing in the panel':plan.rooms[i].name+' is a balcony, but none of its sides is open at the edge of the building · Draw a railing along it';
    return;
  }
  const at=railSettle([Math.round(p.x/step)*step,Math.round(p.y/step)*step]);
  if(!railInside([at,at])){$('rlPrompt').textContent='Tap inside the building.';return;}
  if(!railTool.from){railTool.from=at;railStatus();draw();return;}
  let [x,y]=railTool.from, [b,d]=at;
  if(Math.abs(b-x)<Math.abs(d-y)*.08) b=x;                 // nearly straight is straight
  else if(Math.abs(d-y)<Math.abs(b-x)*.08) d=y;
  if(gapTo([x,y],[b,d])<RAIL.short){$('rlPrompt').textContent='Tap the other end further away.';return;}
  if(!railInside([[x,y],[b,d]])){$('rlPrompt').textContent='Keep the railing inside the building.';return;}
  railTool=null;
  edit(()=>{const list=plan.railings??=[];selected='rail-'+list.length;list.push({line:[x,y,b,d],...railLast});});
  $('hint').textContent='Drag its ends, or choose another railing in the panel';
}
function railingOverlay(px){
  const text=(x,y,s,color)=>`<text x="${x}" y="${y}" fill="${color}" font-family="sans-serif" font-size="${11*px}" font-weight="bold" text-anchor="middle" dominant-baseline="central" stroke="white" stroke-width="${3*px}" paint-order="stroke" pointer-events="none">${escapeText(s)}</text>`;
  const art=[];
  plan.rooms.forEach((room,i)=>{
    if(!balconyOf(room)) return;
    const id='deck-'+i, active=id===selected, color=active?'#96532c':'#6b635a', [u,v]=roomCentre(room);
    art.push([active,`<g data-id="${id}"><title>${escapeText(room.name)}</title>`+roomRings(room).map(r=>`<polygon points="${r.join(' ')}" fill="${color}" fill-opacity="${active?.2:.09}" stroke="${color}" stroke-width="${px*(active?2.5:1.2)}"/>`).join('')+'</g>'+
      text(u,v+span*.024,railingOf(room)?RAIL.types[railingOf(room)[0]]:'No railing',color)+
      balconyRails(i).map(q=>`<path d="M${q.path.map(p=>p.join(' ')).join('L')}" fill="none" stroke="${color}" stroke-width="${(active?4:2)*px}" pointer-events="none"/>`).join('')]);
  });
  (plan.railings||[]).forEach((o,i)=>{
    const id='rail-'+i, active=id===selected, path=railPath(o), d='M'+path.map(p=>p.join(' ')).join('L'), color=active?'#96532c':'#1d1b19';
    art.push([active,`<g data-id="${id}" fill="none"><title>${escapeText(railingEntries().find(q=>q.id===id).name)}</title><path d="${d}" stroke="transparent" stroke-width="${18*px}"/><path d="${d}" stroke="${color}" stroke-width="${(active?4:2.5)*px}"/>`+
      (active?path.map(([x,y],k)=>`<circle data-handle="${k}" cx="${x}" cy="${y}" r="${7*px}" fill="white" stroke="#96532c" stroke-width="${2*px}" style="cursor:move"/>`).join(''):'')+'</g>']);
  });
  return art.sort((p,q)=>p[0]-q[0]).map(p=>p[1]).join('')+(railTool?.from?`<circle cx="${railTool.from[0]}" cy="${railTool.from[1]}" r="${6*px}" fill="#d44d11" pointer-events="none"/>`:'');
}
function setupRailings(){
  for(const k of ['deck','draw']) $('rl-'+k).onclick=()=>{railTool=railTool?.type===k?null:{type:k};selected='';refresh();};
  $('rlStop').onclick=()=>{railTool=null;refresh();};
}
