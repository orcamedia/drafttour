// Walls at an angle in an image. The directions of slanted edges are measured first. For each one the
// picture is turned until those walls run straight across, read by scanWalls, and the result is turned back.
const rad=Math.PI/180;

// Edge pixels that belong to a slanted line, as [x, y, direction in degrees].
function slantedEdges(ink,w,h){
  const edges=[], at=(x,y)=>ink[y*w+x], r=3;
  let soft=Uint16Array.from(ink); // blurred, or the steps in a thin line count more than its direction
  for(const step of [1,w,1,w]){
    const from=soft;
    soft=from.map((v,i)=>v*2+(from[i-step]||0)+(from[i+step]||0));
  }
  for(let y=r+1;y<h-r-1;y++) for(let x=r+1;x<w-r-1;x++){
    if(!at(x,y)||at(x-1,y)&&at(x+1,y)&&at(x,y-1)&&at(x,y+1)) continue;
    let xx=0,yy=0,xy=0;
    for(let j=y-r;j<=y+r;j++) for(let i=x-r;i<=x+r;i++){
      const k=j*w+i,gx=soft[k+1]-soft[k-1],gy=soft[k+w]-soft[k-w];
      xx+=gx*gx;yy+=gy*gy;xy+=gx*gy;
    }
    if(Math.hypot(xx-yy,2*xy)<.35*(xx+yy)) continue; // a corner, text or a speck
    const direction=(Math.atan2(2*xy,xx-yy)/2/rad+270)%180, off=direction%90;
    if(off>2&&off<88) edges.push([x,y,direction]);
  }
  return edges;
}
const apart=(a,b)=>Math.abs((a-b+270)%180-90); // between two directions

// The direction in which the most edge pixels line up, or null.
function mainSlant(edges,least){
  const byDirection=Array.from({length:180},()=>[]);
  for(const e of edges) byDirection[Math.floor(e[2])%180].push(e);
  const along=direction=>Array.from({length:17},(_,i)=>byDirection[(Math.round(direction)+i+172)%180]).flat();
  function lines(direction,size){
    const c=Math.cos(direction*rad),s=Math.sin(direction*rad),bins=new Map();
    for(const e of along(direction)){
      const k=Math.round((e[1]*c-e[0]*s)/size);
      bins.set(k,(bins.get(k)||0)+1);
    }
    let score=0;
    for(const n of bins.values()) if(n>=least) score+=n*n;
    return {score,on:e=>apart(e[2],direction)<9&&[-1,0,1].some(i=>bins.get(Math.round((e[1]*c-e[0]*s)/size)+i)>=least)};
  }
  let best={score:0};
  const look=(directions,size)=>{
    for(const d of directions){
      if(d%90<5||d%90>85) continue;
      const found=lines(d,size);
      if(found.score>best.score) best={...found,direction:d};
    }
  };
  const range=(from,to,step)=>Array.from({length:Math.round((to-from)/step)+1},(_,i)=>from+i*step);
  look(range(4,176,.5),2);
  if(!best.score) return null;
  const {direction}=best;
  best={score:0,direction,on:best.on};
  look(range(direction-.6,direction+.6,.05),1);
  return best;
}

// The part of the image around the ink, turned by -direction. Lines are made a pixel wider
// on both sides, so that one that is not quite level stays in one piece.
function turnedInk(ink,w,h,direction){
  const c=Math.cos(direction*rad),s=Math.sin(direction*rad);
  const corners=[[0,0],[w,0],[0,h],[w,h]].map(([x,y])=>[x*c+y*s,y*c-x*s]);
  const [u0,v0,u1,v1]=bounds(corners).map(Math.floor),W=u1-u0+1,H=v1-v0+1,thin=new Uint8Array(W*H);
  for(let v=0;v<H;v++) for(let u=0;u<W;u++){
    const x=(u+u0)*c-(v+v0)*s,y=(u+u0)*s+(v+v0)*c,i=Math.floor(x),j=Math.floor(y);
    if(i<0||j<0||i>=w-1||j>=h-1) continue;
    const k=j*w+i,f=x-i,g=y-j;
    thin[v*W+u]=(ink[k]*(1-f)+ink[k+1]*f)*(1-g)+(ink[k+w]*(1-f)+ink[k+w+1]*f)*g>.24;
  }
  const out=new Uint8Array(W*H);
  for(let i=0;i<out.length;i++) out[i]=thin[i]|(thin[i-W]||0)|(thin[i+W]||0);
  return {ink:out,w:W,h:H,to:([x,y])=>[x*c+y*s-u0,y*c-x*s-v0],back:([u,v])=>[(u+u0)*c-(v+v0)*s,(u+u0)*s+(v+v0)*c]};
}

function findSlants(ink,w,h,mm,straight){
  const all=slantedEdges(ink,w,h);
  let edges=all;
  const found=[], least=Math.max(12,600/mm);
  for(let n=0;n<12;n++){
    const best=mainSlant(edges,least);
    if(!best) break;
    edges=edges.filter(e=>!best.on(e));
    const turned=turnedInk(ink,w,h,best.direction);
    const c=Math.cos(best.direction*rad),s=Math.sin(best.direction*rad);
    const place=([a,b,d,e])=>[turned.back([a/mm,(b+e)/2/mm]),turned.back([d/mm,(b+e)/2/mm])].map(p=>p.map(v=>v*mm));
    // Both sides of a wall are edges in its own direction. A slice of a straight wall has none.
    const sides=([a,b,d,e],openings)=>[b,e].every(v=>{
      const seen=new Set(), step=4*mm, reach=Math.max(3*mm,40);
      for(const [x,y,direction] of all) if(apart(direction,best.direction)<8){
        const [i,j]=turned.to([x,y]).map(k=>k*mm);
        if(Math.abs(j-v)<reach&&i>a&&i<d) seen.add(Math.round(i/step));
      }
      const open=openings.reduce((n,o)=>n+(o.kind==='doors'?o.at[2]-o.at[0]:0),0);
      return seen.size*step>.4*(d-a-open);
    });
    const near=(v,names)=>names.reduce((p,q)=>dot(unit[q],v)>dot(unit[p],v)+1e-9?q:p);
    for(const wall of scanWalls(turned.ink,turned.w,turned.h,mm,mm,{slanted:true})){
      const [p,q]=place(wall.at), t=wall.at[3]-wall.at[1];
      if(Math.hypot(q[0]-p[0],q[1]-p[1])<700||!sides(wall.at,wall.openings)) continue;
      const openings=wall.openings.map(({kind,at,swing,hinge})=>{
        const o={kind,line:place(at).flat().map(Math.round),thickness:t};
        if(swing) o.swing=near(swing==='down'?[-s,c]:[s,-c],['right','left','down','up']);
        if(hinge) o.hinge=near(hinge==='right'?[c,s]:[-c,-s],['right','left','bottom','top']);
        return o;
      });
      found.push({p,q,t,openings});
    }
  }
  return joinSlants(found,straight.map(w=>{
    const [a,b,c,d]=w.at,across=c-a>=d-b;
    return {at:w.at,t:across?d-b:c-a,...(across?{p:[a,(b+d)/2],q:[c,(b+d)/2]}:{p:[(a+c)/2,b],q:[(a+c)/2,d]})};
  }));
}

// How far along wall a its middle line crosses that of wall b, and the same for b.
function crossing(a,b){
  const [ux,uy]=[a.q[0]-a.p[0],a.q[1]-a.p[1]],[vx,vy]=[b.q[0]-b.p[0],b.q[1]-b.p[1]];
  const la=Math.hypot(ux,uy),lb=Math.hypot(vx,vy),z=(ux*vy-uy*vx)/la/lb;
  if(Math.abs(z)<.06) return null;
  const x=b.p[0]-a.p[0],y=b.p[1]-a.p[1];
  return {la,lb,z:Math.abs(z),i:(x*vy-y*vx)/lb/z,j:(x*uy-y*ux)/la/z,cos:(ux*vx+uy*vy)/la/lb};
}
// Furniture, stair arrows and patterns have slanted lines too. A wall joins another wall and is about as thick.
function joinSlants(found,straight){
  const thickest=straight.length?Math.max(260,...straight.map(w=>w.t*1.35)):400;
  const size=w=>Math.hypot(w.q[0]-w.p[0],w.q[1]-w.p[1]);
  const meets=(a,b)=>{
    const x=crossing(a,b);
    if(!x) return false;
    const free=150+a.t+b.t/2/x.z, other=150+b.t+a.t/2/x.z;
    return Math.min(Math.abs(x.i),Math.abs(x.i-x.la))<free&&x.j>-other&&x.j<x.lb+other||
      Math.min(Math.abs(x.j),Math.abs(x.j-x.lb))<other&&x.i>-free&&x.i<x.la+free;
  };
  let left=found.filter(w=>w.t<=thickest).sort((a,b)=>size(b)-size(a));
  left=left.filter((w,i)=>!left.slice(0,i).some(o=>{ // the same wall, found in two directions
    const mid=beside([(w.p[0]+w.q[0])/2,(w.p[1]+w.q[1])/2],o.p,o.q);
    return mid.off<(o.t+w.t)/2&&mid.along>0&&mid.along<mid.l&&!(crossing(w,o)?.z>.35);
  }));
  left=left.filter(w=>![.1,.3,.5,.7,.9].every(f=>{ // a slanted line through a thick straight wall
    const [x,y]=[0,1].map(k=>w.p[k]+(w.q[k]-w.p[k])*f);
    return straight.some(({at:[a,b,c,d]})=>x>a-1&&x<c+1&&y>b-1&&y<d+1);
  }));
  const kept=[];
  while(left.length){
    let next=left.filter(w=>[...straight,...kept].some(o=>meets(w,o)));
    if(!next.length) next=left.filter(w=>size(w)>3000&&left.some(o=>o!==w&&meets(w,o))).slice(0,1); // walls that only meet each other
    if(!next.length&&!straight.length&&!kept.length) next=left.slice(0,1);
    if(!next.length) break;
    kept.push(...next);
    left=left.filter(w=>!next.includes(w));
  }
  // Let the middle lines end where they cross. At a corner both run on until the outer edges meet.
  const ends=(w,key)=>{
    let best;
    for(const o of [...straight,...kept]){
      const x=o!==w&&crossing(w,o);
      if(!x) continue;
      const off=Math.abs(key==='p'?x.i:x.i-x.la), free=150+w.t+o.t/2/x.z, room=150+o.t+w.t/2/x.z;
      if(off<free&&x.j>-room&&x.j<x.lb+room&&(!best||off<best.off)) best={...x,off,o,room};
    }
    return best;
  };
  const joints=kept.flatMap(w=>{
    const p=ends(w,'p'),q=ends(w,'q'), same=p&&q&&p.o===q.o; // one crossing is not two ends
    return [[w,'p',!(same&&p.off>q.off)&&p],[w,'q',!(same&&p.off<=q.off)&&q]];
  });
  for(const [w,key,best] of joints){
    if(!best) continue;
    const {o,i,j,la,lb,room}=best, sign=key==='p'?-1:1;
    const ux=(w.q[0]-w.p[0])/la,uy=(w.q[1]-w.p[1])/la,end=Math.abs(j)<room?'p':Math.abs(j-lb)<room?'q':null;
    const turn=end?sign*(end==='p'?1:-1)*best.cos:0, reach=end&&turn>-.2?Math.tan(Math.acos(Math.min(1,turn))/2)*Math.min(w.t,o.t)/2:0;
    w[key+'2']=[w.p[0]+ux*(i+sign*reach),w.p[1]+uy*(i+sign*reach)];
    if(end&&o.at&&reach){
      const k=o.q[1]===o.p[1]?0:1, to=(end==='p'?o.p[k]+j-reach:o.p[k]+j+reach);
      o.at[k+(end==='p'?0:2)]=Math.round(to);
    }
  }
  return kept.filter(w=>Math.hypot(...[0,1].map(k=>(w.q2||w.q)[k]-(w.p2||w.p)[k]))>Math.max(300,w.t)).map(w=>({path:[w.p2||w.p,w.q2||w.q].map(p=>p.map(Math.round)),thickness:w.t,openings:w.openings}));
}
