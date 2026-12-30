// Lifts. The same sums as lifts.py: a shaft with walls, and a door or two on every floor it serves.
// A lift is kept with the lowest floor it serves.
const liftWall=100;
function liftShaft(o,level,count){
  const at=o.at,[x,y,b,d]=at,main=liftSide(o,o.door);
  if(o.second_door===o.door) throw Error('Choose another side for the second door.');
  const floors=o.floors??count-level;
  if(!Number.isInteger(floors)||floors<2||level+floors>count) throw Error('A lift must serve 2 to '+(count-level)+' floors from here.');
  const t=liftWall,sides=[main,...(o.second_door?[liftSide(o,o.second_door)]:[])];
  return liftAt({at,lo:level,hi:level+floors-1,inner:[x+t,y+t,b-t,d-t],inside:[(x+b)/2,(y+d)/2],
    walls:[[x,y,b,y+t],[x,d-t,b,d],[x,y+t,x+t,d-t],[b-t,y+t,b,d-t]],sides,opens:Array.from({length:floors},(_,i)=>o.opens?.[i]||'both')},level);
}
// The lift as it is on one floor: with the doors that open there. door, hole, front and entry are those of the first of them.
function liftAt(l,level){
  const used=l.sides.filter(s=>['both',s.door].includes(l.opens[level-l.lo]));
  return {...l,...used[0],used};
}
function liftSide({at,width:wide},door){ // one door: its opening, and where people stand before it
  const v=door==='left'||door==='right',[x,y,b,d]=at;
  const along=v?d-y:b-x,deep=v?b-x:d-y,most=along/2+100;
  if(!at.every(Number.isFinite)||along<1300||deep<1200) throw Error('The shaft must be at least 1300 mm along the door and 1200 mm deep.');
  const width=wide??Math.min(900,Math.floor(most/50)*50);
  if(!(width>=750&&width<=most)) throw Error('The door must be 750 to '+Math.floor(most)+' mm wide here.');
  const c=[(x+b)/2,(y+d)/2],k=v?1:0,side=unit[door],t=liftWall,from=c[k]-width/2,to=c[k]+width/2;
  const face={up:y,down:d-t,left:x,right:b-t}[door], hole=v?[face,from,face+t,to]:[from,face,to,face+t];
  return {door,hole,front:[c[0]+side[0]*((b-x)/2+500),c[1]+side[1]*((d-y)/2+500)],
    entry:{at:hole,swing:door,slide:'pocket',double:true}};
}
function liftsOn(i=floor){
  let id=0;
  return (all.floors||[]).flatMap((level,n)=>(level.lifts||[]).map(o=>{
    const key=id++;
    try{return {...liftShaft(o,n,all.floors.length),id:key};}catch{return null;} // the panel names what is wrong
  })).filter(l=>l&&l.lo<=i&&i<=l.hi).map(l=>liftAt(l,i));
}
// What the plan and its lifts have together on this floor.
const allDoors=()=>[...(plan.doors||[]),...liftsOn().flatMap(l=>l.used.map(s=>s.entry))];
const boxWalls=()=>[...plan.walls.filter(Array.isArray),...liftsOn().flatMap(l=>l.walls)];
const liftData=()=>liftsOn().map(({walls,entry,sides,opens,used,...l})=>({...l,...(used[1]&&{also:{door:used[1].door,hole:used[1].hole,front:used[1].front}})}));
function shaftArea(room){ // the part of a room that a lift takes, in square metres
  return liftsOn().reduce((sum,{at:[x,y,b,d]})=>{
    if(!room.shape) return sum+roomArea(room.rects.map(([p,q,r,s])=>[Math.max(p,x),Math.max(q,y),Math.min(r,b),Math.min(s,d)]).filter(([p,q,r,s])=>r>p&&s>q));
    let ring=room.shape;
    for(const [k,at,sign] of [[0,x,1],[0,b,-1],[1,y,1],[1,d,-1]]) ring=ring.flatMap((p,i)=>{
      const q=ring[(i+1)%ring.length],u=sign*(p[k]-at),w=sign*(q[k]-at), cross=()=>p.map((v,j)=>v+(q[j]-v)*u/(u-w));
      return [...(u>=0?[p]:[]),...(u*w<0?[cross()]:[])];
    });
    return sum+Math.abs(ring.reduce((n,[p,q],i)=>{const [r,s]=ring[(i+1)%ring.length];return n+p*s-r*q;},0))/2e6;
  },0);
}
const liftCross=([x,y,b,d])=>`M${x} ${y}H${b}V${d}H${x}ZL${b} ${d}M${b} ${y}L${x} ${d}`;
const liftSymbols=()=>liftsOn().map(l=>`<g pointer-events="none">`+l.used.reduce((walls,s)=>walls.flatMap(w=>cut(w,s.hole)),l.walls).map(([x,y,b,d])=>`<rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="#5b554d"/>`).join('')+
  `<path d="${liftCross(l.inner)}" stroke="#a39d94" stroke-width="18" fill="none"/></g>`).join('');

function validateLift(l,before){ // before: the same lift as it is now, when it is changed
  const saved={floor,plan,M,obstacles,all};
  try{
    const levels=all.floors.map((f,n)=>before&&n===before.level?{...f,lifts:f.lifts.filter((_,i)=>i!==before.i)}:f);
    all={...all,floors:levels};
    for(floor=l.lo;floor<=l.hi;floor++){
      plan=levels[floor];M=models[floor];
      const name=M.title;
      if(!withinOutline(l.at)) throw Error('The lift extends outside '+name+'.');
      const rings=[...M.stairs.map(s=>s.hole),...M.voids.map(v=>v.ring)];
      if(rings.some(q=>crossesFootprint(q,l.at)||insideRing(q,middle(l.at))||insideRing([[l.at[0],l.at[1]],[l.at[2],l.at[1]],[l.at[2],l.at[3]],[l.at[0],l.at[3]]],q[0]))) throw Error('The lift overlaps the stairs on '+name+'.');
      if(liftsOn().some(o=>overlaps(o.at,l.at))) throw Error('The lift overlaps another lift on '+name+'.');
      const hit=records().find(r=>(['items','doors','windows'].includes(r.key)||r.key==='partitions'&&(!r.w||!r.h))&&!r.obj.walk_through&&!['rug','wall_light'].includes(r.obj.type)&&overlaps([r.x,r.y,r.x+r.w,r.y+r.h],l.at));
      if(hit) throw Error('Move '+hit.name+' out of the way of the lift on '+name+'.');
      obstacles=walkObstacles();
      const {used}=liftAt(l,floor);
      if(!used.every(s=>canStand(...s.front))) throw Error('Leave clear space in front of the lift on '+name+'.');
      const blocked=used.map(s=>cutOff(s.front,l.at)).find(Boolean);
      if(blocked) throw Error('The lift blocks the way to '+blocked+' on '+name+'.');
    }
  }finally{({floor,plan,M,obstacles,all}=saved);}
}
function nextStop(l){return floor<l.hi?floor+1:l.lo;} // up floor by floor, and from the top down to the lowest
