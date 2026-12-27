// The ceiling lights of a floor whose plan lists no fittings of its own: the same sums as drafttour/lights.py.
const LAMP_NEAR=500, STRIP_INSET=40;
const lightGrid=([a,b,c,e],wide,deep=wide)=>{
  const nx=Math.max(1,Math.round((c-a)/wide)), ny=Math.max(1,Math.round((e-b)/deep)), out=[];
  for(let i=0;i<nx;i++) for(let j=0;j<ny;j++) out.push([Math.round(a+(c-a)*(i+.5)/nx),Math.round(b+(e-b)*(j+.5)/ny)]);
  return out;
};
const lightsApart=area=>area<=9e6?1800:area<=60e6?2100:2700;
const roomShape=room=>room.shape||curvesHere(room)?roomRings(room):null;      // null when it is made of rectangles
const farFromEdge=(ring,p,far)=>ring.every((a,i)=>{
  const b=ring[(i+1)%ring.length], l=(b[0]-a[0])**2+(b[1]-a[1])**2;
  const t=l?Math.max(0,Math.min(1,((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/l)):0;
  return gapTo(p,[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t])>far;
});
function lightStrips(room){ // a line along every wall that runs straight across or down
  const sides=[], shape=roomShape(room);
  if(shape) for(const ring of shape) ring.forEach(([a,b],i)=>{
    const [c,e]=ring[(i+1)%ring.length], v=Math.abs(a-c)<25;                    // next to a curved wall a side may lean a little
    if(!v&&Math.abs(b-e)>=25) return;
    const [s,t]=(v?[b,e]:[a,c]).sort((p,q)=>p-q);
    sides.push([v,v?a:b,s,t,insideRing(ring,v?[a+5,(b+e)/2]:[(a+c)/2,b+5])?1:-1]);
  });
  else room.rects.forEach((r,n)=>{
    for(const v of [false,true]){
      const [k,o]=v?[0,1]:[1,0];
      for(const [at,way] of [[r[k],1],[r[k+2],-1]]){
        let left=[[r[o],r[o+2]]];
        room.rects.forEach((q,i)=>{
          if(i===n||!(way>0?q[k]<at-1&&q[k+2]>=at-50:q[k+2]>at+1&&q[k]<=at+50)) return;
          left=left.flatMap(([s,t])=>[[s,Math.min(t,q[o])],[Math.max(s,q[o+2]),t]].filter(p=>p[1]>p[0]));
        });
        for(const [s,t] of left) sides.push([v,at,s,t,way]);
      }
    }
  });
  return sides.filter(([,,s,t])=>t-s>=600).map(([v,at,s,t,way])=>{
    const w=Math.round(at+way*STRIP_INSET), p=Math.round(s+STRIP_INSET), q=Math.round(t-STRIP_INSET);
    return v?[w,p,w,q]:[p,w,q,w];
  });
}
const ceilingStyle=()=>all.lighting?.ceiling||'downlights';
const automaticLights=(style)=>{const out=lightsPlaced(style);return out.length&&skyHoles(floor).length?out.filter(f=>!inSky(f)):out;};     // none hangs in an opening of the ceiling
function lightsPlaced(style=ceilingStyle()){
  if(style==='none') return [];
  const lamps=records().filter(o=>o.key==='items').filter(({obj})=>{const q=DATA.catalog[obj.model];return q?.lampWatts&&q.hangs==='ceiling';}).map(({x,y,w,h})=>[x,y,x+w,y+h]);
  const out=[];
  for(const room of plan.rooms){
    if(openToSky(room)) continue;
    const planes=ceilingPlanes(room)||[], open=room.ceiling==='open', level=!planes.some(q=>q[1]||q[2]), shape=roomShape(room);
    const mine=lamps.filter(q=>inRoom(room,middle(q)));
    const clear=([x,y])=>mine.every(([a,b,c,e])=>Math.hypot(Math.max(a-x,0,x-c),Math.max(b-y,0,y-e))>=LAMP_NEAR);
    const spots=places=>out.push(...places.filter(clear).map(at=>({type:'downlight',at})));
    if(style==='cove'&&level&&!open){
      const found=lightStrips(room);
      if(found.length){out.push(...found.map(line=>({type:'cove',line})));continue;}
    }
    if(shape){
      const inside=lightGrid(bounds(shape.flat()),2000).filter(p=>shape.some(r=>insideRing(r,p)&&farFromEdge(r,p,350)));
      spots(inside.length?inside:[roomCentre(room)]);
      continue;
    }
    for(const rect of room.rects){
      const [a,b,c,e]=rect, area=(c-a)*(e-b);
      let v=e-b>c-a;
      if(area<1.5e6) continue;
      if(open) out.push(...lightGrid(rect,...(v?[2800,2400]:[2400,2800])).map(at=>({type:'pendant',at,length:1200,height:2600,...(v?{v:1}:{})})));
      else if(style==='tracks'&&area>9e6){
        if(!level) v=planes.some(q=>q[1]);
        const short=v?c-a:e-b, n=Math.max(1,Math.round(short/2800));
        for(let j=0;j<n;j++){
          const u=Math.round((v?a:b)+short*(j+.5)/n);
          out.push({type:'track',line:v?[u,b+400,u,e-400]:[a+400,u,c-400,u]});
        }
      }else spots(lightGrid(rect,lightsApart(area)));
    }
  }
  // Nothing hangs from the opening above the stairs, or from a ceiling too low to stand under.
  const boxOf=f=>f.at?[...f.at,...f.at]:f.line, spotsOf=f=>f.at?[f.at]:[f.line.slice(0,2),f.line.slice(2)];
  const holes=[...(M.stairs||[]).map(s=>s.hole),...liftsOn().map(l=>l.at&&[[l.at[0],l.at[1]],[l.at[2],l.at[1]],[l.at[2],l.at[3]],[l.at[0],l.at[3]]])].filter(Boolean);
  const lets=(atticOf(floor)?.lets||[]).filter(q=>q.open).map(q=>growRegion(q.hole,80));       // no lamp hangs in a dormer or a roof window
  return out.filter(f=>f.type!=='downlight'||!lets.some(q=>regionHas(q,...f.at))).filter(f=>!holes.some(ring=>{
    const [a,b,c,e]=bounds(ring), [p,q,r,s]=boxOf(f);
    if(f.at) return insideRing(ring,f.at);
    return p<c&&r>a&&q<e&&s>b;
  })).filter(f=>f.type==='pendant'||Math.min(...spotsOf(f).map(p=>ceilingOver(p)))>2000);
}
