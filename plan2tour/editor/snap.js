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
      if(i===skip || box[cross]>wall[cross+2]+radius || box[cross+2]<wall[cross]-radius) continue;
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

function fitDoor(door,box,walls,occupied,radius){
  const center=[(box[0]+box[2])/2,(box[1]+box[3])/2];
  const wasVertical=['left','right'].includes(door.swing);
  const length=wasVertical?box[3]-box[1]:box[2]-box[0];
  let result=null, best=radius;
  for(const [i,wall] of walls.entries()){
    const v=vertical(wall), a=v?1:0, b=1-a;
    const mid=(wall[b]+wall[b+2])/2;
    if(Math.abs(center[b]-mid)>best || wall[a+2]-wall[a]<length) continue;
    // The closest available position is either directly under the door centre,
    // at a wall end, or next to an existing opening.
    const start=Math.round(center[a]-length/2);
    const positions=[start,wall[a],wall[a+2]-length];
    for(const other of occupied){
      if(overlaps(wall,other)) positions.push(other[a]-length,other[a+2]);
    }
    for(const pos of positions){
      if(pos<wall[a] || pos+length>wall[a+2]) continue;
      const distance=Math.hypot(pos-start,center[b]-mid);
      if(distance>best) continue;
      const at=wall.slice();
      at[a]=pos;at[a+2]=pos+length;
      if(occupied.some(other=>overlaps(at,other))) continue;
      const fitted={...door,at};
      if(wasVertical!==v){
        const hinges=['left','bottom','right','top'], turn=v?1:3;
        fitted.swing=faces[(faces.indexOf(door.swing)+turn)%4];
        if(!door.double) fitted.hinge=hinges[(hinges.indexOf(door.hinge)+turn)%4];
      }
      best=distance;
      result={door:fitted,guides:[{axis:b,at:mid,wall:i}]};
    }
  }
  return result;
}

function moveOnPlan(o,x,y,original,radius){
  const box=[x,y,x+o.w,y+o.h];
  if(o.key==='doors'){
    const door=original.doors[o.i];
    const occupied=[...original.doors.filter((_,i)=>i!==o.i),...(original.windows||[])].map(d=>d.at);
    const fit=radius && fitDoor(door,box,original.walls,occupied,radius);
    plan.doors[o.i]=fit?fit.door:{...door,at:box};
    return fit?fit.guides:[];
  }
  if(o.key==='walls'){
    const join=radius?joinWall(box,original.walls,o.i,radius):{box,guides:[]};
    plan.walls[o.i]=join.box;
    const dx=join.box[0]-o.x,dy=join.box[1]-o.y;
    for(const key of ['doors','windows']){
      (original[key]||[]).forEach(({at},i)=>{
        if(followsWall(original.walls[o.i],at)) plan[key][i].at=slide(at,dx,dy);
      });
    }
    return join.guides;
  }
  place(o,x,y);
  return [];
}

function snapGuides(guides){
  return guides.map(({axis,at,wall})=>{
    const [x,y,b,d]=plan.walls[wall];
    const path=axis===0?'M'+at+' '+(-span)+'v'+3*span:'M'+(-span)+' '+at+'h'+3*span;
    return `<g pointer-events="none" stroke="#ac4c08"><rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="#ffb04755" vector-effect="non-scaling-stroke" stroke-width="2"/><path d="${path}" fill="none" stroke-dasharray="6 4" vector-effect="non-scaling-stroke" stroke-width="1.5"/></g>`;
  }).join('');
}
