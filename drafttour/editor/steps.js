// Stairs in an image: thin lines at even distances are steps, and steps side by side are a flight. The rules
// for putting flights together are those of drafttour/dxf_stairs.py. Sizes are in mm.
const stepDepth=[170,400], flightWidth=[600,2600];

// Thin lines that run across (or down) the page: {at, from, to}. They stop where they meet a wall.
function thinLines(ink,w,h,sx,sy,down){
  const [length,depth,mm,across]=down?[h,w,sy,sx]:[w,h,sx,sy], at=(u,v)=>down?u*w+v:v*w+u;
  const most=Math.max(3,Math.ceil(40/across)), bridge=Math.max(2,Math.round(120/mm)), least=500/mm;
  const thin=new Uint8Array(ink.length);
  for(let u=0;u<length;u++) for(let v=0;v<depth;v++){
    if(!ink[at(u,v)]) continue;
    const from=v;
    while(v<depth&&ink[at(u,v)]) v++;
    if(v-from<=most) for(let k=from;k<v;k++) thin[at(u,k)]=1;
  }
  const lines=[];
  let open=[];
  for(let v=0;v<depth;v++){
    const now=[];
    for(let u=0;u<length;u++){
      if(!thin[at(u,v)]) continue;
      const from=u;
      let last=u;
      for(let blank=0;++u<length&&u-last<=bridge;){ // over a line that crosses this one, or a speck
        if(thin[at(u,v)]) last=u;
        blank=ink[at(u,v)]?0:blank+1;
        if(blank>2) break;
      }
      u=last+1;
      if(last+1-from>=least) now.push({from,to:last+1});
    }
    const next=[];
    for(const r of now){
      const same=open.find(o=>Math.min(o.to,r.to)-Math.max(o.from,r.from)>.8*Math.min(o.to-o.from,r.to-r.from));
      if(same){same.bottom=v+1;same.from=Math.min(same.from,r.from);same.to=Math.max(same.to,r.to);next.push(same);}
      else{const line={...r,top:v,bottom:v+1};lines.push(line);next.push(line);}
    }
    open=next;
  }
  return lines.map(l=>({at:(l.top+l.bottom)/2*across,from:l.from*mm,to:l.to*mm}));
}

// The longest row of evenly spaced positions. Text or a break line may hide one or two.
function ladder(at,slack){
  let best=[], most=0;
  for(let i=0;i<at.length;i++) for(let j=i+1;j<at.length;j++){
    const step=at[j]-at[i];
    if(step<stepDepth[0]) continue;
    if(step>stepDepth[1]) break;
    const run=[at[i],at[j]];
    let k=1,hidden=0;
    while(true){
      const mean=(run.at(-1)-run[0])/k;
      const find=n=>at.filter(p=>p>run.at(-1)+step/2&&Math.abs(p-run.at(-1)-mean*n)<=slack).sort((p,q)=>Math.abs(p-run.at(-1)-mean*n)-Math.abs(q-run.at(-1)-mean*n))[0];
      let next=find(1);
      if(next===undefined&&hidden<2&&run.length>3){next=find(2);if(next!==undefined){hidden++;k++;}}
      if(next===undefined) break;
      run.push(next);k++;
    }
    if(run.length-hidden>most){most=run.length-hidden;best=run;best.steps=run.length+hidden;}
  }
  return best;
}

// Whether a side of the flight is drawn and ends here, so that this is the last step.
const sideEnds=(side,[lo,hi],end,lines)=>lines.some(l=>side.some(s=>Math.abs(l.at-s)<60)&&Math.min(l.to,hi)-Math.max(l.from,lo)>.6*(hi-lo)&&Math.min(Math.abs(l.from-end),Math.abs(l.to-end))<60);

// v: the steps run down the page, so people walk across it.
function findFlights(lines,slack){
  const every=[], shared=(p,q)=>Math.max(0,Math.min(p[1],q[1])-Math.max(p[0],q[0]));
  for(const v of [0,1]){
    const usable=lines[v].filter(l=>l.to-l.from>=flightWidth[0]&&l.to-l.from<=flightWidth[1]).sort((a,b)=>a.at-b.at);
    const tried=[];
    for(const {from,to} of usable){
      const near=Math.max(60,.08*(to-from));
      if(tried.some(t=>Math.abs(t[0]-from)<near/2&&Math.abs(t[1]-to)<near/2)) continue;
      tried.push([from,to]);
      let own=usable.filter(l=>Math.abs(l.from-from)<=near&&Math.abs(l.to-to)<=near);
      if(own.length>200) continue;
      for(let more=0;more<4&&own.length>=4;more++){ // several flights can be in line
        const run=ladder(own.map(l=>l.at),slack), part=own.filter(l=>l.at>=run[0]-1&&l.at<=run.at(-1)+1);
        if(run.length<4) break;
        own=own.filter(l=>!part.includes(l));
        if(run.length>26) continue;
        // The first or last one can be part of a longer line, such as the side of the next flight.
        const step=(run.at(-1)-run[0])/(run.steps-1), ends=lines[v].filter(l=>l.from<=from+near&&l.to>=to-near).map(l=>l.at);
        for(const way of [-1,1]){
          const goal=(way<0?run[0]:run.at(-1))+way*step, end=ends.find(p=>Math.abs(p-goal)<=slack);
          if(end===undefined||sideEnds([from,to],[run[0],run.at(-1)],way<0?run[0]:run.at(-1),lines[1-v])) continue;
          if(way<0) run.unshift(end); else run.push(end);
          run.steps++;
        }
        const lo=run[0],hi=run.at(-1), between=part.filter(l=>l.at>lo&&l.at<hi).length;
        if(between>run.length*1.35) continue; // boards or a hatch, with more lines than steps
        const mine=part.filter(l=>run.includes(l.at)), mid=(key,k)=>mine.map(l=>l[key]).sort((a,b)=>a-b)[Math.floor(k*(mine.length-1))];
        const side=[mid('from',.5),mid('to',.5)];
        // Tiles have lines at even distances both ways. Stairs have a walking line and perhaps a rail.
        const crossing=new Set(lines[1-v].filter(l=>l.at>side[0]+80&&l.at<side[1]-80&&shared([l.from,l.to],[lo,hi])>.6*(hi-lo)).map(l=>Math.round(l.at/60)));
        if(crossing.size>4) continue;
        every.push({v,step,n:run.steps,side,lo,hi,rect:v?[lo,side[0],hi,side[1]]:[side[0],lo,side[1],hi]});
      }
    }
  }
  const size=r=>(r[2]-r[0])*(r[3]-r[1]), both=(r,q)=>shared([r[0],r[2]],[q[0],q[2]])*shared([r[1],r[3]],[q[1],q[3]]), out=[];
  for(const f of every.sort((a,b)=>b.n-a.n||(a.side[1]-a.side[0])-(b.side[1]-b.side[0])))
    if(!out.some(g=>both(f.rect,g.rect)>.1*Math.min(size(f.rect),size(g.rect)))) out.push(f);
  return out;
}

// The far edge of the landing of a U: a line or wall across both flights, closed at the sides.
function landingEdge(shot,v,side,end,way,wide){
  const {ink,w,h,sx,sy}=shot;
  const dark=(along,across)=>{
    const [x,y]=v?[along/sx,across/sy]:[across/sx,along/sy],i=Math.floor(x),j=Math.floor(y);
    return i>=0&&j>=0&&i<w&&j<h&&ink[j*w+i];
  };
  const pixel=v?sx:sy;
  for(let t=.4*wide;t<1.9*wide;t+=pixel){
    let hits=0;
    for(let k=1;k<30;k++) hits+=Number(dark(end+way*t,side[0]+(side[1]-side[0])*k/30));
    if(hits<21) continue;
    const closed=side.map(s=>{
      let n=0;
      for(let k=1;k<20;k++) for(let o=-70;o<=70;o+=v?sy:sx) if(dark(end+way*t*k/20,s+o)){n++;break;}
      return n/19;
    });
    return {at:end+way*t,closed:Math.min(...closed)};
  }
  return null;
}

function joinFlights(flights,lines,shot){
  const over=(p,q)=>Math.min(p[1],q[1])-Math.max(p[0],q[0]);
  const cover=(...rs)=>[Math.min(...rs.map(r=>r[0])),Math.min(...rs.map(r=>r[1])),Math.max(...rs.map(r=>r[2])),Math.max(...rs.map(r=>r[3]))];
  const wide=f=>f.side[1]-f.side[0];
  const straight=f=>({shape:'straight',v:f.v,at:[...f.rect],n:f.n,flights:[f]});
  function uShape(f,g,at){
    const side=[Math.min(f.side[0],g.side[0]),Math.max(f.side[1],g.side[1])],lo=Math.min(f.lo,g.lo),hi=Math.max(f.hi,g.hi),w=Math.min(wide(f),wide(g));
    const ends=[[lo,-1],[hi,1]].map(([end,way])=>{
      const edge=landingEdge(shot,f.v,side,end,way,w);
      return edge&&{...edge,fit:(edge.closed>.5?1:0)-Math.abs(Math.abs(edge.at-end)/w-1)}; // the sides may be open, then about as deep as a flight
    });
    const far=!!ends[1]&&(!ends[0]||ends[1].fit>=ends[0].fit), edge=ends[far?1:0];
    if(!edge||edge.fit<-.4) return null;
    at[(far?3:1)-f.v]=edge.at;
    return {shape:'u',v:f.v,at,n:f.n+g.n,flights:[f,g],far};
  }
  function pair(f,g){
    if(f.v===g.v){
      if(over(f.side,g.side)>.8*Math.max(wide(f),wide(g))){
        if(Math.max(f.lo,g.lo)-Math.min(f.hi,g.hi)>1800) return null;
        return {...straight(f),at:cover(f.rect,g.rect),n:f.n+g.n,flights:[f,g],note:'the landing halfway is left out'};
      }
      if(over(f.side,g.side)<-500||over(f.side,g.side)>100||over([f.lo,f.hi],[g.lo,g.hi])<.5*Math.min(f.hi-f.lo,g.hi-g.lo)) return null;
      return f.n+g.n>26?null:uShape(f,g,cover(f.rect,g.rect)); // more is two storeys
    }
    const [p,q]=f.v?[g,f]:[f,g], c=[p.side[0],q.side[0],p.side[1],q.side[1]]; // where the two would cross
    const beside=r=>{
      const dx=Math.max(r[0]-c[2],c[0]-r[2],0),dy=Math.max(r[1]-c[3],c[1]-r[3],0);
      const inside=Math.max(0,over([c[0],c[2]],[r[0],r[2]]))*Math.max(0,over([c[1],c[3]],[r[1],r[3]]));
      return Math.hypot(dx,dy)<120&&inside<.2*(c[2]-c[0])*(c[3]-c[1]);
    };
    if(!beside(p.rect)||!beside(q.rect)) return null;
    return {shape:'l',v:0,at:cover(p.rect,q.rect,c),n:p.n+q.n,flights:[p,q],corner:middle(c)};
  }
  function single(f){
    const [a,b]=f.side,m=(a+b)/2,long=f.hi-f.lo;
    const rail=b-a>=1500&&lines[1-f.v].find(l=>Math.abs(l.at-m)<.1*(b-a)&&over([l.from,l.to],[f.lo,f.hi])>.8*long);
    if(!rail) return straight(f);
    const halves=[[a,m],[m,b]].map(s=>({...f,side:s,rect:f.v?[f.lo,s[0],f.hi,s[1]]:[s[0],f.lo,s[1],f.hi]})); // a line down the middle
    return uShape(...halves,[...f.rect])||straight(f);
  }
  function around(flights){ // two flights side by side, and a third across one end of them, with corners between
    const mid=flights.find(f=>flights.filter(g=>g.v===f.v).length===1), [f,g]=flights.filter(q=>q!==mid);
    if(flights.length!==3||!mid||over(f.side,g.side)>-100||over([f.lo,f.hi],[g.lo,g.hi])<.5*Math.min(f.hi-f.lo,g.hi-g.lo)) return null;
    const width=Math.min(wide(f),wide(g)),far=mid.side[0]>(f.lo+f.hi)/2,at=cover(f.rect,g.rect,mid.rect);
    if(Math.max(wide(f),wide(g),wide(mid))>1.25*Math.min(width,wide(mid))) return null;
    if([f,g].some(q=>Math.abs(far?mid.side[0]-q.hi:q.lo-mid.side[1])>200)||mid.lo<Math.min(f.side[1],g.side[1])-200||mid.hi>Math.max(f.side[0],g.side[0])+200) return null;
    return {shape:'three',v:f.v,at,n:f.n+g.n+mid.n,flights:[f,g,mid],far,width:Math.round(width)};
  }
  // More flights than one shape can have. Show them, but leave them out.
  const groups=[];
  for(const f of flights){
    const touch=groups.filter(g=>g.some(({rect:r})=>Math.hypot(Math.max(r[0]-f.rect[2],f.rect[0]-r[2],0),Math.max(r[1]-f.rect[3],f.rect[1]-r[3],0))<300));
    for(const g of touch) groups.splice(groups.indexOf(g),1);
    groups.push([f,...touch.flat()]);
  }
  const well=groups.filter(g=>g.length>2&&new Set(g.map(f=>f.v)).size>1);
  const left=flights.filter(f=>!well.some(g=>g.includes(f)));
  const out=well.map(g=>around(g)||({shape:'straight',v:g[0].v,at:cover(...g.map(f=>f.rect)),n:g.reduce((n,f)=>n+f.n,0),flights:g,note:'stairs with '+g.length+' flights cannot be made',excluded:true}));
  while(left.length){
    const f=left.shift(), k=left.findIndex(g=>pair(f,g));
    const st=k<0?single(f):pair(f,left.splice(k,1)[0]);
    const [q]=st.flights, table=st.flights.length===1&&q.n<8&&q.hi-q.lo<wide(q); // a pattern on a table or a rug
    if(st.flights.some(q=>q.n>=5)&&!table) out.push(st);
  }
  return out;
}

// Arrow heads at the ends of the walking line of a flight: {tip, way} in the direction people walk in.
function arrowOn(f,lines,shot){
  const {ink,w,h,sx,sy}=shot, pixel=f.v?sx:sy, cross=f.v?sy:sx;
  const dark=(t,s)=>{
    const i=Math.floor((f.v?t:s)/sx),j=Math.floor((f.v?s:t)/sy);
    return i>=0&&j>=0&&i<w&&j<h&&ink[j*w+i];
  };
  let best=null;
  for(const line of lines[1-f.v]){
    const along=(line.at-f.side[0])/(f.side[1]-f.side[0]);
    if(along<.2||along>.8||Math.min(line.to,f.hi)-Math.max(line.from,f.lo)<.3*(f.hi-f.lo)) continue;
    for(const way of [-1,1]){
      let tip=way>0?line.to:line.from;
      for(let k=0;k<250/pixel&&dark(tip+way*pixel,line.at);k++) tip+=way*pixel; // through a filled head
      const spread=[];
      for(let t=0;t<320;t+=pixel){
        const row=tip-way*(t+pixel/2), reach=[-1,1].map(s=>{
          let far=0;
          for(let d=cross;d<=200;d+=cross) if(dark(row,line.at+s*d)) far=d;
          return far;
        });
        let full=0,all=0;
        for(let d=-200;d<=200;d+=cross){all++;full+=Number(dark(row,line.at+d));}
        if(full<.85*all) spread.push([t,Math.min(...reach),Math.max(...reach)]); // not a step
      }
      const head=spread.filter(([,least,most])=>least>=Math.max(25,1.5*cross)&&most<190&&most-least<=Math.max(35,2.2*cross));
      if(head.length<Math.max(2,30/pixel)) continue;
      // It widens away from the tip.
      const third=Math.ceil(head.length/3), mean=q=>q.reduce((n,r)=>n+r[1],0)/q.length;
      const grows=mean(head.slice(-third))-mean(head.slice(0,third));
      if(grows>=Math.max(12,cross)&&(!best||grows>best.grows)) best={tip:f.v?[tip,line.at]:[line.at,tip],way,grows};
    }
  }
  return best;
}

// Which way is up. The arrow tells, else it is a guess: people start at the end without a wall.
function orientStairs(st,lines,shot,walls){
  const i=1-st.v, unitOf=(way,k)=>k?[0,way]:[way,0], name=v=>['up','down','left','right'].find(n=>dot(unit[n],v)>.5);
  const arrows=st.flights.map(f=>({f,arrow:arrowOn(f,lines,shot)})).filter(a=>a.arrow).sort((a,b)=>b.arrow.grows-a.arrow.grows);
  st.sure=!!arrows.length;
  if(st.shape==='straight'){
    let way=arrows[0]?.arrow.way;
    if(!way){
      const m=(st.at[1-i]+st.at[3-i])/2, free=[st.at[i]-400,st.at[i+2]+400].map(t=>{
        const [x,y]=i?[m,t]:[t,m];
        return !walls.some(({at})=>at&&x>at[0]-250&&x<at[2]+250&&y>at[1]-250&&y<at[3]+250);
      });
      way=free[1]&&!free[0]?-1:1;
    }
    return {...st,up:name(unitOf(way,i))};
  }
  const [f,g]=st.flights, mid=q=>middle(q.rect);
  const goal=q=>st.shape!=='l'?unitOf(st.far?1:-1,i):unitOf(st.corner[1-q.v]>mid(q)[1-q.v]?1:-1,1-q.v); // towards the landing
  let first=f;
  if(arrows.length){
    const {f:q,arrow}=arrows[0], on=dot(unitOf(arrow.way,1-q.v),goal(q))>0;
    if(q!==f&&q!==g) first=(mid(g)[i?0:1]>mid(f)[i?0:1])===arrow.way>0?f:g; // on the flight between them
    else first=on?q:q===f?g:f;
  }
  const second=first===f?g:f, ahead=goal(first), [a,b]=[mid(first),mid(second)];
  const side=(b[0]-a[0])*-ahead[1]+(b[1]-a[1])*ahead[0];
  return {...st,up:name(ahead),turn:side>0?'right':'left',...(st.shape==='three'?{width:st.width}:st.shape==='l'?{width:Math.round(Math.min(...st.flights.map(q=>q.side[1]-q.side[0])))}:{})};
}

// Returns the stairs, and the picture without their steps, which would look like walls drawn as two lines.
// faint: the same picture with lighter lines included.
function scanStairs(ink,w,h,sx,sy,faint){
  const read=ink=>{
    const shot={ink,w,h,sx,sy}, lines=[thinLines(ink,w,h,sx,sy,false),thinLines(ink,w,h,sx,sy,true)];
    const found=Math.max(lines[0].length,lines[1].length)>3000?[]:joinFlights(findFlights(lines,Math.max(12,1.6*Math.max(sx,sy))),lines,shot);
    return {shot,lines,found,steps:found.reduce((n,st)=>n+st.n,0)};
  };
  let best=read(ink);
  if(faint){const more=read(faint);if(more.steps>best.steps) best=more;}
  const {shot,lines,found}=best, clean=ink.slice(), pale=faint&&faint.slice();
  for(const {flights,shape,at,corner} of found){
    const parts=shape==='l'?[...flights.map(f=>f.rect),flights.reduce((c,f)=>f.v?[c[0],f.side[0],c[2],f.side[1]]:[f.side[0],c[1],f.side[1],c[3]],[0,0,0,0])]:[at];
    for(const rect of parts){ // the outside may be a wall, so leave that
      const [x0,y0,x1,y1]=rect.map((v,i)=>Math.round(v/(i%2?sy:sx)+(Math.abs(v-at[i])<100?1:-1)*(i<2?3:-3)));
      for(let y=Math.max(0,y0);y<Math.min(h,y1);y++)
        for(const map of pale?[clean,pale]:[clean]) map.fill(0,y*w+Math.max(0,x0),Math.max(y*w+Math.max(0,x0),y*w+Math.min(w,x1)));
    }
  }
  return {ink:clean,faint:pale,finish:walls=>{
    const boxes=walls.map(q=>q.at||bounds(q.path));
    if(!boxes.length) return [];
    const [x0,y0,x1,y1]=bounds(boxes.flatMap(([a,b,c,d])=>[[a,b],[c,d]]));
    return found.filter(({at:[a,b,c,d]})=>a>x0-150&&b>y0-150&&c<x1+150&&d<y1+150).map(q=>{ // a table beside the plan has even lines too
      const {at,shape,up,turn,width,sure,n,note}=orientStairs(q,lines,shot,walls);
      for(const f of q.flights) for(const k of [0,2]){ // a last step that coincides with a wall was not read
        const i=1-f.v+k, way=k?1:-1;
        if(Math.abs(at[i]-f.rect[i])>1||sideEnds(f.side,[f.lo,f.hi],at[i],lines[1-f.v])) continue;
        const face=walls.map(w=>w.at).filter(w=>w&&Math.min(w[2+f.v],f.side[1])-Math.max(w[f.v],f.side[0])>.7*(f.side[1]-f.side[0])).map(w=>w[1-f.v+2-k]).find(p=>Math.abs((p-at[i])*way-f.step)<30);
        if(face!==undefined) at[i]=face;
      }
      for(const {at:wall} of walls) if(wall) for(const k of [0,1]){ // keep clear of the walls around them
        if(Math.min(at[3-k],wall[3-k])-Math.max(at[1-k],wall[1-k])<100) continue;
        if(wall[k]<at[k]&&wall[k+2]>at[k]&&wall[k+2]-at[k]<150) at[k]=wall[k+2];
        if(wall[k+2]>at[k+2]&&wall[k]<at[k+2]&&at[k+2]-wall[k]<150) at[k+2]=wall[k];
      }
      if(q.excluded) return {at:at.map(Math.round),shape,up,sure,steps:n,note,excluded:true,unknown:true};
      return {at:[Math.ceil(at[0]),Math.ceil(at[1]),Math.floor(at[2]),Math.floor(at[3])],shape,up,...(turn?{turn}:{}),...(width?{width}:{}),sure,steps:n,
        ...(note||n<10?{note:note||'part of the stairs may be cut off'}:{})};
    });
  }};
}
// The same stairs climbed from the other end.
function reversedStair(s){
  const back={up:'down',down:'up',left:'right',right:'left'}, other={left:'right',right:'left'}, turn=s.turn||'right';
  if((s.shape||'straight')==='straight') return {...s,up:back[s.up]};
  if(s.shape==='u'||s.shape==='three') return {...s,turn:other[turn]};
  const [x,y]=unit[s.up], k=turn==='right'?1:-1, cross=['up','down','left','right'].find(n=>dot(unit[n],[-y*k,x*k])>.5);
  return {...s,up:back[cross],turn:other[turn]};
}
