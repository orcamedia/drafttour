// A round corner of the building. The outline gets the points of a part of a circle, the two outer walls end where it begins,
// a curved wall joins them, and the rooms there follow it. The other way round it gives the square corner back.
const wayFrom=(a,b)=>{const l=gapTo(a,b)||1;return [(b[0]-a[0])/l,(b[1]-a[1])/l];};
const linesMeet=(p,u,q,v)=>{const k=u[0]*v[1]-u[1]*v[0];if(Math.abs(k)<1e-6) return null;const s=((q[0]-p[0])*v[1]-(q[1]-p[1])*v[0])/k;return [p[0]+u[0]*s,p[1]+u[1]*s];};
// What lies around the corner p between a and b: the way along both edges, and how thick the wall on each is.
function cornerFrame(level,p,a,b){
  const u=wayFrom(p,a), v=wayFrom(p,b), angle=Math.acos(Math.max(-1,Math.min(1,dot(u,v)))), l=Math.hypot(u[0]+v[0],u[1]+v[1])||1, mid=[(u[0]+v[0])/l,(u[1]+v[1])/l], convex=insideRing(level.outline,[p[0]+mid[0]*2,p[1]+mid[1]*2]);
  const sides=[[u,v],[v,u]].map(([way,other])=>{
    const n=[-way[1],way[0]], s=(dot(n,other)>0?1:-1)*(convex?1:-1), inward=n.map(q=>q*s), from=q=>[q[0]-p[0],q[1]-p[1]], walls=[];
    level.walls.forEach((w,j)=>{
      const axis=wallAxis(w);if(axis.path.length!==2||axis.bow) return;
      const t=axis.thickness||100, at=axis.path.map(q=>dot(way,from(q)));
      if(axis.path.every(q=>Math.abs(dot(inward,from(q))-t/2)<=20)&&Math.max(...at)>1) walls.push({j,axis,t,at});
    });
    const near=walls.filter(q=>Math.min(...q.at)<400);
    return {way,inward,walls,thick:Math.max(0,...near.map(q=>q.t))};
  });
  return {p,u,v,angle,mid,convex,sides,inner:linesMeet(p.map((q,k)=>q+sides[0].inward[k]*sides[0].thick),u,p.map((q,k)=>q+sides[1].inward[k]*sides[1].thick),v)};
}
// n + 1 points around c, from the foot of c on one line to its foot on the other
function arcRound(c,from,to,n){
  const a=Math.atan2(from[1]-c[1],from[0]-c[0]);let turn=Math.atan2(to[1]-c[1],to[0]-c[0])-a;turn-=2*Math.PI*Math.round(turn/2/Math.PI);
  const r=gapTo(c,from), s=gapTo(c,to);
  return Array.from({length:n+1},(_,i)=>{const t=i/n, q=a+turn*t, l=r+(s-r)*t;return (i?i===n?to:[c[0]+l*Math.cos(q),c[1]+l*Math.sin(q)]:from).map(tenth);});
}
function endWallsAt(next,frame,at){                                  // the walls along both edges go as far as at, from the corner
  for(const {way,walls} of frame.sides) for(const q of walls){
    if(Math.min(...q.at)>400) continue;
    const m=q.at[0]<q.at[1]?0:1, path=q.axis.path.map(p=>p.slice()), far=q.at[1-m];
    if(far-at<Math.max(100,q.t)) throw Error('Wall '+(q.j+1)+' is too short for this. Use a smaller radius');
    path[m]=path[m].map((v,k)=>tenth(v+way[k]*(at-q.at[m])));next.walls[q.j]=wallBox({...q.axis,path});
  }
}
function roundCorner(level,i,radius,follow){
  const ring=level.outline, n=ring.length, p=ring[i], a=ring[(i+n-1)%n], b=ring[(i+1)%n], frame=cornerFrame(level,p,a,b), {angle,mid,convex,sides,inner}=frame;
  if(angle>Math.PI-.2||angle<.3) throw Error('This corner is too flat or too sharp to round');
  const half=(Math.PI-angle)/2, reach=radius*Math.tan(half), room=Math.min(gapTo(p,a),gapTo(p,b)), thick=follow?Math.max(...sides.map(q=>q.thick)):0, both=follow&&sides.every(q=>q.thick>0);
  if(reach>room+.5) throw Error('Use a radius of '+Math.floor(room/Math.tan(half)/10)*10+' mm or less here');
  if(both&&convex&&radius<thick*1.6) throw Error('Use a radius of '+Math.ceil(thick*1.6/10)*10+' mm or more: the wall is '+Math.round(thick)+' mm thick');
  const c=p.map((v,k)=>v+mid[k]*radius/Math.sin(angle/2)), steps=Math.max(4,2*Math.ceil(half/CURVE_STEP)), foot=(q,by)=>q.way.map((v,k)=>p[k]+v*reach+q.inward[k]*by), next=cloneFloor(level);
  next.outline.splice(i,1,...arcRound(c,foot(sides[0],0),foot(sides[1],0),steps));
  if(gapTo(next.outline.at(-1),next.outline[0])<1) next.outline.pop();
  next.outline=next.outline.filter((q,k,all)=>gapTo(q,all[(k+1)%all.length])>=1);
  if(!follow) return next;
  for(const key of ['doors','windows']) for(const [j,o] of (level[key]||[]).entries()){       // they go in straight walls
    const at=flat(o,level.walls), ends=at?boxRing(at):[o.line.slice(0,2),o.line.slice(2)];
    if(sides.some(q=>ends.every(e=>{const d=dot(q.inward,[e[0]-p[0],e[1]-p[1]]);return d>-60&&d<q.thick+60;})&&ends.some(e=>dot(q.way,[e[0]-p[0],e[1]-p[1]])<reach-1))) throw Error(types[key]+' '+(j+1)+' is in the way. Use a smaller radius, or move it');
  }
  endWallsAt(next,frame,reach);
  if(both){
    const path=sides.map(q=>foot(q,thick/2).map(tenth)), r=radius+(convex?-1:1)*thick/2, wall={path,thickness:thick,bow:tenth(r*(1-Math.cos(half)))}, top=c.map((v,k)=>v-mid[k]*r);
    if(gapTo(curveMiddle(wall),top)>gapTo(curveMiddle({...wall,bow:-wall.bow}),top)) wall.bow=-wall.bow;
    next.walls.push(wall);
  }
  next.walls.forEach((w,j)=>{if(level.walls[j]&&wallAxis(w).path.some(q=>!insideRing(next.outline,q)&&edgeDistance(next.outline,q)>1)) throw Error('Wall '+(j+1)+' goes past the round corner. Shorten it first');});
  level.rooms.forEach((r,j)=>{
    const shape=r.shape||ringAround(r.rects), at=(shape||r.rects.flatMap(boxRing)).findIndex(q=>gapTo(q,inner)<=60);
    if(at<0) return;
    if(!shape) throw Error('Join the parts of '+r.name+' first');
    const m=shape.length, corner=shape[at], before=shape[(at+m-1)%m], after=shape[(at+1)%m], first=dot(wayFrom(corner,before),sides[0].way)>.99?0:1, ends=[sides[first],sides[1-first]];
    if([before,after].some((q,k)=>dot(wayFrom(corner,q),ends[k].way)<.99)) return;
    const [from,to]=ends.map(q=>linesMeet(corner,q.way,c,q.inward));
    if([before,after].some((q,k)=>gapTo(corner,q)<gapTo(corner,[from,to][k])-1)) throw Error(r.name+' is too small for this. Use a smaller radius');
    const {rects,...rest}=r, made=shape.toSpliced(at,1,...arcRound(c,from,to,steps)).filter((q,k,all)=>gapTo(q,all[(k+1)%all.length])>=1);
    next.rooms[j]=shapedRoom({...rest,shape},made);
  });
  return keepSound(level,next);
}
// The round corner that point i of the outline is part of: its points, its centre and where its two edges meet. Nothing when there is none.
function roundAt(ring,i){
  const n=ring.length, turn=k=>{const [a,b]=[wayFrom(ring[(k+n-1)%n],ring[k%n]),wayFrom(ring[k%n],ring[(k+1)%n])];return Math.atan2(a[0]*b[1]-a[1]*b[0],dot(a,b))*180/Math.PI;};
  const smooth=k=>{const t=Math.abs(turn((k+n)%n));return t>.5&&t<13;}, sign=Math.sign(turn(i));
  if(!smooth(i)) return null;
  let lo=i, hi=i;
  while(hi-lo<n-2&&smooth(lo-1)&&Math.sign(turn((lo-1+n)%n))===sign) lo--;
  while(hi-lo<n-2&&smooth(hi+1)&&Math.sign(turn((hi+1)%n))===sign) hi++;
  if(hi-lo<3||hi-lo>=n-2) return null;
  const at=k=>ring[(k+2*n)%n], a=at(lo-1), s=at(lo), e=at(hi), b=at(hi+1), u=wayFrom(a,s), v=wayFrom(b,e), p=linesMeet(s,u,e,v), c=linesMeet(s,[-u[1],u[0]],e,[-v[1],v[0]]);
  return p&&c&&dot(u,wayFrom(s,p))>0&&dot(v,wayFrom(e,p))>0?{lo:(lo+n)%n,count:hi-lo+1,a,b,s,e,p:p.map(tenth),c,r:gapTo(c,s)}:null;
}
function squareCorner(level,round,follow){
  const ring=level.outline, n=ring.length, {lo,count,p,a,b,c,r,s,e}=round, next=cloneFloor(level);
  next.outline=[p,...Array.from({length:n-count},(_,k)=>ring[(lo+count+k)%n].slice())];
  if(!follow) return next;
  const plain={...level,outline:next.outline}, frame=cornerFrame(plain,p,a,b), thick=Math.max(...frame.sides.map(q=>q.thick)), reach=gapTo(p,s), gone=level.walls.findIndex(w=>isCurve(w)&&Math.abs(gapTo(curveOf(w).c,c))<30&&w.path.every(q=>Math.min(gapTo(q,s),gapTo(q,e))<(w.thickness||100)));
  const t=gone<0?thick:level.walls[gone].thickness||100;
  for(const {way,walls} of frame.sides) for(const q of walls){
    const m=q.at[0]<q.at[1]?0:1;if(Math.abs(q.at[m]-reach)>30) continue;
    const path=q.axis.path.map(v=>v.slice()), to=frame.convex?0:-t;
    path[m]=path[m].map((v,k)=>tenth(v+way[k]*(to-q.at[m])));next.walls[q.j]=wallBox({...q.axis,path});
  }
  if(gone>=0) next.walls.splice(gone,1);
  level.rooms.forEach((room,j)=>{
    if(!room.shape) return;
    const shape=room.shape, m=shape.length, on=shape.map(q=>{const l=gapTo(q,c);return Math.abs(l-r)<=t+20&&dot(wayFrom(c,q),wayFrom(c,p))>=Math.min(dot(wayFrom(c,s),wayFrom(c,p)),dot(wayFrom(c,e),wayFrom(c,p)))-.02;}), first=on.findIndex((v,k)=>v&&!on[(k+m-1)%m]), size=on.filter(Boolean).length;
    if(first<0||size<4||!Array.from({length:size},(_,k)=>on[(first+k)%m]).every(Boolean)) return;
    const at=k=>shape[(first+k+m)%m], corner=linesMeet(at(0),wayFrom(at(-1),at(0)),at(size-1),wayFrom(at(size),at(size-1)));
    if(corner) next.rooms[j]=shapedRoom(room,[corner.map(tenth),...Array.from({length:m-size},(_,k)=>at(size+k).slice())]);
  });
  return keepSound({...level,walls:next.walls.length===level.walls.length?level.walls:level.walls.filter((_,k)=>k!==gone)},next);
}
function roundFields(o){
  const now=roundAt(plan.outline,o.i);
  return `<div class="row"><label>${now?'Radius of the round corner (mm)':'Round it with a radius (mm)'}<input id="o-radius" type="number" data-mm step="100" min="100" value="${now?Math.round(now.r):1000}"></label></div><div class="row"><button id="o-round">${now?'Change radius':'Round corner'}</button>${now?'<button id="o-square">Make it square</button>':''}</div>`;
}
function wireRound(){
  if(!$('o-round')) return;
  const run=make=>()=>{let at=-1;editOutline(()=>{const {i}=current(), now=roundAt(plan.outline,i), ok=useOutline(()=>{const next=make(now,i);at=next.at;return next.level;});if(ok) selected='corner-'+at;return ok;});};
  $('o-round').onclick=()=>{
    const radius=$('o-radius').valueAsNumber;
    if(!(radius>=100&&radius<=50000)){$('hint').textContent='Use a radius from 100 to 50000 mm';return;}
    run((now,i)=>{const level=now?squareCorner(plan,now,followWalls()):plan, at=now?0:i, made=roundCorner(level,at,radius,followWalls());return {level:made,at:Math.min(at+2,made.outline.length-1)};})();
  };
  if($('o-square')) $('o-square').onclick=run(now=>({level:squareCorner(plan,now,followWalls()),at:0}));
}
