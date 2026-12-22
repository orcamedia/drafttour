// Glass walls in a picture: a single thin dark line that runs from wall to wall. Works on what detect.js has found.
// They are drawn as dark as the walls. Furniture and dimension lines look alike, so both ends must meet a wall or another such line.
function findGlass(dark,ink,soft,w,h,sx,sy,walls){
  const solid=building(walls), lines=[];
  if(!solid.length) return [];
  const [west,north,east,south]=[0,1].map(k=>Math.min(...solid.map(q=>q[k]))).concat([2,3].map(k=>Math.max(...solid.map(q=>q[k]))));
  dark=dark.slice(); // without the walls, so that lines end at their faces
  for(const [a,b,c,d] of solid) for(let y=Math.max(0,Math.round(b/sy)-1);y<Math.min(h,Math.round(d/sy)+1);y++) dark.fill(0,y*w+Math.max(0,Math.round(a/sx)-1),y*w+Math.min(w,Math.round(c/sx)+1));
  for(const vertical of [false,true]){
    const [length,depth,mm,across]=vertical?[h,w,sy,sx]:[w,h,sx,sy];
    const at=(map,u,v)=>u>=0&&u<length&&v>=0&&v<depth&&map[vertical?u*w+v:v*w+u];
    const thin=Math.max(2,Math.round(50/across)), least=Math.max(6,Math.round(90/mm)), rows=[];
    const box=(a,b,c,d)=>vertical?[b*across,a*mm,d*across,c*mm]:[a*mm,b*across,c*mm,d*across];
    for(let v=0;v<depth;v++) for(let u=0;u<length;){
      if(!at(dark,u,v)){u++;continue;}
      const a=u;
      while(u<length&&(at(dark,u,v)||at(dark,u+1,v))) u++;
      if(u-a<least) continue;
      const same=rows.find(r=>r.d===v&&Math.min(r.c,u)-Math.max(r.a,a)>.8*Math.max(r.c-r.a,u-a));
      if(same){same.d=v+1;same.a=Math.min(same.a,a);same.c=Math.max(same.c,u);}
      else rows.push({a,b:v,c:u,d:v+1});
      if(rows.length>6000) return [];
    }
    const inside=r=>{const [a,b,c,d]=box(r.a,r.b,r.c,r.d);return a>west-60&&b>north-60&&c<east+60&&d<south+60;};
    const parts=rows.filter(r=>r.d-r.b<=thin&&inside(r)).sort((p,q)=>p.a-q.a);
    // Pieces on one line belong together when there is a door between them.
    for(const r of parts){
      if(r.used) continue;
      const line={vertical,v:(r.b+r.d)/2,a:r.a,c:r.c,b:r.b,d:r.d,doors:[],long:r.c-r.a};
      const paler=(a,c)=>{let n=0;for(let u=a;u<c;u++) n+=Number([-1,0,1].some(k=>at(ink,u,Math.floor(line.v)+k)));return n>=.9*(c-a);}; // the same line, drawn over something
      const far=Math.round(300/across), meets=u=>[1,-1].some(side=>[-3,-2,-1,0,1,2,3].some(k=>{ // it ends on a line that crosses here
        for(let n=3;n<=far;n++) if(!at(ink,u+k,Math.round(line.v)+side*n)) return false;
        return true;
      }));
      for(let next=r;next;){ // an arrow drawn in the opening can lie in between, so look further than the nearest piece
        next=parts.find(q=>{
          const gap=(q.a-line.c)*mm;
          if(q.used||q===r||gap<0||gap>1500||Math.abs((q.b+q.d)/2-line.v)>1.5) return false;
          const joined=gap<60||paler(line.c,q.a);
          if(!joined&&meets(line.c)) return false;
          const pixel=(u,v)=>at(soft,u,v), place=[pixel,line.c,q.a,r.b,r.d,mm,across,vertical];
          const door=joined?null:slidingDoor(...place)||swingDoor(...place,true);
          if(!joined&&!door) return false;
          if(door) line.doors.push({...door,a:line.c,c:q.a});
          line.long=joined?line.long+q.c-line.c:Math.max(line.long,q.c-q.a);line.c=q.c;
          return q.used=true;
        });
      }
      const onward=(u,n)=>{ // a paler stretch counts when it leads to a wall
        for(let k=0;k<1500/mm;k++,u+=n){
          const [x,y]=box(u,line.v,u,line.v);
          if(solid.some(([a,b,c,d])=>x>=a-mm&&x<=c+mm&&y>=b-across&&y<=d+across)) return u;
          if(![-1,0,1].some(j=>at(soft,u,Math.floor(line.v)+j))) return null;
        }
        return null;
      };
      line.a=onward(line.a-1,-1)??line.a;line.c=onward(line.c,1)??line.c;
      line.at=box(line.a,line.v,line.c,line.v);
      line.ticked=[[line.a,1],[line.c,-1]].some(([u,n])=>[2,3,4].filter(k=>[1,-1].some(s=>at(soft,u+n*k,Math.round(line.v)+s*k)&&!at(soft,u+n*(k+3),Math.round(line.v)+s*k))).length>2);
      Object.assign(line,{mm,across});
      const open=line.doors.reduce((n,o)=>n+o.c-o.a,0);
      if((line.c-line.a)*mm>=(line.doors.length?1200:900)&&line.long*mm>=500&&open<.5*(line.c-line.a)) lines.push(line);
    }
  }
  const reach=130, touches=([x,y],[a,b,c,d])=>x>=a-reach&&x<=c+reach&&y>=b-reach&&y<=d+reach;
  const overlap=(p,q,axis)=>Math.min(p[axis+2],q[axis+2])-Math.max(p[axis],q[axis]);
  let left=lines.filter(l=>{
    const k=l.vertical?1:0, o=1-k, size=l.at[k+2]-l.at[k], mid=l.at[o];
    if(lines.some(q=>q!==l&&q.vertical===l.vertical&&Math.abs(q.at[o]-mid)<150&&(q.at[k+2]-q.at[k]>size||q.at[k+2]-q.at[k]===size&&lines.indexOf(q)<lines.indexOf(l))&&overlap(q.at,l.at,k)>.6*size)) return false; // the edge of a leaf
    if(l.doors.length) return true;
    if(l.ticked) return false;
    if(solid.some(q=>{const gap=Math.max(q[o]-mid,mid-q[o+2]);return gap<750&&overlap(q,l.at,k)>.8*size&&q[k+2]-q[k]>q[o+2]-q[o];})) return false; // a worktop or wardrobe along a wall
    return !lines.some(q=>q!==l&&q.vertical===l.vertical&&Math.abs(q.at[o]-mid)<700&&overlap(q.at,l.at,k)>.6*size&&!q.doors.length); // a table, a pattern or steps
  });
  for(let before=-1;before!==left.length;){
    before=left.length;
    left=left.filter(l=>{
      const ends=[l.at.slice(0,2),l.at.slice(2)], onWall=ends.filter(p=>solid.some(q=>touches(p,q))).length;
      return (onWall||l.doors.length)&&ends.every(p=>solid.some(q=>touches(p,q))||left.some(q=>q!==l&&q.vertical!==l.vertical&&touches(p,q.at)));
    });
  }
  return left.map(({vertical,at,doors,across,mm})=>{
    const line=at.map(Math.round), k=vertical?1:0;
    // Up to the face of the wall, or onto the middle of another line.
    for(const end of [k,k+2]){
      const p=end===k?line.slice(0,2):line.slice(2), wall=solid.find(q=>touches(p,q));
      if(wall) line[end]=Math.round(end===k?wall[k+2]>line[k]+reach+50?line[k]:wall[k+2]:wall[k]<line[k+2]-reach-50?line[k+2]:wall[k]);
      else{const other=left.find(q=>q.vertical!==vertical&&touches(p,q.at));if(other) line[end]=Math.round(other.at[k]);}
    }
    return {line,openings:doors.map(({a,c,...door})=>({...door,kind:'doors',at:vertical?[line[0]-20,Math.round(a*mm),line[0]+20,Math.round(c*mm)]:[Math.round(a*mm),line[1]-20,Math.round(c*mm),line[1]+20]}))};
  }).filter(({line:[a,b,c,d]})=>c-a+d-b>=300);
}

// A side that is glass from corner to corner has no solid wall to start from: three or more long lines between the ends of two walls.
function glazedSides(map,w,h,sx,sy,walls){
  const solid=building(walls), out=[];
  for(const vertical of [false,true]){
    const [length,depth,mm,across]=vertical?[h,w,sy,sx]:[w,h,sx,sy], k=vertical?1:0, o=1-k;
    const uprights=solid.filter(q=>q[o+2]-q[o]>q[k+2]-q[k]).sort((p,q)=>p[k]-q[k]);
    for(const p of uprights) for(const end of [0,1]){
      const t=p[k+2]-p[k], from=end?p[o+2]-t:p[o], to=from+t;
      const q=uprights.find(q=>q[k]>p[k+2]&&q[o]<from+60&&q[o+2]>to-60);
      if(!q||t>400) continue;
      const a=Math.round(p[k+2]/mm)+1, c=Math.round(q[k]/mm)-1;
      if((c-a)*mm<1000||(c-a)*mm>12000) continue;
      const at=vertical?[from,p[3],to,q[1]]:[p[2],from,q[0],to];
      if([...solid,...out.map(w=>w.at)].some(([x,y,r,f])=>Math.min(r,at[2])-Math.max(x,at[0])>40&&Math.min(f,at[3])-Math.max(y,at[1])>40)) continue;
      let lines=0, was=false;
      for(let v=Math.max(0,Math.round(from/across)-1);v<Math.min(depth,Math.round(to/across)+2);v++){
        let n=0;
        for(let u=a;u<c;u++) n+=Number(!!map[vertical?u*w+v:v*w+u]);
        const on=n>=.85*(c-a);
        if(on&&!was) lines++;
        was=on;
      }
      if(lines>2) out.push({at:at.map(Math.round),openings:[{kind:'windows',at:at.map(Math.round)}]});
    }
  }
  return out;
}

// The walls of the building: the largest group that hangs together. Leaves out frames, tables and title blocks.
function building(walls){
  const rest=walls.filter(q=>q.at).map(q=>q.at);
  let best=[], size=0;
  while(rest.length){
    const group=[rest.pop()];
    for(const [a,b,c,d] of group) for(let i=rest.length-1;i>=0;i--){
      const [x,y,r,f]=rest[i];
      if(x<=c+120&&r>=a-120&&y<=d+120&&f>=b-120) group.push(...rest.splice(i,1));
    }
    const all=group.reduce((n,[a,b,c,d])=>n+Math.max(c-a,d-b),0);
    if(all>size){size=all;best=group;}
  }
  return best;
}

// A leaf and a quarter-circle beside the gap from a to c, in a wall between b and d. pixel tells what is inked.
// strict asks for both: a leaf alone can also be a line that meets the wall here.
function swingDoor(pixel,a,c,b,d,mm,across,vertical,strict=false){
  return (c-a)*mm<550||(c-a)*mm>1450?null:leafAt(pixel,a,c,b,d,mm,across,c-a,null,vertical,strict);
}
function leafAt(pixel,a,c,b,d,mm,across,gap,only,vertical,strict=!!only){
  const radius=gap*mm/across, tolerance=Math.max(1,Math.round(55/mm));
  let best=0,door=null;
  for(const first of [true,false]) for(const sign of [-1,1]){
    if(only&&(only.first!==first||only.sign!==sign)) continue;
    const pivot=first?a:c-1, edge=sign<0?b:d-1;
    let leaf=0,arc=0;
    for(let i=1;i<=12;i++){
      const f=i/14,angle=f*Math.PI/2;
      const y=Math.round(edge+sign*radius*f);
      const x=Math.round(pivot+(first?1:-1)*gap*Math.cos(angle));
      const z=Math.round(edge+sign*radius*Math.sin(angle));
      let straight=false,curved=false;
      for(let k=-tolerance;k<=tolerance;k++){
        if(pixel(pivot+k,y)) straight=true;
        if(pixel(x+k,z)||pixel(x,z+k)) curved=true;
      }
      if(straight) leaf++;
      if(curved) arc++;
    }
    const score=leaf+arc;
    if((strict?arc>=8&&leaf>=8:arc>=8||leaf>=10)&&score>best){
      best=score;
      door={swing:vertical?(sign<0?'left':'right'):(sign<0?'up':'down'),hinge:vertical?(first?'top':'bottom'):(first?'left':'right')};
    }
  }
  return door;
}
function doubleDoor(pixel,a,c,b,d,mm,across,vertical){
  const half=(c-a)/2;
  if(half*mm<500||half*mm>1300) return null;
  for(const sign of [-1,1]){
    const [p,q]=[true,false].map(first=>leafAt(pixel,a,c,b,d,mm,across,half,{first,sign},vertical));
    if(p&&q) return {swing:p.swing,double:true};
  }
  return null;
}
// A leaf parked beside the gap, flat along the face of the wall: about as long as the gap, or half of it for two.
function slidingDoor(pixel,a,c,b,d,mm,across,vertical){
  const gap=c-a, reach=Math.ceil(150/across);
  if(gap*mm<550||gap*mm>2800) return null;
  const share=(from,to,v)=>{let n=0,all=0;for(let u=Math.round(Math.min(from,to));u<Math.max(from,to);u++){all++;n+=Number(!!(pixel(u,v)));}return all?n/all:0;};
  const parked=(jamb,out,long,sign)=>{
    let lines=0,was=false;
    for(let i=1;i<=reach;i++){
      const v=sign<0?b-i:d-1+i, on=share(jamb+out*.12*long,jamb+out*.9*long,v)>=.85&&
        share(jamb+out*1.2*long,jamb+out*1.35*long,v)<.4&&share(jamb-out*.3*long,jamb-out*.7*long,v)<.3;
      if(on&&!was) lines++;
      was=on;
    }
    return lines;
  };
  let best=null;
  for(const sign of [-1,1]){
    const swing=vertical?(sign<0?'left':'right'):(sign<0?'up':'down');
    if(gap*mm<=1450) for(const first of [true,false]){
      const lines=parked(first?a:c,first?-1:1,gap,sign);
      if(lines>(best?.lines||0)) best={lines,door:{swing,hinge:vertical?(first?'top':'bottom'):(first?'left':'right'),slide:'wall'}};
    }
    if(gap*mm>=1100){
      const lines=Math.min(parked(a,-1,gap/2,sign),parked(c,1,gap/2,sign));
      if(lines>(best?.lines||0)) best={lines,door:{swing,double:true,slide:'wall'}};
    }
  }
  return best?.door||null;
}
