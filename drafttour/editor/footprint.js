// The outline of a building from its walls: everything the walls close in, to their outer faces.
// Gaps in the outside wall up to about a metre, such as an opening that was not read, are closed across.
// Parts narrower than 600 mm that stick out, such as a dimension line touching a wall, are left off.
// Returns a ring of points, or null when the walls do not close a clear shape, or run at an angle.
function footprint(walls){
  const boxes=walls.filter(Array.isArray);
  if(boxes.length<3||boxes.length<walls.length) return null;
  const [x0,y0,x1,y1]=bounds(boxes.flatMap(([a,b,c,d])=>[[a,b],[c,d]]));
  const cell=Math.max(25,Math.sqrt((x1-x0)*(y1-y0)/1.5e6)), reach=Math.ceil(600/cell), pad=reach+2;
  const nx=Math.ceil((x1-x0)/cell)+2*pad, ny=Math.ceil((y1-y0)/cell)+2*pad, at=(x,y)=>y*nx+x;
  const ix=v=>Math.round((v-x0)/cell)+pad, iy=v=>Math.round((v-y0)/cell)+pad;
  let solid=new Uint8Array(nx*ny);
  for(const [a,b,c,d] of boxes) for(let y=iy(b);y<Math.max(iy(b)+1,iy(d));y++) solid.fill(1,at(ix(a),y),at(Math.max(ix(a)+1,ix(c)),y));
  // Grow the walls to close small gaps, find what is outside, then shrink back by as much.
  const grow=(map,on,reach)=>{
    const out=new Uint8Array(nx*ny), row=new Uint8Array(nx*ny);
    for(let y=0;y<ny;y++){let last=-1e9;for(let x=0;x<nx;x++){if(map[at(x,y)]===on) last=x;if(x-last<=reach) row[at(x,y)]=1;}
      last=1e9;for(let x=nx-1;x>=0;x--){if(map[at(x,y)]===on) last=x;if(last-x<=reach) row[at(x,y)]=1;}}
    for(let x=0;x<nx;x++){let last=-1e9;for(let y=0;y<ny;y++){if(row[at(x,y)]) last=y;if(y-last<=reach) out[at(x,y)]=1;}
      last=1e9;for(let y=ny-1;y>=0;y--){if(row[at(x,y)]) last=y;if(last-y<=reach) out[at(x,y)]=1;}}
    return out;
  };
  const closed=grow(solid,1,reach), outside=new Uint8Array(nx*ny), queue=[0];
  outside[0]=1;
  while(queue.length){
    const k=queue.pop(), x=k%nx, y=(k-x)/nx;
    for(const [u,v] of [[x+1,y],[x-1,y],[x,y+1],[x,y-1]]) if(u>=0&&v>=0&&u<nx&&v<ny&&!outside[at(u,v)]&&!closed[at(u,v)]){outside[at(u,v)]=1;queue.push(at(u,v));}
  }
  const far=grow(outside,1,reach), whole=new Uint8Array(nx*ny), thin=Math.ceil(300/cell);
  for(let k=0;k<nx*ny;k++) whole[k]=Number(!far[k]&&(closed[k]||!outside[k]));
  const gaps=grow(whole,0,thin), kept=whole.map((v,k)=>v&&!gaps[k]?1:0), back=grow(kept,1,thin); // shrink, then grow again
  const inside=whole.map((v,k)=>v&&back[k]?1:0);
  let count=0, start=-1;
  for(let k=0;k<nx*ny;k++) if(inside[k]){count++;if(start<0) start=k;}
  if(count*cell*cell<.3*(x1-x0)*(y1-y0)) return null;
  const sx=start%nx, sy=(start-sx)/nx, corners=traceCells((x,y)=>x>=0&&y>=0&&x<nx&&y<ny&&!!inside[at(x,y)],sx,sy,4*nx*ny);
  if(!corners) return null;
  const xs=[...new Set(boxes.flatMap(q=>[q[0],q[2]]))], ys=[...new Set(boxes.flatMap(q=>[q[1],q[3]]))];
  return onFaces(corners.map(([u,v])=>[(u-pad)*cell+x0,(v-pad)*cell+y0]),xs,ys,2*cell);
}
// The corners around a piece of filled cells, walking its edge with the piece on the right, from the top left
// corner of its top left cell. In cell corners, or null when the walk does not come back.
function traceCells(filled,sx,sy,limit){
  const ring=[], move=[[1,0],[0,1],[-1,0],[0,-1]];
  let x=sx, y=sy, dir=0, steps=0; // 0 right, 1 down, 2 left, 3 up
  do{
    ring.push([x,y]);
    for(const turn of [3,0,1,2]){ // left first
      const d=(dir+turn)%4, [dx,dy]=move[d];
      const ahead=[[filled(x,y),filled(x,y-1)],[filled(x-1,y),filled(x,y)],[filled(x-1,y-1),filled(x-1,y)],[filled(x,y-1),filled(x-1,y-1)]][d];
      if(ahead[0]&&!ahead[1]){dir=d;x+=dx;y+=dy;break;}
    }
    if(++steps>limit) return null;
  }while(x!==sx||y!==sy);
  return ring.filter((p,i)=>{const a=ring.at(i-1),b=ring[(i+1)%ring.length];return (p[0]-a[0])*(b[1]-p[1])!==(p[1]-a[1])*(b[0]-p[0]);});
}
// A ring with square corners, in mm, with each edge moved onto the nearest face in xs or ys within reach.
// Edges closer than 40 mm become one. Null when what is left is not a ring of square corners.
function onFaces(points,xs,ys,reach){
  const near=(list,v)=>{const best=list.length?list.reduce((p,q)=>Math.abs(q-v)<Math.abs(p-v)?q:p):v;return Math.abs(best-v)<=reach?best:Math.round(v);};
  const snapped=points.map(([x,y])=>[near(xs,x),near(ys,y)]);
  const merged=[0,1].map(k=>{
    const values=[...new Set(snapped.map(p=>p[k]))].sort((a,b)=>a-b), to=new Map();
    for(const v of values) to.set(v,v-(to.size?[...to.values()].at(-1):-1e9)<=40?[...to.values()].at(-1):v);
    return to;
  });
  const out=snapped.map(p=>[merged[0].get(p[0]),merged[1].get(p[1])]);
  let level=out, n;
  do{ // again after each time: a thin wall that ends in the room folds up to nothing
    n=level.length;
    const tidy=level.filter((p,i)=>{const q=level[(i+1)%level.length];return p[0]!==q[0]||p[1]!==q[1];});
    level=tidy.filter((p,i)=>{const a=tidy.at(i-1),b=tidy[(i+1)%tidy.length];return !(a[0]===p[0]&&p[0]===b[0]||a[1]===p[1]&&p[1]===b[1]);});
  }while(level.length<n);
  return level.length>=4&&level.every((p,i)=>{const q=level[(i+1)%level.length];return p[0]===q[0]||p[1]===q[1];})?level:null;
}
