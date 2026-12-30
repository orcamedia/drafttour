// Geometry for parts that do not run straight across or down: walls with a path, openings with a line, room shapes.
const unit = {up:[0,-1],down:[0,1],left:[-1,0],right:[1,0],top:[0,-1],bottom:[0,1]};
const dot = (a,b) => a[0]*b[0]+a[1]*b[1];
const pieces = (w,path=isCurve(w)?curvePoints(w):w.path||[]) => path.slice(1).map((q,i)=>[path[i],q]);

// How far a point lies from a straight piece of wall, and how far along it.
function beside([x,y],[a,b],[c,d]){
  const l=Math.hypot(c-a,d-b)||1, along=((x-a)*(c-a)+(y-b)*(d-b))/l;
  return {l,along,off:Math.abs((x-a)*(d-b)-(y-b)*(c-a))/l};
}
function insideRing(ring,[x,y]){
  let inside=false;
  ring.forEach(([a,b],i)=>{
    const [c,d]=ring[(i+1)%ring.length];
    if((b>y)!==(d>y)&&x<a+(y-b)*(c-a)/(d-b)) inside=!inside;
  });
  return inside;
}
function edgeDistance(ring,[x,y]){
  return Math.min(...ring.map(([a,b],i)=>{
    const [c,d]=ring[(i+1)%ring.length],dx=c-a,dy=d-b;
    const t=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy||1)));
    return Math.hypot(x-a-t*dx,y-b-t*dy);
  }));
}
// A pose is [x, y, degrees clockwise]: the place and direction of something at an angle.
function posed([x,y,angle],[u,v]){
  const c=Math.cos(angle*Math.PI/180),s=Math.sin(angle*Math.PI/180);
  return [x+u*c-v*s,y+u*s+v*c];
}
const posedBox = (pose,[a,b,c,d]) => [[a,b],[c,b],[c,d],[a,d]].map(p=>posed(pose,p));
const heading = ([a,b],[c,d]) => Math.atan2(d-b,c-a)*180/Math.PI;

// Partitions as the walls that doors can stand in, and everything a door can stand in.
const screenWalls=level=>(level.partitions||[]).map(({line:[a,b,c,d],thickness:thick})=>{
  const t=Math.max(40,thick||0);
  return a===c?[a-t/2,b,a+t/2,d]:b===d?[a,b-t/2,c,b+t/2]:{path:[[a,b],[c,d]],thickness:t};
});
const doorWalls=level=>[...level.walls,...screenWalls(level)];
const standsIn=i=>i<plan.walls.length?'wall '+(i+1):'partition '+(i-plan.walls.length+1);

// An opening given as a line takes its thickness from the wall it sits in.
function thickness(o,walls=doorWalls(plan)){
  if(o.thickness) return o.thickness;
  const mid=[(o.line[0]+o.line[2])/2,(o.line[1]+o.line[3])/2];
  let best=250,t=100;
  for(const w of walls){
    if(Array.isArray(w)){
      const off=Math.hypot(Math.max(w[0]-mid[0],0,mid[0]-w[2]),Math.max(w[1]-mid[1],0,mid[1]-w[3]));
      if(off<best){best=off;t=Math.min(w[2]-w[0],w[3]-w[1]);}
    }else for(const [p,q] of pieces(w)){
      const {l,along,off}=beside(mid,p,q);
      if(along>-1&&along<l+1&&off<best){best=off;t=w.thickness||100;}
    }
  }
  return t;
}
// The box of an opening that runs straight across or down, also when it is given as a line. Null at an angle.
function flat(o,walls=doorWalls(plan)){
  if(o.at) return o.at;
  const [a,b,c,d]=o.line;
  if(a!==c&&b!==d) return null;
  const t=thickness(o,walls)/2;
  return a===c?[a-t,Math.min(b,d),a+t,Math.max(b,d)]:[Math.min(a,c),b-t,Math.max(a,c),b+t];
}
// The same opening seen from its own line, as model.py does it: x runs along the wall.
function upright(o){
  if(!o.line) return o;
  const [a,b,c,d]=o.line,l=Math.hypot(c-a,d-b)/2,t=thickness(o)/2,along=[(c-a)/l/2,(d-b)/l/2];
  const {line,...rest}=o, out={...rest,pose:[(a+c)/2,(b+d)/2,heading([a,b],[c,d])],at:[-l,-t,l,t]};
  if(o.swing) out.swing=dot(unit[o.swing],[-along[1],along[0]])>0?'down':'up';
  if(o.hinge) out.hinge=dot(unit[o.hinge],along)>0?'right':'left';
  return out;
}
// Where an opening starts and ends along a piece of wall, or null when it does not sit in it.
function spanOn(p,q,t,o){
  const [a,b,c,d]=o.at||o.line, mid=beside([(a+c)/2,(b+d)/2],p,q);
  if(mid.off>t/2+60||mid.along<0||mid.along>mid.l) return null;
  const ends=(o.at?[[a,b],[c,b],[c,d],[a,d]]:[[a,b],[c,d]]).map(e=>beside(e,p,q).along);
  return [Math.min(...ends),Math.max(...ends)];
}
// Walls without their openings: boxes, and rings for the parts at an angle. Each opening is {o, grow}, grow leaves room for its frame.
function openWalls(openings,niches=[]){                          // niches: these are cut into a straight wall and leave the rest of it
  let boxes=boxWalls();
  for(const {o,grow=0} of openings){
    const at=flat(o);
    if(!at) continue;
    const v=o.line?o.line[0]===o.line[2]:o.swing?!!unit[o.swing][0]:vertical(at);
    const hole=v?[at[0],at[1]-grow,at[2],at[3]+grow]:[at[0]-grow,at[1],at[2]+grow,at[3]];
    boxes=boxes.flatMap(w=>cut(w,hole));
  }
  for(const {at} of niches) boxes=boxes.flatMap(w=>cut(w,at));
  const parts=[];
  for(const w of plan.walls) for(const [i,[p,q]] of pieces(w).entries()){
    const curve=isCurve(w)&&curveOf(w), last=curve&&i===curve.points.length-2, over=curve?curve.t/2*Math.tan(curve.half/(curve.points.length-1)):0;
    const t=w.thickness||100, {l}=beside(p,p,q), pose=[...p,heading(p,q)];
    if(curve){parts.push({pose,height:w.height,curve,box:[i?-over:-t/2,-t/2,last?l+t/2:l+over,t/2]});continue;}
    const gaps=openings.map(({o,grow=0})=>{const s=spanOn(p,q,t,o);return s&&[s[0]-grow,s[1]+grow];}).filter(Boolean).sort((a,b)=>a[0]-b[0]);
    let from=-t/2;
    for(const [a,b] of [...gaps,[l+t/2,l+t/2]]){
      if(a>from) parts.push({pose,height:w.height,box:[from,-t/2,a,t/2]});
      from=Math.max(from,b);
    }
  }
  return {boxes,parts};
}
