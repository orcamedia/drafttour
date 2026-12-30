// The lines of a wall seen from the front, worked out from the 3D model: the edges of everything in front of it, without what is hidden.
// Places are [u, z, v] in mm: along the wall from its left end, above the floor, and out of the wall towards the eye.
const WALL_LINES={pixel:4,behind:-300,sharp:.82,step:25,least:6,gap:12};    // sharp: the cosine between two faces that make an edge. step: a jump in depth that makes an outline.
// gap: the widest gap between two fronts that is drawn as one line
// scene: a THREE scene in metres. w: a wall as in wallSides, or one laid flat as in curvedSides. Returns {outline, detail}: lists of [u, z, u, z]
function wallLines(scene,w,high,deep){
  const {pixel,behind,sharp,step,least}=WALL_LINES,px=Math.max(w.flat?pixel/2:pixel,w.long/3000),wide=Math.ceil(w.long/px)+1,tall=Math.ceil(high/px)+1;
  const depth=new Float32Array(wide*tall).fill(-1e9),face=new Int32Array(wide*tall),faces=[[0,0,1,-1]],meshes=[];
  scene.updateMatrixWorld?.(true);
  scene.traverse(o=>{
    if(!o.isMesh||!o.material?.isMeshStandardMaterial||o.material.transparent||o.material.transmission) return;
    const p=o.geometry.attributes.position,index=o.geometry.index?.array,m=o.matrixWorld.elements,at=new Float64Array(p.count*3);
    for(let i=0;i<p.count;i++){
      const a=p.getX(i),b=p.getY(i),c=p.getZ(i);
      if(w.flat){
        const [u,v]=w.flat((m[0]*a+m[4]*b+m[8]*c+m[12])*1000,(m[2]*a+m[6]*b+m[10]*c+m[14])*1000);
        at[3*i]=u;at[3*i+1]=(m[1]*a+m[5]*b+m[9]*c+m[13])*1000;at[3*i+2]=v;continue;
      }
      const x=(m[0]*a+m[4]*b+m[8]*c+m[12])*1000-w.a[0],y=(m[1]*a+m[5]*b+m[9]*c+m[13])*1000,d=(m[2]*a+m[6]*b+m[10]*c+m[14])*1000-w.a[1];
      at[3*i]=x*w.along[0]+d*w.along[1];at[3*i+1]=y;at[3*i+2]=x*w.into[0]+d*w.into[1]-w.off;
    }
    const all=index||Uint32Array.from({length:p.count},(_,i)=>i),keep=[];
    for(let k=0;k+2<all.length;k+=3){
      const t=[all[k],all[k+1],all[k+2]],span=n=>[Math.min(at[3*t[0]+n],at[3*t[1]+n],at[3*t[2]+n]),Math.max(at[3*t[0]+n],at[3*t[1]+n],at[3*t[2]+n])];
      const [u0,u1]=span(0),[z0,z1]=span(1),[v0,v1]=span(2);
      if(u1>=0&&u0<=w.long&&z1>=0&&z0<=high&&v1>=behind&&v0<=deep&&!(u1-u0>w.wide)) keep.push(...t);
    }
    if(keep.length) meshes.push({at,keep,color:o.material.color.getHex()});
  });
  // What is in front, point by point
  const normals=[];
  for(const {at,keep,color} of meshes){
    const N=new Float32Array(keep.length);
    normals.push(N);
    for(let k=0;k<keep.length;k+=3){
      const [a,b,c]=[keep[k]*3,keep[k+1]*3,keep[k+2]*3],e=[at[b]-at[a],at[b+1]-at[a+1],at[b+2]-at[a+2]],f=[at[c]-at[a],at[c+1]-at[a+1],at[c+2]-at[a+2]];
      const n=[e[1]*f[2]-e[2]*f[1],e[2]*f[0]-e[0]*f[2],e[0]*f[1]-e[1]*f[0]],l=Math.hypot(...n)||1;
      N[k]=n[0]/l;N[k+1]=n[1]/l;N[k+2]=n[2]/l;
      if(Math.abs(n[2]/l)<.02) continue;                   // seen from its side
      const s=Math.sign(n[2]),id=faces.push([s*n[0]/l,s*n[1]/l,s*n[2]/l,color])-1;
      const i0=Math.max(0,Math.ceil(Math.min(at[a],at[b],at[c])/px)),i1=Math.min(wide-1,Math.floor(Math.max(at[a],at[b],at[c])/px));
      const j0=Math.max(0,Math.ceil(Math.min(at[a+1],at[b+1],at[c+1])/px)),j1=Math.min(tall-1,Math.floor(Math.max(at[a+1],at[b+1],at[c+1])/px));
      for(let j=j0;j<=j1;j++) for(let i=i0;i<=i1;i++){
        const u=i*px-at[a],z=j*px-at[a+1],p=(u*f[1]-z*f[0])/n[2],q=(z*e[0]-u*e[1])/n[2];
        if(p<-1e-6||q<-1e-6||p+q>1.000001) continue;
        const v=at[a+2]+p*e[2]+q*f[2],k=j*wide+i;
        if(v>depth[k]&&v<=deep&&v>=behind){depth[k]=v;face[k]=id;}
      }
    }
  }
  const lines={outline:[],detail:[],seam:[]};
  const look=(u,z)=>{const i=Math.round(u/px),j=Math.round(z/px);return i<0||j<0||i>=wide||j>=tall?-1:j*wide+i;};
  function edge(p,q){
    const long=Math.hypot(q[0]-p[0],q[1]-p[1]);
    if(long<1) return;
    const out=[-(q[1]-p[1])/long*1.6*px,(q[0]-p[0])/long*1.6*px],n=Math.max(1,Math.round(long/px)),seen=[];
    for(let i=0;i<n;i++){
      const t=(i+.5)/n,[u,z,v]=p.map((a,k)=>a+(q[k]-a)*t);
      seen.push('');
      if(v>deep||v<behind||u<1||z<1||u>w.long-1||z>high-1) continue;
      const a=look(u+out[0],z+out[1]),b=look(u-out[0],z-out[1]);
      if(a<0||b<0||Math.min(depth[a],depth[b])>v+6) continue;     // something stands before it
      if(Math.max(depth[a],depth[b])<v-step*4&&Math.min(depth[a],depth[b])<-1e8) continue;
      const jump=Math.abs(depth[a]-depth[b]),f=faces[face[a]],g=faces[face[b]];
      if(jump>step) seen[i]='outline';
      else if(jump<1&&Math.abs(depth[a]-v)<1&&f[2]>.99&&g[2]>.99&&f[3]===g[3]) seen[i]='seam';
      else if(jump>3||f[3]!==g[3]||f[0]*g[0]+f[1]*g[1]+f[2]*g[2]<.95) seen[i]='detail';
    }
    for(let i=0;i<n;){
      let j=i+1;
      while(j<n&&seen[j]===seen[i]) j++;
      if(seen[i]&&(seen[i]==='outline'||long*(j-i)/n>=least)){
        const at=t=>[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t];
        lines[seen[i]].push([...at(i/n),...at(j/n)]);
      }
      i=j;
    }
  }
  const side=n=>Math.abs(n)<.02?0:Math.sign(n);              // of a face: seen from its front, its back or its edge
  meshes.forEach(({at,keep},m)=>{
    const N=normals[m],ids=new Map(),spot=new Map(),edges=new Map();
    const corner=i=>{                                      // corners in one place are one corner
      let id=spot.get(i);
      if(id===undefined){
        const key=(Math.round(at[3*i])+5e4)*2**34+(Math.round(at[3*i+1])+5e4)*2**17+Math.round(at[3*i+2])+5e4;
        id=ids.get(key);
        if(id===undefined) ids.set(key,id=i);
        spot.set(i,id);
      }
      return id;
    };
    for(let k=0;k<keep.length;k+=3) for(let e=0;e<3;e++){
      const a=corner(keep[k+e]),b=corner(keep[k+(e+1)%3]);
      if(a===b) continue;
      const key=Math.min(a,b)*2**26+Math.max(a,b),same=edges.get(key);
      if(same) same.push(k); else edges.set(key,[k]);
    }
    for(const [key,of] of edges){
      if(of.length===2){
        const [i,j]=of,dot3=N[i]*N[j]+N[i+1]*N[j+1]+N[i+2]*N[j+2];
        if(dot3>sharp&&side(N[i+2])===side(N[j+2])) continue; // a flat or a round face goes on
      }
      const a=Math.floor(key/2**26)*3,b=key%2**26*3;
      edge([at[a],at[a+1],at[a+2]],[at[b],at[b+1],at[b+2]]);
    }
  });
  return {outline:joinLines(lines.outline),detail:joinLines([...lines.detail,...gapLines(lines.seam,WALL_LINES.gap)])};
}
// Two edges side by side in one plane, a few mm apart: the gap between two doors or drawers, given as the first of them. What
// touches has no gap, and an edge by itself is where one board lies against another.
function gapLines(list,most){
  const ways=new Map(),out=[];
  for(let [a,b,c,d] of joinLines(list)){
    const l=Math.hypot(c-a,d-b),x=(c-a)/l,y=(d-b)/l,key=Math.round(x*200)+','+Math.round(y*200);
    (ways.get(key)||ways.set(key,[]).get(key)).push({line:[a,b,c,d],off:a*y-b*x,from:a*x+b*y,to:c*x+d*y});
  }
  for(const row of ways.values()){
    row.sort((p,q)=>p.off-q.off);
    row.forEach((p,i)=>{
      for(let k=i+1;k<row.length&&row[k].off-p.off<=most;k++){
        const q=row[k];
        if(q.off-p.off>.7&&Math.min(p.to,q.to)-Math.max(p.from,q.from)>.8*Math.min(p.to-p.from,q.to-q.from)){out.push(p.line);break;}
      }
    });
  }
  return out;
}
// Lines in one direction that touch or lie over one another become one.
function joinLines(list){
  const rows=new Map();
  for(let [a,b,c,d] of list){
    if(a>c+.01||Math.abs(a-c)<=.01&&b>d) [a,b,c,d]=[c,d,a,b];
    const l=Math.hypot(c-a,d-b),x=(c-a)/l,y=(d-b)/l,off=a*y-b*x,key=Math.round(x*200)+','+Math.round(y*200)+','+Math.round(off);
    const row=rows.get(key)||rows.set(key,{x,y,off,spans:[]}).get(key);
    row.spans.push([a*x+b*y,c*x+d*y]);
  }
  const out=[];
  for(const {x,y,off,spans} of rows.values()){
    spans.sort((p,q)=>p[0]-q[0]);
    let now=null;
    const put=()=>now&&out.push([now[0]*x+off*y,now[0]*y-off*x,now[1]*x+off*y,now[1]*y-off*x].map(v=>Math.round(v*10)/10));
    for(const s of spans){
      if(now&&s[0]<=now[1]+1.5) now[1]=Math.max(now[1],s[1]);
      else{put();now=[...s];}
    }
    put();
  }
  return out;
}
