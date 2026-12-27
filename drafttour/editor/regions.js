// Shapes on the plan with holes in them, joined, cut and made wider: what shapely does for drafttour/outside.py. A region is a list of
// polygons, each a list of rings of [x, d] points in mm: the outer one and its holes. Nothing here knows about the plan or the page.
const regionHas=(region,x,y)=>{let hit=false;for(const poly of region) for(const ring of poly) for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [a,b]=ring[i],[c,d]=ring[j];if(b>y!==d>y&&x<(c-a)*(y-b)/(d-b)+a) hit=!hit;}return hit;};
const ringTurn=ring=>{let s=0;for(let i=0,j=ring.length-1;i<ring.length;j=i++) s+=ring[j][0]*ring[i][1]-ring[i][0]*ring[j][1];return s/2;};
const regionArea=region=>region.reduce((n,poly)=>n+poly.reduce((m,r,i)=>m+Math.abs(ringTurn(r))*(i?-1:1),0),0);
const widest=region=>region.reduce((a,b)=>!a||regionArea([b])>regionArea([a])?b:a,null);
const regionRound=region=>region.map(poly=>poly.map(ring=>ring.map(p=>p.map(v=>Math.round(v*10)/10))));
function segmentGap([x,y],[a,b],[c,d]){
  const dx=c-a, dy=d-b, t=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy||1)));
  return Math.hypot(x-a-t*dx,y-b-t*dy);
}
const regionGap=(region,p)=>{let far=Infinity;for(const poly of region) for(const r of poly) for(let i=0,j=r.length-1;i<r.length;j=i++) far=Math.min(far,segmentGap(p,r[j],r[i]));return far;};

// The region where rule says yes. rule gets has(i): whether a point lies in region i of the list. Every edge is cut where another one
// meets it, and stays when the rule says yes on one side of it only. fine: what is thinner than that is lost, in mm. Shapes that were rounded need more, so that no gap stays between them.
function mixRegions(list,rule,fine=.02){
  const near=fine/4, beside=fine, spots=new Map(), nodes=[], edges=[];
  const node=([x,y])=>{
    const i=Math.floor(x/near), j=Math.floor(y/near);
    for(let a=i-1;a<=i+1;a++) for(let b=j-1;b<=j+1;b++) for(const n of spots.get(a+','+b)||[]) if(Math.hypot(nodes[n][0]-x,nodes[n][1]-y)<near) return n;
    const key=i+','+j;if(!spots.has(key)) spots.set(key,[]);spots.get(key).push(nodes.length);
    return nodes.push([x,y])-1;
  };
  const boxes=list.map(region=>{
    const box=[Infinity,Infinity,-Infinity,-Infinity];
    for(const poly of region) for(const ring of poly) ring.forEach((a,i)=>{
      const b=ring[(i+1)%ring.length];
      box[0]=Math.min(box[0],a[0]);box[1]=Math.min(box[1],a[1]);box[2]=Math.max(box[2],a[0]);box[3]=Math.max(box[3],a[1]);
      if(Math.hypot(b[0]-a[0],b[1]-a[1])>near) edges.push({a,b,x0:Math.min(a[0],b[0])-near,x1:Math.max(a[0],b[0])+near,y0:Math.min(a[1],b[1])-near,y1:Math.max(a[1],b[1])+near,on:new Set([node(a),node(b)])});
    });
    return box;
  });
  edges.sort((p,q)=>p.x0-q.x0);
  for(let i=0;i<edges.length;i++) for(let j=i+1;j<edges.length&&edges[j].x0<=edges[i].x1;j++){
    const p=edges[i], q=edges[j];
    if(p.y0>q.y1||q.y0>p.y1) continue;
    const ux=p.b[0]-p.a[0], uy=p.b[1]-p.a[1], vx=q.b[0]-q.a[0], vy=q.b[1]-q.a[1], over=ux*vy-uy*vx;
    for(const e of [q.a,q.b]) if(segmentGap(e,p.a,p.b)<near){const n=node(e);p.on.add(n);q.on.add(n);}
    for(const e of [p.a,p.b]) if(segmentGap(e,q.a,q.b)<near){const n=node(e);p.on.add(n);q.on.add(n);}
    if(Math.abs(over)<1e-9*Math.hypot(ux,uy)*Math.hypot(vx,vy)) continue;
    const wx=q.a[0]-p.a[0], wy=q.a[1]-p.a[1], t=(wx*vy-wy*vx)/over, s=(wx*uy-wy*ux)/over;
    if(t>=0&&t<=1&&s>=0&&s<=1){const n=node([p.a[0]+ux*t,p.a[1]+uy*t]);p.on.add(n);q.on.add(n);}
  }
  const yes=(x,y)=>!!rule(i=>{const b=boxes[i];return x>=b[0]&&x<=b[2]&&y>=b[1]&&y<=b[3]&&regionHas(list[i],x,y);});
  const seen=new Set(), from=new Map();
  for(const {a,b,on} of edges){
    const dx=b[0]-a[0], dy=b[1]-a[1], row=[...on].sort((m,n)=>(nodes[m][0]-nodes[n][0])*dx+(nodes[m][1]-nodes[n][1])*dy);
    for(let k=1;k<row.length;k++){
      const m=row[k-1], n=row[k], key=m<n?m+' '+n:n+' '+m;
      if(m===n||seen.has(key)) continue;
      seen.add(key);
      const p=nodes[m], q=nodes[n], l=Math.hypot(q[0]-p[0],q[1]-p[1]), x=(p[0]+q[0])/2, y=(p[1]+q[1])/2, ox=-(q[1]-p[1])/l*beside, oy=(q[0]-p[0])/l*beside;
      const left=yes(x+ox,y+oy);
      if(left===yes(x-ox,y-oy)) continue;
      const [s,e]=left?[m,n]:[n,m];
      if(!from.has(s)) from.set(s,[]);
      from.get(s).push(e);
    }
  }
  const into=new Map();                                             // loose ends, where two edges almost lie on each other, go
  for(const [s,ways] of from) for(const e of ways) into.set(e,[...(into.get(e)||[]),s]);
  const loose=[...new Set([...from.keys(),...into.keys()])];
  while(loose.length){
    const n=loose.pop(), a=from.get(n)||[], b=into.get(n)||[];
    if(!a.length===!b.length) continue;
    for(const e of a){into.get(e).splice(into.get(e).indexOf(n),1);loose.push(e);}
    for(const s of b){from.get(s).splice(from.get(s).indexOf(n),1);loose.push(s);}
    a.length=b.length=0;
  }
  const outer=[], holes=[];                                         // the inside lies to the left of every edge that is left
  for(const [start,ways] of from) while(ways.length){
    const path=[start];let at=ways.pop(), back=start;
    while(at!==start){
      path.push(at);
      const next=from.get(at);
      if(!next?.length) break;
      const turn=n=>{const a=Math.atan2(nodes[back][1]-nodes[at][1],nodes[back][0]-nodes[at][0]), b=Math.atan2(nodes[n][1]-nodes[at][1],nodes[n][0]-nodes[at][0]);return ((a-b)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)||2*Math.PI;};
      let best=0;
      for(let k=1;k<next.length;k++) if(turn(next[k])<turn(next[best])) best=k;
      back=at;at=next.splice(best,1)[0];
    }
    if(at!==start) continue;
    const ring=straight(path.map(n=>nodes[n]));
    if(ring.length<3||Math.abs(ringTurn(ring))<100) continue;
    (ringTurn(ring)>0?outer:holes).push(ring);
  }
  const out=outer.map(r=>[r]);
  for(const h of holes){
    const [x,y]=[(h[0][0]+h[1][0])/2,(h[0][1]+h[1][1])/2], home=out.filter(([r])=>regionHas([[r]],x,y)||regionGap([[r]],[x,y])<near).sort((a,b)=>Math.abs(ringTurn(a[0]))-Math.abs(ringTurn(b[0])))[0];
    if(home) home.push(h);
  }
  return out;
}
function straight(ring){                                           // without the points that lie on a side
  let out=ring, was;
  do{was=out.length;out=out.filter((p,i)=>{const a=out[(i||out.length)-1], b=out[(i+1)%out.length];return i%2||segmentGap(p,a,b)>.05;});if(out.length===was) out=out.filter((p,i)=>!(i%2)||segmentGap(p,out[i-1],out[(i+1)%out.length])>.05);}while(out.length<was&&out.length>3);
  return out;
}
const joinRegions=(list,fine)=>mixRegions(list,has=>list.some((_,i)=>has(i)),fine);
const cutRegion=(region,list,fine)=>list.length&&region.length?mixRegions([region,...list],has=>has(0)&&!list.some((_,i)=>has(i+1)),fine):region;
const sharedRegion=(...list)=>mixRegions(list,has=>list.every((_,i)=>has(i)));

// A region that is wider all around, or narrower with by under 0. Its corners stay sharp, or get round.
function growRegion(region,by,round=false){
  const far=Math.abs(by), strips=[];
  if(!far) return region;
  for(const poly of region) for(const [k,given] of poly.entries()){
    const ring=straight(given), side=ringTurn(ring)>0===!k===by>0?1:-1;       // the strips lie to the right of an outer ring that runs with its inside on the left
    const n=ring.map((a,i)=>{const b=ring[(i+1)%ring.length], l=Math.hypot(b[0]-a[0],b[1]-a[1]);return [(b[1]-a[1])/l*side*far,-(b[0]-a[0])/l*side*far];});
    ring.forEach((a,i)=>{
      const b=ring[(i+1)%ring.length], u=n[i], v=n[(i+1)%ring.length];
      strips.push([[[a,b,[b[0]+u[0],b[1]+u[1]],[a[0]+u[0],a[1]+u[1]]]]]);
      if((u[0]*v[1]-u[1]*v[0])*side<=1e-6*far*far) return;            // the corner turns the other way, so that the strips overlap
      const p=[b[0]+u[0],b[1]+u[1]], q=[b[0]+v[0],b[1]+v[1]], cos=(u[0]*v[0]+u[1]*v[1])/far/far;
      if(round){
        const from=Math.atan2(u[1],u[0]), wide=Math.acos(Math.max(-1,Math.min(1,cos)))*side, steps=Math.max(1,Math.ceil(Math.abs(wide)/(Math.PI/16)));
        strips.push([[[b,...Array.from({length:steps+1},(_,j)=>{const t=from+wide*j/steps;return [b[0]+Math.cos(t)*far,b[1]+Math.sin(t)*far];})]]]);
      }else if(cos<-.5){                                              // a sharp corner is cut off at twice the width, as the build does it
        const c=Math.sqrt((1+cos)/2), t=(2-c)/Math.sqrt(1-c*c)*side;
        strips.push([[[b,p,[p[0]-u[1]*t,p[1]+u[0]*t],[q[0]+v[1]*t,q[1]-v[0]*t],q]]]);
      }else strips.push([[[b,p,[b[0]+(u[0]+v[0])/(1+cos),b[1]+(u[1]+v[1])/(1+cos)],q]]]);
    });
  }
  return by>0?joinRegions([region,...strips]):cutRegion(region,strips);
}
// The parts of the line from a to b that lie in a region, as [t0, t1] with t from 0 to 1
function lineIn(region,a,b){
  const cuts=[0,1], ux=b[0]-a[0], uy=b[1]-a[1], out=[];
  for(const poly of region) for(const r of poly) for(let i=0,j=r.length-1;i<r.length;j=i++){
    const [p,q]=[r[j],r[i]], vx=q[0]-p[0], vy=q[1]-p[1], over=ux*vy-uy*vx;
    if(Math.abs(over)<1e-9) continue;
    const wx=p[0]-a[0], wy=p[1]-a[1], t=(wx*vy-wy*vx)/over, s=(wx*uy-wy*ux)/over;
    if(t>0&&t<1&&s>-1e-9&&s<1+1e-9) cuts.push(t);
  }
  cuts.sort((p,q)=>p-q);
  for(let i=1;i<cuts.length;i++){
    const t=(cuts[i-1]+cuts[i])/2;
    if(cuts[i]-cuts[i-1]<1e-9||!regionHas(region,a[0]+ux*t,a[1]+uy*t)) continue;
    if(out.length&&cuts[i-1]-out.at(-1)[1]<1e-9) out.at(-1)[1]=cuts[i];else out.push([cuts[i-1],cuts[i]]);
  }
  return out;
}
// The own floor of a room where stairs or a high room below leave it open, or nothing where it is whole.
function laidFloor(room){
  if(!M?.voids?.length) return null;
  const own=joinRegions(roomRings(room).map(q=>[[q]])), left=cutRegion(own,M.voids.map(v=>[[v.ring]]));
  return regionArea(own)-regionArea(left)>1?{laid:regionRound(left)}:null;
}
