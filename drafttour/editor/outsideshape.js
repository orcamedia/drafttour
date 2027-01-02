// The roof, the garden and the pools as shapes, for the 3D view, the 3D file and a tour made in this page: the same sums as in
// drafttour/outside.py, which a build uses, and the same data for viewer/outside.js. test_outside.py compares the two.
const OUTWAY={right:[1,0],left:[-1,0],down:[0,1],up:[0,-1]};
const planeAt=([h,x,d],p)=>h+x*p[0]+d*p[1];
const cutConvex=(ring,k,o)=>{                                       // the part of a shape without inward corners where plane k is not above plane o
  const [a,b,c]=[k[0]-o[0],k[1]-o[1],k[2]-o[2]], n=Math.hypot(b,c), f=p=>(a+b*p[0]+c*p[1])/n, out=[];
  if(n<1e-9) return a<=0?ring:[];
  ring.forEach((p,i)=>{
    const q=ring[(i+1)%ring.length], u=f(p), v=f(q);
    if(u<=0) out.push(p);
    if(u<0&&v>0||u>0&&v<0) out.push([p[0]+(q[0]-p[0])*u/(u-v),p[1]+(q[1]-p[1])*u/(u-v)]);
  });
  return out;
};
function fewerPoints(ring,tol){                                    // without corners that lie closer than tol to the line between others
  let far=0, half=0;
  ring.forEach((p,i)=>{const d=Math.hypot(p[0]-ring[0][0],p[1]-ring[0][1]);if(d>far){far=d;half=i;}});
  const thin=list=>{
    let best=0, at=0;
    for(let i=1;i<list.length-1;i++){const d=segmentGap(list[i],list[0],list.at(-1));if(d>best){best=d;at=i;}}
    return best>tol?[...thin(list.slice(0,at+1)).slice(0,-1),...thin(list.slice(at))]:[list[0],list.at(-1)];
  };
  const out=[...thin(ring.slice(0,half+1)).slice(0,-1),...thin([...ring.slice(half),ring[0]]).slice(0,-1)];
  return out.length<3?ring:out.length>3&&segmentGap(out[0],out.at(-1),out[1])<=tol?out.slice(1):out;
}
const leftTurning=ring=>ringTurn(ring)<0?[...ring].reverse():ring;
function convexParts(ring){                                        // the largest pieces without an inward corner, as convex() in outside.py
  const todo=[leftTurning(ring)], out=[], most=60;
  while(todo.length){
    if(todo.length+out.length>most) throw Error('the outline has too many corners for a sloped roof. Use a flat roof');
    const q=todo.pop(), n=q.length;
    const i=q.findIndex((r,k)=>{const a=q[(k||n)-1], b=q[(k+1)%n], u=[r[0]-a[0],r[1]-a[1]], v=[b[0]-r[0],b[1]-r[1]];return (u[0]*v[1]-u[1]*v[0])/(Math.hypot(...u)*Math.hypot(...v)||1)<-.01;});
    if(i<0){out.push(q);continue;}
    const r=q[i], a=q[(i||n)-1], b=q[(i+1)%n];
    for(const [way,side] of [[[r[0]-a[0],r[1]-a[1]],1],[[r[0]-b[0],r[1]-b[1]],-1]]){
      const l=Math.hypot(...way), d=[way[0]/l,way[1]/l];let t=Infinity, at=-1;
      q.forEach((p,j)=>{
        const e=q[(j+1)%n], vx=e[0]-p[0], vy=e[1]-p[1], over=d[0]*vy-d[1]*vx, wx=p[0]-r[0], wy=p[1]-r[1], along=wx*d[0]+wy*d[1];
        if(j!==i&&along>1&&Math.abs(wx*d[1]-wy*d[0])<.05&&along<t){t=along;at=j;return;}
        if(Math.abs(over)<1e-9*Math.hypot(vx,vy)) return;
        const far=(wx*vy-wy*vx)/over, s=(wx*d[1]-wy*d[0])/over;
        if(far>1&&s>=0&&s<=1&&far<t){t=far;at=j;}
      });
      if(at<0) throw Error('a sloped roof does not fit on this outline. Use a flat roof');
      const hit=[r[0]+d[0]*t,r[1]+d[1]*t], walk=(from,to)=>{const list=[];for(let k=from;k!==to;k=(k+1)%n) list.push(q[k]);return [...list,q[to]];};
      const parts=[[...walk(i,at),hit],[hit,...walk((at+1)%n,i)]].map(p=>p.filter((v,k)=>Math.hypot(v[0]-p[(k+1)%p.length][0],v[1]-p[(k+1)%p.length][1])>.01)).filter(p=>p.length>2);
      const by=Math.min(20,(t+1)/2), near=[r[0]+d[0]*by-d[1]*side*5,r[1]+d[1]*by+d[0]*side*5], off=p=>regionHas([[p]],...near)?0:regionGap([[p]],near);
      const best=parts.sort((x,y)=>off(x)-off(y))[0];
      if(Math.abs(ringTurn(best))>1e4) todo.push(fewerPoints(best,1));
    }
  }
  const keep=[];
  for(const q of out.sort((x,y)=>ringTurn(y)-ringTurn(x))) if(!keep.some(k=>q.every(p=>regionHas([[k]],...p)||regionGap([[k]],p)<2))) keep.push(q);
  return keep;
}
function roofSlopes(ring,tan,down,gable,axis){
  const n=ring.length, sidesOf=ring.map((a,i)=>[a,ring[(i+1)%n]]), out=[];
  if(gable&&!axis){                                                // along the longer side of the smallest rectangle around it
    let least=Infinity;
    for(const [a,b] of sidesOf){
      const l=Math.hypot(b[0]-a[0],b[1]-a[1]);if(l<1e-6) continue;
      const u=[(b[0]-a[0])/l,(b[1]-a[1])/l], s=ring.map(p=>p[0]*u[0]+p[1]*u[1]), t=ring.map(p=>p[1]*u[0]-p[0]*u[1]), w=Math.max(...s)-Math.min(...s), h=Math.max(...t)-Math.min(...t);
      if(w*h<least-1){least=w*h;const v=[-u[1],u[0]];axis=Math.abs(w-h)<1?Math.abs(v[1])>Math.abs(u[1])?v:u:w>h?u:v;}
    }
  }
  const slope=(a,b)=>{const l=Math.hypot(b[0]-a[0],b[1]-a[1]);return [l,-(b[1]-a[1])/l,(b[0]-a[0])/l];};
  if(gable&&sidesOf.filter(([a,b])=>{const [l,x,d]=slope(a,b);return l>1&&Math.abs(x*axis[0]+d*axis[1])<=.8;}).length<2) gable=false;
  for(const [a,b] of sidesOf){
    const [l,x,d]=slope(a,b);
    if(l<1||gable&&Math.abs(x*axis[0]+d*axis[1])>.8) continue;
    out.push([-tan*(a[0]*x+a[1]*d)-down,tan*x,tan*d]);
  }
  return out;
}
const samePlane=(p,q)=>Math.hypot(p[1]-q[1],p[2]-q[2])<1e-6&&Math.abs(p[0]-q[0])<.5;
// A shape without inward corners, less another one like that, as pieces of the same kind. No corner is lost here, however narrow a piece is
function withoutConvex(list,hole){
  const lines=leftTurning(hole).filter((p,i,r)=>{const q=r[(i+1)%r.length];return Math.hypot(q[0]-p[0],q[1]-p[1])>.01;}).map((a,i,r)=>{const b=r[(i+1)%r.length], l=Math.hypot(b[0]-a[0],b[1]-a[1])||1, x=(b[0]-a[0])/l, y=(b[1]-a[1])/l;return [y*a[0]-x*a[1],-y,x];}), flat=[0,0,0], left=[];
  for(let q of list) for(const line of lines){
    const off=cutConvex(q,line,flat);
    if(off.length>2&&Math.abs(ringTurn(off))>.5) left.push(off);
    q=cutConvex(q,flat,line);
    if(q.length<3||Math.abs(ringTurn(q))<.5) break;
  }
  return left;
}
function roofSurface(ring,tan,down,gable,axis){                     // [{shape, plane}]: the parts of the slopes that are seen from above
  const parts=convexParts(ring).map(q=>[q,roofSlopes(q,tan,down,gable,axis)]), found=[];
  for(const [i,[q,planes]] of parts.entries()) for(const k of planes){
    let g=q;
    for(const o of planes) if(o!==k&&g.length) g=cutConvex(g,k,o);
    if(g.length<3) continue;
    let left=[g];
    for(const [j,[r,others]] of parts.entries()){                   // the part of it over which another roof is higher
      if(j===i||!left.length) continue;
      let h=r;
      for(const o of others) h=samePlane(k,o)?j<i?h:[]:h.length?cutConvex(h,k,o):h;
      if(h.length>2&&Math.abs(ringTurn(h))>1) left=withoutConvex(left,h);
    }
    if(!left.length) continue;
    const old=found.find(f=>samePlane(f.plane,k));
    if(old) old.pieces.push(...left);else found.push({pieces:left,plane:k});
  }
  return found.map(({pieces,plane})=>{
    const all=pieces.map(q=>[leftTurning(q)]), whole=regionArea(all), joined=[.02,.3].map(fine=>joinRegions(all.map(q=>[q]),fine)).find(s=>Math.abs(regionArea(s)-whole)<whole*2e-4+100);
    return {shape:joined||all,plane};
  });
}
function uprights(region,faces,inside,low,high,mark=0){             // upright faces along the edges of a shape, as [x, d, x, d, four heights], cut where the roof passes the height mark
  const out=[];
  for(const poly of region) for(const ring of poly) ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length], l=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(l<1) return;
    const n=[-(b[1]-a[1])/l*inside,(b[0]-a[0])/l*inside], p=[a[0]+n[0],a[1]+n[1]], q=[b[0]+n[0],b[1]+n[1]], at=t=>[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t];
    const cuts=faces.flatMap(f=>lineIn(f.shape,p,q).filter(([s,t])=>(t-s)*l>=1).map(([s,t])=>[s,t,planeAt(f.plane,at(s)),planeAt(f.plane,at(t))])).flatMap(q=>{const [s,t,h0,h1]=q;if(!mark||(h0-mark)*(h1-mark)>=0) return [q];const u=s+(t-s)*(mark-h0)/(h1-h0);return [[s,u,h0,mark],[u,t,mark,h1]];}).sort((x,y)=>x[0]-y[0]);
    for(const [s,t,h0,h1] of cuts){
      const z=[low(h0),low(h1),high(h1),high(h0)];
      if(Math.max(z[2]-z[1],z[3]-z[0])<5) continue;
      out.push([s,t].flatMap(v=>[a[0]+(b[0]-a[0])*v,a[1]+(b[1]-a[1])*v]).concat(z).map(tenth));
    }
  });
  return out;
}
function onSlope(faces,at,wide,up,what){                            // what stands or lies on a slope: its foot, and where and how steep it is
  const k=faces.find(f=>regionHas(f.shape,...at)||regionGap(f.shape,at)<=1);
  if(!k) throw Error(what+': it is not on the roof');
  const [h,x,d]=k.plane, tan=Math.hypot(x,d);
  if(tan<.02) throw Error(what+': it needs a sloping roof');
  const down=[-x/tan,-d/tan], [back,front]=up(tan), s=[-down[1],down[0]];
  const foot=[[-1,front],[1,front],[1,back],[-1,back]].map(([i,u])=>[at[0]+s[0]*wide/2*i-down[0]*u,at[1]+s[1]*wide/2*i-down[1]*u]);
  if(regionArea(cutRegion([[foot]],[k.shape]))>1e4) throw Error(what+': it does not fit on this slope. Move it '+(front===0?'down the slope':'to the middle of the slope')+', or make it smaller');
  return [foot,{at:at.map(tenth),down:down.map(v=>+v.toFixed(7)),tan:+tan.toFixed(7),z:tenth(h+x*at[0]+d*at[1]),width:wide}];
}
function roofFoot(faces,kind,q,name){                              // kind: dormer or window. What it covers of the roof, seen from above
  if(kind==='window'){const l=q.length??1180;return onSlope(faces,q.at,q.width??780,tan=>[l/2/Math.hypot(1,tan),-l/2/Math.hypot(1,tan)],name);}
  const w=q.width??1800;return onSlope(faces,q.at,w,tan=>[((q.height??1400)+dormerRise(q,tan))/tan,0],name);
}
const dormerRise=(q,tan)=>(q.type||'gable')==='gable'?(q.width??1800)/2*Math.min(tan,1):0;
function roofOpenings(o,faces){
  const feet=[], dormers=[], windows=[], add=(name,foot)=>{
    const over=feet.find(f=>regionArea(sharedRegion([[f.foot]],[[foot]]))>1e4);
    if(over) throw Error(name+': it overlaps '+over.name);
    feet.push({name,foot});
  };
  (o.dormers||[]).forEach((q,i)=>{
    const name='dormer '+(i+1), [foot,d]=roofFoot(faces,'dormer',q,name);
    add(name,foot);dormers.push({...d,type:q.type||'gable',height:q.height??1400,rise:tenth(dormerRise(q,d.tan))});
  });
  (o.windows||[]).forEach((q,i)=>{
    const name='roof window '+(i+1), [foot,d]=roofFoot(faces,'window',q,name);
    add(name,foot);windows.push({...d,length:q.length??1180});
  });
  return {dormers,windows};
}
// The roof over the highest floor. shell and covered: regions, the whole of that floor and what of it has a ceiling
const roofGiven=given=>typeof given==='string'?{type:given}:given||{};
// Which floor of n the roof lies over, from 0, as roofed() in outside.py
const roofLevel=(o,n)=>{const k=o?.roof?.floor;return Number.isInteger(k)&&k>=1&&k<=n?k-1:n-1;};
// Its gable ends as far over the walls as overhang_ends says, as ended() there
const roofReach=o=>{const pair=v=>Array.isArray(v)?v:[v,v], ends=pair(o.overhang_ends??o.overhang??500), tips=o.overhang_ridge===undefined?ends:pair(o.overhang_ridge);return [[ends[0],tips[0]],[ends[1],tips[1]]];}; // at the eaves and at the ridge, for both ends
function roofEnded(o,ring,off=[]){                                 // off: gets the corners to take off where the ridge reaches further than the eaves
  if(o.overhang_ends===undefined&&o.overhang_ridge===undefined) return ring;
  const k=o.ridge==='across'?0:1, ends=roofReach(o), edge=[Math.min(...ring.map(p=>p[k])),Math.max(...ring.map(p=>p[k]))], by=[-(ends[0][1]-(o.overhang??500)),ends[1][1]-(o.overhang??500)];
  if(ends.some(([low,tip])=>tip<low)) throw Error('the ridge must reach as far as the roof does at that end, or further');
  if(edge.some(e=>ring.filter(p=>Math.abs(p[k]-e)<1).length<2)) throw Error('a longer overhang at the ends needs walls that stand straight across the ridge there');
  edge.forEach((e,i)=>{
    const [low,tip]=ends[i], on=ring.filter(p=>Math.abs(p[k]-e)<1).map(p=>p[1-k]).sort((a,b)=>a-b);
    if(tip===low) return;
    if(on.length!==2) throw Error('a ridge that reaches further is for a roof with one gable at each end');
    const u=e+by[i], back=u-(i?1:-1)*(tip-low);
    for(const v of on) off.push([[leftTurning([[back,v],[u,v],[u,(on[0]+on[1])/2]].map(([a,b])=>k?[b,a]:[a,b]))]]);
  });
  return ring.map(p=>{const q=[...p], n=edge.findIndex(e=>Math.abs(p[k]-e)<1);if(n>=0) q[k]=edge[n]+by[n];return q;});
}
// The slopes of the roof, in mm above where it meets the outer walls, as shape_of_roof() in outside.py
function roofBody(o,shell,covered){
  const kind=o.type||'flat';
  if(kind==='none'||!covered.length) return null;
  covered=joinRegions([covered]);                                  // with its inside to the left of every edge
  const parapet=kind==='flat'?o.parapet??300:0, over=o.overhang??(kind==='flat'?0:500), thick=o.thickness??(parapet?150:o.cover==='thatch'?300:200), tan=Math.tan((o.pitch??(kind==='shed'?10:25))*Math.PI/180);
  const whole=joinRegions(covered.map(poly=>growRegion(growRegion([[leftTurning(poly[0])]],300),-300).map(([r])=>[fewerPoints(r,5)]))), off=[], full=(over?growRegion(whole,over):whole).map(([r])=>[leftTurning(kind==='gable'?roofEnded(o,fewerPoints(r,1),off):fewerPoints(r,1))]);
  const wide=off.length?cutRegion(full,off):full, open=[...cutRegion(shell,[covered]),...off.flat()];let faces=[];
  for(const [ring] of full){
    if(kind==='flat') faces.push({shape:[[ring]],plane:[0,0,0]});
    else if(kind==='shed'){const [x,d]=OUTWAY[o.rise||'up'], low=Math.min(...whole.flatMap(([r])=>r.map(p=>x*p[0]+d*p[1])));faces.push({shape:[[ring]],plane:[-tan*low,tan*x,tan*d]});}
    else faces.push(...roofSurface(ring,tan,tan*over,kind==='gable',{across:[1,0],down:[0,1]}[o.ridge]));
  }
  if(open.length) faces=faces.map(f=>({...f,shape:cutRegion(f.shape,[open])}));
  faces=faces.filter(f=>regionArea(f.shape)>100);
  if(!faces.length) return null;
  return {kind,parapet,thick,covered,faces,total:open.length?cutRegion(wide,[open]):wide};
}
// ceil: how high its walls are. base: the height of its floor. lets: what atticMade() in roofrooms.js found that opens into a room below
function roofShape(given,shell,covered,ceil,y=0,lets=[]){
  const o=roofGiven(given), eaves=o.eaves??ceil, above=ceil-eaves, base=y+eaves;
  if(above<0) throw Error('it meets the outer walls at '+eaves+' mm, and they are '+ceil+' mm high');
  const made=roofBody(o,shell,covered);
  if(!made) return null;
  const {kind,parapet,thick,faces,total}=made, {dormers,windows}=roofOpenings(o,faces), opened=lets.filter(q=>q.open), plane=k=>[+k[0].toFixed(2),+k[1].toFixed(7),+k[2].toFixed(7)];covered=made.covered;
  for(const q of opened) (q.kind==='dormer'?dormers:windows)[q.i].open=1;
  const high=Math.max(...faces.flatMap(f=>f.shape.flatMap(([r])=>r.map(p=>planeAt(f.plane,p)))))+thick;
  return {type:kind,base,thick,color:o.color||(kind==='flat'?'#b9b4aa':o.cover==='thatch'?'#a88c60':'#8f4f3c'),...(o.cover==='thatch'&&{cover:'thatch'}),under:o.underside||'#f1ece2',faces:faces.map(f=>opened.length?{polys:regionRound(cutRegion(f.shape,opened.map(q=>q.hole))),tiles:regionRound(cutRegion(f.shape,opened.map(q=>q.tiles||q.hole))),plane:plane(f.plane)}:{polys:regionRound(f.shape),plane:plane(f.plane)}),
    edges:uprights(total,faces,1,h=>h,h=>h+thick),walls:uprights(covered,faces,1,h=>above?Math.min(h,above):0,h=>h,above),...(dormers.length&&{dormers}),...(windows.length&&{windows}),
    ...(parapet&&{parapet:{polys:regionRound(cutRegion(total,[growRegion(total,-150)])),height:parapet}}),top:Math.round(base+high+parapet)};
}
// The underside of a sloped roof over the top floor, in mm above that floor, and what can open in it, as slopes_over() in outside.py
function roofOver(given,shell,covered,ceil){
  const o=roofGiven(given), made=roofBody(o,shell,covered), base=o.eaves??ceil;
  if(!made) return null;
  let lets=[];
  try{const {dormers,windows}=roofOpenings(o,made.faces);lets=[...dormers.map((q,i)=>roofLet(q,'dormer',i,base+made.thick,made.thick)),...windows.map((q,i)=>roofLet(q,'window',i,base+made.thick,made.thick))];}catch{}       // the panel of the outside says what is wrong
  return {slopes:made.faces.map(f=>({shape:f.shape,plane:[f.plane[0]+base,f.plane[1],f.plane[2]]})),lets};
}
function roofLet(q,kind,i,top,thick){                               // as through() in outside.py
  const [x,d]=q.at, [a,b]=q.down, put=(s,u)=>[x-b*s-a*u,d+a*s-b*u], shape=points=>[[leftTurning(points)]];
  if(kind!=='dormer'){
    const w=q.width/2-70, l=(q.length/2-65)/Math.hypot(1,q.tan);
    return {kind,i,hole:shape([put(-w,-l),put(w,-l),put(w,l),put(-w,l)]),pieces:[],up:80,thick,open:false};
  }
  const cheek=100, high=top+q.z+q.height, k=q.rise/(q.width/2), w=q.width/2-cheek, back=(q.height+q.rise+2000)/q.tan;
  const pieces=(q.rise?[-1,1]:[0]).map(s=>{const h=high+q.rise, e=k*s*b, f=-k*s*a, l=s<1?-w:0, r=s>-1?w:0;return {shape:shape([put(l,cheek),put(r,cheek),put(r,back),put(l,back)]),plane:[h-e*x-f*d,e,f]};});
  return {kind,i,hole:[],pieces,open:false,thick,lid:90,front:cheek,spot:put(0,cheek),across:p=>-b*(p[0]-x)+a*(p[1]-d),into:p=>-a*(p[0]-x)-b*(p[1]-d),half:q.width/2-180,sill:top+q.z+160,head:top+q.z+q.height-120};
}
function poolShape(p){                                              // the basin, as pool() in outside.py
  const ring=poolRing(p), depth=poolDepth(p), shallow=p.shallow??depth, [h,x,d]=poolFloor(p), {treads,ladder,disc}=poolInside(p);
  const wide=poolEdge(p), water=[[leftTurning(ring)]], grow=by=>growRegion(water,by,!POOL_SHARP.includes(p.form||'rectangle')), rim=wide?grow(wide):water, over=p.overflow&&poolSpill(p,water,grow);
  return {water,rim,data:{water:regionRound(water),plane:[+h.toFixed(2),+x.toFixed(7),+d.toFixed(7)],depth:[shallow,depth],color:p.color||'#4fb6c9',...(p.light&&{lit:true}),edge:wide||disc?regionRound(cutRegion(disc?joinRegions([rim,disc]):rim,[water,...(over||[])])):[],...(over&&{fall:POOL_FALL,over:over.map(regionRound)}),
    ...(treads.length&&{treads:treads.map(t=>({z:tenth(t.z),polys:regionRound(t.shape)}))}),...(ladder&&{ladder})}};
}
// The wall that a climber grows on: the way from it to the plant, and how far that is, as climbs() in outside.py. walls: rings
function climbsOn([x,y],walls){
  let best=null;
  for(const r of walls) r.forEach(([a,b],i)=>{
    const [c,d]=r[(i+1)%r.length], l=Math.hypot(c-a,d-b);if(l<1) return;
    const u=(c-a)/l, v=(d-b)/l, t=(x-a)*u+(y-b)*v, off=(y-b)*u-(x-a)*v;
    if(t<0||t>l||Math.abs(off)>DATA.outsideRules.climb||best&&Math.abs(off)>=Math.abs(best[2])-.01) return;
    const s=off>.5||off>-.5&&!regionHas([[r]],a+u*t-v*2,b+v*t+u*2)?1:-1;best=[-v*s,u*s,Math.abs(off)];
  });
  return best&&{n:best.slice(0,2).map(k=>+k.toFixed(4)+0),gap:tenth(best[2])};
}
// The timber under what a floor reaches over the one below, as framed() in outside.py
function framedUnder(q,low,high){
  const rules=DATA.outsideRules, {wide,edge:out,lip}=rules.frame, shell=high.shell, holes=high.holes||[], over=cutRegion(shell,[low.shell]).filter(p=>regionArea([p])>1e5);if(!over.length) return null;
  let edge=cutRegion(growRegion(shell,out),[growRegion(shell,out-wide),low.shell]);const beams=[];
  if(holes.length) edge=cutRegion(joinRegions([edge,cutRegion(sharedRegion(over,growRegion(holes,wide)),[low.shell])]),[growRegion(holes,-lip)]);      // stairs come up here: open, with an edge around it
  for(const p of over){
    const [a,b,c,d]=bounds(p[0]), right=(q.along||(c-a<=d-b?'right':'down'))==='right', start=right?b:a, end=right?d:c, n=Math.max(1,Math.ceil((end-start)/(q.spacing??rules.frame.spacing)-1e-6));
    for(let i=1;i<n;i++){const s=start+i*(end-start)/n, strip=[[leftTurning(boxRing(right?[a,s-wide/2,c,s+wide/2]:[s-wide/2,b,s+wide/2,d]))]];beams.push(...cutRegion(sharedRegion([p],strip),[edge,...(holes.length?[holes]:[])]).filter(g=>regionArea([g])>1e3));}
  }
  return {y:low.y+low.ceil,top:high.y,h:q.height??rules.frame.height,color:q.color||rules.timber,under:regionRound(holes.length?cutRegion(over,[holes]):over),edge:regionRound(edge),beams:regionRound(beams)};
}
// The beach along one side of the plot, as shore() in outside.py. fall: how far a point lies under the ground of the garden, as a height
function shoreOf(o,plot){
  const q=o.shore;if(!q||o.ground==='water') return null;
  const [x,d]=OUTWAY[q.side], k=x?0:1, s=x||d, b=bounds(plot), edge=s>0?b[k+2]:b[k], beach=q.beach??6000, below=q.below??600, start=edge-s*beach, r=[...b], sand=DATA.outsideRules.grounds.sand[1];
  r[s>0?k:k+2]=start;const region=[[leftTurning(boxRing(r))]];
  return {region,fall:(...at)=>-tenth(below*Math.min(1,Math.max(0,(at[k]-start)*s/beach)))||0,data:{side:q.side,start,edge,beach,below,depth:q.depth??2500,color:q.color||DATA.outsideRules.grounds.water[1],sand:o.ground==='sand'&&o.ground_color||sand,polys:regionRound(region)}};
}
// The top of the beach as a line, and what of the plot lies level before it
const beachTop=coast=>{if(!coast) return null;const [a,b,c,d]=bounds(coast.region[0][0]), {side,start}=coast.data;return OUTWAY[side][0]?[[start,b],[start,d]]:[[a,start],[c,start]];};
function flatPart(b,coast){const [x,d]=OUTWAY[coast.data.side], k=x?0:1, r=[...b];r[(x||d)>0?k+2:k]=coast.data.start;return r;}
// Where a gate stands: the nearest point of the edge of the plot, or of the top of the beach when the fence goes on along it
function gatePoint(ring,top,p){
  const at=edgePoint(ring,p), low=top&&edgePoint(top,p), far=q=>Math.hypot(q[0]-p[0],q[1]-p[1]);
  return low&&far(low)<=far(at)?{at:low,low:true}:{at,low:false};
}
// The posts of a gate and its leaves, as gate() in drafttour/outside.py makes them
function openGate(at,line,land,wide,leaf,high,up){
  const rules=DATA.outsideRules.gate, {post,thick,side}=rules, off=line.map((a,i)=>{const b=line[(i+1)%line.length], q=edgePoint([a,b],at);return Math.hypot(q[0]-at[0],q[1]-at[1]);}), i=off.indexOf(Math.min(...off)), a=line[i], b=line[(i+1)%line.length], l=Math.hypot(b[0]-a[0],b[1]-a[1]);
  let u=[(b[0]-a[0])/l,(b[1]-a[1])/l], n=[-u[1],u[0]];if(u[0]<-1e-6||u[0]<1e-6&&u[1]<-1e-6) u=u.map(v=>-v);
  if(!insideRing(land[0],[at[0]+n[0]*50,at[1]+n[1]*50])) n=n.map(v=>-v);
  const p=(s,t)=>[tenth(at[0]+u[0]*s+n[0]*t),tenth(at[1]+u[1]*s+n[1]*t)], two=wide>1300, long=(two?wide/2:wide)-side, band=(s,s1,t,t1)=>[p(s,t),p(s,t1),p(s1,t1),p(s1,t)];
  return {leaf,height:high,posts:[-1,1].map(k=>band(k*wide/2,k*(wide/2+post),-post/2,post/2)),leaves:(two?[-1,1]:[-1]).map(k=>band(k*(wide/2+side),k*(wide/2+side+thick),post/2+side,post/2+side+long)),...up([at[0]+n[0]*50,at[1]+n[1]*50])};
}
// Everything around the building. Without a ground there is no steps, grid or place. floors: of each, from below, { shell, covered, outdoor: regions, y, ceil }. ground: { doors: [{ ring, outside, v, turn, wide }], blocks: [box or ring], start }
function outsideShapes(o,floors,ground){
  const drop=o.drop??150, building=floors[0].shell, shell=building[0][0], plot=[[leftTurning(outsidePlot(o,shell))]], top=floors[roofLevel(o,floors.length)], rules=DATA.outsideRules, sea=o.ground==='water', below=o.water_below??1500, name=o.name||(sea?'Deck':'Garden');      // over water, heights over the ground are heights over the decks
  const roof=roofShape(o.roof,top.shell,top.covered,top.ceil,top.y,top.lets), pools=[], raised=[], wet=[], stones=[];      // stones: the pools with their stone as it lies there, with its corners
  (o.pools||[]).forEach((p,i)=>{
    const {water,rim,data}=poolShape(p);
    if(p.floor){const f=floors[p.floor-1];raised.push({...data,name:null,level:p.floor-1,y:tenth(f.y+data.depth[1]+100),stand:tenth(f.y),side:regionRound(rim)});return;}
    wet.push(growRegion(water,poolEdge(p),true));stones.push(rim);pools.push({data:{...data,name:outsideName(o,i),...(sea&&{side:regionRound(rim),side_color:p.wall_color||'#8f6b48'})},water});
  });
  const areas=(o.areas||[]).map(q=>({type:q.type,name:q.name,level:q.level,wall_color:q.wall_color,color:q.color||rules.grounds[q.type][1],shape:mixRegions([[[q.shape||boxRing(q.at)]],plot,building],has=>has(0)&&has(1)&&!has(2))})).filter(q=>q.shape.length);
  const decks=!sea?plot:areas.length?joinRegions(areas.map(q=>q.shape)):[], dry=(x,y)=>!sea||regionHas(decks,x,y), coast=shoreOf(o,plot[0][0]), fall=coast?coast.fall:()=>0;
  const tops=levelTops(areas), floorAt=(x,y)=>regionHas(building,x,y)?drop:dry(x,y)?levelOver(tops,x,y)+fall(x,y):-below-rules.wade, up=at=>{const h=tenth(levelOver(tops,...at)+fall(...at));return h?{up:h}:{};};
  pools.forEach((p,i)=>{const t=tops.find(t=>regionArea(sharedRegion(t.shape,wet[i]))>1e4);if(t) p.data.up=t.level;});
  const flights=(o.steps||[]).map(q=>({...gardenFlight(q,floorAt),at:q.at,color:q.color})), stairs=flights.map(q=>[[q.foot]]);
  const lows=(o.low_walls||[]).map(q=>{
    const shape=mixRegions([[[leftTurning(q.shape||boxRing(q.at))]],decks,building],has=>has(0)&&has(1)&&!has(2)), near=growRegion(shape,50,true), beside=tops.filter(t=>regionArea(sharedRegion(t.shape,near))>1e3).map(t=>t.level), foot=Math.max(...beside,...(!beside.length||regionArea(cutRegion(near,tops.map(t=>t.shape)))>1e3?[0]:[]));
    return {shape,foot,top:foot+(q.height??LEVEL.wall),color:q.color||LEVEL.stone,...(q.finish==='boards'&&{finish:'boards'})};
  }).filter(q=>regionArea(q.shape)>=1e4);
  const seenOf=areas.map((q,i)=>cutRegion(q.shape,[...stones,...stairs,...areas.slice(i+1).map(k=>k.shape)]));
  const laid=areas.flatMap((q,i)=>levelSplit(seenOf[i],tops).map(({level,shape})=>({type:q.type,color:q.color,polys:regionRound(shape),...(q.name&&{name:String(q.name)}),...(level&&{level})})));
  const beds=seenOf.filter((q,i)=>areas[i].type==='flowerbed'&&q.length), bed=beds.length?joinRegions(beds):[];
  const base=o.ground||'grass', stuck=[...wet.flatMap(r=>r.map(([ring])=>({ring})))];

  let fence=null;
  if(o.fence){
    const own=typeof o.fence==='string'?{type:o.fence}:o.fence, kind=own.type||'timber', [,high,color,thick]=rules.fences[kind], ring=plot[0][0], near=growRegion(building,200,true), top=own.beach!==undefined?beachTop(coast):null, along=[], leaves=[];let paths=[];
    const gates=(own.gates||[]).map(g=>{
      const {at,low}=gatePoint(ring,top,g.at), wide=g.width??1200;if(g.leaf) leaves.push(openGate(at,low?top:ring,low?[boxRing(flatPart(bounds(ring),coast))]:[ring],wide,g.leaf,low?own.beach:own.height??high,up));
      return {at,r:wide/2+(g.leaf?rules.gate.post+(kind==='hedge'?thick/2:0):0)};});
    const walk=(a,b)=>{
      const l=Math.hypot(b[0]-a[0],b[1]-a[1]), u=[(b[0]-a[0])/l,(b[1]-a[1])/l];
      let free=[[0,1]];const without=([s,e])=>{free=free.flatMap(([p,q])=>s>=q||e<=p?[[p,q]]:[...(s>p?[[p,s]]:[]),...(e<q?[[e,q]]:[])]);};
      lineIn(near,a,b).forEach(without);if(coast&&!(top&&a===top[0])) lineIn(growRegion(coast.region,1,true),a,b).forEach(without);
      for(const g of gates){const t=(g.at[0]-a[0])*u[0]+(g.at[1]-a[1])*u[1], off=Math.hypot(g.at[0]-a[0]-u[0]*t,g.at[1]-a[1]-u[1]*t), h=Math.sqrt(Math.max(0,g.r**2-off**2));if(h) without([(t-h)/l,(t+h)/l]);}
      for(const [s,e] of free){
        const p=[a[0]+(b[0]-a[0])*s,a[1]+(b[1]-a[1])*s], q=[a[0]+(b[0]-a[0])*e,a[1]+(b[1]-a[1])*e], last=paths.at(-1);
        if(s<1e-9&&last&&Math.hypot(last.at(-1)[0]-p[0],last.at(-1)[1]-p[1])<.1) last.push(q);else paths.push([p,q]);
      }
    };
    if(top){walk(...top);along.push(...paths);paths=[];}
    ring.forEach((a,i)=>walk(a,ring[(i+1)%ring.length]));
    if(paths.length>1&&Math.hypot(paths[0][0][0]-paths.at(-1).at(-1)[0],paths[0][0][1]-paths.at(-1).at(-1)[1])<.1) paths[0]=[...paths.pop(),...paths[0].slice(1)];
    const long=p=>p.slice(1).reduce((n,q,i)=>n+Math.hypot(q[0]-p[i][0],q[1]-p[i][1]),0), kept=[...paths,...along].filter(p=>long(p)>200), highs=kept.map(p=>along.includes(p)?own.beach:own.height??high);
    fence={type:kind,height:own.height??high,color:own.color||color,thick,paths:kept.map(p=>p.map(q=>q.map(tenth))),...(leaves.length&&{gates:leaves})};
    const parts=tops.length?fence.paths.flatMap((p,i)=>levelAlong(p,tops).map(q=>({...q,high:highs[i]}))):[], lifted=parts.some(p=>p.level);
    if(kept.some(p=>along.includes(p))) fence.highs=lifted?parts.map(p=>p.high):highs;
    if(lifted) Object.assign(fence,{paths:parts.map(p=>p.path),ups:parts.map(p=>p.level)}); // it stands on the ground that is there
    for(const p of kept) p.slice(1).forEach((b,i)=>{const a=p[i], l=Math.hypot(b[0]-a[0],b[1]-a[1]), n=[-(b[1]-a[1])/l*(thick/2+10),(b[0]-a[0])/l*(thick/2+10)];stuck.push({ring:[[a[0]+n[0],a[1]+n[1]],[b[0]+n[0],b[1]+n[1]],[b[0]-n[0],b[1]-n[1]],[a[0]-n[0],a[1]-n[1]]]});});
    for(const g of leaves) for(const r of [...g.posts,...g.leaves]) stuck.push({ring:r});
  }
  const plants=(o.plants||[]).map(q=>{const [,usual,r]=rules.plants[q.type], h=q.height??usual;stuck.push({spot:q.at,r:r*(q.type==='shrub'?h/usual:1)});return {type:q.type,x:q.at[0],d:q.at[1],h,...up(q.at),...(q.type==='climber'&&{color:q.color||rules.bloom,...climbsOn(q.at,[building,...lows.map(k=>k.shape)].flat(2))})};});
  const lights=(o.lights||[]).map(q=>{const [,usual,r]=rules.lights[q.type];stuck.push({spot:q.at,r});return {type:q.type,x:q.at[0],d:q.at[1],h:q.height??usual,...up(q.at)};});
  const posts=(o.posts||[]).map(q=>{
    const wide=q.width??rules.post.width, foot=(up(q.at).up||0)-drop, k=floors.findIndex((f,i)=>i&&regionHas(f.shell,...q.at)), top=tenth(q.height!==undefined?foot+q.height:k>0?floors[k-1].y+floors[k-1].ceil:foot+rules.post.height);
    stuck.push({spot:q.at,r:wide/2});return {x:q.at[0],d:q.at[1],w:wide,z0:tenth(foot),z1:top,color:q.color||rules.timber,...(q.foot&&{foot:Math.min(q.foot,tenth(top-foot)),foot_color:q.foot_color||rules.post.foot_color})};
  });
  const frames=o.frame?floors.slice(1).map((high,i)=>framedUnder(o.frame,floors[i],high)).filter(Boolean):[];

  const steps=flights.flatMap(q=>q.treads.map(t=>({polys:[[t.ring]],height:t.height,garden:true,...(q.color&&{color:q.color})})));
  for(const k of ground?ground.doors:[]){                          // in front of an outer door when the ground lies lower than one can step
    const sill=drop+(k.base||0);                                     // a door of a room that lies higher or lower stands so too
    if(sill<=200) continue;
    const c=[0,1].map(i=>k.ring.reduce((s,p)=>s+p[i],0)/k.ring.length);
    if(edgeDistance(shell,c)>400) continue;
    const turned=(k.turn+(k.v?90:0))*Math.PI/180, there=[1,-1].map(s=>[c[0]-s*Math.sin(turned)*500,c[1]+s*Math.cos(turned)*500]).find(p=>!regionHas(building,...p))||c;
    if(stairs.some(q=>regionHas(q,...there))||!dry(...there)) continue;              // steps of its own lead up to this door
    const from=Math.min(sill,levelOver(tops,...there)), n=Math.ceil((sill-from)/200)-1;
    for(let i=0;i<n;i++){
      const w=(k.wide+200)/2, deep=400+300*(n-i), tread=cutRegion([[posedBox([...c,k.turn+(k.v?90:0)],[-w,-deep,w,deep])]],[building]);
      if(regionArea(tread)>1e4) steps.push({polys:regionRound(tread),height:tenth(from+(sill-from)*(n-i)/(n+1))});
    }
  }
  for(const q of lows) for(const [ring] of q.shape) stuck.push({ring});
  if(ground&&(tops.length||flights.length)){                       // nobody can climb a wall that holds raised ground, or the side of a flight of steps
    const height=(x,y)=>Math.max(...steps.filter(s=>regionHas(s.polys,x,y)).map(s=>s.height)), standing=(x,y)=>{const h=height(x,y);return h===-Infinity?floorAt(x,y):h;};
    stuck.push(...levelEdges([...tops.map(t=>t.shape),...flights.flatMap(q=>q.treads.map(t=>[[t.ring]]))],standing));
  }
  const land=sea&&growRegion(joinRegions([...decks.length?[decks]:[],building,...flights.flatMap(q=>q.treads.filter(t=>t.height>-below).map(t=>[[leftTurning(t.ring)]]))]),1,true); // nobody walks into the sea
  const walk=ground&&gardenGrid(plot,building,[...ground.blocks,...stuck],ground.start,land), {grid,cells,seen}=walk||{}, places=[];

  // the places that the tour can show, each with a free place to stand
  const centre=r=>{let s=0,x=0,y=0;for(let i=0,j=r.length-1;i<r.length;j=i++){const k=r[j][0]*r[i][1]-r[i][0]*r[j][1];s+=k;x+=(r[j][0]+r[i][0])*k;y+=(r[j][1]+r[i][1])*k;}return [x/3/s,y/3/s];};
  const [ba,bb,bc,bd]=bounds(shell), middle=centre(shell), away=growRegion(building,300,true);
  const add=(name,shape,near,room,look,around)=>{
    if(!ground) return;
    const spot=nearestCell(grid,cells,seen,near,(x,y)=>room(x,y)&&!regionHas(away,x,y));
    if(!spot) return;
    const big=widest(shape), [a,b,c,d]=bounds(shape.flatMap(p=>p[0])), own=centre(big[0]), pin=around!=='yard'&&regionHas([big],...own)?own:innerPoint(around==='yard'?[widest(cutRegion([big],wet))]:[big]);
    places.push({name,poly:regionRound([Array.isArray(around)?widest(around):big])[0][0],size:null,box:[Math.round(c-a),Math.round(d-b)],area:+(regionArea(shape)/1e6).toFixed(2),pin:pin.map(Math.round),spot:spot.at,look:look.map(Math.round),reached:spot.reached,...up(spot.at)});
  };
  const [pa,pb,pc,pd]=bounds(plot[0][0]), yard=decks.length?cutRegion(decks,[building]):[], edges=[[0,1,pd-bd],[1,0,pc-bc],[-1,0,ba-pa],[0,-1,bb-pb]].reduce((p,q)=>q[2]>p[2]?q:p), [ex,ey,ev]=edges;
  const corner=[(ex>0?bc:ex<0?ba:bc)+ex*ev*.8,(ey>0?bd:ey<0?bb:bd)+ey*ev*.8], called=areas.filter(q=>q.name).map(q=>q.shape);
  const apart=s=>called.filter(q=>regionArea(mixRegions([growRegion(s,600,true),q],has=>has(0)&&has(1)))<1);                          // what has a name of its own keeps its ground, unless the pool lies in it
  const rims=pools.map(p=>[widest(cutRegion(mixRegions([growRegion(p.water,2500,true),plot],has=>has(0)&&has(1)),[building,...apart(p.water)]))]);
  if(regionArea(yard)>1e6){
    const own=(x,y)=>regionHas(plot,x,y)&&![...rims,...called].some(r=>regionHas(r,x,y));
    const any=ground&&nearestCell(grid,cells,seen,corner,(x,y)=>own(x,y)&&!regionHas(away,x,y));
    add(String(name),yard,corner,any?own:(x,y)=>regionHas(plot,x,y),middle,'yard');
  }
  pools.forEach((p,i)=>{const e=p.water[0][0].reduce((a,b)=>Math.hypot(b[0]-middle[0],b[1]-middle[1])>Math.hypot(a[0]-middle[0],a[1]-middle[1])?b:a);add(p.data.name,p.water,e,(x,y)=>regionHas(rims[i],x,y),centre(p.water[0][0]),rims[i]);});
  for(const q of areas) if(q.name) add(String(q.name),q.shape,q.shape.flatMap(p=>p[0]).reduce((a,b)=>regionGap(building,b)>regionGap(building,a)?b:a),(x,y)=>regionHas(q.shape,x,y),middle);

  const bands=drop?[{z0:-drop,z1:0,rings:regionRound(building)}]:[];
  floors.slice(1).forEach((high,i)=>{const low=floors[i];bands.push({z0:low.y+low.ceil,z1:high.y,rings:regionRound(low===top&&roof?high.shell:joinRegions([low.covered,high.shell]))});});
  if(roof&&top!==floors.at(-1)) roof.floor=floors.indexOf(top);
  return {name:String(name),drop,plot:regionRound(plot)[0][0],bounds:[pa,pb,pc,pd].map(Math.round),ground:{type:base,color:o.ground_color||rules.grounds[base][1],polys:regionRound(cutRegion(plot,[building,...stones,...stairs,...areas.map(q=>q.shape),...(coast?[coast.region]:[])]))},
    areas:laid,pools:[...pools.map(p=>p.data),...raised],roof,walls:o.walls?{kind:'paint',scale:DATA.outsideRules.wall_sizes?.[o.walls.kind]??1,rotation:0,...o.walls}:null,bands,steps,fence,plants,planting:o.planting||'simple',...(o.beyond&&{beyond:o.beyond}),lights,flowers:bedFlowers(bed).map(f=>{const h=levelOver(tops,f[0],f[1]);return h?[...f,h]:f;}),open:floors.map(f=>regionRound(f.outdoor)),grid,places,top:Math.max(...floors.map(f=>f.y+f.ceil)),
    ...(posts.length&&{posts}),...(frames.length&&{frames}),...(coast&&{shore:coast.data}),...(sea&&{sea:{below,depth:o.water_depth??1500,house:regionRound(building)}}),...(tops.length&&{levels:tops.map(t=>({level:t.level,color:t.color,polys:regionRound(cutRegion(t.shape,stairs))}))}),...(!sea&&tops.some(t=>t.level<0)&&{pits:levelPits(tops)}),...(lows.length&&{low_walls:lows.map(({shape,...q})=>({...q,polys:regionRound(shape)}))})};
}
function edgePoint(ring,p){                                         // the nearest point of a ring
  let best=null, far=Infinity;
  ring.forEach((a,i)=>{const b=ring[(i+1)%ring.length], l=(b[0]-a[0])**2+(b[1]-a[1])**2||1, t=Math.max(0,Math.min(1,((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/l)), q=[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])], d=Math.hypot(p[0]-q[0],p[1]-q[1]);if(d<far){far=d;best=q;}});
  return best;
}
function innerPoint(region){                                        // a place well inside, for a name on the map
  const [a,b,c,d]=bounds(region.flatMap(p=>p[0])), step=Math.max(200,Math.max(c-a,d-b)/50);let best=region[0][0][0], far=-1;
  for(let x=a+step/2;x<c;x+=step) for(let y=b+step/2;y<d;y+=step) if(regionHas(region,x,y)){const g=regionGap(region,[x,y]);if(g>far){far=g;best=[x,y];}}
  return best;
}
// Everywhere one can stand on the plot and in the ground floor, on a grid of 100 mm, as steps of cells that are taken and free by turns
function gardenGrid(plot,building,blocks,start,land){                // land: where there is ground, when that is not the whole plot
  const cell=100, [a,b,c,d]=bounds([...plot[0][0],...building[0][0]]), x0=Math.floor(a/cell)*cell, y0=Math.floor(b/cell)*cell, nx=Math.ceil((c-x0)/cell), ny=Math.ceil((d-y0)/cell), cells=new Uint8Array(nx*ny);
  const X=i=>x0+(i+.5)*cell, Y=j=>y0+(j+.5)*cell, each=([a,b,c,d],by,fn)=>{                                    // what lies just at that distance is taken
    const i0=Math.max(0,Math.floor((a-by-x0)/cell)), i1=Math.min(nx-1,Math.ceil((c+by-x0)/cell)), j0=Math.max(0,Math.floor((b-by-y0)/cell)), j1=Math.min(ny-1,Math.ceil((d+by-y0)/cell));
    for(let j=j0;j<=j1;j++) for(let i=i0;i<=i1;i++) if(cells[j*nx+i]&&fn(X(i),Y(j))) cells[j*nx+i]=0;
  };
  const grounds=land||[plot[0],[building[0][0]]];
  for(const rings of grounds) for(let j=0;j<ny;j++){                // inside the plot, row by row
    const y=Y(j), hits=[];
    for(const ring of rings) ring.forEach((p,i)=>{const q=ring[(i+1)%ring.length];if(p[1]>y!==q[1]>y) hits.push(p[0]+(q[0]-p[0])*(y-p[1])/(q[1]-p[1]));});
    hits.sort((p,q)=>p-q);
    for(let k=0;k+1<hits.length;k+=2) for(let i=Math.max(0,Math.ceil((hits[k]-x0)/cell-.5));i<nx&&X(i)<hits[k+1];i++) cells[j*nx+i]=1;
  }
  for(const ring of land?land.flat():[plot[0][0]]) ring.forEach((p,i)=>{const q=ring[(i+1)%ring.length];each(bounds([p,q]),bodyRadius,(x,y)=>segmentGap([x,y],p,q)<=bodyRadius+1e-6);});
  for(const q of blocks){
    if(q.spot) each([...q.spot,...q.spot],q.r+bodyRadius,(x,y)=>Math.hypot(x-q.spot[0],y-q.spot[1])<=q.r+bodyRadius+1e-6);
    else if(!q.ring&&!Array.isArray(q[0])) each(q,bodyRadius,(x,y)=>Math.max(q[0]-x,0,x-q[2])**2+Math.max(q[1]-y,0,y-q[3])**2<=bodyRadius**2+.1);
    else{const ring=q.ring||q;each(bounds(ring),bodyRadius,(x,y)=>insideRing(ring,[x,y])||edgeDistance(ring,[x,y])<=bodyRadius+1e-6);}
  }
  const seen=new Uint8Array(nx*ny), first=nearestCell({cell,nx,ny,x0,y0},cells,null,start,()=>true);
  if(first){
    const todo=[first.k];seen[first.k]=1;
    while(todo.length){const k=todo.pop(), i=k%nx;for(const [n,ok] of [[k-1,i>0],[k+1,i<nx-1],[k-nx,k>=nx],[k+nx,k+nx<cells.length]]) if(ok&&cells[n]&&!seen[n]){seen[n]=1;todo.push(n);}}
  }
  const runs=[0];let now=0;
  for(const v of cells){if(v!==now){runs.push(0);now=v;}runs[runs.length-1]++;}
  return {grid:{cell,nx,ny,x0,y0,runs},cells,seen};
}
function nearestCell({cell,nx,x0,y0},cells,seen,near,ok){           // the free cell nearest to a point, one that can be reached before any other
  let best=null, least=Infinity;
  for(let k=0;k<cells.length;k++){
    if(!cells[k]) continue;
    const x=x0+(k%nx+.5)*cell, y=y0+(Math.floor(k/nx)+.5)*cell, far=(x-near[0])**2+(y-near[1])**2+(seen&&!seen[k]?1e14:0);
    if(far<least&&ok(x,y)){least=far;best={k,at:[x,y],reached:!seen||!!seen[k]};}
  }
  return best;
}
function bedFlowers(bed,step=420,most=500){                         // the same flowers as scatter() in outside.py puts there
  const out=[], part=v=>v-Math.floor(v);
  for(const g of bed.length?growRegion(bed,-120):[]){
    const [a,b,c,d]=bounds(g[0]), n=Math.max(step,Math.sqrt((c-a)*(d-b)/most));
    for(let i=0;i<=Math.trunc((c-a)/n);i++) for(let j=0;j<=Math.trunc((d-b)/n);j++){
      const k=Math.sin(i*127.1+j*311.7)*43758.5453, x=a+(i+.5+.5*(part(k)-.5))*n, y=b+(j+.5+.5*(part(k*7)-.5))*n;
      if(out.length<most&&regionHas([g],x,y)) out.push([Math.round(x),Math.round(y),Math.round(250+350*part(k*13)),Math.trunc((k*31%5+5)%5)]);
    }
  }
  return out;
}
