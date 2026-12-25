// A revised drawing replaces the walls and openings of the floor on screen. What stands on it stays: furniture, the
// rooms with their names and settings, finishes, light and the project's details. A wall, door or window that the
// new drawing shows where one already was is kept as it was, so that only what changed changes.
const SAME_PLACE=60; // mm: a wall drawn closer than this to an old one is that wall
const OPENING_END=150; // mm: a drawn wall stops this close to the door or window in it, frame and all

// The upright and the level runs of wall, each as [where, from, to].
// A DXF gives a wall shape that is not a box, as one at an angle with what joins it, as the closed outline of that shape.
const closedRing=w=>!!w.path&&w.path.length>3&&Math.hypot(w.path[0][0]-w.path.at(-1)[0],w.path[0][1]-w.path.at(-1)[1])<=1;
function wallRuns(walls){
  const v=[],h=[];
  for(const w of walls){
    if(closedRing(w)) continue;
    if(Array.isArray(w)){const [x,y,b,d]=w;if(d-y>=b-x) v.push([(x+b)/2,y,d]);else h.push([(y+d)/2,x,b]);}
    else for(const [p,q] of pieces(w)){
      if(Math.abs(p[0]-q[0])<1) v.push([p[0],Math.min(p[1],q[1]),Math.max(p[1],q[1])]);
      else if(Math.abs(p[1]-q[1])<1) h.push([p[1],Math.min(p[0],q[0]),Math.max(p[0],q[0])]);
    }
  }
  return {v,h};
}
// How far the new drawing has to move to lie on the walls there were: the move that most wall length agrees on,
// with the share of the walls that meet: of the old ones or of the new ones, whichever are fewer, so that a building
// that was cut down or added to still counts. Nothing when that is under six tenths, as for another building or a
// drawing at another scale.
function shiftOnto(before,after){
  const old=wallRuns(before), now=wallRuns(after), long=runs=>[...runs.v,...runs.h].reduce((n,[,a,b])=>n+b-a,0), total=Math.min(long(old),long(now));
  if(!total) return null;
  const votes=(a,b)=>{
    const count=new Map();
    for(const [p,s,e] of a) for(const [q,t,f] of b){const k=Math.round((p-q)/10)*10;count.set(k,(count.get(k)||0)+Math.min(e-s,f-t));}
    return [...new Set([...[...count].sort((x,y)=>y[1]-x[1]).slice(0,6).map(([k])=>k),0])];
  };
  const pairs=(a,b,along,across,reach,use)=>{for(const [p,s,e] of a){let sum=0;for(const [q,t,f] of b){const o=Math.min(e,f+across)-Math.max(s,t+across);if(o>0&&Math.abs(p-q-along)<=reach){sum+=o;use?.(p-q,o);}}use||(pairs.n+=Math.min(sum,e-s));}};
  const met=(dx,dy)=>{pairs.n=0;pairs(old.v,now.v,dx,dy,SAME_PLACE);pairs(old.h,now.h,dy,dx,SAME_PLACE);return Math.min(1,pairs.n/total);};
  let best={dx:0,dy:0,share:-1};
  for(const dx of votes(old.v,now.v)) for(const dy of votes(old.h,now.h)){const share=met(dx,dy);if(share>best.share+1e-9) best={dx,dy,share};}
  if(best.share<.6) return null;
  const exact=(a,b,along,across)=>{let sum=0,weight=0;pairs(a,b,along,across,30,(d,o)=>{sum+=d*o;weight+=o;});return weight?Math.round(sum/weight):along;};
  return {dx:exact(old.v,now.v,best.dx,best.dy),dy:exact(old.h,now.h,best.dy,best.dx),share:best.share};
}
const sameBox=(a,b,near)=>a.length===b.length&&a.every((v,i)=>Math.abs(v-b[i])<=near);
function sameWall(a,b){
  if(Array.isArray(a)!==Array.isArray(b)) return false;
  if(Array.isArray(a)) return sameBox(a,b,SAME_PLACE);
  return Math.abs((a.thickness||100)-(b.thickness||100))<=SAME_PLACE&&a.path.length===b.path.length&&
    (a.path.every((p,i)=>sameBox(p,b.path[i],SAME_PLACE))||a.path.every((p,i)=>sameBox(p,b.path.at(-1-i),SAME_PLACE)));
}
// The walls of the new drawing, with each wall that is still there kept as it was. A straight wall is still there
// when the new drawing has wall along its line from end to end. Where walls meet, a drawing may end one at either face
// of the other, so an end may differ by the thickness of a wall. A gap in it is a door or a window, when one is drawn
// there or the gap is small. Walls at an angle are compared corner by corner. One that is not found that way stays
// all the same: a picture is not read for walls at an angle, and a DXF gives only the outline of their shape. Where
// the drawing has nothing along such a wall it is counted as not seen, to be checked by eye. An outline counts as
// wall for what lies inside it, and is not taken as a wall itself.
const WALL_END=250, WALL_GAP=300;
function wallsKept(old,now,openings){
  const run=w=>{const [x,y,b,d]=w, up=d-y>=b-x;return up?{up,lo:x,hi:b,a:y,b:d}:{up,lo:y,hi:d,a:x,b};};
  const used=new Set(), kept=[], twins=new Set();
  let unseen=0, untaken=0;
  for(const o of old) if(!Array.isArray(o)){
    const i=now.findIndex((n,j)=>!used.has(j)&&sameWall(o,n));
    if(i>=0){used.add(i);twins.add(o);}
  }
  const rings=now.filter((n,j)=>!used.has(j)&&closedRing(n)), padded=([a,b,c,d],by)=>[a-by,b-by,c+by,d+by], inRings=p=>rings.some(n=>insideRing(n.path,p));
  const alongside=(p,[a,b],reach,past)=>{const q=beside(p,a,b);return q.off<=reach&&q.along>=-past&&q.along<=q.l+past;};
  const drawnAt=p=>inRings(p)||now.some(n=>Array.isArray(n)&&inBox(padded(n,30),p))||openings.some(g=>g.line?alongside(p,[g.line.slice(0,2),g.line.slice(2)],120,50):inBox(padded(g.at,50),p));
  for(const o of old){
    if(!Array.isArray(o)){
      kept.push(o);
      if(twins.has(o)) continue;
      let on=0, all=0;
      for(const [a,b] of pieces(o)){
        const l=Math.hypot(b[0]-a[0],b[1]-a[1]);
        for(let t=25;t<l;t+=50){all++;if(drawnAt([a[0]+(b[0]-a[0])*t/l,a[1]+(b[1]-a[1])*t/l])) on++;}
        now.forEach((n,j)=>{ // a box drawn along one of its legs is that leg
          if(used.has(j)||!Array.isArray(n)) return;
          const level=n[2]-n[0]>=n[3]-n[1], ends=level?[[n[0],(n[1]+n[3])/2],[n[2],(n[1]+n[3])/2]]:[[(n[0]+n[2])/2,n[1]],[(n[0]+n[2])/2,n[3]]];
          if(ends.every(p=>alongside(p,[a,b],(o.thickness||100)/2+SAME_PLACE,WALL_END))) used.add(j);
        });
      }
      if(on<.8*all) unseen++;
      continue;
    }
    const r=run(o), on=now.map((n,j)=>[n,j]).filter(([n,j])=>{
      if(used.has(j)||!Array.isArray(n)) return false;
      const q=run(n);
      return q.up===r.up&&Math.abs(q.lo-r.lo)<=SAME_PLACE&&Math.abs(q.hi-r.hi)<=SAME_PLACE&&Math.min(q.b,r.b)-Math.max(q.a,r.a)>0;
    }).map(([n,j])=>({...run(n),j}));
    if(rings.length){ // what the outlines cover of its middle line
      const mid=(r.lo+r.hi)/2;
      let from=null;
      for(let t=r.a+12;t<r.b+25;t+=25){
        const inside=t<r.b&&inRings(r.up?[mid,t]:[t,mid]);
        if(inside&&from===null) from=t-12;
        if(!inside&&from!==null){on.push({a:from,b:t-13,j:-1});from=null;}
      }
    }
    on.sort((p,q)=>p.a-q.a);
    if(!on.length||Math.abs(on[0].a-r.a)>WALL_END||Math.abs(Math.max(...on.map(q=>q.b))-r.b)>WALL_END) continue;
    const opening=(from,to)=>openings.some(g=>{const [x,y,b,d]=g.at||[Math.min(g.line[0],g.line[2]),Math.min(g.line[1],g.line[3]),Math.max(g.line[0],g.line[2]),Math.max(g.line[1],g.line[3])], [s,e,lo,hi]=r.up?[y,d,x,b]:[x,b,y,d];return s<=from+150&&e>=to-150&&hi>r.lo-100&&lo<r.hi+100;});
    let end=on[0].b, whole=true;
    for(const q of on.slice(1)){
      if(q.a-end>WALL_GAP&&!opening(end,q.a)){whole=false;break;}
      end=Math.max(end,q.b);
    }
    if(!whole) continue;
    for(const q of on) if(q.j>=0) used.add(q.j);
    kept.push(o);
  }
  const inKept=p=>kept.some(w=>Array.isArray(w)?inBox(padded(w,30),p):pieces(w).some(leg=>alongside(p,leg,(w.thickness||100)/2+30,30)));
  for(const {path} of rings){ // an outline that the walls kept do not account for: a wall at an angle that is new
    const [x0,y0,x1,y1]=bounds(path);
    let on=0, all=0;
    for(let x=x0+25;x<x1;x+=50) for(let y=y0+25;y<y1;y+=50) if(insideRing(path,[x,y])){all++;if(inKept([x,y])) on++;}
    if(on<.8*all) untaken++;
  }
  const added=now.filter((n,j)=>!used.has(j)&&!closedRing(n));
  return {list:[...kept,...added],kept:kept.length-unseen,added:added.length,gone:old.length-kept.length,moved:0,unseen,untaken};
}
const placeOf=o=>o.line||o.at;
const sameSpot=(a,b,near)=>!a.line===!b.line&&(sameBox(placeOf(a),placeOf(b),near)||!!a.line&&sameBox(a.line,[...b.line.slice(2),...b.line.slice(0,2)],near));
// Glass along the same line, whose ends may differ as those of walls do.
function sameGlass(a,b){
  const run=([x,y,c,d])=>x===c?[0,x,Math.min(y,d),Math.max(y,d)]:y===d?[1,y,Math.min(x,c),Math.max(x,c)]:null, p=run(a.line), q=run(b.line);
  return p&&q?p[0]===q[0]&&Math.abs(p[1]-q[1])<=SAME_PLACE&&Math.abs(p[2]-q[2])<=WALL_END&&Math.abs(p[3]-q[3])<=WALL_END:sameSpot(a,b,SAME_PLACE);
}
// A drawing of the walls alone leaves a gap at each door and window. Where one that was there still has its gap, the
// wall runs through it again, as walls do here. One whose gap is now up to 400 mm along goes with its gap.
function joinedAcross(walls,openings){
  const list=walls.map(w=>Array.isArray(w)?[...w]:w), put=new Map();
  for(const exact of [true,false]) for(const o of openings){
    const at=o.at;
    if(!at||put.has(o)) continue;
    const k=at[3]-at[1]>at[2]-at[0]?1:0, long=at[k+2]-at[k];
    const row=list.filter(w=>Array.isArray(w)&&Math.abs(w[1-k]-at[1-k])<=SAME_PLACE&&Math.abs(w[3-k]-at[3-k])<=SAME_PLACE).sort((p,q)=>p[k]-q[k]);
    for(let i=0;i+1<row.length;i++){
      const p=row[i], q=row[i+1], a=p[k+2], b=q[k], wide=b-a;
      if(exact?Math.abs(a-at[k])>OPENING_END||Math.abs(b-at[k+2])>OPENING_END:Math.abs((a+b)/2-(at[k]+at[k+2])/2)>400||wide<long/2||wide>long*2) continue;
      const next=[...at];
      if(!exact){ // as wide as it was when the gap is, and in the middle of it; otherwise as wide as the gap
        next[k]=Math.abs(wide-long)<=200?Math.round((a+b-long)/2):a;
        next[k+2]=Math.abs(wide-long)<=200?next[k]+long:b;
      }
      put.set(o,exact?at:next);
      p[k+2]=q[k+2];
      list.splice(list.indexOf(q),1);
      break;
    }
  }
  return {list,put};
}
// The new list, with each one that was already there kept as it was. For doors and windows, one that only moved
// along keeps how it was set to open.
function keptOrNew(old,now,same,moves=false,stays=null){
  const used=new Set(), list=now.map(n=>{const i=old.findIndex((o,j)=>!used.has(j)&&same(o,n));if(i<0) return null;used.add(i);return old[i];});
  const kept=used.size, mid=o=>{const p=placeOf(o);return [(p[0]+p[2])/2,(p[1]+p[3])/2];}, tall=o=>{const p=placeOf(o);return Math.abs(p[3]-p[1])>Math.abs(p[2]-p[0]);};
  let moved=0;
  now.forEach((n,k)=>{
    if(list[k]) return;
    const c=moves&&mid(n), i=moves?old.findIndex((o,j)=>!used.has(j)&&!o.line===!n.line&&tall(o)===tall(n)&&Math.hypot(mid(o)[0]-c[0],mid(o)[1]-c[1])<=400):-1;
    if(i<0){list[k]=n;return;}
    used.add(i);moved++;
    // along its wall it goes where the new drawing has it; across the wall it stays in it as before
    const was=old[i].at, at=n.at&&(tall(n)?[was[0],n.at[1],was[2],n.at[3]]:[n.at[0],was[1],n.at[2],was[3]]), close=at&&sameBox(at,n.at,100);
    list[k]={...old[i],...(n.line?{line:n.line}:{at:close?at:n.at})};
  });
  // One that the new drawing does not show may stay: see revisedLevel.
  const unseen=stays?old.filter((o,j)=>!used.has(j)&&stays(o)):[];
  return {list:[...list,...unseen],kept,moved,added:now.length-used.size,gone:old.length-used.size-unseen.length,unseen:unseen.length};
}
// Where wall faces and the edge of the building are, along each axis.
function facesOf(level){
  const xs=level.outline.map(p=>p[0]), ys=level.outline.map(p=>p[1]);
  for(const w of level.walls){
    if(Array.isArray(w)){xs.push(w[0],w[2]);ys.push(w[1],w[3]);}
    else for(const [p,q] of pieces(w)){const t=(w.thickness||100)/2;if(Math.abs(p[0]-q[0])<1) xs.push(p[0]-t,p[0]+t);else if(Math.abs(p[1]-q[1])<1) ys.push(p[1]-t,p[1]+t);}
  }
  return [xs,ys];
}
// A dimension line stays when each end still meets a wall face or the edge of the building, or met none before, as
// one between two pieces of furniture. A size written on the new drawing is added where no line measures it yet.
function dimensionsKept(old,drawn,was,now){
  const met=([xs,ys],o)=>o.between?[[0,1],[2,3]].map(([i,j])=>nearFace(xs,o.between[i],30)!==null||nearFace(ys,o.between[j],30)!==null):(o.down||o.across).map(v=>nearFace(o.down?ys:xs,v,30)!==null);
  const kept=old.filter(o=>{const before=met(was,o);return met(now,o).every((on,i)=>on||!before[i]);});
  const same=(a,b)=>!a.between&&!b.between&&!a.down===!b.down&&sameBox(a.down||a.across,b.down||b.across,100);
  const added=drawn.filter(n=>!kept.some(o=>same(o,n)));
  return {list:[...kept,...added],gone:old.length-kept.length,added:added.length};
}
// The floor with the walls and openings of the new drawing, which is first moved onto the walls there were. Where the
// outer walls did not change the outline stays as it was, also one drawn wider than the walls. Otherwise it follows
// the new walls, and a single floor then moves so that the plan still starts at its top left corner. Nothing when
// the drawing does not line up with this floor.
function revisedLevel(level,spec,several){
  const onto=shiftOnto(level.walls,spec.walls);
  if(!onto) return null;
  const {dx,dy}=onto, put=o=>Array.isArray(o)?slide(o,dx,dy):o.path?{...o,path:o.path.map(([x,y])=>[x+dx,y+dy])}:o.line?{...o,line:slide(o.line,dx,dy)}:{...o,at:slide(o.at,dx,dy)};
  const drawnWalls=spec.walls.map(put), drawnDoors=(spec.doors||[]).map(put), drawnWindows=(spec.windows||[]).map(put), picture=!!spec.reference;
  const joined=picture?{list:drawnWalls,put:new Map()}:joinedAcross(drawnWalls,[...level.doors||[],...level.windows||[]]);
  const placed=o=>joined.put.has(o)&&joined.put.get(o)!==o.at?{...o,at:joined.put.get(o)}:o, oldDoors=(level.doors||[]).map(placed), oldWindows=(level.windows||[]).map(placed);
  const walls=wallsKept(level.walls,joined.list,[...drawnDoors,...drawnWindows,...oldDoors,...oldWindows]);
  // Glass walls are read from a picture, so there the new ones count. A drawing of the walls alone shows none: they stay.
  const parts=keptOrNew(level.partitions||[],(spec.partitions||[]).map(put),sameGlass,false,picture?null:()=>true);
  // A door or window that the new drawing does not show stays while it still sits in a wall. A picture does not show
  // every one, so those are named to be checked by eye. A drawing of the walls alone shows them as gaps. Where wall
  // is now drawn through one, a door goes, as a door is always a gap. A window stays to be checked: some drawings
  // draw their walls through the windows.
  const solid=o=>!!o.at&&drawnWalls.reduce((n,w)=>n+(Array.isArray(w)?Math.max(0,Math.min(o.at[2],w[2])-Math.max(o.at[0],w[0]))*Math.max(0,Math.min(o.at[3],w[3])-Math.max(o.at[1],w[1])):0),0)>=.8*(o.at[2]-o.at[0])*(o.at[3]-o.at[1]);
  const sits=o=>hosted(o,walls.list);
  const doors=keptOrNew(oldDoors,drawnDoors,(a,b)=>sameSpot(a,b,100),true,o=>sits(o)&&(picture||!solid(o))), windows=keptOrNew(oldWindows,drawnWindows,(a,b)=>sameSpot(a,b,100),true,sits);
  if(!picture){
    const settle=(c,old,was,check)=>{
      const moved=old.filter((o,i)=>o!==was[i]&&c.list.includes(o)).length, through=check?c.list.filter(solid).length:0;
      Object.assign(c,{moved:c.moved+moved,kept:c.kept+c.unseen-moved-through,unseen:through});
    };
    settle(doors,oldDoors,level.doors||[]);settle(windows,oldWindows,level.windows||[],true);settle(parts,[],[]);
  }
  // The outline is what the walls enclose. Where that cannot be worked out, as with walls at an angle, it stays while
  // the walls still fit in it, and is otherwise the box around them.
  const ringOf=list=>{const ring=footprint(list), box=ring&&spread({walls:list});return ring&&bounds(ring).every((v,i)=>Math.abs(v-box[i])<=1000)?ring:null;};
  const near=(a,b)=>a.every(p=>b.some(q=>sameBox(p,q,SAME_PLACE)));
  let outline=level.outline;
  if(walls.added||walls.gone){
    const was=ringOf(level.walls), now=ringOf(walls.list), box=spread({walls:walls.list}), [a,b,c,d]=bounds(level.outline);
    if(now){if(!(was&&near(was,now)&&near(now,was))) outline=now.map(p=>p.map(Math.round));}
    else if(box[0]<a-SAME_PLACE||box[1]<b-SAME_PLACE||box[2]>c+SAME_PLACE||box[3]>d+SAME_PLACE) outline=[[box[0],box[1]],[box[2],box[1]],[box[2],box[3]],[box[0],box[3]]].map(p=>p.map(Math.round));
  }
  let next={...level,outline,walls:walls.list};
  for(const [key,made] of [['doors',doors],['windows',windows],['partitions',parts]]) if(made.list.length||level[key]) next[key]=made.list; // an empty list is saved, a missing one is not
  const [a,b]=bounds(outline), [sx,sy]=several?[0,0]:[-a,-b];
  if(several&&(a<-1||b<-1)) throw Error('The revised floor would start '+(a<-1?'left of':'above')+' the corner of the building. That is not possible yet with several floors.');
  if(sx||sy) next=movedPlan(next,sx,sy);
  if(spec.reference){
    const {mm_per_px:k,origin_px:[i,j]}=spec.reference;
    next.reference={...spec.reference,origin_px:[i-(dx+sx)/k,j-(dy+sy)/k]};
  }
  const fresh=next.walls.filter((w,i)=>!level.walls.includes(walls.list[i]));
  return {next,shift:[sx,sy],put:[dx+sx,dy+sy],onto,fresh,counts:{walls,doors,windows,partitions:parts}};
}
// Furniture that walls or the edge of the building leave no room for.
function crowded(walls){
  return records().filter(o=>{
    if(o.key!=='items'||o.obj.type==='rug'||!o.w) return false;
    if(!withinOutline([o.x+5,o.y+5,o.x+o.w-5,o.y+o.h-5])) return true;
    const [a,b,c,d]=[o.x+40,o.y+40,o.x+o.w-40,o.y+o.h-40], mid=[o.x+o.w/2,o.y+o.h/2];
    return walls.some(w=>Array.isArray(w)?Math.min(c,w[2])>Math.max(a,w[0])&&Math.min(d,w[3])>Math.max(b,w[1]):pieces(w).some(([p,q])=>{const at=beside(mid,p,q);return at.off<=(w.thickness||100)/2&&at.along>0&&at.along<at.l;}));
  }).map(o=>o.i);
}
function applyRevision(spec){
  if(!plan.walls.length) throw Error('This floor has no walls to update yet. Choose New draft.');
  if(!spec.walls.length) throw Error('The new drawing has no walls yet. Detect its walls, or choose its wall layer, first.');
  const several=!!all.floors, made=revisedLevel(plan,spec,several);
  if(!made) throw Error('This drawing does not line up with the walls of this floor: too few of them match. Check its scale, or choose New draft.');
  const {next,shift:[sx,sy]}=made, model=sx||sy?movedModel(M,sx,sy):M;
  if(!simpleRing(next.outline)) throw Error('The outline of the new drawing crosses itself. Check its walls.');
  const inside=p=>insideRing(next.outline,p)||edgeDistance(next.outline,p)<1;
  if([...model.stairs.map(s=>s.hole),...model.voids.map(v=>v.ring)].some(ring=>!ring.every(inside))) throw Error('The stairs would lie outside the new drawing. Move them first.');
  if(liftsOn().some(({at:[x,y,b,d]})=>![[x+sx,y+sy],[b+sx,y+sy],[b+sx,d+sy],[x+sx,d+sy]].every(inside))) throw Error('The lift would lie outside the new drawing. Move it first.');
  const old=sx||sy?movedPlan(plan,sx,sy):plan, was=facesOf(old), before=next.dimensions||[], stood=new Set(crowded(plan.walls)); // what already stood in a wall is left alone
  const drawnBefore=roomsFound(old); // what the walls gave before: a room drawn another way was drawn so on purpose
  mode(false);
  remember();
  if(several) all.floors[floor]=next;
  else{
    all=next;models=[model];
    if(sheetModel) sheetModel=model;
  }
  plan=next;M=models[floor];
  syncShapes();
  const [px,py]=made.put, dims=dimensionsKept(before,placedDims(spec.dims||[],spec.left+px,spec.top+py),was,facesOf(plan));
  if(dims.list.length||plan.dimensions) plan.dimensions=dims.list;
  if(dims.list.some(o=>o.suffix)&&!(all.notes||[]).includes(UNSURE_NOTE)) all.notes=[...(all.notes||[]),UNSURE_NOTE];
  const alike=(a,b)=>JSON.stringify(roomRings(a))===JSON.stringify(roomRings(b)), wasDrawn=new Map(old.rooms.map((r,i)=>[r.name,[r,drawnBefore.rooms[i]]]));
  // The rooms as the walls now give them. A room that the new drawing did not touch stays as it was drawn, and a space
  // left without a room stays without one.
  const settled=()=>{
    const found=roomsFound(), count=plan.rooms.length;
    found.rooms=found.rooms.filter((r,i)=>i<count||!drawnBefore.rooms.slice(old.rooms.length).some(q=>alike(q,r))).map((r,i)=>{
      const [authored,drawn]=i<count&&wasDrawn.get(r.name)||[];
      return drawn&&r!==plan.rooms[i]&&drawn!==authored&&alike(r,drawn)?plan.rooms[i]:r;
    });
    found.changed=found.changed.filter(name=>{const i=plan.rooms.findIndex(r=>r.name===name);return found.rooms[i]!==plan.rooms[i];});
    found.added=found.added.filter(name=>found.rooms.slice(count).some(r=>r.name===name));
    found.lost=found.lost.filter(name=>!drawnBefore.lost.includes(name));
    return {...found,left:found.changed.length||found.added.length?takeRooms(found):[]};
  };
  const found=settled(), left=found.left;
  const written=(found.changed.length||found.added.length)&&spec.labels?.length?findRooms(plan,spec.labels.map(l=>({...l,at:[l.at[0]+px,l.at[1]+py]}))):[];
  // Rooms that were planned anew: a room whose name is written in another space of the new drawing goes there. What
  // stood in that space goes, unless its own name is written somewhere too. The other rooms then settle once more.
  const plain=s=>String(s).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim(), spaceOf=room=>written.find(w=>plain(w.name)===plain(room.name));
  const within=(room,space)=>insideRing(space.shape,roomCentre(room));
  const movers=plan.rooms.filter(r=>{const space=spaceOf(r);return space&&!within(r,space)&&r.ceiling===undefined;}), dropped=[];
  if(movers.length){
    const gone=new Set(movers.flatMap(r=>plan.rooms.filter(q=>q!==r&&!spaceOf(q)&&within(q,spaceOf(r)))));
    dropped.push(...[...gone].map(q=>q.name));
    plan.rooms=plan.rooms.filter(q=>!gone.has(q)).map(r=>movers.includes(r)?refitRoom(r,spaceOf(r).shape):r);
    if(all.tour) all.tour=all.tour.filter(t=>!dropped.includes(t));
    const again=settled(), now=new Set(plan.rooms.map(r=>r.name));
    found.changed=[...new Set([...found.changed,...movers.map(r=>r.name),...again.changed])].filter(name=>now.has(name));
    found.added=[...found.added,...again.added].filter(name=>now.has(name));
    found.lost=again.lost;
    left.push(...again.left.filter(name=>!left.includes(name)));
  }
  // The finishes on the walls of a room that went do not wait for another room of that name.
  const bare=gone=>{if(plan.wall_finishes) plan.wall_finishes=plan.wall_finishes.filter(f=>!gone.some(name=>String(name)===String(f.room)));};
  bare(dropped);
  // A room that is new takes the name written in it on the drawing.
  const names=new Set((all.floors||[all]).flatMap(f=>f.rooms.map(r=>String(r.name)))), renamed=[];
  for(const name of found.added){
    const i=plan.rooms.findIndex(r=>r.name===name), at=i<0?null:roomCentre(plan.rooms[i]), own=at&&written.find(r=>roomRings(r).some(ring=>insideRing(ring,at)))?.name;
    if(!own||/^Room \d+$/.test(own)||names.has(own)){renamed.push(name);continue;}
    names.add(own);renamed.push(own);
    plan.rooms[i]={...plan.rooms[i],name:own};
    if(all.tour) all.tour=all.tour.map(t=>t===name?own:t);
    if(plan.wall_finishes) plan.wall_finishes=plan.wall_finishes.map(f=>f.room===name?{...f,room:own}:f);
  }
  // A room that has no space of its own left and lies outside the new drawing goes.
  const out=outsideOf(plan).filter(name=>found.lost.includes(name));
  if(out.length&&out.length<plan.rooms.length){
    plan.rooms=plan.rooms.filter(r=>!out.includes(r.name));
    bare(out);
    if(all.tour) all.tour=all.tour.filter(t=>!out.includes(t));
  }
  // The tour starts in the first room when its starting point is no longer inside.
  const begins=floor===0?[models[0].start!==undefined?models[0].start:DATA.starts?.[0],all.start].filter(s=>s?.at):[];
  if(begins.some(s=>!inside(s.at))){
    const c=roomCentre(plan.rooms[0]).map(Math.round), start={at:c,look:[c[0],Math.max(0,c[1]-1000)]};
    models=models.map((m,i)=>i?m:{...m,start});
    if(sheetModel) sheetModel=models[0];
    M=models[floor];
    if(all.start) all.start=start;
  }
  selected='';layer='objects';tracing=false;firstPoint=null;
  show();$('fit').click();
  const lost=crowded(made.fresh).filter(i=>!stood.has(i)), {walls,doors,windows,partitions}=made.counts, list=n=>n.slice(0,4).join(', ')+(n.length>4?' and '+(n.length-4)+' more':'');
  const tally=(word,c)=>c.added||c.gone||c.moved||c.unseen?word+': '+[c.kept&&c.kept+' kept',c.added&&c.added+' new',c.moved&&c.moved+' moved',c.gone&&c.gone+' removed',c.unseen&&c.unseen+' not on the new drawing, kept to check'].filter(Boolean).join(', '):'';
  const done=found.changed.filter(n=>!left.includes(n)), still=found.lost.filter(n=>!out.includes(n));
  if(lost.length){pick(lost.map(i=>'items-'+i),'items-'+lost[0]);refresh();}
  const pieces_=lost.map(i=>records().find(o=>o.id==='items-'+i).name);
  $('hint').textContent=['Updated from '+spec.name,tally('walls',walls)||'walls as they were',walls.untaken?'walls at an angle are not taken from a drawing: draw the new '+(walls.untaken>1?'ones':'one')+' by hand':'',
    tally('glass walls',partitions),tally('doors',doors),tally('windows',windows),
    done.length?'rooms changed: '+list(done):'',renamed.length?'new rooms: '+list(renamed):'',out.length?'rooms removed, outside the new drawing: '+list(out):'',
    dropped.length?'rooms removed, another room is named in their place: '+list(dropped):'',
    still.length?'no space of their own found for: '+list(still):'',left.length?'left as they were, because of their ceiling: '+list(left):'',
    dims.gone?dims.gone+(dims.gone>1?' dimensions':' dimension')+' removed':'',dims.added?dims.added+(dims.added>1?' dimensions':' dimension')+' added':'',
    lost.length?countOf(lost.length)+' no longer '+(lost.length>1?'fit':'fits')+' and '+(lost.length>1?'are':'is')+' selected: '+list(pieces_):''].filter(Boolean).join(' · ');
}
