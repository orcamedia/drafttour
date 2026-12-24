// Plan coordinates in millimetres. Compute each move from the pointer-down
// geometry so leaving a guide restores the original door size and orientation.
const vertical = ([x,y,b,d]) => d-y > b-x;
const slide = ([x,y,b,d],dx,dy) => [x+dx,y+dy,b+dx,d+dy];
const overlaps = ([x,y,b,d],[l,t,r,f]) => x<r && b>l && y<f && d>t;

function followsWall(wall,opening){
  const v=vertical(wall);
  const a=v?1:0, b=1-a;
  return opening[b]===wall[b] && opening[b+2]===wall[b+2] &&
    opening[a]>=wall[a] && opening[a+2]<=wall[a+2];
}

function joinWall(box,walls,skip,radius){
  const delta=[0,0], guides=[];
  for(const axis of [0,1]){
    const cross=1-axis;
    let best=radius, guide;
    for(const [i,wall] of walls.entries()){
      if(i===skip || !Array.isArray(wall) || box[cross]>wall[cross+2]+radius || box[cross+2]<wall[cross]-radius) continue;
      for(const edge of [axis,axis+2]) for(const target of [axis,axis+2]){
        const diff=wall[target]-box[edge];
        if(Math.abs(diff)>best) continue;
        // Prefer a flush joint over embedding a wall end inside the other wall.
        if(edge===target && axis===Number(vertical(box)) && vertical(box)!==vertical(wall)) continue;
        best=Math.abs(diff);
        delta[axis]=diff;
        guide={axis,at:wall[target],wall:i};
      }
    }
    if(guide) guides.push(guide);
  }
  return {box:slide(box,...delta),guides};
}

// Keep the side a door opens to and its hinge when it turns into a wall with another direction.
function aimDoor(door,from,to){
  const side=([x,y])=>[-y,x], sign=dot(from,to)<0?-1:1, along=to.map(v=>v*sign);
  const choose=(name,names,old,next)=>{
    const dir=next.map(v=>v*Math.sign(dot(unit[name],old)));
    if(dot(unit[name],dir)>.3) return name;
    return names.reduce((a,b)=>dot(unit[b],dir)>dot(unit[a],dir)+1e-6?b:a);
  };
  const out={...door,swing:choose(door.swing,['up','down','left','right'],side(from),side(along))};
  if(!door.double) out.hinge=choose(door.hinge,['top','bottom','left','right'],from,along);
  return out;
}
function doorLine(door,box){ // its direction and clear width
  if(!door.line) return ['left','right'].includes(door.swing)?{along:[0,1],length:box[3]-box[1]}:{along:[1,0],length:box[2]-box[0]};
  const [a,b,c,d]=door.line,length=Math.hypot(c-a,d-b);
  return {along:[(c-a)/length,(d-b)/length],length};
}

// occupied holds the other openings, or their boxes.
function fitDoor(door,box,walls,occupied,radius){
  const center=[(box[0]+box[2])/2,(box[1]+box[3])/2];
  const wasVertical=['left','right'].includes(door.swing);
  const {along,length}=doorLine(door,box);
  const others=occupied.map(o=>Array.isArray(o)?{at:o}:o), boxes=others.map(o=>flat(o,walls)).filter(Boolean);
  let result=null, best=radius;
  for(const [i,wall] of walls.entries()){
    if(!Array.isArray(wall)) continue;
    const v=vertical(wall), a=v?1:0, b=1-a;
    const mid=(wall[b]+wall[b+2])/2;
    if(Math.abs(center[b]-mid)>best || wall[a+2]-wall[a]<length) continue;
    // The closest available position is either directly under the door centre,
    // at a wall end, or next to an existing opening.
    const start=Math.round(center[a]-length/2);
    const positions=[start,wall[a],wall[a+2]-length];
    for(const other of boxes){
      if(overlaps(wall,other)) positions.push(other[a]-length,other[a+2]);
    }
    for(const pos of positions){
      if(pos<wall[a] || pos+length>wall[a+2]) continue;
      const distance=Math.hypot(pos-start,center[b]-mid);
      if(distance>best) continue;
      const at=wall.slice();
      at[a]=pos;at[a+2]=pos+length;
      if(boxes.some(other=>overlaps(at,other))) continue;
      let fitted={...door,at};
      if(door.line){
        fitted=aimDoor(fitted,along,v?[0,1]:[1,0]);
        delete fitted.line;delete fitted.thickness;
      }else if(wasVertical!==v){
        const hinges=['left','bottom','right','top'], turn=v?1:3;
        fitted.swing=faces[(faces.indexOf(door.swing)+turn)%4];
        if(!door.double) fitted.hinge=hinges[(hinges.indexOf(door.hinge)+turn)%4];
      }
      best=distance;
      result={door:fitted,guides:[{axis:b,at:mid,wall:i}]};
    }
  }
  for(const [i,wall] of walls.entries()) for(const [p,q] of isCurve(wall)?[]:pieces(wall)){ // walls at an angle
    if(wall.height&&wall.height<M.ceil)continue;
    const {l,along:middleAt,off}=beside(center,p,q);
    if(off>best||l<length) continue;
    const start=middleAt-length/2, taken=others.map(o=>spanOn(p,q,wall.thickness||100,o)).filter(Boolean);
    for(const pos of [start,0,l-length,...taken.flatMap(([a,b])=>[a-length,b])]){
      const distance=Math.hypot(pos-start,off);
      if(pos<0||pos+length>l+1e-6||distance>best||taken.some(([a,b])=>pos<b-1e-6&&pos+length>a+1e-6)) continue;
      const to=[(q[0]-p[0])/l,(q[1]-p[1])/l], spot=u=>p.map((v,k)=>Math.round((v+to[k]*u)*10)/10);
      const fitted=aimDoor({...door,line:[...spot(pos),...spot(pos+length)]},along,to);
      delete fitted.at;delete fitted.thickness;
      best=distance;
      result={door:fitted,guides:[{wall:i}]};
    }
  }
  return result;
}

// Does an opening sit in this wall, so that it moves along with it?
function rides(wall,o,walls){
  if(Array.isArray(wall)){
    if(o.at) return followsWall(wall,o.at);
    const box=flat(o,walls);
    return !!box&&followsWall(wall.map(Math.round),box.map(Math.round));
  }
  if(isCurve(wall)) return false;                          // nothing opens in a curve
  const t=wall.thickness||100;
  return pieces(wall).some(([p,q])=>{
    const s=spanOn(p,q,t,o), [a,b,c,d]=o.at||o.line;
    return s&&s[0]>=-1&&s[1]<=beside(p,p,q).l+1&&beside([(a+c)/2,(b+d)/2],p,q).off<=5;
  });
}

function moveOnPlan(o,x,y,original,radius){
  const box=[x,y,x+o.w,y+o.h];
  if(o.key==='doors'){
    const door=original.doors[o.i];
    const occupied=[...original.doors.filter((_,i)=>i!==o.i),...(original.windows||[])];
    const fit=radius && fitDoor(door,box,doorWalls(original),occupied,radius);
    plan.doors[o.i]=fit?fit.door:door.line?{...door,line:slide(door.line,x-o.x,y-o.y)}:{...door,at:box};
    return fit?fit.guides:[];
  }
  if(o.key==='walls'){
    const join=radius&&!o.points?joinWall(box,original.walls,o.i,radius):{box,guides:[]};
    const dx=join.box[0]-o.x,dy=join.box[1]-o.y,old=original.walls[o.i];
    const next=old.path?{...old,path:old.path.map(([x,y])=>[x+dx,y+dy])}:join.box;
    const error=reviseWall(o.i,next,original);
    if(error)return Object.assign([],{error});
    return join.guides;
  }
  if(o.key==='partitions') for(const {i} of doorsIn(o.obj,original)){
    const door=original.doors[i], how=door.line?'line':'at';
    plan.doors[i]={...door,[how]:slide(door[how],x-o.x,y-o.y)};
  }
  place(o,x,y);
  return [];
}

function snapGuides(guides){
  const walls=doorWalls(plan);
  return guides.map(({axis,at,wall})=>{
    if(walls[wall].path) return `<polyline pointer-events="none" points="${(isCurve(walls[wall])?curvePoints(walls[wall]):walls[wall].path).join(' ')}" fill="none" stroke="#ffb047" stroke-opacity=".55" stroke-width="${(walls[wall].thickness||100)+40}"/>`;
    const [x,y,b,d]=walls[wall];
    const path=axis===0?'M'+at+' '+(-span)+'v'+3*span:'M'+(-span)+' '+at+'h'+3*span;
    return `<g pointer-events="none" stroke="#ac4c08"><rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="#ffb04755" vector-effect="non-scaling-stroke" stroke-width="2"/><path d="${path}" fill="none" stroke-dasharray="6 4" vector-effect="non-scaling-stroke" stroke-width="1.5"/></g>`;
  }).join('');
}
