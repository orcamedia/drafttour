// A floor that is not level everywhere: rooms and parts of rooms that lie higher or lower, and the steps between them, as
// drafttour/floorlevels.py works them out. Heights are in mm over the floor of the storey. The sums are those of the garden, in gardenlevels.js.
const FLOOR_LEVEL={deep:-1500,high:1500,least:10,headroom:2000,under:50};
const levelText=h=>(h>0?'+':'−')+lengthText(Math.abs(h));
const levelRegion=o=>[[leftTurning(o.shape||boxRing(o.at))]];
// What is wrong with a height, or nothing. i: the floor
function levelProblem(h,i=floor){
  const {deep,high,least,under}=FLOOR_LEVEL;
  if(!Number.isFinite(h)||h<deep||h>high||h&&Math.abs(h)<least) return 'A level is from '+deep+' to '+high+' mm over the floor, and '+least+' or more from it';
  const slab=i&&models[i-1]?models[i].y-models[i-1].y-models[i-1].ceil:0;
  return i&&h<0&&-h>slab-under?'The slab under this floor is '+tenth(slab)+' mm thick, so it can be sunk by '+Math.max(0,tenth(slab-under))+' at most. A greater height of the floor below makes it thicker':'';
}
const levelAreas=()=>[...plan.rooms.filter(r=>r.level).map(r=>({level:r.level,shape:joinRegions(roomRings(r).map(q=>[[leftTurning(q)]]))})),...(plan.levels||[]).map(o=>({level:o.level,shape:levelRegion(o)}))];
const levelLand=()=>{const tops=levelTops(levelAreas());return (x,y)=>levelOver(tops,x,y);};
const unevenFloor=()=>!!(plan.levels?.length||plan.level_steps?.length||plan.rooms.some(r=>r.level));
const heightIn=(u,x,y)=>u?floorHeight(u,x,y):0;
function heightUnder(u,points){                                   // the higher of the floors beside a line, for what stands on it
  let out=null;
  points.slice(1).forEach(([c,d],i)=>{
    const [a,b]=points[i], l=Math.max(1,Math.hypot(c-a,d-b)), v=(c-a)/l*90, w=(d-b)/l*90;
    for(const t of [.25,.5,.75]) for(const s of [-1,1]) out=Math.max(out??-Infinity,heightIn(u,a+(c-a)*t-s*w,b+(d-b)*t+s*v));
  });
  return out??0;
}
// Everything the tour and the 3D view draw of it, or null for a level floor. It is kept until something it comes from changes
const unevenSeen=new Map();
function uneven(){
  if(!unevenFloor()) return null;
  const key=JSON.stringify([floor,plan.outline,plan.levels,plan.level_steps,plan.walls,plan.doors,plan.windows,plan.partitions,M.floor,plan.rooms.map(r=>[r.level,r.level?roomRings(r):0])]);
  if(!unevenSeen.has(key)){
    if(unevenSeen.size>12) unevenSeen.clear();
    unevenSeen.set(key,makeUneven());
  }
  return unevenSeen.get(key);
}
function makeUneven(){
  const tops=levelTops(levelAreas()), {boxes,parts}=openWalls([]), ring=plan.outline||M.outline;
  const walls=[...boxes.map(b=>[[leftTurning(boxRing(b))]]),...parts.map(p=>[[leftTurning(posedBox(p.pose,p.box))]])];
  const doors=(plan.doors||[]).map(o=>{                           // a door stands on the higher of the floors on its two sides
    const {hole:[a,b,c,d],v,pose}=doorGeometry(o), turn=(pose?.[2]||0)*Math.PI/180, put=(x,y)=>pose?[pose[0]+x*Math.cos(turn)-y*Math.sin(turn),pose[1]+x*Math.sin(turn)+y*Math.cos(turn)]:[x,y];
    const sides=[-1,1].map(s=>put((a+c)/2+(v?s*((c-a)/2+80):0),(b+d)/2+(v?0:s*((d-b)/2+80)))).filter(p=>insideRing(ring,p)).map(p=>levelOver(tops,...p));
    return {base:sides.length?Math.max(...sides):0,cut:[[leftTurning(posedBox(pose||[0,0,0],[a,b,c,d]))]]};
  });
  const shapes=tops.map(t=>({h:t.level,color:t.color,region:joinRegions([cutRegion(t.shape,walls),...doors.filter(d=>d.base===t.level&&regionArea(sharedRegion(growRegion(d.cut,3),t.shape))>1).map(d=>d.cut)])})).filter(q=>regionArea(q.region)>1e4);
  const land=(x,y)=>shapes.find(q=>regionHas(q.region,x,y))?.h||0, flights=[], wrong=[];
  (plan.level_steps||[]).forEach((o,i)=>{try{flights.push(gardenFlight(o,land));}catch(error){wrong.push('Steps '+(i+1)+': '+levelWords(error.message));}});
  const out={base:doors.map(d=>d.base),wrong,floor:regionRound(cutRegion(M.floor,shapes.map(q=>q.region))),
    floorLevels:shapes.map(q=>({h:q.h,polys:regionRound(q.region)})),wells:levelPits(shapes.map(q=>({level:q.h,color:q.color,shape:q.region}))).map(({lo,hi,polys})=>({lo,hi,polys})),
    treads:flights.flatMap(q=>q.treads.map(t=>({h:t.height,lo:q.low,polys:[[t.ring]]})))};
  out.brinks=levelEdges([...out.floorLevels.map(q=>q.polys),...flights.map(q=>[[q.foot]])],(x,y)=>floorHeight(out,x,y),LEVEL.step).map(q=>q.ring);
  return out;
}
const levelWords=s=>s.replaceAll('ground','floor');
function evenModel(m){                                            // a floor as the build made it is open where it is raised or sunken. Here it starts whole
  if(!m.floorLevels) return;
  m.floor=regionRound(joinRegions([m.floor,...m.floorLevels.map(q=>q.polys)]));
  for(const key of ['floorLevels','wells','treads']) delete m[key];
}
// How high the floor lies under most of a piece of furniture
function liftUnder(u,{x,d,w,l,turn=0,angle=0}){
  const a=turn*Math.PI/2-angle*Math.PI/180, count=new Map();
  for(let i=0;i<7;i++) for(let k=0;k<7;k++){
    const p=w*((i+.5)/7-.5), q=l*((k+.5)/7-.5), h=(u.floorLevels.find(s=>s.polys.some(([outer,...holes])=>insideRing(outer,[x+p*Math.cos(a)+q*Math.sin(a),d-p*Math.sin(a)+q*Math.cos(a)])&&!holes.some(r=>insideRing(r,[x+p*Math.cos(a)+q*Math.sin(a),d-p*Math.sin(a)+q*Math.cos(a)]))))?.h||0);
    count.set(h,(count.get(h)||0)+1);
  }
  return [...count].sort((p,q)=>q[1]-p[1])[0][0];
}
// What the scene of the 3D view and of a tour made here needs to know of it, for buildScene
function levelScene(items,doors){
  const u=uneven();
  if(!u) return {};
  const {base,wrong,brinks,floor:whole,...shown}=u;
  items.forEach(i=>{const h=liftUnder(u,i);if(h) i.lift=h;});
  doors.forEach((d,i)=>{if(base[i]) d.base=base[i];});
  return {...shown,floor:whole,partitions:M.partitions.map(p=>{
    const turn=(p.pose?.[2]||0)*Math.PI/180, put=([x,y])=>p.pose?[p.pose[0]+x*Math.cos(turn)-y*Math.sin(turn),p.pose[1]+x*Math.sin(turn)+y*Math.cos(turn)]:[x,y], h=heightUnder(u,[p.line.slice(0,2),p.line.slice(2)].map(put));
    return h?{...p,base:h}:p;})};
}
const levelRails=list=>{const u=uneven();return u?list.map(r=>{const h=heightUnder(u,r.path);return h?{...r,base:h}:r;}):list;};
const laidOf=room=>{                                             // the floor of one room by the height it lies at, open where stairs or a high room below are, when it has a finish of its own
  const u=uneven(), voids=M?.voids||[];
  if(!u&&!voids.length) return null;
  const whole=joinRegions(roomRings(room).map(q=>[[leftTurning(q)]])), left=voids.length?cutRegion(whole,voids.map(v=>[[v.ring]])):whole, own=regionArea(whole)-regionArea(left)>1?left:whole;
  if(!u) return own===whole?null:[{h:0,polys:regionRound(own)}];
  return levelSplit(own,u.floorLevels.map(q=>({level:q.h,shape:q.polys}))).map(q=>({h:q.level,polys:regionRound(q.shape)}));
};
// ---------- on the plan
const LEVEL_UPS={right:'Right →',left:'Left ←',down:'Down the page ↓',up:'Up the page ↑'};
function levelInk(){
  const u=uneven();
  if(!u) return '';
  const path=polys=>polys.flat().map(r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z').join('');
  return '<g pointer-events="none" stroke="#6b635a" stroke-width="14">'+u.floorLevels.map(q=>`<path d="${path(q.polys)}" fill="${q.h<0?'#5b7d95':'#b98a5a'}" fill-opacity=".1"/>`).join('')+u.treads.map(q=>`<path d="${path(q.polys)}" fill="#ffffff" fill-opacity=".5"/>`).join('')+'</g>'+
    '<g pointer-events="none" font-family="Menlo,monospace" font-size="150" fill="#4f4a45" text-anchor="middle">'+u.floorLevels.map(q=>{const [x,y]=levelSpot(q.polys);return `<text x="${x}" y="${y}">${levelText(q.h)}</text>`;}).join('')+'</g>';
}
function levelSpot(polys){                                        // in the upper left corner of the largest piece, clear of its edge
  const big=widest(polys), [a,b,c,d]=bounds(big[0]);
  for(let y=b+230;y<d;y+=100) for(let x=a+380;x<c;x+=100) if([[x-300,y-160],[x+300,y-160],[x-300,y+40],[x+300,y+40]].every(p=>insideRing(big[0],p)&&!big.slice(1).some(h=>insideRing(h,p)))) return [x,y];
  return middle([a,b,c,d]);
}
// The way up of steps in this box: the one given where that works, or else the first one that does. It gives the steps, or says why there are none
function stepsIn(at,up){
  const land=levelLand();let why='';
  for(const way of [...new Set([up,...(at[2]-at[0]>=at[3]-at[1]?['right','left','down','up']:['down','up','right','left'])].filter(Boolean))]){
    try{gardenFlight({at,up:way},land);return {up:way};}catch(error){why||=levelWords(error.message);}
  }
  return {why:why[0].toUpperCase()+why.slice(1)};
}
// ---------- the level of a whole room, beside its ceiling
const levelField=room=>`<label>Floor level<input type="number" data-mm step="any" id="r-level" value="${room.level||0}"></label><p>Higher or lower than the floor of the storey. A door stands on the higher side.</p>`;
function wireLevel(o){
  if(!$('r-level')) return;
  $('r-level').onchange=()=>{
    const h=tenth($('r-level').valueAsNumber), why=levelProblem(h), before=snapshot();
    if(!why){
      const {level,...rest}=plan.rooms[o.i];
      plan.rooms[o.i]=h?{...rest,level:h}:rest;
      remember(before);
    }
    refresh();
    why?sayWrong(why):sayDone(plan.rooms[o.i].name+': '+(h?'its floor lies '+lengthText(Math.abs(h))+(h>0?' higher':' lower')+levelHelp(h):'its floor is level with the others'));
  };
}
const levelHelp=h=>{const wrong=uneven()?.wrong[0];return wrong?' · '+wrong:Math.abs(h)>LEVEL.step?' · More than '+lengthText(LEVEL.step)+' needs steps, under Structure':'';};
