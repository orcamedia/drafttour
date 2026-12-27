// Steps around a post, the same as stairs.spiral.
const spiralPost=60,spiralLast=50;
function spiralStair({at,up,turn='right',leave},rise){
  const f=unit[up],s=turn==='left'?-1:1,out=leave?unit[leave]:f.map(v=>-v),[x,y,b,d]=at;
  const c=[(x+b)/2,(y+d)/2],r=Math.min(b-x,d-y)/2,rad=Math.PI/180;
  if(!at.every(Number.isFinite)||!(r>=600)) throw Error('Spiral stairs need at least 1200 by 1200 mm.');
  const ties=rise/200,n=Math.max(3,ties%2===.5?Math.floor(ties):Math.round(ties)),way=spiralPost+(r-spiralPost)*.6;
  const start=Math.atan2(0-f[1],0-f[0])/rad,base=((s*(Math.atan2(out[1],out[0])/rad-start))%360+360)%360;
  let best=null;
  for(const sweep of [base,base+360]){
    if(sweep<180||sweep>360&&rise*360/sweep<1990) continue;
    const deep=rad*(sweep-spiralLast/2)/(n-1.5)*way;
    if(!best||best[1]<190) best=[sweep,deep];
  }
  if(!best||best[1]<120) throw Error('Make the spiral wider, or let people walk off on another side.');
  const [sweep,going]=best,step=(sweep-spiralLast/2)/(n-1.5),k=rise/n,m=Math.ceil(sweep/15);
  const point=(deg,q=r)=>[c[0]+q*Math.cos((start+s*deg)*rad),c[1]+q*Math.sin((start+s*deg)*rad)];
  const line=[[...point(0),0],...Array.from({length:m+1},(_,i)=>{const t=sweep*i/m;return [...point(t,way),Math.min(rise,k+(rise-k)*t/(sweep-spiralLast/2))];}),[...point(sweep),rise]];
  const hole=Array.from({length:36},(_,i)=>[c[0]+r*Math.cos(i*10*rad),c[1]+r*Math.sin(i*10*rad)]);
  const rails=[],end=sweep+spiralLast/2,symbol=[];
  for(let i=1;i<n-1;i++) rails.push([...point(step*(i-.5)),k*(i+.5),...point(step*(i+.5)),Math.min(rise,k*(i+1.5))]);
  rails.push([...point(end,spiralPost),rise,...point(end),rise]);
  const loop=ring=>ring.forEach((p,i)=>symbol.push([...p,...ring[(i+1)%ring.length]]));
  loop(Array.from({length:36},(_,i)=>point(i*10)));loop(Array.from({length:8},(_,i)=>point(i*45,spiralPost)));
  for(const t of [...Array.from({length:n},(_,i)=>step*(i-.5)),end]) symbol.push([...point(t,spiralPost),...point(t)]);
  line.slice(1).forEach(([u,v],i)=>{if(gapTo([u,v],line[i])>1) symbol.push([line[i][0],line[i][1],u,v]);});
  const last=line.at(-1),dx=Math.cos((start+s*sweep)*rad),dy=Math.sin((start+s*sweep)*rad);
  for(const sign of [-1,1]) symbol.push([last[0],last[1],last[0]-160*dx+sign*90*dy,last[1]-160*dy-sign*90*dx]);
  return {at,flights:[],landings:[],rails,line,foot:point(0,r+350),head:point(sweep,r+350),rise,width:r-spiralPost,hole,symbol,going,
    spiral:{c,r,post:spiralPost,start,way:s,step,n,sweep,last:spiralLast}};
}
// Same local coordinates and step allocation as stairs.build. Length runs
// along the first flight, side runs towards the second flight.
function staircase({at,up,shape='straight',turn='right',width,leave,color},rise){
  if(shape==='spiral') return spiralStair({at,up,turn,leave},rise);
  const f=unit[up],k=turn==='right'?1:-1,r=[-f[1]*k,f[0]*k];
  const [x,y,b,d]=at, L=f[0]?b-x:d-y,W=f[0]?d-y:b-x;
  const origin=[f[0]+r[0]<0?b:x,f[1]+r[1]<0?d:y];
  const point=(a,s)=>origin.map((v,i)=>v+a*f[i]+s*r[i]);
  const rect=(a,c,s,t)=>bounds([point(a,s),point(c,t)]);
  const dir=v=>faces.find(name=>dot(unit[name],v)===1);
  const rounded=v=>v%2===.5?Math.floor(v):Math.round(v); // Python rounds ties to even
  const n=Math.max(2,rounded(rise/175));
  const w=shape==='u'?(W-100)/2:shape==='l'?width??Math.min(1000,W/2,L/2):W;
  const g=shape==='straight'?L:L-w,h=shape==='l'?W-w:g;
  if(!at.every(Number.isFinite)||!(w>=600&&g>0&&h>0&&W>0))
    throw Error('Allow at least 600 mm per flight and space for the landing.');
  const first=shape==='straight'?n:shape==='u'?Math.floor(n/2):Math.max(1,Math.min(n-1,rounded(n*g/(g+h))));
  const going=Math.min(g/first,h/(n-first));
  if(going<120) throw Error('Lengthen the staircase to fit '+n+' steps.');
  const z=rise*first/n,flights=[{rect:rect(0,g,0,w),dir:up,h0:0,h1:z,n:first}];
  const landings=[],line=[],rails=[],symbol=[];
  const add=(a,s,v)=>line.push([...point(a,s),v]);
  const rail=(a,s,v,c,t,u)=>rails.push([...point(a,s),v,...point(c,t),u]);
  add(0,w/2,0);add(g,w/2,z);
  for(const s of [0,w]) rail(0,s,0,g,s,z);
  if(shape!=='straight'){
    const end=shape==='u'?W:w;
    landings.push({rect:rect(g,L,0,end),h:z});
    rail(g,0,z,L,0,z);rail(L,0,z,L,end,z);
    add(L-w/2,w/2,z);
    if(shape==='u'){
      flights.push({rect:rect(0,g,W-w,W),dir:dir(f.map(v=>-v)),h0:z,h1:rise,n:n-first});
      add(L-w/2,W-w/2,z);add(g,W-w/2,z);add(0,W-w/2,rise);
      rail(g,W,z,L,W,z);
      for(const s of [W-w,W]) rail(g,s,z,0,s,rise);
    }else{
      flights.push({rect:rect(g,L,w,W),dir:dir(r),h0:z,h1:rise,n:n-first});
      add(L-w/2,w,z);add(L-w/2,W,rise);
      for(const a of [g,L]) rail(a,w,z,a,W,rise);
    }
  }
  const hole=(shape==='l'?[[0,0],[L,0],[L,W],[g,W],[g,w],[0,w]]:[[0,0],[L,0],[L,W],[0,W]]).map(([a,s])=>point(a,s));
  for(const {rect:[a,c,e,j],dir,n} of flights){
    for(let i=1;i<n;i++){
      const u=a+(e-a)*i/n,v=c+(j-c)*i/n;
      symbol.push(unit[dir][0]?[u,c,u,j]:[a,v,e,v]);
    }
  }
  hole.forEach((p,i)=>symbol.push([...p,...hole[(i+1)%hole.length]]));
  line.slice(1).forEach(([u,v],i)=>symbol.push([line[i][0],line[i][1],u,v]));
  const end=(p,q,amount)=>p.slice(0,2).map((a,i)=>a+(a-q[i])*amount/Math.hypot(p[0]-q[0],p[1]-q[1]));
  const last=line.at(-1),prev=line.at(-2),foot=end(line[0],line[1],350),head=end(last,prev,350);
  const [a,c]=end(last,prev,-160),[dx,dy]=unit[flights.at(-1).dir];
  for(const sign of [-1,1]) symbol.push([last[0],last[1],a+sign*dy*90,c-sign*dx*90]);
  return {at,flights,landings,rails,line,foot,head,rise,width:w,hole,symbol,going,...(color&&{color})};
}

// Leave a gap in the upper guard rail where the last flight arrives.
function stairOpening({hole,line,width,color,spiral:q},shut=()=>false){
  if(q){ // all around, except where you walk off
    const free=360-q.last,m=Math.round(free/15),at=t=>{const a=(q.start+q.way*(q.sweep+q.last/2+free*t/m))*Math.PI/180;return [q.c[0]+q.r*Math.cos(a),q.c[1]+q.r*Math.sin(a)];};
    return {ring:hole,rails:Array.from({length:m},(_,i)=>[...at(i),...at(i+1)]).filter(r=>!shut(r.slice(0,2),r.slice(2)))};
  }
  const rails=[],exit=line.at(-1);
  hole.forEach((p,i)=>{
    const q=hole[(i+1)%hole.length],{l,along,off}=beside(exit,p,q);
    if(shut(p,q)) return;
    if(off>1||along<0||along>l){rails.push([...p,...q]);return;}
    const at=t=>p.map((v,j)=>v+(q[j]-v)*t/l);
    if(along-width/2>150) rails.push([...p,...at(along-width/2)]);
    if(l-along-width/2>150) rails.push([...at(along+width/2),...q]);
  });
  return {ring:hole,rails,...(color&&{color})};
}

// Whether a side of the stairs runs along a wall or a window, for more than 60% of it and within 80 mm. It needs no rail there, as in stairs.py.
function alongWall(p,q){
  const boxes=[...boxWalls(),...(plan.windows||[]).map(o=>flat(o)).filter(Boolean)], slanted=plan.walls.filter(w=>!Array.isArray(w)), n=50;
  let hits=0;
  for(let i=0;i<n;i++){
    const [x,y]=p.slice(0,2).map((v,k)=>v+(q[k]-v)*(i+.5)/n);
    if(boxes.some(([a,b,c,d])=>Math.hypot(Math.max(a-x,0,x-c),Math.max(b-y,0,y-d))<=80)||
      slanted.some(w=>pieces(w).some(([a,b])=>{const {l,along}=beside([x,y],a,b),t=Math.max(0,Math.min(1,along/l));return Math.hypot(x-a[0]-(b[0]-a[0])*t,y-a[1]-(b[1]-a[1])*t)<=(w.thickness||100)/2+80;}))) hits++;
  }
  return hits>.6*n;
}
// The stairs and the openings of this floor with rails only on their open sides, for the walls as they are now.
function openSides(){
  const stairs=M.stairs.map((s,i)=>{
    const spec=plan.stairs?.[i];
    if(!spec||s.spiral) return s;
    try{return {...s,rails:staircase(spec,s.rise).rails.filter(r=>!alongWall(r.slice(0,2),r.slice(3,5)))};}catch{return s;}
  });
  const below=models[floor-1]?.stairs||[], voids=M.voids.some(v=>v.open)?M.voids:M.voids.map((v,i)=>below[i]?{...v,rails:stairOpening(below[i],alongWall).rails}:v);
  return {stairs,voids};
}
