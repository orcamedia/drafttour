// Rectangular walls use their long centreline for precision edits.
function wallAxis(w){
  if(w.path)return w;
  const [x,y,b,d]=w,[u,v]=middle(w);
  return keepWallId(w,{path:vertical(w)?[[u,y],[u,d]]:[[x,v],[b,v]],thickness:Math.min(b-x,d-y)}); // the same wall, seen another way
}
function wallBox(w){
  const [a,b]=w.path,t=w.thickness/2;
  if(w.path.length!==2||w.bow||w.height||gapTo(a,b)<=2*t)return w;
  if(a[0]===b[0])return keepWallId(w,[a[0]-t,Math.min(a[1],b[1]),a[0]+t,Math.max(a[1],b[1])]);
  if(a[1]===b[1])return keepWallId(w,[Math.min(a[0],b[0]),a[1]-t,Math.max(a[0],b[0]),a[1]+t]);
  return w;
}
const wallWidth=w=>wallAxis(w).thickness??100;
const polarEnd=(p,length,angle)=>posed([...p,angle],[length,0]).map(tenth);
const wallOpenings=level=>[...(level.doors||[]),...(level.windows||[])];
function draftWalls(points,thickness,height){
  if(!(thickness>=20&&thickness<=2000))throw Error('Use a thickness from 20 to 2000 mm.');
  if(!(height>=100&&height<=M.ceil))throw Error('Use a height from 100 to '+M.ceil+' mm.');
  const walls=[];
  for(const [a,b] of pieces({path:points})){
    if(gapTo(a,b)<100)throw Error('Keep wall ends at least 100 mm apart.');
    if(!segmentOnFloor(a,b,plan.outline))throw Error('Keep wall centrelines inside the footprint.');
    const w={path:[a,b],thickness};
    if(height<M.ceil){
      w.height=height;
      if(wallOpenings(plan).some(o=>rides(w,o,plan.walls)))throw Error('Use full height for walls with openings.');
    }
    if([...plan.walls,...walls].some(other=>pieces(wallAxis(other)).some(([p,q])=>{
      const u=beside(a,p,q),v=beside(b,p,q);
      return u.off<.1&&v.off<.1&&Math.min(u.l,Math.max(u.along,v.along))-Math.max(0,Math.min(u.along,v.along))>1;
    })))throw Error('This segment overlaps another wall.');
    walls.push(w);
  }
  return walls;
}

// Move matching room edges when an axis-aligned wall slides across the plan.
function resizeAlongWall(original,before,after){
  const [p,q]=before.path,[a,b]=after.path;
  const k=p[0]===q[0]?0:p[1]===q[1]?1:-1;
  if(k<0||before.path.length!==2||a[k]!==b[k])return original.rooms;
  const j=1-k,lo=Math.min(p[j],q[j]),hi=Math.max(p[j],q[j]);
  const shift=(v,side)=>{
    const offset=side*wallWidth(before)/2;
    if(Math.abs(v-p[k]-offset)<.01)return a[k]+side*wallWidth(after)/2;
    return v===p[k]?a[k]:v;
  };
  return original.rooms.map(room=>{
    if(!room.rects)return room;
    const rects=room.rects.map(rect=>{
      if(rect[j]<lo-1||rect[j+2]>hi+1)return rect;
      const r=rect.slice();
      r[k]=shift(r[k],1);r[k+2]=shift(r[k+2],-1);
      if(r[k]===rect[k]&&r[k+2]===rect[k+2])return rect;
      if(r[k+2]-r[k]<100||!withinOutline(r))throw Error('This move would collapse a room or cross the footprint.');
      return r;
    });
    return rects.some((r,i)=>r!==room.rects[i])?updateRoom(room,rects):room;
  });
}

// A perpendicular wall can end on the face of a wall or on its centreline.
function linkedEnd(p,q,before,after){
  const n=before.path.findIndex(v=>gapTo(p,v)<.01);
  if(n>=0)return after.path[n];
  if(before.path.length!==2)return p;
  const [a,b]=before.path,[u,v]=after.path;
  const k=a[0]===b[0]?0:a[1]===b[1]?1:-1;
  if(k<0||u[k]!==v[k]||p[1-k]!==q[1-k])return p;
  const {along,l}=beside(p,a,b);
  if(along<0||along>l)return p;
  const side=Math.sign(q[k]-p[k]),offset=p[k]-a[k];
  if(offset!==0&&Math.abs(offset-side*wallWidth(before)/2)>.01)return p;
  const next=p.slice();
  next[k]=u[k]+(offset?side*wallWidth(after)/2:0);
  return next;
}

// Stage all affected walls and openings together. An invalid neighbour leaves the last valid drag intact.
function reviseWall(i,replacement,original){
  const before=wallAxis(original.walls[i]),after=wallAxis(replacement);
  if(after.path.some(p=>p.some(v=>!Number.isFinite(v)||Math.abs(v)>200000)))return 'Use coordinates within 200000 mm.';
  if(!replacement.path&&!original.walls[i].path&&vertical(replacement)!==vertical(original.walls[i]))
    return 'Keep the wall longer than its thickness. Use Angle to turn it.';
  const changed=new Map([[i,replacement]]);
  if($('linkWalls').checked!==false){
    original.walls.forEach((w,j)=>{
      if(i===j)return;
      const axis=wallAxis(w);
      const path=axis.path.map((p,n)=>linkedEnd(p,axis.path[n+1]||axis.path[n-1],before,after));
      if(path.some((p,n)=>gapTo(p,axis.path[n])>.01)){
        const next={...axis,path};
        changed.set(j,w.path?next:wallBox(next));
      }
    });
  }
  const staged={walls:original.walls.slice(),niches:original.niches?.slice(),doors:original.doors?.slice(),windows:original.windows?.slice()};
  for(const [j,w] of changed){
    const old=original.walls[j],from=wallAxis(old),to=wallAxis(w);
    const legs=w=>pieces(w,w.path), wrong=isCurve(to)&&curveProblem(to);
    if(wrong)return wrong;
    if(j!==i&&legs(from).some(([p,q],n)=>{
      const [a,b]=legs(to)[n];
      return dot([q[0]-p[0],q[1]-p[1]],[b[0]-a[0],b[1]-a[1]])<=0;
    }))return 'This move would reverse a connected wall.';
    if(legs(to).some(([a,b])=>gapTo(a,b)<(w.path?100:50)))return 'Keep adjacent wall ends apart.';
    if((w.height??M.ceil)<M.ceil&&wallOpenings(original).some(o=>rides(old,o,original.walls)))return 'Use full height for walls with openings.';
    const delta=to.path[0].map((v,k)=>v-from.path[0][k]);
    const translates=!!w.path===!!old.path&&wallWidth(from)===wallWidth(to)&&
      from.path.every((p,n)=>p.every((v,k)=>Math.abs(v+delta[k]-to.path[n][k])<1e-6));
    if(translates){
      for(const key of ['doors','windows'])for(const [n,o] of (original[key]||[]).entries()){
        if(!rides(old,o,original.walls))continue;
        const field=o.at?'at':'line';
        staged[key][n]={...o,[field]:slide(o[field],...delta)};
      }
      for(const id of ridingNiches(old,original)){const n=+id.slice(7), v=original.niches[n];staged.niches[n]={...v,at:slide(v.at,...delta)};}
      staged.walls[j]=w;
      continue;
    }
    const lost=carryOpenings(from,to,original,staged);
    if(lost)return lost+' would no longer fit in this wall';
    for(const key of ['doors','windows'])for(const [n,o] of (original[key]||[]).entries()){
      if(!rides(old,o,original.walls))continue;
      const moved={...staged[key][n]};
      if(w.path){
        if(moved.at){
          const [x,y,b,d]=moved.at,[u,v]=middle(moved.at);
          moved.line=vertical(moved.at)?[u,y,u,d]:[x,v,b,v];delete moved.at;
        }
        if(moved.thickness!==undefined)moved.thickness=wallWidth(w);
      }else{
        const box=flat(moved,[w]),k=vertical(w)?0:1;
        moved.at=box.slice();moved.at[k]=w[k];moved.at[k+2]=w[k+2];
        delete moved.line;delete moved.thickness;
      }
      staged[key][n]=moved;
    }
    staged.walls[j]=w;
  }
  if($('linkWalls').checked!==false){
    try{staged.rooms=resizeAlongWall(original,before,after);}
    catch(e){return e.message;}
  }
  // Later edits can mutate individual records. Never share them with undo history.
  for(const key in staged)if(staged[key])plan[key]=structuredClone(staged[key]);
  return '';
}
function splitWall(o,distance){
  const w=wallAxis(o.obj),[a,b]=w.path,length=gapTo(a,b);
  if(!(distance>=100&&distance<=length-100))return 'Leave 100 mm on each side of the split.';
  for(const opening of wallOpenings(plan)){
    const s=spanOn(a,b,wallWidth(w),opening);
    if(s&&distance>=s[0]-1&&distance<=s[1]+1)return 'Split outside the opening.';
  }
  const p=polarEnd(a,distance,heading(a,b));
  plan.walls.splice(o.i,1,...[[a,p],[p,b]].map(path=>o.points?{...w,path}:wallBox({...w,path})));
}
function joinStraight(o){
  const w=wallAxis(o.obj),[a,b]=w.path;
  for(const [i,other] of plan.walls.entries()){
    const v=wallAxis(other);
    if(i===o.i||v.bow||v.path.length!==2||wallWidth(v)!==wallWidth(w)||(w.height??M.ceil)!==(v.height??M.ceil))continue;
    for(const [p,q] of [v.path,v.path.slice().reverse()]){
      const start=gapTo(a,p)<.1,end=gapTo(b,p)<.1;
      if(!start&&!end)continue;
      const s=beside(q,a,b);
      if(s.off>.15||!(start?s.along<0:s.along>s.l))continue;
      const next={...w,path:start?[q,b]:[a,q]};
      plan.walls[o.i]=o.points||other.path?next:wallBox(next);
      plan.walls.splice(i,1);
      selected='walls-'+(o.i-Number(i<o.i));
      return '';
    }
  }
  return 'Join needs a touching straight wall with the same direction, height and thickness.';
}
function precisionFields(o,field){
  const w=wallAxis(o.obj),one=w.path.length===2,[a,b]=w.path,long=gapTo(a,b);
  return curveFields(o,field)+(one?'<div class="row">'+field('s-long','Length',long)+field('s-angle','Angle °',heading(a,b))+'</div>':'')+
    '<div class="row">'+field('s-thick','Thickness',wallWidth(w))+field('s-height','Height',w.height??M.ceil)+'</div>'+
    (one&&!w.bow?'<div class="row">'+field('s-splitAt','From start',long/2)+'<button id="s-split">Split</button><button id="s-join">Join</button></div>':'')+
    (o.points&&!w.bow?'<button id="s-bend">Add bend</button>':'');
}
function wirePrecision(o,change){
  const w=wallAxis(o.obj),[a,b]=w.path;
  const revise=(original,next)=>reviseWall(o.i,o.points?next:wallBox(next),original);
  wireCurve(o,change);
  if(w.path.length===2){
    const turn=(length,angle,original)=>length>=100&&length<=200000?
      revise(original,{...w,path:[a,polarEnd(a,length,angle)]}):'Use a length from 100 to 200000 mm.';
    change('s-long','onchange',(_,v,original)=>turn(v,heading(a,b),original));
    change('s-angle','onchange',(_,v,original)=>turn(gapTo(a,b),v,original));
    change('s-split','onclick',()=>splitWall(o,$('s-splitAt').valueAsNumber));
    change('s-join','onclick',joinStraight);
  }
  change('s-thick','onchange',(_,v,original)=>v>=20&&v<=2000?revise(original,{...w,thickness:v}):'Use 20 to 2000 mm.');
  change('s-height','onchange',(_,v,original)=>{
    if(v<100||v>M.ceil)return 'Use 100 to '+M.ceil+' mm.';
    const next={...w,height:v};
    if(v===M.ceil)delete next.height;
    return revise(original,next);
  });
  if(o.points&&!w.bow)change('s-bend','onclick',addBend);
}
