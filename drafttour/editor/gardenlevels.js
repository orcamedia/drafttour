// The levels of a garden: ground that is raised or sunken, the steps between them, and low walls, as drafttour/levels.py works them out.
// All heights are in mm over the ground of the garden, which itself lies a step or more under the ground floor.
const LEVEL={step:200,climb:600,rise:170,tread:250,stone:'#b5aa9a',wall:450};
const GARDEN_WAYS={right:[1,0],left:[-1,0],down:[0,1],up:[0,-1]};
function levelTops(areas){                                          // [{level, color, shape}]: the raised ground, none of it over another
  let out=[];
  for(const q of areas) if(q.level!==undefined){
    out=out.map(t=>({...t,shape:cutRegion(t.shape,[q.shape])}));
    if(q.level) out.push({level:q.level,color:q.wall_color||LEVEL.stone,shape:q.shape});
  }
  return out.filter(t=>regionArea(t.shape)>1e4);
}
const gardenTops=(o,outline)=>(o.areas||[]).some(q=>q.level)?levelTops(o.areas.map(q=>({...q,shape:cutRegion([[leftTurning(q.shape||boxRing(q.at))]],[[[leftTurning(outline)]]])}))):[]; // from the settings alone, while they are being changed
const levelOver=(tops,x,y)=>tops.find(t=>regionHas(t.shape,x,y))?.level||0;
function levelPits(tops){                                           // the walls around sunken ground, which face into it. What is sunk further gets a wall of its own
  const low=[...new Set(tops.filter(t=>t.level<0).map(t=>t.level))].sort((a,b)=>a-b);
  return low.map((lo,i)=>({lo,hi:low[i+1]??0,color:tops.find(t=>t.level===lo).color,polys:regionRound(joinRegions(tops.filter(t=>t.level<=lo).map(t=>t.shape)))}));
}
function levelSplit(shape,tops){                                    // a piece of ground by the height it lies at
  if(!tops.length) return [{level:0,shape}];
  const parts=[{level:0,shape:cutRegion(shape,tops.map(t=>t.shape))},...tops.map(t=>({level:t.level,shape:sharedRegion(shape,t.shape)}))], kept=parts.filter(q=>regionArea(q.shape)>1e3);
  return kept.length?kept:parts.slice(0,1);
}
// Half an oval against the high side of a box, set back that far from its edge all around: its points from one end to the other
function halfRound([a,b,c,d],up,back){
  const [x,y]=GARDEN_WAYS[up], [half,long]=x?[(d-b)/2,c-a]:[(c-a)/2,d-b], top=x?[x>0?c:a,(b+d)/2]:[(a+c)/2,y>0?d:b];
  return Array.from({length:33},(_,k)=>{const s=Math.sin(Math.PI*k/32), t=Math.cos(Math.PI*k/32);return [tenth(top[0]-x*s*(long-back)-y*t*(half-back)),tenth(top[1]-y*s*(long-back)+x*t*(half-back))];});
}
const stepsRing=q=>q.form==='curved'?leftTurning(halfRound(q.at,q.up,0)):boxRing(q.at);
// The steps in a box, straight across it or half round. land(x, d): how high the ground lies. It throws with what is wrong
function gardenFlight(q,land){
  const [a,b,c,d]=q.at, [x,y]=GARDEN_WAYS[q.up], [long,wide]=x?[c-a,d-b]:[d-b,c-a], mid=[(a+c)/2,(b+d)/2], end=s=>land(mid[0]+s*x*(long/2+200),mid[1]+s*y*(long/2+200));
  if(wide<600) throw Error('they must be 600 mm wide or more');
  const low=end(-1), rise=end(1)-low;
  if(rise<1) throw Error('the ground at their high end lies '+(rise<-1?tenth(-rise)+' mm lower than':'as high as')+' at their low end. Turn the steps, or change the level there');
  const n=Math.max(2,Math.ceil(rise/LEVEL.rise-1e-9)), each=long/(n-1), foot={right:a,left:c,down:b,up:d}[q.up];
  if(each<LEVEL.tread) throw Error(n+' steps up '+tenth(rise)+' mm need a length of '+(n-1)*LEVEL.tread+' mm or more');
  if(q.form==='curved'){                                            // each one lies as far inside the one below on every side, so that one can climb from all around
    const need=2*each*(n-2)+600, arcs=Array.from({length:n-1},(_,i)=>halfRound(q.at,q.up,each*i));
    if(need>wide+1e-6) throw Error(n+' curved steps of '+tenth(each)+' mm need a width of '+tenth(need)+' mm or more');
    return {low,rise,count:n,foot:leftTurning(arcs[0]),treads:arcs.map((p,i)=>({height:tenth(low+rise*(i+1)/n),ring:leftTurning(i+2<n?[...p,...arcs[i+1].slice().reverse()]:p)}))};
  }
  return {low,rise,count:n,foot:boxRing(q.at),treads:Array.from({length:n-1},(_,i)=>{
    const [s,t]=[i,i+1].map(k=>foot+(x||y)*k*each).sort((p,r)=>p-r);
    return {height:tenth(low+rise*(i+1)/n),ring:boxRing(x?[s,b,t,d]:[a,s,c,t])};
  })};
}
// The edges that nobody can step over: lines along these rings where the ground on one side lies too high above the other
function levelEdges(regions,height,most=LEVEL.climb){
  const out=[];
  for(const ring of regions.flat(2)) ring.forEach((p,i)=>{
    const [[a,b],[c,d]]=[p,ring[(i+1)%ring.length]].sort((v,w)=>v[0]-w[0]||v[1]-w[1]), l=Math.hypot(c-a,d-b);
    if(l<1) return;
    const n=Math.ceil(l/100), u=(c-a)/l, v=(d-b)/l, at=t=>[a+u*l*t/n,b+v*l*t/n];let start=null;
    for(let k=0;k<=n;k++){
      const [x,y]=at(k+.5), high=k<n&&Math.abs(height(x-v*20,y+u*20)-height(x+v*20,y-u*20))>most;
      if(high&&start===null) start=k;
      if(!high&&start!==null){out.push({ring:[at(start),at(k)]});start=null;}
    }
  });
  return out;
}
function levelAlong(line,tops){                                     // a line on the ground, cut where the ground changes its height
  const out=[], near=tops.map(t=>({level:t.level,shape:growRegion(t.shape,5)}));
  line.slice(1).forEach((b,i)=>{
    const a=line[i], l=Math.hypot(b[0]-a[0],b[1]-a[1]), at=t=>[0,1].map(k=>tenth(a[k]+(b[k]-a[k])*t));
    if(l<1) return;
    const cuts=[0,1,...near.flatMap(t=>lineIn(t.shape,a,b).filter(([s,e])=>(e-s)*l>1).flat())].sort((p,q)=>p-q);
    cuts.slice(1).forEach((t,j)=>{
      const s=cuts[j], last=out.at(-1);
      if((t-s)*l<1) return;
      const mid=at((s+t)/2), under=near.filter(q=>regionHas(q.shape,...mid)).map(q=>q.level), level=under.length?Math.max(...under):0, from=at(s), end=last?.path.at(-1);
      if(last&&last.level===level&&Math.hypot(end[0]-from[0],end[1]-from[1])<1) last.path.push(at(t));else out.push({level,path:[from,at(t)]});
    });
  });
  return out;
}
