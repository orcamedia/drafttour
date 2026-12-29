// Curved walls: a wall with a path of two points and a bow, how far its middle stands out from the straight line to the
// right of its direction (less than 0: to the left). curves.py has the same shape for the drawings and the tour.
const CURVE_STEP=Math.PI/36, CURVE_LEAST=10;               // how much of the circle one straight piece takes, and the smallest bow
const isCurve=w=>!Array.isArray(w)&&!!w.bow&&w.path?.length===2;
const curveCache=new Map();
// The circle of a wall: u runs along the straight line between its ends, v to the right of it.
function curveOf(w){
  const t=w.thickness||100, key=JSON.stringify([w.path,w.bow,t]);
  if(curveCache.has(key)) return curveCache.get(key);
  const [a,b]=w.path, long=gapTo(a,b), way=[(b[0]-a[0])/long,(b[1]-a[1])/long], s=Math.sign(w.bow), h=Math.abs(w.bow), r=(long*long/4+h*h)/(2*h), half=Math.asin(Math.min(1,long/2/r));
  const put=(u,v)=>[a[0]+way[0]*u-way[1]*v,a[1]+way[1]*u+way[0]*v], get=([x,y])=>[(x-a[0])*way[0]+(y-a[1])*way[1],(y-a[1])*way[0]-(x-a[0])*way[1]];
  const n=Math.max(4,2*Math.ceil(half/CURVE_STEP)), points=[a];
  for(let i=1;i<n;i++){const q=half*(2*i/n-1);points.push(put(long/2+r*Math.sin(q),s*(r*Math.cos(q)-r+h)).map(tenth));}
  points.push(b);
  const c=put(long/2,s*(h-r)), out=[-way[1]*s,way[0]*s];
  // one face of it, corner by corner: side 1 is to the right
  const face=side=>points.map((p,i)=>{
    const legs=[[points[i-1],p],[p,points[i+1]]].filter(q=>q[0]&&q[1]).map(([p,q])=>{const l=gapTo(p,q);return [-(q[1]-p[1])/l,(q[0]-p[0])/l];}), m=legs[1]||legs[0], k=t/2*side/(1+dot(legs[0],m));
    return [p[0]+(legs[0][0]+m[0])*k,p[1]+(legs[0][1]+m[1])*k];
  });
  const curve={long,way,s,h,r,half,t,c,out,put,get,points,face,data:{c:c.map(tenth),r:tenth(r),t,out:out.map(v=>Math.round(v*1e5)/1e5),half:Math.round(half*1e5)/1e5}};
  if(curveCache.size>200) curveCache.clear();
  curveCache.set(key,curve);
  return curve;
}
const curvePoints=w=>curveOf(w).points;
const curveData=level=>level.walls.filter(isCurve).map(w=>curveOf(w).data);
function curveProblem(w){
  const long=gapTo(...w.path), h=Math.abs(w.bow);
  if(long<200) return 'Keep the ends of a curved wall at least 200 mm apart.';
  if(!(h>=CURVE_LEAST&&h<=long/2+.1)) return 'Use a curve from '+CURVE_LEAST+' to '+Math.floor(long/2)+' mm, half of the length.';
  if((long*long/4+h*h)/(2*h)<=(w.thickness||100)) return 'The wall is too thick for this curve.';
  const curve=curveOf(w);
  return [1,-1].some(side=>{const p=curve.put(long/2,w.bow+side*curve.t/2);return !insideRing(plan.outline,p)&&edgeDistance(plan.outline,p)>1;})||
    curve.points.slice(1,-1).some(p=>!insideRing(plan.outline,p))?'The curve leaves the building.':'';
}
// A room as it is written has straight edges. Along a curved wall its edge is the face of the wall.
function bentRing(ring,curve){
  const {long,t,put,get}=curve;
  return ring.flatMap((p,i)=>{
    const q=ring[(i+1)%ring.length], [u0,v0]=get(p), [u1,v1]=get(q), side=Math.sign(v0);
    if([v0,v1].some(v=>Math.abs(v-side*t/2)>=6)||Math.min(Math.max(u0,u1),long)-Math.max(Math.min(u0,u1),0)<=50) return [p];
    let face=curve.face(side).map(p=>[p,...get(p)]);
    const lo=Math.min(u0,u1), hi=Math.max(u0,u1), cut=u=>{
      const k=face.findIndex((f,i)=>i&&(face[i-1][1]-u)*(f[1]-u)<=0);
      if(k<1) return null;
      const [a,b]=[face[k-1],face[k]], s=b[1]===a[1]?0:(u-a[1])/(b[1]-a[1]);
      return [put(u,a[2]+(b[2]-a[2])*s),u,0];
    };
    const ends=[cut(lo),cut(hi)];
    const line=side*t/2, back=list=>{                          // where the edge goes on past the curve, it goes back to the straight face first
      const over=f=>f[2]-line, k=list.findIndex((f,i)=>i&&over(list[i-1])*over(f)<=0&&over(list[i-1])!==over(f));
      if(k<1){                                             // the face ends before it: on in its own direction, as the two walls are joined
        if(!list.length) return list;
        const [a,b]=list, go=b&&over(b)!==over(a)?over(a)/(over(a)-over(b)):1, u=a[1]+(b?b[1]-a[1]:0)*go;
        return [[put(go<0&&Math.abs(u-a[1])<=t?u:a[1],line)],...list];
      }
      const [a,b]=[list[k-1],list[k]], s=over(a)/(over(a)-over(b));
      return [[put(a[1]+(b[1]-a[1])*s,line)],...list.slice(k)];
    };
    face=face.filter(f=>f[1]>lo+.5&&f[1]<hi-.5).sort((a,b)=>a[1]-b[1]);
    if(!ends[0]) face=back(face);
    if(!ends[1]) face=back(face.reverse()).reverse();
    face=[ends[0],...face,ends[1]].filter(Boolean).map(f=>f[0].map(tenth));
    if(u0>u1) face.reverse();
    return [...(ends[u0>u1?1:0]?[]:[p]),...face,...(ends[u0>u1?0:1]?[]:[q])];
  }).filter((p,i,all)=>gapTo(p,all[(i+1)%all.length])>.5);
}
const levelOf=room=>plan.rooms?.includes(room)?plan:(all.floors||[]).find(l=>l.rooms?.includes(room))||plan;
function curvedRings(room,rings){
  for(const w of levelOf(room).walls||[]) if(isCurve(w)){const curve=curveOf(w);rings=rings.map(ring=>bentRing(ring,curve));}
  return rings;
}
const curvesHere=room=>(levelOf(room).walls||[]).some(isCurve);
// The straight pieces of its face that a wall finish with this line covers, or null when the line is on no curved wall.
function curveUnder(line,walls=plan.walls){
  for(const w of walls) if(isCurve(w)){
    const curve=curveOf(w), [u0,v0]=curve.get(line.slice(0,2)), [u1,v1]=curve.get(line.slice(2));
    if(Math.max(Math.abs(v0),Math.abs(v1))<=curve.t/2+60&&Math.min(Math.max(u0,u1),curve.long)-Math.max(Math.min(u0,u1),0)>50) return curve;
  }
  return null;
}
function curveLines(curve,line,lines){
  let [lo,hi]=[line.slice(0,2),line.slice(2)].map(p=>curve.get(p)[0]).sort((a,b)=>a-b);
  if(lo<curve.t) lo=-1e9;
  if(hi>curve.long-curve.t) hi=1e9;
  const faces=[1,-1].map(side=>curve.face(side)), on=([p,q])=>faces.some(f=>f.some((a,i)=>i&&[p,q].every(e=>{const s=beside(e,f[i-1],a);return s.off<1.5&&s.along>-2&&s.along<s.l+2;})));
  return lines.filter(on).flatMap(([p,q,n])=>{
    const a=curve.get(p)[0], b=curve.get(q)[0], at=v=>Math.min(1,Math.max(0,(v-a)/(b-a))), [s,e]=Math.abs(b-a)<.1?(a>=lo&&a<=hi?[0,1]:[0,0]):[at(lo),at(hi)].sort((x,y)=>x-y);
    return e-s<1e-6?[]:[[p.map((v,k)=>v+(q[k]-v)*s),p.map((v,k)=>v+(q[k]-v)*e),n]];
  });
}
// Bend the wall that is selected, or make it straight again with a bow under 10 mm. Returns what is wrong, or nothing.
function setBow(o,bow,original){
  const was=original.walls[o.i], {bow:_,...rest}=wallAxis(was), w={...rest,path:rest.path.map(p=>p.map(tenth))};
  if(Math.abs(bow)<CURVE_LEAST){plan.walls[o.i]=wallBox(w);return '';}
  const next={...w,bow:tenth(bow)};
  if(!isCurve(was)&&wallOpenings(original).some(q=>rides(was,q,original.walls))) return 'Doors and windows go in straight walls. Split the wall beside them first.';
  const curve=curveOf(next), edge=p=>edgeDistance(plan.outline,p);
  if([1,-1].some(side=>edge(curve.put(curve.long/2,side*curve.t/2))<10)) return 'The outer walls are straight. Curve a wall inside the building.';
  const wrong=curveProblem(next);
  if(!wrong) plan.walls[o.i]=next;
  return wrong;
}
const curveMiddle=w=>{const c=curveOf(w);return c.put(c.long/2,w.bow);};
// Which way there is more room for a new curve.
function firstBow(w){
  const {path:[a,b]}=w, long=gapTo(a,b), h=Math.round(long/6/10)*10, spot=v=>[(a[0]+b[0])/2-(b[1]-a[1])/long*v,(a[1]+b[1])/2+(b[0]-a[0])/long*v];
  const free=v=>insideRing(plan.outline,spot(v))?edgeDistance(plan.outline,spot(v)):-1;
  return free(-h)>free(h)?-h:h;
}
function curveFields(o,field){
  const w=wallAxis(o.obj);
  if(w.path.length!==2) return '';
  if(!isCurve(w)) return '<button id="s-curve">Curve this wall</button>';
  return '<div class="row">'+field('s-bow','Curve depth',Math.abs(w.bow))+field('s-radius','Radius',curveOf(w).r)+'</div>'+
    '<div class="row"><button id="s-turn">Other side</button><button id="s-straight">Straighten</button></div>';
}
function wireCurve(o,change){
  const w=wallAxis(o.obj);
  change('s-curve','onclick',(o,_,original)=>setBow(o,firstBow(w),original));
  change('s-bow','onchange',(o,v,original)=>v<0?'Use Other side to curve it the other way.':setBow(o,v*Math.sign(w.bow),original));
  change('s-radius','onchange',(o,v,original)=>{
    const half=gapTo(...w.path)/2;
    return v<half-.1?'Use a radius from '+Math.ceil(half)+' mm, half of the length.':setBow(o,(v-Math.sqrt(Math.max(0,v*v-half*half)))*Math.sign(w.bow),original);
  });
  change('s-turn','onclick',(o,_,original)=>setBow(o,-w.bow,original));
  change('s-straight','onclick',(o,_,original)=>setBow(o,0,original));
}
