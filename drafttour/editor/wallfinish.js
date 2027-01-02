// Finishes on walls: for a room, for one wall or for part of one. Where each one runs is worked out here as
// drafttour/wall_finishes.py does it, so that the 3D view follows the draft. The layer places and changes them.
const WALL_FINISH=DATA.wallFinishes;                       // kinds: name, colour, roughness, repeat in metres, thickness
let wallFinishTool=null, wallFinishLast={};
const wallFinishKind=f=>WALL_FINISH.kinds[f.kind||'paint'];

// The part of the line p + dir × u, for u from lo to hi, that is inside a ring whose corners all point outwards.
function wfClip(ring,p,dir,lo,hi){
  const turn=Math.sign(ring.reduce((n,[x,y],i)=>{const [c,d]=ring[(i+1)%ring.length];return n+x*d-c*y;},0))||1;
  for(const [i,[x,y]] of ring.entries()){
    const [c,d]=ring[(i+1)%ring.length], side=turn*((c-x)*(p[1]-y)-(d-y)*(p[0]-x)), rate=turn*((c-x)*dir[1]-(d-y)*dir[0]);
    if(Math.abs(rate)<1e-9){if(side<0) return null;continue;}
    if(rate>0) lo=Math.max(lo,-side/rate);
    else hi=Math.min(hi,-side/rate);
  }
  return hi-lo>1e-6?[lo,hi]:null;
}
const wfWithout=(spans,cut)=>cut?spans.flatMap(([a,b])=>[[a,Math.min(b,cut[0])],[Math.max(a,cut[1]),b]].filter(([a,b])=>b-a>=1)):spans;
function wfMerge(spans){
  const out=[];
  for(const [a,b] of spans.slice().sort((p,q)=>p[0]-q[0]||p[1]-q[1])){
    if(out.length&&a<=out.at(-1)[1]+1) out.at(-1)[1]=Math.max(out.at(-1)[1],b);
    else out.push([a,b]);
  }
  return out;
}
// Fewer, larger rectangles for the same cells: each is [from, to, low, high].
function wfBoxes(cells){
  const tall=new Map(), wide=new Map(), order=(p,q)=>p[0]-q[0]||p[1]-q[1]||p[2]-q[2];
  for(const [u0,u1,z0,z1] of cells.slice().sort(order)){               // first up each column
    const key=u0+' '+u1, col=tall.get(key)||tall.set(key,{u0,u1,spans:[]}).get(key);
    if(col.spans.length&&Math.abs(col.spans.at(-1)[1]-z0)<.01) col.spans.at(-1)[1]=z1;
    else col.spans.push([z0,z1]);
  }
  for(const {u0,u1,spans} of [...tall.values()].sort((p,q)=>p.u0-q.u0||p.u1-q.u1)) for(const [z0,z1] of spans){   // then along the wall
    const key=z0+' '+z1, row=wide.get(key)||wide.set(key,{z0,z1,spans:[]}).get(key);
    if(row.spans.length&&Math.abs(row.spans.at(-1)[1]-u0)<.01) row.spans.at(-1)[1]=u1;
    else row.spans.push([u0,u1]);
  }
  return [...wide.values()].flatMap(({z0,z1,spans})=>spans.map(([u0,u1])=>[u0,u1,z0,z1]));
}
// The rectangles without what the cuts cover.
function wfLess(rects,cuts){
  if(!cuts.length) return rects;
  const marks=k=>[...new Set([...rects,...cuts].flatMap(r=>r.slice(k,k+2)))].sort((a,b)=>a-b), us=marks(0), zs=marks(2), cells=[];
  const hit=(list,u,z)=>list.some(r=>r[0]<=u&&u<=r[1]&&r[2]<=z&&z<=r[3]);
  for(let i=0;i<us.length-1;i++) for(let j=0;j<zs.length-1;j++){
    const u=(us[i]+us[i+1])/2, z=(zs[j]+zs[j+1])/2;
    if(hit(rects,u,z)&&!hit(cuts,u,z)) cells.push([us[i],us[i+1],zs[j],zs[j+1]]);
  }
  return wfBoxes(cells);
}
const wfRing=(pose,[x,y,b,d])=>pose?posedBox(pose,[x,y,b,d]):[[x,y],[b,y],[b,d],[x,d]];
// Every solid wall as a ring, with its height where it stops below the ceiling. A window fills its place in a wall.
function wfWalls(){
  const {boxes,parts}=openWalls([]);
  return [...boxes.map(box=>({ring:wfRing(null,box)})),...parts.map(p=>({ring:posedBox(p.pose,p.box),height:p.height})),
    ...(plan.windows||[]).map(o=>{const at=flat(o), w=at?{at}:upright(o);return {ring:wfRing(w.pose,w.at)};})];
}
// What a finish leaves free: each door up to the height of doors, each window from its sill to its head. It runs on beside the curve of an arch, and the 3D view cuts it there.
function wfOpenings(){
  const stands=uneven()?.base, doors=allDoors().map(o=>{const g=doorGeometry(o), arch=archable(o,'doors')?doorArch(o):undefined;const base=stands?.[(plan.doors||[]).indexOf(o)]||0;return {ring:wfRing(g.pose,g.hole),z0:base,z1:base+(o.height??M.doorH)-(arch?.rise||0),arch};});
  const free=(plan.windows||[]).some(o=>o.shape)&&curtainFree();
  const windows=(plan.windows||[]).map(o=>{const at=flat(o), form=windowForm(o,free);return {...(at?{...o,at}:upright(o)),form};})
    .map(o=>({form:o.form,ends:o.form&&wfEnds(o),ring:wfRing(o.pose,o.at),z0:o.sill??(o.glazed?100:900),z1:windowHeights(o)[1]-(o.arch?windowArch(o).rise:0),arch:o.arch?windowArch(o):undefined}));
  return [...doors,...windows,...nichesHere().map(v=>{const arch=archOf(v,nicheLong(v));return {ring:wfRing(null,v.at),z0:nicheSill(v),z1:nicheHead(v)-(arch?.rise||0),arch};})];
}
// The two ends of an opening on the plan, along the middle of its wall.
const wfEnds=({pose,at:[a,b,c,d]})=>{const v=!pose&&vertical([a,b,c,d]), q=v?[[(a+c)/2,b],[(a+c)/2,d]]:[[a,(b+d)/2],[c,(b+d)/2]];return pose?q.map(([x,y])=>posedBox(pose,[x,y,x,y])[0]):q;};
// The faces of walls along the line from a to b that look towards n: [from, to, how far towards n, height of the wall].
function wfFaces(walls,a,b,n){
  const long=Math.hypot(b[0]-a[0],b[1]-a[1]), t=[(b[0]-a[0])/long,(b[1]-a[1])/long], found=new Map();
  for(const w of walls) w.ring.forEach((p,i)=>{
    const r=w.ring[(i+1)%w.ring.length], e=[r[0]-p[0],r[1]-p[1]], size=Math.hypot(...e);
    if(size<1||Math.abs(t[0]*e[1]-t[1]*e[0])>.02*size) return;                       // not along the line
    const off=(p[0]-a[0])*n[0]+(p[1]-a[1])*n[1];
    if(Math.abs(off)>WALL_FINISH.near) return;
    if(!insideRing(w.ring,[(p[0]+r[0])/2-n[0]*WALL_FINISH.inside,(p[1]+r[1])/2-n[1]*WALL_FINISH.inside])) return;   // the wall is not behind this face
    const us=[dot([p[0]-a[0],p[1]-a[1]],t),dot([r[0]-a[0],r[1]-a[1]],t)].sort((x,y)=>x-y), u0=Math.max(us[0],0), u1=Math.min(us[1],long);
    if(u1-u0<1) return;
    let open=[[u0,u1]];                                                                // what another wall stands against is no face
    const out=[a[0]+n[0]*(off+1),a[1]+n[1]*(off+1)];
    for(const other of walls) if(other!==w&&open.length) open=wfWithout(open,wfClip(other.ring,out,t,u0,u1));
    const key=Math.round(off)+' '+(w.height??''), face=found.get(key)||found.set(key,{off:Math.round(off),height:w.height,spans:[]}).get(key);
    face.spans.push(...open);
  });
  return [...found.values()].flatMap(({off,height,spans})=>wfMerge(spans).map(([u0,u1])=>[u0,u1,off,height]));
}
// The edges of a room that walls can stand along: [from, to, the way into the room].
function wfRoomLines(room){
  const rings=roomRings(room), out=[];
  for(const ring of rings) ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length], long=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(long<10) return;
    const way=[(b[0]-a[0])/long,(b[1]-a[1])/long], mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];
    const s=insideRing(ring,[mid[0]+way[1]*20,mid[1]-way[0]*20])?1:-1, n=[s*way[1],-s*way[0]];
    let open=[[0,long]];                                                               // not where another part of the room goes on
    for(const other of rings) if(other!==ring&&open.length) open=wfWithout(open,wfClip(other,[a[0]-n[0],a[1]-n[1]],way,0,long));
    for(const [u0,u1] of open) out.push([[a[0]+way[0]*u0,a[1]+way[1]*u0],[a[0]+way[0]*u1,a[1]+way[1]*u1],n]);
  });
  return out;
}
// A finish with round corners or an edge is a board: its corners in the order of WALL_FINISH.corners, and one board on
// each stretch of wall it covers, as board() in wall_finishes.py gives it.
const wfCorners=f=>{const list=[f.corners||[]].flat();return WALL_FINISH.corners.map(c=>list.includes(c));};
const wfIsBoard=f=>!!f.edge||wfCorners(f).some(Boolean);
function wfBoard(f,a,b,low,high,left,right){
  const [tl,tr,bl,br]=wfCorners(f), r=wfCorners(f).some(Boolean)?Math.min(f.radius??WALL_FINISH.radius,gapTo(a,b)/Math.max(1,tl+tr,bl+br),(high-low)/Math.max(1,tl+bl,tr+br)):0;
  return [...[...a,...b].map(v=>Math.round(v*10)/10),low,high,Math.round(r*10)/10,left,right];
}
// The squares at its round corners: [from, to, low, high, on the right, at the top].
const wfRounds=(f,[u0,u1],[,,,,low,high,r])=>[[false,true],[true,true],[false,false],[true,false]].filter((_,i)=>wfCorners(f)[i])
  .map(([right,top])=>[right?u1-r:u0,right?u1:u0+r,top?high-r:low,top?high:low+r,right,top]);
// Where every finish of this floor runs: runs [x, y, x, y, low, high] with the room on the right, the ends of a glow, the
// area, the lines it follows and the way into the room. A finish that cannot be placed says why. cap: no higher than this.
function wallFinishRuns(cap=Infinity,list=plan.wall_finishes||[]){
  const walls=wfWalls(), openings=wfOpenings(), placed=[], tenth=v=>Math.round(v*10)/10, {inside}=WALL_FINISH;
  const out=list.map((f,i)=>({f,i,runs:[],glows:[],boards:[],area:0,lines:[],note:''}));
  for(const q of out){
    const {f}=q, room=plan.rooms.find(r=>String(r.name)===String(f.room));
    if(!room||!wallFinishKind(f)){q.note=room?'This kind of finish is not known':'There is no room called '+f.room;continue;}
    const up=room.level||0, most=Math.min(M.ceil,(f.to??Infinity)+up), low=(f.from??0)+up, high=Math.min(most,cap);     // from the floor of the room
    const curve=f.line&&curveUnder(f.line);
    if(curve&&f.glow){q.note='A glow goes on a straight wall';continue;}
    if(curve&&wfIsBoard(f)){q.note='Round corners and an edge go on a straight wall';continue;}
    if(curve) q.lines=curveLines(curve,f.line,wfRoomLines(room));
    else if(f.line){
      const a=f.line.slice(0,2), b=f.line.slice(2), long=Math.hypot(b[0]-a[0],b[1]-a[1]), way=[(b[0]-a[0])/long,(b[1]-a[1])/long];
      if(!(long>=10)){q.note='Its two ends need to be apart';continue;}
      let n=f.face&&unit[f.face];
      if(!n){                                              // the faces beside the line that look into the room: the nearer side, if both do
        const sides=[];
        for(const s of [1,-1]){
          const m=[s*way[1],-s*way[0]], seen=wfFaces(walls,a,b,m).filter(([u0,u1,off])=>{
            const p=[a[0]+way[0]*(u0+u1)/2+m[0]*(off+20),a[1]+way[1]*(u0+u1)/2+m[1]*(off+20)];
            return inRoom(room,p)||inRoom(room,[p[0]+m[0]*inside,p[1]+m[1]*inside]);
          });
          if(seen.length) sides.push([Math.min(...seen.map(face=>Math.abs(face[2]))),m]);
        }
        if(!sides.length||sides.length===2&&sides[0][0]===sides[1][0]){
          q.note=sides.length?'It is between two faces of a thin wall · Move it onto one of them':'It is not on a wall of '+room.name;continue;
        }
        n=sides.sort((x,y)=>x[0]-y[0])[0][1];
      }
      q.lines=[[a,b,n]];
    }else q.lines=wfRoomLines(room);
    if(high-low<1) continue;                               // above what is drawn
    let got=0;
    for(const [a,b,n] of q.lines){
      const t=[n[1],-n[0]], long=Math.hypot(b[0]-a[0],b[1]-a[1]), way=[(b[0]-a[0])/long,(b[1]-a[1])/long];
      for(const [u0,u1,off,height] of wfFaces(walls,a,b,n)){
        const ends=[u0,u1].map(u=>[a[0]+way[0]*u+n[0]*off,a[1]+way[1]*u+n[1]*off]), c=dot(ends[0],n), U=ends.map(p=>dot(p,t)).sort((x,y)=>x-y);
        const top=Math.min(high,height??Infinity), behind=[n[0]*(c-inside),n[1]*(c-inside)];
        if(top-low<1) continue;
        const cuts=openings.filter(o=>!o.form).map(o=>{const hit=wfClip(o.ring,behind,t,U[0],U[1]);return hit&&[tenth(hit[0]),tenth(hit[1]),o.z0,o.z1];}).filter(Boolean);
        const rects=wfLess([[tenth(U[0]),tenth(U[1]),low,top]],cuts);
        if(!rects.length) continue;
        const curves=openings.filter(o=>o.arch).map(o=>{const hit=wfClip(o.ring,behind,t,U[0]-1e5,U[1]+1e5);return hit&&{a:hit[0],wide:hit[1]-hit[0],...o};}).filter(Boolean);
        const forms=openings.filter(o=>o.form&&wfClip(o.ring,behind,t,U[0],U[1])).map(o=>{const [p,q]=o.ends.map(e=>dot(e,t)), way=q>p?1:-1;return o.form.map(([u,z])=>[p+way*u,o.z0+z]);});  // the 3D view cuts these out
        let cut=[], r=0;
        if(wfIsBoard(f)){
          const free=[U[0]-20,U[1]+20].map(u=>inRoom(room,[t[0]*u+n[0]*(c+20),t[1]*u+n[1]*(c+20)]));
          const board=wfBoard(f,...U.map(u=>[t[0]*u+n[0]*c,t[1]*u+n[1]*c]),low,Math.min(most,height??Infinity),...free);
          q.boards.push(board);cut=wfRounds(f,U,board);r=board[6];
        }
        const [tl,tr,bl,br]=wfCorners(f);
        placed.push({cut,curves,forms,q,face:n.map(v=>Math.round(v*1000)/1000)+' '+Math.round(c),n,c,rects});got++;
        const round=r;
        if(f.glow) q.glows.push(...U.map((u,k)=>{const s=k?1:-1, r=v=>Math.round(v*1e4)/1e4;
          return [tenth(t[0]*u+n[0]*c),tenth(t[1]*u+n[1]*c),low+round*(k?br:bl),Math.min(high,most-round*(k?tr:tl)),s*r(t[0]),s*r(t[1]),r(n[0]),r(n[1])];}));
      }
    }
    if(!got) q.note=f.line?'No wall is along it':room.name+' has no walls along its edges';
  }
  placed.forEach(({q,face,n,c,rects,curves,cut,forms},k)=>{                 // a later finish on the same face covers this one
    const t=[n[1],-n[0]];
    for(const [u0,u1,z0,z1] of wfLess(rects,placed.slice(k+1).filter(p=>p.face===face&&p.q!==q).flatMap(p=>wfLess(p.rects,p.cut.map(s=>s.slice(0,4)))))){
      if(u1-u0<5||z1-z0<5) continue;
      q.runs.push([tenth(t[0]*u0+n[0]*c),tenth(t[1]*u0+n[1]*c),tenth(t[0]*u1+n[0]*c),tenth(t[1]*u1+n[1]*c),z0,z1]);
      q.area+=(u1-u0)*(z1-z0)/1e6;
      for(const form of forms) q.area-=shapeArea(form,u0,u1,z0,z1)/1e6;
      for(const [a,b,low,high,right,top] of cut){         // less what is outside a round corner
        const r=b-a, p=Math.max(a,u0), step=(Math.min(b,u1)-p)/64;
        if(step<=0) continue;
        for(let j=0;j<64;j++){
          const v=p+step*(j+.5)-a, far=r-Math.sqrt(Math.max(0,r*r-(right?v:r-v)**2));
          q.area-=Math.max(0,top?Math.min(z1,high)-Math.max(z0,high-far):Math.min(z1,low+far)-Math.max(z0,low))*step/1e6;
        }
      }
      for(const {a,wide,arch,z1:spring} of curves){         // less what is open below the curve
        const from=Math.max(a,u0), step=(Math.min(a+wide,u1)-from)/64;
        if(z1<=spring||step<=0) continue;
        for(let i=0;i<64;i++) q.area-=Math.max(0,Math.min(z1,spring+archHeight(arch,wide,from+step*(i+.5)-a))-z0)*step/1e6;
      }
    }
  });
  return out;
}
// What the 3D view and a tour made here draw: each finish that has runs, as web.py gives them.
function wallFinishData(cap=Infinity){
  return [...wallFinishRuns(cap).filter(q=>q.runs.length).map(({f,runs,glows,boards})=>wallFinishLook(f,runs,glows,boards)),...nicheLinings(cap)];
}
// How far a piece that hangs on a wall is drawn into the room, to be in front of the finish there: as wall_finishes.in_front works it out.
function inFront(item,finishes){
  const a=(item.angle||0)*Math.PI/180, [x,y]=[[0,1],[1,0],[0,-1],[-1,0]][item.turn], hx=x*Math.cos(a)-y*Math.sin(a), hy=x*Math.sin(a)+y*Math.cos(a), foot=item.above_floor+(item.lift||0);
  let most=0;
  for(const f of finishes) for(const [x0,y0,x1,y1,low,high] of f.runs){
    const out=f.deep+(WALL_FINISH.out[f.kind]||0), long=Math.hypot(x1-x0,y1-y0), tx=(x1-x0)/long, ty=(y1-y0)/long, px=item.x-x0, py=item.d-y0;
    if(hy*tx-hx*ty<.99) continue;
    const u=px*tx+py*ty, gap=py*tx-px*ty-item.l/2;
    if(gap>-WALL_FINISH.near&&gap<out&&u+item.w/2>10&&u-item.w/2<long-10&&low<foot+WALL_FINISH.tall&&foot<high) most=Math.max(most,out-gap);
  }
  return most>(item.l>200?item.l/5:Math.min(15,item.l/5))?[most,hx,hy]:[0,hx,hy];
}
function hangInFront(items){
  const hung=items.filter(i=>i.type==='wall_light'||typeof i.model==='string'&&typeof DATA.catalog[i.model]?.hangs==='number');
  if(!hung.length||!plan.wall_finishes?.length&&!plan.niches?.length) return;
  const finishes=wallFinishData(), u=uneven(), tenth=v=>Math.round(v*10)/10;
  for(const i of hung){
    const [far,x,y]=inFront({...i,lift:u?liftUnder(u,i):0},finishes);
    if(far){i.x=tenth(i.x+x*far);i.d=tenth(i.d+y*far);}
  }
}
function wallFinishLook(f,runs,glows=[],boards=[]){
    const kind=f.kind||'paint', [,colour,rough,repeat,deep]=wallFinishKind(f), color=String(f.color||colour).toLowerCase();
    const pattern=f.pattern??(kind==='wallpaper'&&!f.image?'stripes':undefined);
    const d={kind,color,rough,deep:Math.max(deep,f.glow?WALL_FINISH.glow:0,boards.length?WALL_FINISH.board:0),runs};
    if(WALL_FINISH.flat.includes(kind)&&kind!=='paint') d.finish={kind:f.image?'custom':pattern||kind,color,
      scale:f.scale??(pattern?(kind==='tile'?WALL_FINISH.tiles:WALL_FINISH.patterns)[pattern]:f.image?1:repeat),rotation:f.rotation??((finishPhotos[kind]?.like||kind)==='wood'?90:0),...(f.image?{image:f.image}:{})};
    if(DATA.tilings[kind]){d.finish=laidFinish({...d.finish,second:f.second});d.color=d.finish.color;}
    if(glows.length) d.glow=glows;
    if(boards.length) d.board={corners:wfCorners(f),spans:boards,...(f.edge?{edge:WALL_FINISH.edges[f.edge]}:{})};
    return d;
}

// ---------- the layer: each finish is a band beside its wall. Finishes of one room stand in their order, the later ones further in
const wallFinishEntries=()=>(plan.wall_finishes||[]).map((obj,i)=>({id:'wf-'+i,i,obj,finish:true,
  name:'WF'+(i+1)+' · '+(wallFinishKind(obj)?.[0]||title(String(obj.kind)))+' · '+obj.room+(obj.line?'':' · every wall')}));
const wallFinishHint='Drag an end of a finish along its wall · A finish for every wall of a room stays with the room';
// The edge of the room that a finish with a line lies on: how far it reaches before and after the start of the line, along it.
function wallFinishHost(f){
  const room=plan.rooms.find(r=>String(r.name)===String(f.room)), [x,y,b,d]=f.line, long=Math.hypot(b-x,d-y), way=[(b-x)/long,(d-y)/long];
  for(const [p,q] of room?wfRoomLines(room):[]){
    const size=Math.hypot(q[0]-p[0],q[1]-p[1]), us=[p,q].map(e=>dot([e[0]-x,e[1]-y],way)).sort((m,n)=>m-n);
    if(Math.abs(way[0]*(q[1]-p[1])-way[1]*(q[0]-p[0]))>.02*size||Math.abs((p[0]-x)*way[1]-(p[1]-y)*way[0])>WALL_FINISH.near) continue;
    if(us[0]<long/2&&us[1]>long/2) return us;
  }
  return null;
}
function shiftWallFinish(o,handle,dx,dy){
  if(!o.obj.line) return false;
  const [x,y,b,d]=o.obj.line, long=Math.hypot(b-x,d-y), way=[(b-x)/long,(d-y)/long], along=dx*way[0]+dy*way[1];
  const [lo,hi]=wallFinishHost(o.obj)||[-Infinity,Infinity];
  let u0=0, u1=long;
  if(handle==null){const s=Math.max(Math.min(lo,0),Math.min(Math.max(hi,long)-long,along));u0+=s;u1+=s;}   // the whole of it slides along the wall
  else if(Number(handle)===0) u0=Math.max(Math.min(lo,0),Math.min(long-100,along));
  else u1=Math.min(Math.max(hi,long),Math.max(100,long+along));
  const line=[x+way[0]*u0,y+way[1]*u0,x+way[0]*u1,y+way[1]*u1].map(v=>Math.round(v*10)/10);
  plan.wall_finishes[o.i]={...o.obj,line};
  return String(line)!==String(o.obj.line)||!!handle;       // an arrow key across the wall moves nothing
}
function syncWallFinish(o){
  const q=wallFinishRuns()[o.i], long=o.obj.line&&Math.hypot(o.obj.line[2]-o.obj.line[0],o.obj.line[3]-o.obj.line[1]);
  $('selection').textContent=q.note?q.note+' · It is left out of the tour':(long?Math.round(long)+' mm of wall · ':'')+q.area.toFixed(2)+' m²';
  (o.obj.line||[]).forEach((n,i)=>{if($('wf'+i)) $('wf'+i).value=n;});
}
function wallFinishFields(o){
  const f=o.obj, kind=f.kind||'paint', colour=wallFinishKind(f)?.[1]||'#e9e2d6', own=()=>plan.wall_finishes[o.i];
  const number=(name,id,v)=>'<label>'+name+'<input id="'+id+'" type="number" data-mm step="any" value="'+v+'"></label>';
  const pick=(id,list,now)=>'<select id="'+id+'">'+list.map(([v,text])=>'<option value="'+escapeText(v)+'"'+(v===now?' selected':'')+'>'+escapeText(text)+'</option>').join('')+'</select>';
  $('fields').innerHTML='<label>Finish'+pick('wfKind',Object.entries(WALL_FINISH.kinds).map(([k,v])=>[k,v[0]]),kind)+'</label>'+
    (kind==='wallpaper'?'<label>Pattern'+pick('wfPattern',[...Object.keys(WALL_FINISH.patterns).map(k=>[k,title(k)]),...(f.image?[['','Its own picture']]:[])],f.image?'':f.pattern||'stripes')+'</label>':'')+
    (kind==='tile'?'<label>Pattern'+pick('wfPattern',[['','Square'],...Object.keys(WALL_FINISH.tiles).map(k=>[k,title(k)])],f.pattern||'')+'</label>':'')+
    '<label>Colour<input id="wfColor" type="color" value="'+escapeText(f.color||colour)+'"></label>'+
    (DATA.tilings[kind]?'<label>Second colour<input id="wfSecond" type="color" value="'+escapeText(f.second||DATA.tilings[kind].second)+'"></label>':'')+
    '<div class="serviceGrid">'+number('From the floor','wfFrom',f.from??0)+number('Up to','wfTo',f.to??M.ceil)+'</div>'+
    (f.line?'<div class="serviceGrid">'+f.line.map((n,i)=>number(['X','Y','End X','End Y'][i],'wf'+i,n)).join('')+'</div>'+
      (kind==='panels'?'':'<fieldset id="wfCorners"><legend>Round corners</legend>'+WALL_FINISH.corners.map((c,i)=>'<label class="magnet"><input type="checkbox" data-corner="'+c+'"'+(wfCorners(f)[i]?' checked':'')+'>'+title(c)+'</label>').join('')+'</fieldset>'+
        (wfCorners(f).some(Boolean)?number('Radius','wfRadius',f.radius??WALL_FINISH.radius):''))+
      '<label>Edge'+pick('wfEdge',[['','None'],...Object.keys(WALL_FINISH.edges).map(k=>[k,title(k)])],f.edge||'')+'</label>'+
      '<label class="magnet"><input type="checkbox" id="wfGlow"'+(f.glow?' checked':'')+'>Light behind its two ends</label>'+
      '<div class="row"><button id="wfWhole">Whole wall</button><button id="wfTop">Show on top</button></div>':
      '<label>Room'+pick('wfRoom',plan.rooms.map(r=>[String(r.name),String(r.name)]),String(f.room))+'</label><button id="wfTop">Show on top</button>')+
    '<button id="remove">Delete wall finish</button>';
  syncWallFinish(o);
  const mark=o.name.split(' · ')[0], update=(next,said)=>{edit(()=>{plan.wall_finishes[o.i]=next;});sayDone(said||mark+' updated');};
  const refuse=said=>{fields();sayWrong(said);};
  $('wfKind').onchange=()=>{                               // a pattern, a repeat and a turn belong to the kind they were chosen for, and so does a colour that was its own
    const {pattern,image,scale,rotation,color,second,...rest}=own(), next=$('wfKind').value;
    wallFinishLast={kind:next};
    if(next==='panels'){delete rest.corners;delete rest.radius;}   // its frames are square
    update({...rest,kind:next,...(color&&color!==colour?{color}:{}),...(second&&DATA.tilings[next]?{second}:{})},mark+' is '+WALL_FINISH.kinds[next][0].toLowerCase());
  };
  if($('wfPattern')) $('wfPattern').onchange=()=>{
    const {image,...rest}=own(), pattern=$('wfPattern').value;
    if(!pattern&&kind==='wallpaper') return;               // its own picture stays
    const {pattern:was,scale,...plain}=rest;               // the repeat was that of the other pattern
    wallFinishLast={...wallFinishLast,kind,pattern:pattern||undefined};
    update(pattern?{...(kind==='tile'?plain:rest),pattern}:plain);
  };
  $('wfColor').onchange=()=>{wallFinishLast={kind,...wallFinishLast,color:$('wfColor').value};update({...own(),color:$('wfColor').value});};
  if($('wfSecond')) $('wfSecond').onchange=()=>update({...own(),second:$('wfSecond').value});
  for(const id of ['wfFrom','wfTo']) $(id).onchange=()=>{
    const low=$('wfFrom').valueAsNumber, high=$('wfTo').valueAsNumber, {from,to,...rest}=own();
    if(!(low>=0&&low<high&&high<=M.ceil)) return refuse('Heights are above the floor, from 0 to the ceiling at '+M.ceil+' mm, with the first below the second');
    update({...rest,...(low?{from:low}:{}),...(high<M.ceil?{to:high}:{})});
  };
  (f.line||[]).forEach((n,i)=>$('wf'+i).onchange=()=>{
    const line=own().line.slice();line[i]=$('wf'+i).valueAsNumber;
    if(!line.every(Number.isFinite)||Math.hypot(line[2]-line[0],line[3]-line[1])<10) return refuse('Use numbers, and two ends that are apart');
    update({...own(),line});
  });
  if($('wfCorners')) $('wfCorners').onchange=()=>{
    const {corners,radius,...rest}=own(), on=[...$('wfCorners').querySelectorAll('input:checked')].map(q=>q.dataset.corner);
    update(on.length?{...rest,corners:on,...(radius?{radius}:{})}:rest);
  };
  if($('wfRadius')) $('wfRadius').onchange=()=>{
    const v=$('wfRadius').valueAsNumber, {radius,...rest}=own();
    if(!(v>=20&&v<=3000)) return refuse('Use a radius from 20 to 3000 mm. A smaller board takes as much as fits');
    update(v===WALL_FINISH.radius?rest:{...rest,radius:v});
  };
  if($('wfEdge')) $('wfEdge').onchange=()=>{const {edge,...rest}=own(), v=$('wfEdge').value;update(v?{...rest,edge:v}:rest,v?mark+' has a strip of '+v+' along its free sides':mark+' has no edge');};
  if(f.line){
    $('wfGlow').onchange=()=>{const {glow,...rest}=own();update($('wfGlow').checked?{...rest,glow:true}:rest,$('wfGlow').checked?mark+' stands off the wall, with light behind its two ends':mark+' is flat on the wall');};
    $('wfWhole').onclick=()=>{
      const host=wallFinishHost(own()), [x,y,b,d]=own().line, long=Math.hypot(b-x,d-y), way=[(b-x)/long,(d-y)/long];
      if(!host) return refuse('It is not along an edge of '+f.room+' · Drag its ends');
      update({...own(),line:[x+way[0]*host[0],y+way[1]*host[0],x+way[0]*host[1],y+way[1]*host[1]].map(v=>Math.round(v*10)/10)},'It covers the wall from end to end');
    };
  }else $('wfRoom').onchange=()=>update({...own(),room:plan.rooms.find(r=>String(r.name)===$('wfRoom').value).name});
  $('wfTop').disabled=o.i===plan.wall_finishes.length-1;
  $('wfTop').onclick=()=>edit(()=>{
    const list=plan.wall_finishes;
    list.push(...list.splice(o.i,1));selected='wf-'+(list.length-1);
    sayDone('Where finishes meet, the last one in the list shows');
  });
  $('remove').onclick=()=>edit(()=>{plan.wall_finishes.splice(o.i,1);selected='';});
}
function wallFinishStatus(){
  const found=wallFinishRuns(), off=found.filter(q=>q.note).length, area=found.reduce((n,q)=>n+q.area,0);
  $('wfCount').textContent=found.length?found.length+(found.length>1?' finishes':' finish')+' · '+area.toFixed(1)+' m²'+(off?' · '+off+' not on a wall':''):'No wall finishes on this floor';
  $('wfStop').hidden=!wallFinishTool;
  for(const k of ['room','wall']) $('wf-'+k).setAttribute('aria-pressed',String(wallFinishTool?.type===k));
  $('wfPrompt').textContent=wallFinishTool?.type==='room'?'Tap inside a room · Every wall of it gets the finish':wallFinishTool?'Tap a wall from inside its room · Then drag the ends for part of the wall':
    'Add a finish, or select one on the plan. Where two meet, the later one shows.';
}
function wallFinishPick(e){
  const p=point(e), at=[p.x,p.y], reach=Math.max(450,30/drawing.getScreenCTM().a);
  let room=plan.rooms.find(r=>inRoom(r,at)), line=null;
  if(wallFinishTool.type==='room'){
    if(!room){$('wfPrompt').textContent='Tap inside a room.';return;}
  }else{
    let best=null;                                         // the nearest edge of a room, of the room under the pointer first
    for(const r of plan.rooms) for(const [a,b] of wfRoomLines(r)){
      const {l,along,off}=beside(at,a,b), gap=Math.hypot(off,Math.max(0,-along,along-l));
      if(gap<reach&&(!best||(r===room)>(best.room===room)||(r===room)===(best.room===room)&&gap<best.gap)) best={room:r,a,b,gap};
    }
    if(!best){$('wfPrompt').textContent='Tap closer to a wall of a room.';return;}
    room=best.room;line=[...best.a,...best.b].map(v=>Math.round(v*10)/10);
    if(!wallFinishRuns(Infinity,[{room:room.name,line}])[0].runs.length){$('wfPrompt').textContent='There is no wall along that side of '+room.name+'.';return;}
  }
  wallFinishTool=null;
  edit(()=>{
    const list=plan.wall_finishes??=[];
    selected='wf-'+list.length;
    list.push({room:room.name,...(line?{line}:{}),...wallFinishLast});
  });
  const made=wallFinishKind(plan.wall_finishes.at(-1))[0].toLowerCase();
  sayDone(line?'Drag an end to cover part of the wall · It is '+made+' until you choose another finish':'Every wall of '+room.name+' has '+made+' · Choose another finish in the panel');
}
function wallFinishOverlay(px){
  const found=wallFinishRuns(), before=new Map(), wide=Math.max(40,5*px);
  const text=(x,y,s,color)=>`<text x="${x}" y="${y}" fill="${color}" font-family="sans-serif" font-size="${11*px}" font-weight="bold" text-anchor="middle" dominant-baseline="central" stroke="white" stroke-width="${3*px}" paint-order="stroke" pointer-events="none">${escapeText(s)}</text>`;
  const art=found.map(q=>{
    const {f,i}=q, id='wf-'+i, active=id===selected, rank=before.get(String(f.room))||0, inset=wide*(.8+1.3*Math.min(rank,3));
    before.set(String(f.room),rank+1);
    const lost=q.note&&f.line&&!q.lines.length, low=f.from??0, seen=new Set();
    const lines=lost?[[f.line.slice(0,2),f.line.slice(2),[0,0]]]:f.line||q.note?q.lines:q.runs.filter(r=>!(r[4]>low&&r[4]>=M.doorH)&&!seen.has(String(r.slice(0,4)))&&seen.add(String(r.slice(0,4))))
      .map(([x,y,b,d])=>{const long=Math.hypot(b-x,d-y);return [[x,y],[b,d],[(y-d)/long,(b-x)/long]];});      // not where it only passes over a door
    const drawn=lines.map(([a,b,n])=>[[a[0]+n[0]*inset,a[1]+n[1]*inset],[b[0]+n[0]*inset,b[1]+n[1]*inset],n]), path=drawn.map(([a,b])=>`M${a}L${b}`).join('');
    if(!path) return [active,''];
    const edge=q.note?'#bd3638':active?'#96532c':'#1d1b19', fill=q.note?'#f3b8b4':f.color||wallFinishKind(f)[1];
    const [a,b,n]=drawn.reduce((m,l)=>Math.hypot(l[1][0]-l[0][0],l[1][1]-l[0][1])>Math.hypot(m[1][0]-m[0][0],m[1][1]-m[0][1])?l:m), place=f.line?.5:[.5,.3,.7,.15][rank%4];   // marks of one room stand apart
    let svg=`<path d="${path}" stroke="transparent" stroke-width="${Math.max(wide,18*px)}"/><path d="${path}" stroke="${edge}" stroke-width="${wide+(active?5:2.5)*px}" ${q.note?'stroke-dasharray="'+9*px+' '+5*px+'"':''}/>`+
      `<path d="${path}" stroke="${fill}" stroke-width="${wide}" pointer-events="none"/>`+text(a[0]+(b[0]-a[0])*place+n[0]*(wide/2+11*px),a[1]+(b[1]-a[1])*place+n[1]*(wide/2+11*px),'WF'+(i+1)+(q.note?' !':''),edge);
    if(active&&f.line) drawn[0].slice(0,2).forEach(([x,y],k)=>{svg+=`<circle data-handle="${k}" cx="${x}" cy="${y}" r="${7*px}" fill="white" stroke="#96532c" stroke-width="${2*px}" style="cursor:move"/>`;});
    return [active,`<g data-id="${id}" fill="none" stroke-linecap="butt"><title>${escapeText(wallFinishEntries()[i].name)}</title>${svg}</g>`];
  });
  return art.sort((p,q)=>p[0]-q[0]).map(p=>p[1]).join('');
}
function setupWallFinishes(){
  for(const k of ['room','wall']) $('wf-'+k).onclick=()=>{wallFinishTool=wallFinishTool?.type===k?null:{type:k};selected='';refresh();};
  $('wfStop').onclick=()=>{wallFinishTool=null;refresh();};
}

// A finish goes with its wall. When a wall that runs straight across or down is moved or made thicker, the finishes on its
// faces move as far. Undo and a new floor bring their own finishes, so show() forgets what was seen.
let wallFinishSeen=null;
function settleWallFinishes(){
  const was=wallFinishSeen, text=JSON.stringify(plan.walls);
  wallFinishSeen={text,walls:structuredClone(plan.walls),ids:plan.walls.map(w=>w.id)};
  if(!was||was.text===text||!plan.wall_finishes?.length) return;
  plan.wall_finishes.forEach((f,i)=>{
    const room=plan.rooms.find(r=>String(r.name)===String(f.room));
    if(!f.line||!room) return;
    const k=f.line[0]===f.line[2]?0:f.line[1]===f.line[3]?1:null;                       // the face holds this coordinate of the line
    if(k===null) return;
    const at=f.line[k], lo=Math.min(f.line[1-k],f.line[3-k]), hi=Math.max(f.line[1-k],f.line[3-k]), centre=roomCentre(room)[k];
    for(const [n,old] of was.walls.entries()){
      const next=was.ids[n]===undefined?was.walls.length===plan.walls.length&&plan.walls[n]:plan.walls.find(w=>w.id===was.ids[n]); // the same wall: one that was deleted moves the others up in the list
      if(!Array.isArray(old)||!Array.isArray(next)||String(old)===String(next)||old[1-k]>=hi||old[3-k]<=lo) continue;
      const face=centre<(old[k]+old[k+2])/2?k:k+2, slide=next[1-k]-old[1-k], moved=f.line.slice();   // the face that the room sees
      if(Math.abs(old[face]-at)>WALL_FINISH.near) continue;
      for(const j of [k,k+2]) moved[j]+=next[face]-old[face];
      if(slide===next[3-k]-old[3-k]) for(const j of [1-k,3-k]) moved[j]+=slide;          // the wall slid along itself
      if(String(moved)===String(f.line)||!wallFinishRuns(Infinity,[{...f,line:moved}])[0].runs.length) continue;
      plan.wall_finishes[i]={...f,line:moved};
      return;
    }
  });
}
