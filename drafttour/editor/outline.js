// The outer footprint. Moving an edge takes along what stands on it: outer walls and their openings, the ends of
// the walls that meet it, room boundaries, furniture against it and dimensions.
let outlineError='';
const outlineParts=()=>[...plan.outline.map((p,i,ring)=>{
  const q=ring[(i+1)%ring.length];
  return {id:'edge-'+i,i,edge:[p,q],name:'Edge '+(i+1)+' · '+Math.round(gapTo(p,q))+' mm'};
}),...plan.outline.map((p,i)=>({id:'corner-'+i,i,corner:p,name:'Corner '+(i+1)}))];
const isLevel=([p,q])=>p[0]===q[0]||p[1]===q[1];

function simpleRing(ring){
  const n=ring.length, side=([a,b],[c,d],[e,f])=>Math.sign((c-a)*(f-b)-(d-b)*(e-a));
  if(n<3) return false;
  const span=(p,a,b)=>{const {l,along}=beside(p,a,b),t=Math.max(0,Math.min(1,along/l));return Math.hypot(...p.map((v,k)=>v-a[k]-(b[k]-a[k])*t));};
  for(let i=0;i<n;i++){
    const a=ring[i],b=ring[(i+1)%n];
    if(gapTo(a,b)<1||span(ring[(i+2)%n],a,b)<1||span(a,b,ring[(i+2)%n])<1) return false;
    for(let j=i+2;j<n;j++){
      if((j+1)%n===i) continue;
      const c=ring[j],d=ring[(j+1)%n];
      if(side(a,b,c)!==side(a,b,d)&&side(c,d,a)!==side(c,d,b)||Math.min(span(a,c,d),span(b,c,d),span(c,a,b),span(d,a,b))<1) return false;
    }
  }
  return true;
}
const ringArea=ring=>Math.abs(ring.reduce((n,[a,b],i)=>{const [c,d]=ring[(i+1)%ring.length];return n+a*d-c*b;},0))/2e6;

// Straight edge i: the axis across it, its position, the way out, the part it covers and the walls that stand on it.
function edgeBand(level,i){
  const ring=level.outline, p=ring[i], q=ring[(i+1)%ring.length], k=p[0]===q[0]?0:1, c=p[k], lo=Math.min(p[1-k],q[1-k]), hi=Math.max(p[1-k],q[1-k]);
  const probe=[0,0];probe[k]=c+1;probe[1-k]=(lo+hi)/2;
  const out=insideRing(ring,probe)?-1:1;
  const on=w=>Array.isArray(w)&&vertical(w)===(k===0)&&Math.abs((out>0?w[k+2]:w[k])-c)<=20&&w[3-k]>lo+1&&w[1-k]<hi-1;
  const thick=Math.max(0,...level.walls.filter(on).map(w=>w[k+2]-w[k]));
  return {k,c,lo,hi,out,on,thick,inner:c-out*thick};
}
// Where points beside the outline go when its edges turn: they keep their distance to the edge, and to the next edge near a corner.
function bendWith(level,outline,turning){
  const ring=level.outline, n=ring.length;
  const frames=ring.map((a,i)=>{
    const b=ring[(i+1)%n], long=gapTo(a,b)||1, along=[(b[0]-a[0])/long,(b[1]-a[1])/long], normal=[-along[1],along[0]];
    const inward=insideRing(ring,[0,1].map(k=>(a[k]+b[k])/2+normal[k]))?1:-1;
    const depth=p=>inward*dot(normal,[p[0]-a[0],p[1]-a[1]]), at=p=>dot(along,[p[0]-a[0],p[1]-a[1]]);
    const thick=isLevel([a,b])?edgeBand(level,i).thick:Math.max(0,...level.walls.filter(w=>w.path&&pieces(w).some(([p,q])=>[p,q].every(v=>depth(v)>-20&&depth(v)<(w.thickness||100)&&at(v)>-400&&at(v)<long+400))).map(w=>w.thickness||100));
    const c=outline[i], d=outline[(i+1)%n], size=gapTo(c,d)||1, dir=[(d[0]-c[0])/size,(d[1]-c[1])/size], away=[-dir[1]*inward,dir[0]*inward];
    return {i,long,along,a,depth,at,thick,c,d,dir,away,size};
  });
  const holds=(f,p)=>f.depth(p)>-60&&f.depth(p)<f.thick+60&&f.at(p)>-400&&f.at(p)<f.long+400;
  return p=>{
    const on=frames.filter(f=>holds(f,p)), turned=on.filter(f=>turning.includes(f.i));
    if(!turned.length) return null;
    const f=turned[0], base=f.c.map((v,k)=>v+f.away[k]*f.depth(p)), g=on.find(g=>g!==f&&Math.abs(dot(g.away,f.dir))>.2);
    // along the edge a point stays where it is, so that a wall across it still meets it
    const level=dot(f.dir,f.along);
    let t=level>.5?(f.at(p)-dot(f.along,[base[0]-f.a[0],base[1]-f.a[1]]))/level:f.at(p)/f.long*f.size;
    if(g) t=(g.depth(p)-dot(g.away,[base[0]-g.c[0],base[1]-g.c[1]]))/dot(g.away,f.dir);
    return base.map((v,k)=>tenth(v+f.dir[k]*t));
  };
}
// The edge around rectangles that touch each other, as one ring, or null when that needs more than one.
function ringAround(rects){
  const [xs,ys]=[0,1].map(k=>[...new Set(rects.flatMap(q=>[q[k],q[k+2]]))].sort((a,b)=>a-b)), from=new Map();
  const filled=(i,j)=>i>=0&&j>=0&&i<xs.length-1&&j<ys.length-1&&rects.some(q=>inBox(q,[(xs[i]+xs[i+1])/2,(ys[j]+ys[j+1])/2]));
  const add=(a,b)=>from.set(a.join(),[...(from.get(a.join())||[]),b]);
  for(let i=0;i<xs.length-1;i++) for(let j=0;j<ys.length-1;j++) if(filled(i,j)){
    const [x,y,b,d]=[xs[i],ys[j],xs[i+1],ys[j+1]];
    if(!filled(i,j-1)) add([x,y],[b,y]);
    if(!filled(i+1,j)) add([b,y],[b,d]);
    if(!filled(i,j+1)) add([b,d],[x,d]);
    if(!filled(i-1,j)) add([x,d],[x,y]);
  }
  if([...from.values()].some(v=>v.length>1)) return null;
  const start=[...from.keys()][0].split(',').map(Number), ring=[start];
  for(let p=from.get(start.join())[0];p.join()!==start.join();p=from.get(p.join())[0]) ring.push(p);
  return ring.length===from.size?tidyOutline(ring,ring.map((_,i)=>i)):null;
}
// Does an opening still sit in a wall from end to end?
function hosted(o,walls){
  const at=flat(o,walls), v=at&&vertical(at), ends=at?(v?[[(at[0]+at[2])/2,at[1]+2],[(at[0]+at[2])/2,at[3]-2]]:[[at[0]+2,(at[1]+at[3])/2],[at[2]-2,(at[1]+at[3])/2]]):[o.line.slice(0,2),o.line.slice(2)];
  return ends.every(p=>walls.some(w=>w.path?pieces(w).some(([a,b])=>{const q=beside(p,a,b);return q.off<=(w.thickness||100)/2+1&&q.along>-3&&q.along<q.l+3;}):inBox([w[0]-1,w[1]-1,w[2]+1,w[3]+1],p)));
}
function keepSound(level,next){ // what was right before has to be right after
  for(const key of ['doors','windows']) for(const [i,o] of (level[key]||[]).entries())
    if(hosted(o,level.walls)&&!hosted(next[key][i],next.walls)) throw Error(types[key]+' '+(i+1)+' would no longer fit in its wall');
  const was=outsideOf(level);
  const lost=outsideOf(next).find(name=>!was.includes(name));
  if(lost) throw Error(lost+' would lie outside. Make it smaller first');
  return next;
}
function outsideOf(level){
  return level.rooms.filter(r=>combineRings(roomRings(r),[level.outline]).some(([q])=>ringArea(q)>.005)).map(r=>r.name);
}
function changePath(next,original,i,map){ // returns an opening that no longer fits
  const before=original.walls[i], path=before.path.map(map);
  if(path.every((p,j)=>!gapTo(p,before.path[j]))) return '';
  const wall={...before,path};
  if(pieces(wall).some(([p,q])=>gapTo(p,q)<100)) return 'A wall';
  const lost=carryOpenings(before,wall,original,next);
  next.walls[i]=wall;
  return lost;
}
function moveDims(level,map,far){ // map moves a point. far moves the line of a dimension that lies outside the edge
  level.dimensions=level.dimensions?.map(o=>{
    if(o.between){
      const between=[map(o.between.slice(0,2)),map(o.between.slice(2))].flat();
      return {...o,between,mm:between.every((v,i)=>v===o.between[i])?o.mm:Math.round(Math.hypot(between[2]-between[0],between[3]-between[1]))};
    }
    const down=!!o.down, key=dimAxis(o), side=down?1:0, out={...o,...far(o,down)};
    const pair=o[key].map(v=>{const p=[o.line,o.line];p[side]=v;return map(p,side)[side];});
    if(pair.some((v,i)=>v!==o[key][i])&&lengthOf(pair)) Object.assign(out,{[key]:pair,mm:lengthOf(pair)});
    return out;
  });
}
// The finish on a stretch of wall goes with it. One that would turn around, or be left too short to see, stays where it was.
function carryFinishes(next,level,point){
  next.wall_finishes?.forEach((f,i)=>{
    const was=level.wall_finishes[i].line;
    if(!was) return;
    const [a,b,p,q]=[was.slice(0,2),was.slice(2),point(was.slice(0,2)),point(was.slice(2))];
    if(gapTo(p,q)>=10&&dot([q[0]-p[0],q[1]-p[1]],[b[0]-a[0],b[1]-a[1]])>0) f.line=[...p,...q];
  });
}
// A copy of the floor with straight edge i moved by so many mm, plus or minus along the axis across it. Throws when that cannot be.
function moveStraightEdge(level,i,by,follow,check=true){
  const next=cloneFloor(level), n=next.outline.length, {k,c,lo,hi,out,thick,inner}=edgeBand(level,i);
  for(const j of [i,(i+1)%n]) next.outline[j][k]+=by;
  if(!follow||!by) return next;
  const low=Math.min(c,inner)-1, high=Math.max(c,inner)+1, reach=thick+1;
  const move=v=>v>=low&&v<=high?v+by:v, beside=(a,b)=>b>lo-reach&&a<hi+reach;
  const box=(at,what)=>{
    if(!beside(at[1-k],at[3-k])) return at;
    const to=keepWallId(at,at.slice());to[k]=move(at[k]);to[k+2]=move(at[k+2]);
    if(to[k+2]-to[k]<Math.min(50,at[k+2]-at[k])) throw Error(what+' is in the way');
    return to;
  };
  const ring=level.outline, oblique=[(i+n-1)%n,(i+1)%n].filter(j=>!isLevel([ring[j],ring[(j+1)%n]]));
  const bent=oblique.length?bendWith(level,next.outline,[...oblique,i]):()=>null;
  const point=p=>{
    const turned=bent(p);
    if(turned) return turned;
    if(p[k]<low-60||p[k]>high+60||p[1-k]<lo-reach-60||p[1-k]>hi+reach+60) return p;
    const to=p.slice();to[k]=tenth(p[k]+by);return to;
  };
  level.walls.forEach((w,j)=>{
    if(Array.isArray(w)){next.walls[j]=box(w,'Wall '+(j+1));return;}
    const lost=changePath(next,level,j,point);
    if(lost) throw Error(lost+' would no longer fit');
  });
  for(const key of ['doors','windows','hoods']) next[key]?.forEach((o,j)=>{
    if(o.at) o.at=box(o.at,(types[key]||'Hood')+' '+(j+1));
    else if(isLevel([o.line.slice(0,2),o.line.slice(2)])&&!level.walls.some(w=>w.path&&rides(w,level[key][j],level.walls))) o.line=[point(o.line.slice(0,2)),point(o.line.slice(2))].flat();
  });
  next.canopies?.forEach(o=>{ // what hangs on the wall goes along as it is
    const [a,b,c,d]=o.at, on={down:[(a+c)/2,b],up:[(a+c)/2,d],right:[a,(b+d)/2],left:[c,(b+d)/2]}[o.face], to=point(on);
    o.at=slide(o.at,to[0]-on[0],to[1]-on[1]);
  });
  next.niches?.forEach(o=>{const on=middle(o.at), to=point(on);o.at=slide(o.at,to[0]-on[0],to[1]-on[1]);});
  next.signs?.forEach(o=>{o.at=point(o.at);});
  (level.partitions||[]).forEach((o,j)=>{
    const p=o.line.slice(0,2), q=o.line.slice(2), [a,b]=[point(p),point(q)];
    if(!gapTo(a,p)&&!gapTo(b,q)) return;
    if(gapTo(a,b)<200) throw Error('Partition '+(j+1)+' is in the way');
    const gaps=gapsOf(o), grown=gapTo(a,b)-gapTo(p,q);
    next.partitions[j]=partitionWith(o,a,b,gapTo(a,p)&&!gapTo(b,q)?gaps.map(g=>g.map(v=>v+grown)):gaps);
  });
  carryFinishes(next,level,point);
  next.items?.forEach(o=>{ // furniture that stands against the wall
    if(o.at?.length!==4||o.angle||!(o.at[3-k]>lo&&o.at[1-k]<hi)) return;
    if(Math.abs((out>0?o.at[k+2]:o.at[k])-inner)<=60){o.at=o.at.slice();o.at[k]+=by;o.at[k+2]+=by;}
  });
  level.rooms.forEach((r,j)=>{
    if(r.shape){
      const shape=r.shape.map(point);
      if(shape.some((p,m)=>gapTo(p,r.shape[m]))){
        if(!simpleRing(shape)) throw Error(r.name+' is in the way');
        next.rooms[j]=shapedRoom(r,shape);
      }
      return;
    }
    const rects=r.rects.map(q=>box(q,r.name));
    if(rects.some((q,m)=>q.some((v,s)=>v!==r.rects[m][s]))) next.rooms[j]=updateRoom(r,rects);
  });
  const flat=p=>{const to=p.slice();if(p[1-k]>=lo-reach&&p[1-k]<=hi+reach) to[k]=move(p[k]);return to;};
  moveDims(next,(p,side)=>side===undefined?flat(p):side===k?p.map((v,s)=>s===k?move(v):v):p,(o,down)=>{
    const moved={};
    if((down?0:1)===k){
      if((o.line-c)*out>0) moved.line=o.line+by;
      if(o.from!==undefined) moved.from=Array.isArray(o.from)?o.from.map(move):move(o.from);
    }
    return moved;
  });
  return check?keepSound(level,next):next;
}
// Corners that go somewhere else, as [from, to]. The edges beside them turn, with the walls and rooms along them.
function moveCorners(level,moves,follow){
  const next=cloneFloor(level), ring=level.outline, n=ring.length;
  next.outline=ring.map(p=>moves.find(([a])=>a===p)?.[1].map(tenth)||p.slice());
  if(!follow) return next;
  const turning=ring.flatMap((p,i)=>[p,ring[(i+1)%n]].some((q,k)=>gapTo(q,next.outline[(i+k)%n]))?[i]:[]);
  const bend=bendWith(level,next.outline,turning), point=p=>bend(p)||p, changed=(p,q)=>gapTo(p,q)>.1;
  const stands=turning.filter(i=>isLevel([ring[i],ring[(i+1)%n]])).map(i=>({...edgeBand(level,i),i}));
  const fixed=ring.map((_,i)=>i).filter(i=>!turning.includes(i)&&isLevel([ring[i],ring[(i+1)%n]])).map(i=>edgeBand(level,i));
  const still=(i,wall)=>{const [p,q]=[next.outline[i],next.outline[(i+1)%n]];return isLevel([p,q])&&(p[0]===q[0])===vertical(wall);};
  level.walls.forEach((w,j)=>{
    if(w.path){
      const lost=changePath(next,level,j,point);
      if(lost) throw Error(lost+' would no longer fit');
      return;
    }
    if(fixed.some(f=>f.on(w))) return;
    const edge=stands.find(f=>f.on(w)), v=vertical(w), k=v?1:0, mid=(w[1-k]+w[3-k])/2;
    const ends=[k,k+2].map(side=>v?[mid,w[side]]:[w[side],mid]), to=ends.map(point);
    if(!to.some((p,m)=>changed(p,ends[m]))) return;
    if(edge&&!still(edge.i,w)){ // an outer wall turns with its edge
      const path={path:ends,thickness:w[3-k]-w[1-k]}, walls=level.walls.slice();walls[j]=path;
      const base={...level,walls}, lost=changePath(next,base,j,point);
      if(lost) throw Error(lost+' would no longer fit');
      return;
    }
    const wall=keepWallId(w,w.slice());
    [k,k+2].forEach((side,m)=>{wall[side]=to[m][k];});
    if(wall[k+2]-wall[k]<50) throw Error('Wall '+(j+1)+' is in the way');
    next.walls[j]=wall;
  });
  level.rooms.forEach((r,j)=>{
    const shape=r.shape||ringAround(r.rects);
    if(!shape){if(r.rects.some(q=>[[q[0],q[1]],[q[2],q[1]],[q[2],q[3]],[q[0],q[3]]].some(p=>changed(point(p),p)))) throw Error('Join the parts of '+r.name+' first');return;}
    const to=shape.map(point);
    if(!shape.some((p,m)=>changed(p,to[m]))) return;
    if(!simpleRing(to)) throw Error(r.name+' is in the way');
    if(r.rects&&to.length===4&&to.every((p,m)=>isLevel([p,to[(m+1)%4]]))){next.rooms[j]=updateRoom(r,[bounds(to)]);return;}
    const {rects,...rest}=r;
    next.rooms[j]=shapedRoom({...rest,shape},to);
  });
  carryFinishes(next,level,point);
  moveDims(next,(p,side)=>side===undefined?point(p):p,()=>({}));
  return keepSound(level,next);
}
function moveEdge(level,i,[dx,dy],follow){
  const ring=level.outline, n=ring.length, a=ring[i], b=ring[(i+1)%n];
  if(isLevel([a,b])) return moveStraightEdge(level,i,a[0]===b[0]?dx:dy,follow);
  // at an angle: it stays parallel, and its ends slide along the edges beside it
  const long=gapTo(a,b), along=[(b[0]-a[0])/long,(b[1]-a[1])/long], normal=[-along[1],along[0]], by=dot(normal,[dx,dy]);
  const slideTo=(p,other)=>{
    const l=gapTo(p,other), dir=[(other[0]-p[0])/l,(other[1]-p[1])/l], across=dot(dir,normal);
    return Math.abs(across)<.1?p.map((v,k)=>v+normal[k]*by):p.map((v,k)=>v+dir[k]*by/across);
  };
  return moveCorners(level,[[a,slideTo(a,ring[(i+n-1)%n])],[b,slideTo(b,ring[(i+2)%n])]],follow);
}
function moveCorner(level,i,[dx,dy],follow,square){
  const ring=level.outline, n=ring.length, before=(i+n-1)%n, p=ring[i];
  const axis=j=>{const a=ring[j],b=ring[(j+1)%n];return a[0]===b[0]?0:a[1]===b[1]?1:-1;};
  if(square&&axis(before)>=0&&axis(i)>=0&&axis(before)!==axis(i))
    return [before,i].reduce((now,j)=>moveStraightEdge(now,j,axis(j)?dy:dx,follow),level);
  return moveCorners(level,[[p,[p[0]+dx,p[1]+dy]]],follow);
}
// Half of a straight edge steps back, which makes an L of a rectangle. Walls and rooms on it are divided.
function addStep(level,i,follow){
  const {k,lo,hi,c,thick}=edgeBand(level,i), u=1-k, long=hi-lo, size=bounds(level.outline)[k+2]-bounds(level.outline)[k];
  if(long<2000||size<2000) throw Error('Choose an edge of at least 2 m');
  const sides=level.rooms.flatMap(r=>roomRings(r).flat().map(p=>p[u])), tight=at=>Number(sides.some(v=>v>at-thick-300&&v<at+thick+300));
  const spots=[.5,.4,.6,.3,.7].map(f=>Math.round((lo+long*f)/50)*50).sort((a,b)=>tight(a)-tight(b));
  let reason='';
  for(const depth of [1000,600].map(v=>Math.min(v,Math.round(size/3)))) for(const at of spots) for(const high of [true,false])
    try{
      const next=stepAt(level,i,at,depth,high,follow);
      return follow?keepSound(level,next):next;
    }catch(e){reason||=e.message;}
  throw Error('There is no room for a step here: '+reason.replace(/^./,v=>v.toLowerCase()));
}
function stepAt(level,i,mid,depth,high,follow){ // high: the part beyond mid moves in, otherwise the part before it
  const {k,out,on,thick,inner,c}=edgeBand(level,i), ring=level.outline, u=1-k, onward=ring[(i+1)%ring.length][u]>ring[i][u];
  const next=cloneFloor(level), corner=[0,0], cut=high?mid-thick:mid+thick;
  corner[k]=c;corner[u]=mid;
  next.outline.splice(i+1,0,corner.slice(),corner.slice());
  const divide=(q,at)=>{const a=keepWallId(q,q.slice()),b=q.slice();a[u+2]=b[u]=at;return [a,b];}, across=(q,at)=>q[u]<at-1&&q[u+2]>at+1;
  if(follow){
    if([...(level.doors||[]),...(level.windows||[])].some(o=>{const q=flat(o,level.walls);return q&&Math.min(Math.abs(q[k]-c),Math.abs(q[k+2]-c))<=20&&q[u]<Math.max(mid,cut)+50&&q[u+2]>Math.min(mid,cut)-50;})) throw Error('A door or window is in the way');
    next.walls=next.walls.flatMap(w=>on(w)&&across(w,mid)?divide(w,mid):[w]);
    next.rooms=next.rooms.map(r=>{
      const rects=r.rects?.flatMap(q=>Math.abs((out>0?q[k+2]:q[k])-inner)<=1&&across(q,cut)?divide(q,cut):[q]);
      return !rects||rects.length===r.rects.length?r:updateRoom(r,rects);
    });
  }
  // what touches the step from the part that stays keeps its place
  const stays=q=>high?q[u+2]<=mid+1&&q[u]<cut-1:q[u]>=mid-1&&q[u+2]>cut+1, by=-out*depth;
  const done=moveStraightEdge(next,onward===high?i+2:i,by,follow,false);
  if(!follow) return done;
  done.walls=done.walls.map((w,j)=>Array.isArray(next.walls[j])&&stays(next.walls[j])?next.walls[j]:w);
  done.rooms=done.rooms.map((r,j)=>{
    const was=next.rooms[j];
    if(r.rects) return was.rects.some(stays)?updateRoom(was,r.rects.map((q,m)=>stays(was.rects[m])?was.rects[m]:q)):r;
    const n=was.shape.length, m=was.shape.findIndex((p,a)=>{const q=was.shape[(a+1)%n];return Math.abs(p[k]-inner)<=1&&Math.abs(q[k]-inner)<=1&&Math.min(p[u],q[u])<cut-1&&Math.max(p[u],q[u])>cut+1;});
    if(m<0) return r;
    const at=v=>{const p=[0,0];p[u]=cut;p[k]=v;return p;}, rising=was.shape[(m+1)%n][u]>was.shape[m][u], bend=[at(inner),at(inner+by)];
    return shapedRoom(was,r.shape.toSpliced(m+1,0,...(rising===high?bend:bend.reverse())));
  });
  if(thick){
    const side=[0,0,0,0];
    side[u]=Math.min(mid,cut);side[u+2]=Math.max(mid,cut);side[k]=Math.min(c,inner+by);side[k+2]=Math.max(c,inner+by);
    done.walls.push(side);
  }
  return done;
}
// Drop corners that fell together or lie in a straight line, beside the edge that was moved.
function tidyOutline(ring,ids){
  const marked=ring.map((p,i)=>({p,check:ids.includes(i)}));
  for(let i=0;i<marked.length&&marked.length>3;){
    const n=marked.length, a=marked[(i+n-1)%n].p, {p,check}=marked[i], b=marked[(i+1)%n].p;
    if(check&&(gapTo(a,p)<1||gapTo(p,b)<1||beside(p,a,b).off<1)){marked.splice(i,1);i=0;}
    else i++;
  }
  return marked.map(q=>q.p);
}

// ---------- the floor on screen
const followWalls=()=>$('follow').checked!==false;
function useOutline(make){ // replaces the floor when the result is sound
  const was={...plan};
  try{
    const next=make();
    if(!simpleRing(next.outline)) throw Error('The outline would cross or touch itself');
    if(ringArea(next.outline)<1) throw Error('The outline would be too small');
    const [a,b,c,d]=bounds(next.outline);
    if(c-a>200000||d-b>200000) throw Error('The outline would be longer than 200 m');
    for(const s of [...M.stairs.map(s=>s.hole),...M.voids.map(v=>v.ring)])
      if(!s.every(p=>insideRing(next.outline,p)||edgeDistance(next.outline,p)<1)) throw Error('The stairs would lie outside. Move them first');
    for(const {at:[x,y,b,d]} of liftsOn()) if(![[x,y],[b,y],[b,d],[x,d]].every(p=>insideRing(next.outline,p)||edgeDistance(next.outline,p)<1)) throw Error('The lift would lie outside. Move it first');
    Object.assign(plan,next);
    syncShapes();
    outlineError='';
    return true;
  }catch(e){
    Object.assign(plan,was);
    syncShapes();
    outlineError=e.message;
    return false;
  }
}
function shiftOutline(o,dx,dy){
  const from=drag?planIn(drag.before):cloneFloor(plan);
  return useOutline(()=>o.corner?moveCorner(from,o.i,[dx,dy],followWalls(),$('square').checked!==false):moveEdge(from,o.i,[dx,dy],followWalls()));
}
function outlineValues(o){
  if(o.corner) return {left:o.corner[0],top:o.corner[1]};
  const [p,q]=o.edge, length=tenth(gapTo(p,q));
  return p[0]===q[0]?{left:p[0],length}:p[1]===q[1]?{top:p[1],length}:{length};
}
function setOutlineValue(o,key,value){
  const was=outlineValues(o)[key], by=value-was;
  if(key!=='length') return shiftOutline(o,key==='left'?by:0,key==='top'?by:0);
  if(!(value>=100)){outlineError='Use a length of 100 mm or more';return false;}
  const [p,q]=o.edge, n=plan.outline.length, next=outlineParts()[(o.i+1)%n], d=p.map((v,k)=>(q[k]-v)/was*by);
  if(isLevel(o.edge)&&isLevel(next.edge)) return shiftOutline(next,...d);
  return shiftOutline({corner:q,i:(o.i+1)%n},...d);
}
// After an edit: remove idle corners and keep the left and top of the building at 0.
function settleOutline(id){
  const [kind,n]=id.split('-'), size=plan.outline.length, i=Number(n);
  const near=kind==='edge'?[i,(i+1)%size]:kind==='corner'?[(i+size-1)%size,(i+1)%size]:[];
  const ring=tidyOutline(plan.outline,near);
  if(ring.length!==size){plan.outline=ring;selected='';}
  const levels=all.floors||[all], [dx,dy]=[0,1].map(k=>-Math.min(...levels.flatMap(f=>f.outline.map(p=>p[k]))));
  if(dx||dy){
    const starts=models.map((_,i)=>startOf(i));
    models=models.map((m,i)=>movedModel({...m,start:starts[i]},dx,dy));
    all=all.floors?{...all,...(all.start?{start:movedStart(all.start,dx,dy)}:{}),...(all.outside?{outside:movedOutside(all.outside,dx,dy)}:{}),...(all.sections?{sections:movedSections(all.sections,dx,dy)}:{}),floors:all.floors.map(f=>movedPlan(f,dx,dy))}:movedPlan(all,dx,dy);
    cx+=dx;cy+=dy;
  }
  show();
  const out=outsideOf(plan);
  const stuck=records().filter(o=>o.key==='items'&&o.obj.type!=='rug'&&o.w&&!withinOutline([o.x+5,o.y+5,o.x+o.w-5,o.y+o.h-5])).map(o=>o.name);
  $('hint').textContent=out.length?out.join(', ')+(out.length>1?' lie':' lies')+' partly outside the outline · Adjust under Rooms':stuck.length?'Outline updated · Now outside: '+stuck.slice(0,3).join(', ')+(stuck.length>3?' and '+(stuck.length-3)+' more':''):'Outline updated · '+ringArea(plan.outline).toFixed(1)+' m²';
}
function editOutline(fn){
  const before=snapshot(), id=selected;
  if(!fn()){syncMeasure(current());$('hint').textContent=outlineError;draw();return;}
  remember(before);
  settleOutline(id);
}
function outlineButtons(o){
  return (o.edge?'<div class="row">'+(isLevel(o.edge)?'<button id="o-step">Add step</button>':'')+'<button id="o-corner">Add corner</button></div>':
    roundFields(o)+'<button id="remove">Remove corner</button>');
}
function wireOutline(){
  const keep=fn=>()=>editOutline(()=>useOutline(fn));
  wireRound();
  if($('o-step')) $('o-step').onclick=keep(()=>addStep(cloneFloor(plan),current().i,followWalls()));
  if($('o-corner')) $('o-corner').onclick=()=>{
    const {i,edge:[p,q]}=current();
    if(gapTo(p,q)<200){$('hint').textContent='This edge is too short for another corner';return;}
    edit(()=>{plan.outline=plan.outline.toSpliced(i+1,0,p.map((v,k)=>tenth((v+q[k])/2)));selected='corner-'+(i+1);});
    $('hint').textContent='Drag the new corner into place';
  };
  if($('remove')) $('remove').onclick=()=>{
    const {i}=current();
    if(plan.outline.length<4){$('hint').textContent='The outline needs three corners';return;}
    editOutline(()=>{const ok=useOutline(()=>{
      const n=plan.outline.length, p=plan.outline[i], a=plan.outline[(i+n-1)%n], b=plan.outline[(i+1)%n], {l,along}=beside(p,a,b), t=Math.max(.2,Math.min(.8,along/l));
      const next=moveCorners(plan,[[p,a.map((v,k)=>v+(b[k]-v)*t)]],followWalls());
      return {...next,outline:next.outline.toSpliced(i,1)};
    });if(ok) selected='';return ok;});
  };
}
function outlineOverlay(px){
  const parts=outlineParts(), edges=parts.filter(o=>o.edge), corners=parts.filter(o=>o.corner);
  const small=i=>[i,(i+parts.length/2-1)%(parts.length/2)].every(k=>gapTo(...edges[k].edge)<24*px);      // along a round corner
  return edges.map(o=>{
    const [p,q]=o.edge, on=o.id===selected, tilt=Math.atan((q[1]-p[1])/(q[0]-p[0]||1e-9))*180/Math.PI;
    return `<g data-id="${o.id}" style="cursor:move"><path d="M${p}L${q}" stroke="transparent" stroke-width="${18*px}"/><path d="M${p}L${q}" stroke="${on?'#96532c':'#5b554d'}" stroke-width="${px*(on?5:3)}"/>`+
      `<g transform="translate(${(p[0]+q[0])/2} ${(p[1]+q[1])/2}) rotate(${tilt})"><text y="${-7*px}" text-anchor="middle" font-family="Menlo,monospace" font-size="${12*px}" fill="#1d1b19" stroke="white" stroke-width="${4*px}" paint-order="stroke">${gapTo(p,q)<30*px?'':showLength(Math.round(gapTo(p,q)))}</text></g></g>`;
  }).join('')+corners.map(o=>`<circle data-id="${o.id}" cx="${o.corner[0]}" cy="${o.corner[1]}" r="${(small(o.i)&&o.id!==selected?3:7)*px}" fill="${o.id===selected?'#96532c':'white'}" stroke="${o.id===selected?'#96532c':'#5b554d'}" stroke-width="${2*px}" style="cursor:move"/>`).join('');
}

// ---------- everything a plan holds, moved as a whole
const movedSections=(list,dx,dy)=>list.map(s=>({...s,at:slide(s.at,dx,dy)}));
const movedStart=(s,dx,dy)=>({...s,...Object.fromEntries(['at','look'].filter(k=>s[k]).map(k=>[k,[s[k][0]+dx,s[k][1]+dy]]))});
function movedPlan(level,dx,dy){
  const by=p=>[p[0]+dx,p[1]+dy], at=q=>q.length===2?by(q):slide(q,dx,dy), out={...level};
  const each=(key,fn)=>{if(level[key]) out[key]=level[key].map(fn);};
  out.outline=level.outline.map(by);
  each('walls',w=>Array.isArray(w)?keepWallId(w,at(w)):{...w,path:w.path.map(by)});
  each('columns',c=>{const [x,y,...size]=c;return keepWallId(c,[x+dx,y+dy,...size]);});
  for(const key of ['doors','windows','hoods','canopies','signs','niches','ceiling_openings','items','labels','stairs','lifts','services','fittings']) each(key,o=>({...o,...(o.at?{at:at(o.at)}:{}),...(o.line?{line:slide(o.line,dx,dy)}:{}),...(key==='labels'&&o.to?{to:by(o.to)}:{})}));
  each('wall_finishes',o=>o.line?{...o,line:slide(o.line,dx,dy)}:o);
  each('partitions',o=>partitionWith(o,...[o.line.slice(0,2),o.line.slice(2)].map(by),gapsOf(o)));
  each('cladding',points=>keepWallId(points,points.map(by)));
  for(const key of ['levels','level_steps']) each(key,o=>({...o,...(o.at?{at:at(o.at)}:{}),...(o.shape?{shape:o.shape.map(by)}:{})}));
  each('railings',o=>({...o,...(o.line?{line:slide(o.line,dx,dy)}:{}),...(o.path?{path:o.path.map(by)}:{})}));
  each('rooms',r=>({...r,...(r.rects?{rects:r.rects.map(at)}:{}),...(r.shape?{shape:r.shape.map(by)}:{}),...(r.ceiling?.over?{ceiling:{...r.ceiling,over:at(r.ceiling.over)}}:{}),...Object.fromEntries(['pin','stand','look'].filter(k=>r[k]).map(k=>[k,by(r[k])])),...movedCamera(r,by)}));
  each('dimensions',o=>{
    if(o.between) return {...o,between:slide(o.between,dx,dy)};
    const [key,along,side]=o.down?['down',dy,dx]:['across',dx,dy], move=v=>Array.isArray(v)?v.map(u=>u+side):v+side;
    return {...o,[key]:o[key].map(v=>v+along),line:o.line+side,...(o.from===undefined?{}:{from:move(o.from)})};
  });
  if(level.start) out.start=movedStart(level.start,dx,dy);
  if(level.outside) out.outside=movedOutside(level.outside,dx,dy);
  if(level.sections) out.sections=movedSections(level.sections,dx,dy);
  if(level.reference){
    const {mm_per_px:k,origin_px:[i,j]}=level.reference;
    out.reference={...level.reference,origin_px:[i-dx/k,j-dy/k]};
  }
  if(level.context) out.context=Object.fromEntries(Object.entries(level.context).map(([key,list])=>[key,list.map(v=>key==='arcs'?[v[0]+dx,v[1]+dy,...v.slice(2)]:slide(v,dx,dy))]));
  return out;
}
function movedModel(m,dx,dy){
  const by=([x,y,...more])=>[x+dx,y+dy,...more], box=q=>q.length===2?by(q):slide(q,dx,dy), rings=list=>list?.map(poly=>poly.map(ring=>ring.map(by)));
  const rail=q=>q.length===6?[q[0]+dx,q[1]+dy,q[2],q[3]+dx,q[4]+dy,q[5]]:slide(q,dx,dy);
  return {...m,X:m.X+dx,Y:m.Y+dy,outline:m.outline.map(by),floor:rings(m.floor),roof:rings(m.roof),shellUnion:rings(m.shellUnion),slab:m.slab&&{...m.slab,polys:rings(m.slab.polys),over:rings(m.slab.over)},
    columns:m.columns.map(by),hoods:m.hoods.map(o=>({...o,at:box(o.at)})),fittings:m.fittings.map(o=>({...o,...(o.at?{at:box(o.at)}:{}),...(o.line?{line:slide(o.line,dx,dy)}:{})})),
    rooms:m.rooms.map(r=>({...r,...Object.fromEntries(['pin','spot','look'].filter(k=>r[k]).map(k=>[k,by(r[k])]))})),
    stairs:m.stairs.map(s=>({...s,at:box(s.at),flights:s.flights.map(f=>({...f,rect:box(f.rect)})),landings:s.landings.map(f=>({...f,rect:box(f.rect)})),...(s.winders&&{winders:s.winders.map(f=>({...f,ring:f.ring.map(by)}))}),rails:s.rails.map(rail),
      line:s.line.map(by),foot:by(s.foot),head:by(s.head),hole:s.hole.map(by),...(s.spiral?{spiral:{...s.spiral,c:by(s.spiral.c)}}:{}),symbol:s.symbol.map(q=>slide(q,dx,dy))})),
    voids:m.voids.map(v=>({...v,ring:v.ring.map(by),rails:v.rails.map(rail)})),
    ...(m.found?{found:m.found.map(s=>({...s,at:box(s.at)}))}:{}),start:m.start&&movedStart(m.start,dx,dy)};
}

// Plan shapes added together and cut away, as strips with two upright sides. Used for floors that differ in outline.
function combineRings(add,cutters){
  const edges=[...add,...cutters].flatMap((ring,r)=>ring.map((p,i)=>{const q=ring[(i+1)%ring.length];return p[0]<q[0]?{r,p,q}:{r,p:q,q:p};})).filter(e=>e.q[0]-e.p[0]>1e-9);
  const y=(e,x)=>e.p[1]+(e.q[1]-e.p[1])*(x-e.p[0])/(e.q[0]-e.p[0]), xs=[...add,...cutters].flat().map(p=>p[0]), out=[];
  for(const [i,a] of edges.entries()) for(const b of edges.slice(i+1)){
    const lo=Math.max(a.p[0],b.p[0]),hi=Math.min(a.q[0],b.q[0]);
    if(hi-lo<1e-9) continue;
    const s=y(a,lo)-y(b,lo),t=y(a,hi)-y(b,hi);
    if(s*t<0) xs.push(lo+(hi-lo)*s/(s-t));
  }
  const at=[...new Set(xs)].sort((a,b)=>a-b);
  for(let i=1;i<at.length;i++){
    const [l,r]=[at[i-1],at[i]], mid=(l+r)/2;
    if(r-l<1e-6) continue;
    const inside=new Set();let from=null;
    for(const e of edges.filter(e=>e.p[0]<mid&&e.q[0]>mid).sort((a,b)=>y(a,mid)-y(b,mid))){
      inside.has(e.r)?inside.delete(e.r):inside.add(e.r);
      const filled=[...inside].some(n=>n<add.length)&&![...inside].some(n=>n>=add.length);
      if(filled&&!from) from=e;
      else if(!filled&&from){
        if(y(e,mid)-y(from,mid)>.01) out.push([[[l,y(from,l)],[r,y(from,r)],[r,y(e,r)],[l,y(e,l)]].filter((p,k,q)=>gapTo(p,q[(k+1)%4])>.001)]);
        from=null;
      }
    }
  }
  return out;
}
function slabBetween(outline,below,voids,drop){
  const rings=voids.map(v=>v.ring);
  return JSON.stringify(outline)===JSON.stringify(below)?{drop,over:[],polys:[[outline,...rings]]}:{drop,over:combineRings([outline],[below,...rings]),polys:combineRings([outline,below],rings)};
}
// Bring what the model derives from outlines and partitions up to date with the plan, also after undo.
// Where the tour starts on a floor. What the plan says for the first floor goes before what the build chose.
const startOf=i=>!i&&all.start?.at?{...(models[0].start??DATA.starts?.[0]),...all.start}:models[i].start!==undefined?models[i].start:DATA.starts[i];
const partitionText=new WeakMap();
function syncShapes(){
  syncOutlines();
  syncCeilings();
}
function syncOutlines(){
  const changed=models.map((m,i)=>{
    const level=all.floors?.[i]||all, shape=level.partitions?.length?JSON.stringify([level.partitions,level.doors,level.walls]):'';
    if(partitionText.get(m)!==shape){m.partitions=(level.partitions||[]).map(o=>partitionModel(o,level));partitionText.set(m,shape);}
    if(JSON.stringify(level.outline)===JSON.stringify(m.outline)) return false;
    m.outline=structuredClone(level.outline);
    [,,m.X,m.Y]=bounds(m.outline);
    m.floor=[[m.outline,...m.voids.map(v=>v.ring)]];
    m.roof=[[m.outline,...m.stairs.map(s=>s.hole)]];
    return true;
  });
  if(!changed.some(Boolean)) return;
  models.forEach((m,i)=>{
    if(!i||!changed[i]&&!changed[i-1]) return;
    m.shellUnion=null;
    m.slab=slabBetween(m.outline,models[i-1].outline,m.voids,m.slab?.drop??m.y-models[i-1].y-models[i-1].ceil);
  });
  X=Math.max(...models.map(m=>m.X));Y=Math.max(...models.map(m=>m.Y));span=Math.max(X,Y);
}
