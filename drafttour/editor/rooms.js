// The rooms of a new draft from a picture: the spaces its walls, glass walls and doors close off, each traced
// and laid against the faces around it, and named from the largest words written inside it. A space with two
// room names in it, as a waiting area open to a workspace, is cut in two where it is narrowest between them.
// labels: [{text, at:[x, y] in mm, tall: height of the letters in mm}]
function findRooms(plan,labels=[]){
  const ring=plan.outline, [x0,y0,x1,y1]=bounds(ring);
  const cell=Math.max(25,Math.sqrt((x1-x0)*(y1-y0)/1.2e6)), nx=Math.ceil((x1-x0)/cell)+2, ny=Math.ceil((y1-y0)/cell)+2;
  const at=(i,j)=>j*nx+i, ci=x=>Math.floor((x-x0)/cell)+1, cj=y=>Math.floor((y-y0)/cell)+1;
  const closed=new Uint8Array(nx*ny), xs=ring.map(p=>p[0]), ys=ring.map(p=>p[1]);
  const block=([a,b,c,d])=>{ // every cell it touches
    for(let j=Math.max(0,cj(b));j<=Math.min(ny-1,cj(d-.01));j++) for(let i=Math.max(0,ci(a));i<=Math.min(nx-1,ci(c-.01));i++) closed[at(i,j)]=1;
    xs.push(a,c);ys.push(b,d);
  };
  const stroke=(p,q,thick)=>{ // a line, as small squares along it
    const n=Math.max(1,Math.ceil(Math.hypot(q[0]-p[0],q[1]-p[1])/(cell/2))), r=Math.max(thick/2,cell*.3);
    for(let k=0;k<=n;k++){const x=p[0]+(q[0]-p[0])*k/n, y=p[1]+(q[1]-p[1])*k/n;block([x-r,y-r,x+r,y+r]);xs.pop();xs.pop();ys.pop();ys.pop();}
    if(p[0]===q[0]) xs.push(p[0]);
    if(p[1]===q[1]) ys.push(p[1]);
  };
  for(const w of plan.walls) if(Array.isArray(w)) block(w); else for(let k=1;k<w.path.length;k++) stroke(w.path[k-1],w.path[k],w.thickness||150);
  for(const o of [...plan.doors||[],...plan.windows||[]]) if(o.at) block(o.at); else if(o.line) stroke(o.line.slice(0,2),o.line.slice(2),60);
  for(const o of plan.partitions||[]) stroke(o.line.slice(0,2),o.line.slice(2),40);
  for(let j=0;j<ny;j++) for(let i=0;i<nx;i++) if(!insideRing(ring,[x0+(i-.5)*cell,y0+(j-.5)*cell])) closed[at(i,j)]=1;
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
  // Names: words that read as a name, not a size or a note; a name has at most three words. Reading sometimes
  // runs words together, as OPENWORKSPACE: those are parted where every part is a word known on plans.
  const named=text=>{
    const t=text.trim().replace(/([A-Za-z])(\d)/g,'$1 $2').split(/\s+/).map(planWords).join(' ');
    const letters=(t.match(/[A-Za-z]/g)||[]).length;
    if(letters<3||t.split(/\s+/).length>3||letters<t.replace(/\s/g,'').length*.6||/\d\s*[×x]\s*\d|\bmm\b|desks?\b|seats?\b|^\W/i.test(t)) return null;
    return t.toLowerCase().replace(/(^|\s)\S/g,c=>c.toUpperCase());
  };
  const faces=[[...new Set(xs)],[...new Set(ys)]];
  splitNamed(labels,named,{piece,pieces,nx,ny,at,ci,cj,cell,x0,y0,faces});
  const rooms=[];
  for(const [id,{start,count}] of pieces.entries()){
    if(count*cell*cell<1e6) continue; // under a square metre: a gap, not a room
    const si=start%nx, sj=(start-si)/nx, corners=traceCells((i,j)=>i>=0&&j>=0&&i<nx&&j<ny&&piece[at(i,j)]===id,si,sj,4*nx*ny);
    let shape=corners&&onFaces(corners.map(([i,j])=>[x0+(i-1)*cell,y0+(j-1)*cell]),...faces,1.5*cell);
    if(shape&&plan.walls.some(w=>!Array.isArray(w))) shape=straighter(shape,cell); // steps along walls at an angle become a slope
    if(!shape||!simpleRing(shape)) continue;
    const words=labels.filter(l=>insideRing(shape,l.at)), [a,b,c,d]=bounds(shape), m=cell*1.5;
    const door=(plan.doors||[]).some(o=>{const [p,q,r,t]=o.at||bounds([o.line.slice(0,2),o.line.slice(2)]);return p<=c+m&&r>=a-m&&q<=d+m&&t>=b-m;});
    if(!door&&!words.some(l=>named(l.text))) continue; // shut off and nameless, as a shower behind a screen: not a room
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
    return {name,shape:r.shape};
  });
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
// A ring with runs of small steps drawn as straight slopes: points closer than reach to the line through their
// neighbours are left out, as long as the ring stays clear of itself.
function straighter(ring,cell){
  const reach=Math.max(cell,70), step=Math.max(cell*3,200);
  let out=ring.slice(), changed=true;
  while(changed&&out.length>4){
    changed=false;
    for(let i=0;i<out.length&&out.length>4;i++){
      const a=out[(i+out.length-1)%out.length], p=out[i], b=out[(i+1)%out.length];
      const long=Math.hypot(b[0]-a[0],b[1]-a[1]), off=Math.abs((b[0]-a[0])*(a[1]-p[1])-(a[0]-p[0])*(b[1]-a[1]))/Math.max(long,1e-9);
      const short=Math.max(Math.hypot(p[0]-a[0],p[1]-a[1]),Math.hypot(b[0]-p[0],b[1]-p[1]))<=step;
      if(off<=reach&&short){const next=out.filter((_,k)=>k!==i);if(simpleRing(next)){out=next;changed=true;i--;}}
    }
  }
  return out.map(([x,y])=>[Math.round(x),Math.round(y)]);
}
