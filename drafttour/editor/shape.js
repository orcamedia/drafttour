// Change the shape of walls and partitions with handles: ends, bends and the gaps to walk through.
const tenth=v=>Math.round(v*10)/10;
const gapTo=([a,b],[c,d])=>Math.hypot(c-a,d-b);
// Gaps are positions on the plan in a straight partition and distances from its start in one at an angle. Here always from the start.
const lineStart=([a,b,c,d])=>a===c?b:b===d?a:0;
const gapsOf=o=>(o.gaps||[]).map(g=>g.map(v=>v-lineStart(o.line))).sort((a,b)=>a[0]-b[0]);
function partitionWith(before,p,q,gaps){
  const long=gapTo(p,q);
  if(p[0]===q[0]&&p[1]>q[1]||p[1]===q[1]&&p[0]>q[0]){ // straight ones are written from left to right or from top to bottom
    [p,q]=[q,p];gaps=gaps.map(([a,b])=>[long-b,long-a]).reverse();
  }
  const out={...before,line:[...p,...q]}, from=lineStart(out.line), end=Math.floor(long*10)/10;
  gaps=gaps.map(([a,b])=>[tenth(Math.max(0,a)),Math.min(end,tenth(b))]).filter(([a,b])=>b-a>=1);
  if(gaps.length) out.gaps=gaps.map(g=>g.map(v=>tenth(v+from)));
  else delete out.gaps;
  return out;
}
// The doors that stand in a partition, and where they start and end from its start. The same sums as in drafttour/doors.py.
function doorsIn(o,level=plan){
  const p=o.line.slice(0,2), q=o.line.slice(2), long=gapTo(p,q);
  return (level.doors||[]).flatMap((d,i)=>{
    const [x,y,r,f]=d.line||d.at, ends=d.line?[[x,y],[r,f]]:['left','right'].includes(d.swing)?[[(x+r)/2,y],[(x+r)/2,f]]:[[x,(y+f)/2],[r,(y+f)/2]];
    const on=ends.map(e=>beside(e,p,q));
    if(on.some(({along,off})=>off>60||along<-1||along>long+1)||walled(...ends,level)) return [];
    const [from,to]=on.map(e=>e.along).sort((a,b)=>a-b);
    return [{i,from,to,frame:d.double||d.slide==='panel'||d.fold?80:50}];
  });
}
function walled(p,q,level){ // in a solid wall for more than half its width
  let inside=0;
  for(let k=0;k<21;k++){
    const at=p.map((v,n)=>v+(q[n]-v)*(k+.5)/21);
    inside+=level.walls.some(w=>w.path?pieces(w).some(([a,b])=>{const {l,along,off}=beside(at,a,b);return along>=0&&along<=l&&off<=(w.thickness||100)/2;}):at[0]>=w[0]&&at[0]<=w[2]&&at[1]>=w[1]&&at[1]<=w[3]);
  }
  return inside>10;
}
const onGlass=d=>(plan.partitions||[]).some(p=>!(p.thickness>=40)&&doorsIn(p,{walls:plan.walls,doors:[d]}).length);
// When a partition changes, its doors keep their distance to the end that stays.
function carryDoors(o,p,q,original){
  const [a,b]=o.points, was=gapTo(a,b), long=gapTo(p,q), way=(u,v)=>[(v[0]-u[0])/gapTo(u,v),(v[1]-u[1])/gapTo(u,v)], old=way(a,b), now=way(p,q), moved=[];
  for(const {i,from,to} of doorsIn(o.obj,original)){
    const door=original.doors[i], start=gapTo(p,a)&&!gapTo(q,b)?long-was+from:from;
    if(start<-1||start+to-from>long+1) return 'Door '+(i+1)+' would no longer fit';
    const spot=u=>p.map((v,k)=>tenth(v+now[k]*u)), line=[...spot(start),...spot(start+to-from)], {at,line:_,...rest}=door;
    if(gapTo(old,now)<1e-9&&gapTo(spot(start),a.map((v,k)=>tenth(v+old[k]*from)))<1){moved.push([i,door]);continue;} // only the length changed
    const next=aimDoor({...rest,line},old,now);
    if(door.at&&(line[0]===line[2]||line[1]===line[3])){
      const t=Math.min(at[2]-at[0],at[3]-at[1])/2, [x,y,r,f]=line;
      next.at=x===r?[x-t,Math.min(y,f),x+t,Math.max(y,f)]:[Math.min(x,r),y-t,Math.max(x,r),y+t];
      delete next.line;
    }
    moved.push([i,next]);
  }
  for(const [i,door] of moved) plan.doors[i]=door;
  return '';
}
// What the scene and the walking check need, as model.py makes it.
function partitionModel(o,level=plan){
  const [a,b,c,d]=o.line, straight=a===c||b===d, long=Math.hypot(c-a,d-b);
  const line=straight?o.line.slice():[0,0,long,0], v=straight&&a===c, segs=[], gaps=[], shown=[];
  const first=lineStart(o.line), doors=doorsIn(o,level).map(({from,to,frame})=>[first+Math.max(0,from-frame),first+Math.min(long,to+frame)]);
  for(const [g,h] of [...(o.gaps||[]),...doors].sort((p,q)=>p[0]-q[0])){
    if(doors.length&&gaps.length&&g<=gaps.at(-1)[1]) gaps.at(-1)[1]=Math.max(h,gaps.at(-1)[1]);
    else gaps.push([g,h]);
  }
  const end=v?line[3]:line[2];
  for(const [list,cuts] of [[segs,gaps],[shown,doors.sort((p,q)=>p[0]-q[0])]]){
    let from=v?line[1]:line[0];
    for(const [g,h] of [...cuts,[end,end]]){if(g-from>1) list.push([from,g]);from=Math.max(from,h);}
  }
  return {pose:straight?null:[a,b,heading([a,b],[c,d])],line,v,segs,gaps,shown,thick:o.thickness||0};
}

const isClosed=path=>path.length>3&&gapTo(path[0],path.at(-1))===0;
function handlesOf(o){ // the places to drag, each with its name
  if(o.key==='walls'&&!o.points){
    const [x,y,b,d]=[o.x,o.y,o.x+o.w,o.y+o.h];
    return vertical([x,y,b,d])?[['n',(x+b)/2,y],['s',(x+b)/2,d]]:[['w',x,(y+d)/2],['e',b,(y+d)/2]];
  }
  if(o.key==='walls') return [...o.points.slice(0,isClosed(o.points)?-1:undefined).map(([x,y],i)=>['p'+i,x,y]),...(isCurve(o.obj)?[['bow',...curveMiddle(o.obj)]]:[])];
  if(o.key!=='partitions') return [];
  const [p,q]=o.points, long=gapTo(p,q), spot=v=>p.map((n,k)=>n+(q[k]-n)*v/long);
  const gaps=gapsOf(o.obj).flatMap(([a,b],i)=>[['g'+i+'a',a],['g'+i+'b',b]]).filter(([,v])=>v>1&&v<long-1); // not on top of the ends
  return [...gaps.map(([key,v])=>[key,...spot(v)]),['p0',...p],['p1',...q]];
}
function shapeHandles(o){
  const px=1/drawing.getScreenCTM().a;
  return '<g>'+handlesOf(o).map(([key,x,y])=>`<circle data-handle="${key}" cx="${x}" cy="${y}" r="${(key[0]==='g'?5:7)*px}" fill="${key[0]==='g'?'#f0e4db':'white'}" stroke="#96532c" stroke-width="${2*px}" style="cursor:move"/>`).join('')+'</g>';
}

// The nearest point on the middle line of another wall, to join an end to it.
function jointNear(p,walls,skip,radius){
  let best=radius, found=null;
  for(const [i,w] of walls.entries()){
    if(i===skip) continue;
    const v=!w.path&&vertical(w), mid=w.path?null:middle(w);
    for(const [a,b] of w.path?pieces(w):[v?[[mid[0],w[1]],[mid[0],w[3]]]:[[w[0],mid[1]],[w[2],mid[1]]]]){
      const {l,along}=beside(p,a,b), t=Math.max(0,Math.min(1,along/l)), at=a.map((n,k)=>tenth(n+(b[k]-n)*t)), far=gapTo(p,at);
      if(far>best) continue;
      best=far;found={at,guide:w.path?{wall:i}:{wall:i,axis:v?0:1,at:mid[v?0:1]}};
    }
  }
  return found;
}
// Openings follow when a wall with a path changes. They keep their distance to the end that stays. Returns the name of one that no longer fits.
function carryOpenings(before,next,original,level){
  const was=pieces(before), now=pieces(next), t=before.thickness||100, moved={doors:[],windows:[]};
  for(const key of ['doors','windows']) for(const [i,o] of (original[key]||[]).entries()){
    if(!rides(before,o,original.walls)) continue;
    const k=was.findIndex(([p,q])=>{const s=spanOn(p,q,t,o);return s&&s[0]>=-1&&s[1]<=gapTo(p,q)+1;});
    if(k<0||!now[k]) continue;
    const [p,q]=was[k], [a,b]=now[k];
    if(!gapTo(p,a)&&!gapTo(q,b)) continue;
    const span=spanOn(p,q,t,o), wide=span[1]-span[0], long=gapTo(a,b), start=gapTo(p,a)&&!gapTo(q,b)?long-(gapTo(p,q)-span[0]):span[0];
    if(start<-1||start+wide>long+1) return types[key]+' '+(i+1);
    const from=[(q[0]-p[0])/gapTo(p,q),(q[1]-p[1])/gapTo(p,q)], to=[(b[0]-a[0])/long,(b[1]-a[1])/long];
    const spot=u=>a.map((n,j)=>tenth(n+to[j]*u)), {at,line,...rest}=o, placed={...rest,line:[...spot(start),...spot(start+wide)]};
    moved[key].push([i,key==='doors'?aimDoor(placed,from,to):placed]);
  }
  for(const key in moved) for(const [i,o] of moved[key]) level[key][i]=o;
  return '';
}
function setPath(i,path,original){
  return reviseWall(i,{...original.walls[i],path},original);
}
// Move one handle from where it was in original. Returns what is wrong, or nothing.
function reshape(o,handle,dx,dy,original,radius){
  const guides=[];
  if(handle.length===1){ // the end of a straight wall
    const axis='ns'.includes(handle)?1:0, side='es'.includes(handle)?axis+2:axis, at=original.walls[o.i].slice(), cross=1-axis;
    at[side]+=axis?dy:dx;
    let best=radius, to=null;
    original.walls.forEach((w,i)=>{
      if(i===o.i||w.path||w[cross]>at[cross+2]+radius||w[cross+2]<at[cross]-radius) return;
      for(const edge of [w[axis],w[axis+2]]) if(Math.abs(edge-at[side])<best){best=Math.abs(edge-at[side]);to={axis,at:edge,wall:i};}
    });
    if(to){at[side]=to.at;guides.push(to);}
    if(at[axis+2]-at[axis]<50) return {error:'Keep the wall at least 50 mm long',guides:[]};
    return {error:reviseWall(o.i,at,original),guides};
  }
  if(handle==='bow'){ // the middle of a curved wall, across its straight line. It does not become straight under the hand
    const {way}=curveOf(o.obj), h=o.obj.bow+dy*way[0]-dx*way[1], step=+$('snap').value||1, most=gapTo(...o.points)/2, bow=Math.max(-most,Math.min(most,Math.round(h/step)*step));
    return {error:setBow(o,Math.abs(bow)<CURVE_LEAST?CURVE_LEAST*(Math.sign(h)||1):bow,original),guides};
  }
  if(handle[0]==='g'){
    const [p,q]=o.points, long=gapTo(p,q), by=((q[0]-p[0])*dx+(q[1]-p[1])*dy)/long, gaps=gapsOf(o.obj), n=parseInt(handle.slice(1),10), end=handle.at(-1)==='a'?0:1;
    const low=end?gaps[n][0]+100:gaps[n-1]?.[1]??0, high=end?gaps[n+1]?.[0]??long:gaps[n][1]-100;
    gaps[n][end]=Math.max(low,Math.min(high,gaps[n][end]+by));
    plan.partitions[o.i]=partitionWith(o.obj,p,q,gaps);
    return {error:'',guides};
  }
  const n=Number(handle.slice(1)), points=o.points.map(p=>p.slice()), closed=isClosed(points), beside=[points[n-1]||(closed?points.at(-2):null),points[n+1]].filter(Boolean);
  let p=[points[n][0]+dx,points[n][1]+dy];
  if(radius){
    const joint=jointNear(p,original.walls,o.key==='walls'?o.i:-1,radius);
    if(joint){p=joint.at;guides.push(joint.guide);}
    else for(const k of [0,1]) for(const q of beside) if(Math.abs(p[k]-q[k])<radius){p[k]=q[k];break;} // straight across or down
  }
  points[n]=p.map(tenth);
  if(closed&&!n) points[points.length-1]=points[0].slice();
  if(o.key==='walls'){
    const error=setPath(o.i,points,original);
    return {error,guides:error?[]:guides};
  }
  return {error:setPartition(o,points,original),guides};
}
function setPartition(o,[p,q],original){
  const was=gapTo(...o.points), now=gapTo(p,q), gaps=gapsOf(o.obj);
  if(now<200) return 'Keep the partition at least 200 mm long';
  const error=carryDoors(o,p,q,original);
  if(error) return error;
  const fixed=gapTo(p,o.points[0])&&!gapTo(q,o.points[1]); // the start moved: gaps keep their distance to the other end
  plan.partitions[o.i]=partitionWith(o.obj,p,q,fixed?gaps.map(g=>g.map(v=>v+now-was)):gaps);
  return '';
}
function addGap(o){
  const long=gapTo(...o.points), gaps=gapsOf(o.obj);
  let from=0, best=[0,0];
  for(const [a,b] of [...gaps,[long,long]]){if(a-from>best[1]-best[0]) best=[from,a];from=b;}
  const free=best[1]-best[0], wide=Math.min(900,free-100);
  if(wide<300) return 'There is no room for another gap';
  const at=best[0]+Math.round((free-wide)/2);
  plan.partitions[o.i]=partitionWith(o.obj,...o.points,[...gaps,[at,at+wide]].sort((a,b)=>a[0]-b[0]));
  return '';
}
// A new point in the longest piece of a wall that has room beside its openings.
function addBend(o){
  const wall=o.obj, all=[...(plan.doors||[]),...(plan.windows||[])], t=wall.thickness||100;
  let best=null;
  pieces(wall).forEach(([p,q],i)=>{
    const long=gapTo(p,q), taken=all.map(v=>spanOn(p,q,t,v)).filter(Boolean);
    for(const part of [.5,.35,.65,.2,.8]){
      const at=long*part, room=Math.min(at,long-at);
      if(room<200||room<=(best?.room||0)||taken.some(([a,b])=>at>a-50&&at<b+50)) continue;
      best={room,i,at:p.map((n,k)=>tenth(n+(q[k]-n)*part))};
    }
  });
  if(!best) return 'There is no room for a bend between the openings';
  plan.walls[o.i]={...wall,path:wall.path.toSpliced(best.i+1,0,best.at)};
  return '';
}
function setOpeningWidth(o,wide){
  const [a,b,c,d]=o.obj.line, long=Math.hypot(c-a,d-b), along=[(c-a)/long,(d-b)/long], mid=[(a+c)/2,(b+d)/2];
  const line=[-1,1].flatMap(s=>mid.map((v,k)=>tenth(v+s*along[k]*wide/2)));
  if(!(wide>=300)) return 'Use a width of 300 mm or more';
  const inWall=list=>doorWalls(plan).some(w=>pieces(w).some(([p,q])=>{const s=spanOn(p,q,w.thickness||100,{line:list});return s&&s[0]>=-1&&s[1]<=gapTo(p,q)+1;}));
  if(inWall(o.obj.line)&&!inWall(line)) return 'That is wider than the wall';
  plan[o.key][o.i]={...o.obj,line};
  return '';
}

// Number fields and buttons for these shapes, below the position of the selected object.
function shapeFields(o){
  const field=(id,text,value,more='')=>`<label>${text}<input type="number"${id==='s-angle'?'':' data-mm'} step="any" id="${id}" value="${tenth(value)}" ${more}></label>`;
  if(o.key==='doors'||o.key==='windows') return (o.points?field('s-wide','Width',gapTo(...o.points)):'')+openingSetFields([o]);
  if(o.key==='walls')return precisionFields(o,field);
  if(!o.points) return '';
  const one=o.points.length===2?'<div class="row">'+field('s-long','Length',gapTo(...o.points))+field('s-angle','Angle °',heading(...o.points))+'</div>':'';
  return one+field('s-thick','Thickness · 0 is a glass screen, 40 or more a wall',o.obj.thickness||0,'min="0"')+
    gapsOf(o.obj).map(([a,b],i)=>'<div class="row">'+field('s-gap'+i,'Gap from start',a)+field('s-open'+i,'Gap width',b-a)+`<button id="s-close${i}" aria-label="Remove gap ${i+1}">×</button></div>`).join('')+
    '<div class="row"><button id="s-addgap">Add gap</button></div>'+gapsDrawnField(o);
}
function wireShape(){
  const change=(id,event,fn)=>{
    const el=$(id);
    if(el) el[event]=()=>{
      const before=snapshot(), o=current(), value=el.valueAsNumber;
      const error=event==='onchange'&&!Number.isFinite(value)?'Use a number':fn(o,value,planIn(before));
      if(!error) remember(before);
      refresh();
      error?sayWrong(error):sayDone(o.name+' updated');
    };
  };
  const turnTo=(o,long,angle,original)=>{
    const [p]=o.points, q=[p[0]+long*Math.cos(angle*Math.PI/180),p[1]+long*Math.sin(angle*Math.PI/180)].map(tenth);
    return setPartition(o,[p,q],original);
  };
  const o=current();
  wireOpeningSets();
  if(!o||!$('fields').innerHTML.includes('id="s-')) return;
  if(o.key==='walls')return wirePrecision(o,change);
  change('s-wide','onchange',setOpeningWidth);
  if(o.points?.length===2){
    change('s-long','onchange',(o,v,original)=>v>0?turnTo(o,v,heading(...o.points),original):'Use a positive length');
    change('s-angle','onchange',(o,v,original)=>turnTo(o,gapTo(...o.points),v,original));
  }
  change('s-thick','onchange',(o,v)=>{
    if(v<(o.key==='walls'?20:0)||v>2000) return 'Use a thickness up to 2000 mm';
    plan[o.key][o.i]={...o.obj,thickness:v};
    if(o.key==='partitions'&&!v) delete plan.partitions[o.i].thickness;
    return '';
  });
  change('s-addgap','onclick',addGap);
  wireGapsDrawn();
  if(o.key==='partitions') gapsOf(o.obj).forEach((_,i)=>{
    const set=fn=>(o,v)=>{
      const gaps=gapsOf(o.obj), long=gapTo(...o.points);
      fn(gaps,v);
      const order=gaps.flat();
      if(order.some((n,k)=>n<0||n>long+.1||k%2&&n-order[k-1]<1||k&&n<order[k-1])) return 'Keep the gaps inside the partition and apart from each other';
      plan.partitions[o.i]=partitionWith(o.obj,...o.points,gaps);
      return '';
    };
    change('s-gap'+i,'onchange',set((g,v)=>{g[i]=[v,v+g[i][1]-g[i][0]];}));
    change('s-open'+i,'onchange',set((g,v)=>{g[i]=[g[i][0],g[i][0]+v];}));
    change('s-close'+i,'onclick',set(g=>{g.splice(i,1);}));
  });
}
