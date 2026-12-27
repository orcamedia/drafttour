// The form of a pool, and the steps, the ladder, the bench and the shelf in it: the same sums as in drafttour/pools.py
const POOL_SIDED=['rectangle','rounded'], POOL_SHARP=['rectangle','l_shape','octagon'], POOL_RISE=250, POOL_TREAD=300, POOL_SWIM=600, POOL_LEDGES={shelf:[1800,250],bench:[450,450]}, POOL_STAND=400, POOL_FALL=20;
const POOL_TYPES={                                                 // what one can start from. side: where it is shallow
  family:['Family pool',side=>({shallow:1000,steps:{side}})],
  lap:['Lap pool',side=>({depth:1350,steps:{side,form:'curved',along:0}}),'rectangle'],
  plunge:['Plunge pool',side=>({bench:{left:'right',right:'left',up:'down',down:'up'}[side],steps:{side}})],
  two:['Two depths',(side,q)=>{const [a,b,c,d]=q.at||bounds(q.shape), long=['left','right'].includes(side)?c-a:d-b;return {depth:1600,shelf:side,shelf_width:Math.max(1500,Math.round(long*.4/50)*50),shelf_depth:900,steps:{side}};}],
  villa:['Infinity pool',side=>({shelf:side,shelf_width:2400,steps:{side,form:'square',along:0},overflow:[{left:'right',right:'left',up:'down',down:'up'}[side],['left','right'].includes(side)?'down':'right']}),'rectangle'],
  sun:['Pool with a sun shelf',side=>({shelf:side,steps:{side}})],
  beach:['Beach entry',()=>({shallow:0})],
  children:['Children’s pool',()=>({depth:400})],
  spa:['Spa',()=>({depth:1000,bench:'all'})],
};
const poolBend=([a,b,c,d])=>Math.min(Math.min(c-a,d-b)*.2,800);      // the radius of its corners, as bend() in pools.py
function poolRing(p){                                              // the edge of its water, as ring() in pools.py
  if(p.shape) return p.shape;
  const [a,b,c,d]=p.at, w=c-a, h=d-b, short=Math.min(w,h), form=p.form||'rectangle', q=Math.PI/2;
  const arc=(x,y,r,start,n=8)=>Array.from({length:n+1},(_,k)=>[x+r*Math.cos(start+k/n*q),y+r*Math.sin(start+k/n*q)]);
  if(form==='rectangle') return boxRing(p.at);
  let out;
  if(form==='rounded'||form==='capsule'){const r=form==='rounded'?poolBend(p.at):short/2;out=[...arc(w-r,r,r,-q),...arc(w-r,h-r,r,0),...arc(r,h-r,r,q),...arc(r,r,r,2*q)];}
  else if(form==='octagon'){const r=Math.min(short*.25,1200);out=[[r,0],[w-r,0],[w,r],[w,h-r],[w-r,h],[r,h],[0,h-r],[0,r]];}
  else if(form==='roman'){
    const l=Math.max(w,h), r=short*.3, m=short/2;
    out=[[r,0],[l-r,0],...arc(l-r,m,r,-q),...arc(l-r,m,r,0).slice(1),[l-r,short],[r,short],...arc(r,m,r,q),...arc(r,m,r,2*q).slice(1)];
    if(h>w) out=out.map(([x,y])=>[y,x]);
  }else if(form==='l_shape') out=[[0,0],[w,0],[w,h/2],[w/2,h/2],[w/2,h],[0,h]];
  else{
    out=Array.from({length:64},(_,k)=>{
      const t=k/32*Math.PI, r=form==='oval'?1:form==='kidney'?1-.34*Math.exp(-(((t-Math.PI*1.5)/.55)**2)):1+.14*Math.sin(2*t+.5)+.12*Math.sin(3*t+1.2), x=r*Math.cos(t), y=r*Math.sin(t);
      return form==='kidney'?{up:[x,y],down:[x,-y],left:[y,x],right:[-y,x]}[p.waist||'up']:[x,y];
    });
    const [x0,y0,x1,y1]=bounds(out);out=out.map(([x,y])=>[(x-x0)/(x1-x0)*w,(y-y0)/(y1-y0)*h]);
  }
  if(form==='l_shape'||form==='freeform'){const [up,side]=(p.corner||'down_right').split('_');out=out.map(([x,y])=>[side==='left'?w-x:x,up==='up'?h-y:y]);}
  out=out.map(([x,y])=>[a+x,b+y]);
  return out.filter((r,i)=>{const s=out.at(i-1);return Math.hypot(r[0]-s[0],r[1]-s[1])>.01;});
}
const poolEdge=p=>p.edge??(p.overflow?600:300);                    // the stone around its water
function poolSpill(p,water,grow){                                  // the tiled rim that the water runs over, and the channel behind it, as spill() in pools.py
  const e=poolEdge(p), over=p.overflow, near=grow(.4*e), far=grow(.8*e), rim=cutRegion(near,[water]), channel=cutRegion(far,[near]);
  if(over==='all') return [rim,channel];
  const [a,b,c,d]=bounds(water[0][0]);
  if(p.form==='rounded'){                                          // around the corners at both ends of that side too
    const r=poolBend([a,b,c,d]), there=joinRegions(over.map(k=>[[leftTurning(boxRing({left:[a-e,b-e,a+r,d+e],right:[c-r,b-e,c+e,d+e],up:[a-e,b-e,c+e,b+r],down:[a-e,d-r,c+e,d+e]}[k]))]]));
    return [sharedRegion(rim,there),sharedRegion(channel,there)];
  }
  const by=side=>over.includes(side)?e:0, there=[[boxRing([a-by('left'),b-by('up'),c+by('right'),d+by('down')])]];
  return [sharedRegion(rim,there),sharedRegion(channel,there)];
}
function poolUnder(p,x,y){                                         // how far under the edge one stands at a point in it, from its data
  return Math.min(...(p.treads||[]).filter(t=>regionHas(t.polys,x,y)).map(t=>t.z),-(p.plane[0]+p.plane[1]*x+p.plane[2]*y));
}
function poolFloor(p){                                             // the height of its floor at 0, 0 and how it rises along x and d, under the edge
  const ring=poolRing(p), depth=poolDepth(p), shallow=p.shallow??depth, [x,d]={right:[1,0],left:[-1,0],down:[0,1],up:[0,-1]}[outsideDeep(p)], reach=ring.map(q=>x*q[0]+d*q[1]), low=Math.min(...reach), k=(depth-shallow)/(Math.max(...reach)-low);
  return [-shallow+k*low,-k*x,-k*d];
}
// What one stands and sits on in the water, from the top: { z: under the edge, shape }, and the ladder. It throws when something does not fit. As inside() in pools.py
function poolInside(p){
  const ring=poolRing(p), water=[[leftTurning(ring)]], [a,b,c,d]=bounds(ring), plane=poolFloor(p), out=[];let ladder=null, disc=null;
  const deep=([x,y])=>-(plane[0]+plane[1]*x+plane[2]*y), flat=side=>side==='up'||side==='down', across=side=>flat(side)?[a,c]:[b,d], long=side=>flat(side)?d-b:c-a;
  const spot=(side,s,t)=>({up:[s,b+t],down:[s,d-t],left:[a+t,s],right:[c-t,s]})[side];
  const strip=(side,low,high,far,near=-10)=>{const [x0,y0]=spot(side,low,near), [x1,y1]=spot(side,high,far);return sharedRegion([[boxRing([Math.min(x0,x1),Math.min(y0,y1),Math.max(x0,x1),Math.max(y0,y1)])]],water);};
  const part=[p.shelf_width??POOL_LEDGES.shelf[0],p.shelf_depth??POOL_LEDGES.shelf[1]];
  for(const [name,[wide,under]] of Object.entries({...POOL_LEDGES,shelf:part})){
    const side=p[name];if(!side) continue;
    if(side==='all'){
      const middle=growRegion(water,-wide);
      if(regionArea(middle)<1e5) throw Error('the pool is too small for a '+name+' all around');
      if(Math.min(...ring.map(deep))<under+100) throw Error('the water is too shallow for a '+name);
      out.push({z:under,shape:cutRegion(water,[middle])});continue;
    }
    const [low,high]=across(side);
    if(long(side)<wide+POOL_SWIM) throw Error('the pool is too small for a '+name+' on that side');
    if(deep(spot(side,(low+high)/2,0))<under+100) throw Error('the water is too shallow for a '+name+' on that side');
    out.push({z:under,shape:strip(side,low-10,high+10,wide)});
  }
  if(p.steps){
    const s=p.steps, side=s.side, form=s.form||'straight', [low,high]=across(side), shelf=p.shelf===side&&part[1]<=POOL_STAND, onto=p.shelf===side&&part[1]>POOL_STAND, square=form==='curved'||form==='square';let middle=low+(high-low)*(s.along??50)/100;
    const k=flat(side)?0:1, into=q=>({up:q[1]-b,down:d-q[1],left:q[0]-a,right:c-q[0]})[side];
    const met=off=>{const x=Math.min(Math.max(middle,low+off),high-off);return ring.flatMap((q,i)=>{const r=ring[(i+1)%ring.length], u=q[k]-x, v=r[k]-x;return u===0&&v===0?[into(q),into(r)]:u*v<=0?[into(q)+(into(r)-into(q))*u/(u-v)]:[];});}, start=Math.min(...met(1)), deepEnd=Math.max(...met((high-low)/4)); // at the end of a round side there is hardly any water to measure
    if(form==='ladder'){
      if(p.shelf===side||[side,'all'].includes(p.bench)) throw Error('a ladder needs a side without a bench or a shelf');
      const half=high-low>700?300:0, at=spot(side,Math.min(Math.max(middle,low+half),high-half),start);
      ladder={at:at.map(tenth),way:{right:[1,0],left:[-1,0],down:[0,1],up:[0,-1]}[side],depth:Math.round(deep(at))};
    }else{
      const [from,top]=shelf?[Math.max(start,part[0]),part[1]]:[start,0], end=onto?part[0]+POOL_SWIM:deepEnd;
      let wide=s.width??(square?1200:start<=50||shelf?null:2000), n=1, drop;
      if(wide&&form==='straight'){if(wide>=high-low) wide=null;else middle=Math.min(Math.max(middle,low+wide/2),high-wide/2);}
      const level=s.platform?1:0, rounded=r=>[[leftTurning(Array.from({length:64},(_,t)=>spot(side,middle+r*Math.cos(t/32*Math.PI),from+r*Math.sin(t/32*Math.PI))))]];      // level: the highest step is level with the edge, a whole round, and the others lie around it
      if(level&&(shelf||onto)) throw Error('a platform needs a side without a shelf');
      const reach=k=>from+(square?wide/2+(k-1+level)*POOL_TREAD:k*POOL_TREAD);
      if(level){disc=rounded(wide/2);out.push({z:0,shape:sharedRegion(disc,water)});}
      while((drop=(onto?part[1]:deep(spot(side,middle,reach(n))))-top)/(n+1)>POOL_RISE&&n<60) n++;
      if(drop<350) throw Error('the water is shallow there, so it needs no steps');
      if(reach(n)>end-POOL_SWIM) throw Error('the steps need '+Math.ceil((reach(n)-start+POOL_SWIM-1)/100)*100+' mm of '+(onto?'shelf':'water')+' from that side. Make the '+(onto?'shelf':'pool')+' longer or less deep, or choose '+(onto?'other steps':'a ladder'));
      for(let k=1;k<=n;k++){
        const r=reach(k)-from, shape=form==='curved'?sharedRegion(rounded(r),shelf?strip(side,low-10,high+10,reach(k)+10,from):water)
          :form==='square'?strip(side,middle-r,middle+r,from+r,shelf?from:-10):strip(side,wide===null?low-10:middle-wide/2,wide===null?high+10:middle+wide/2,reach(k),shelf?from:-10);
        out.push({z:top+drop*k/(n+1),shape});
      }
    }
  }
  return {treads:out.sort((q,r)=>q.z-r.z),ladder,disc};
}
function mirroredPool(p,m){                                        // m: from mirrorOf(). Without at and shape, which movers of every object do
  const q={...p}, turned=flat=>m.side(flat?'left':'up')!==(flat?'left':'up');
  if(p.shallow!==undefined&&p.shallow!==poolDepth(p)) q.deep=m.side(outsideDeep(p));
  if(p.form==='kidney'){q.waist=m.side(p.waist||'up');if(q.waist==='up') delete q.waist;}
  if(['l_shape','freeform'].includes(p.form)){q.corner=(p.corner||'down_right').split('_').map(m.side).join('_');if(q.corner==='down_right') delete q.corner;}
  for(const k of ['bench','shelf']) if(p[k]&&p[k]!=='all') q[k]=m.side(p[k]);
  if(Array.isArray(p.overflow)) q.overflow=p.overflow.map(m.side);
  if(p.steps) q.steps={...p.steps,side:m.side(p.steps.side),...(p.steps.along!==undefined&&turned(['up','down'].includes(p.steps.side))&&{along:100-p.steps.along})};
  return q;
}
function setPoolType(q,type){                                      // the pool as that type. Its size, place, name and colour stay
  const [,make,form]=POOL_TYPES[type], side={right:'left',left:'right',down:'up',up:'down'}[outsideDeep(q)];
  for(const k of ['depth','shallow','steps','bench','shelf','shelf_width','shelf_depth','overflow']) delete q[k];
  if(form){delete q.form;delete q.waist;delete q.corner;}
  Object.assign(q,make(side,q));
}
