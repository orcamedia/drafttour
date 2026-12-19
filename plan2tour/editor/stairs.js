// Same local coordinates and step allocation as stairs.build. Length runs
// along the first flight, side runs towards the second flight.
function staircase({at,up,shape='straight',turn='right',width},rise){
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
  return {at,flights,landings,rails,line,foot,head,rise,width:w,hole,symbol,going};
}

// Leave a gap in the upper guard rail where the last flight arrives.
function stairOpening({hole,line,width}){
  const rails=[],exit=line.at(-1);
  hole.forEach((p,i)=>{
    const q=hole[(i+1)%hole.length],{l,along,off}=beside(exit,p,q);
    if(off>1||along<0||along>l){rails.push([...p,...q]);return;}
    const at=t=>p.map((v,j)=>v+(q[j]-v)*t/l);
    if(along-width/2>150) rails.push([...p,...at(along-width/2)]);
    if(l-along-width/2>150) rails.push([...at(along+width/2),...q]);
  });
  return {ring:hole,rails};
}
