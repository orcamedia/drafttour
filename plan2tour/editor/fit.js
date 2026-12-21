// Walls fitted to the sizes written on the drawing. A picture measured at one scale is still a pixel or two off
// here and there, so a building 14850 long comes out 14875. Each size whose line was found says how far apart its
// two ends are: the ends are taken to the wall or glass faces they lie on, and the faces along each direction are
// moved, as little as they can be, until the sizes come out as written. Between them everything is stretched
// evenly, and faces a few mm from a fitted one are lined up with it. A size that does not end on two faces, such
// as one across a desk, whose line is far from its number, or that does not agree with the others, is left out.
function fitAxis(lines,faces,reach,same){
  const snap=v=>{let best=null,gap=reach;for(const f of faces) if(Math.abs(f-v)<=gap){gap=Math.abs(f-v);best=f;}return best;};
  let rows=lines.map(l=>({...l,a:snap(l.a),b:snap(l.b)})).filter(l=>l.a!==null&&l.b!==null&&l.b-l.a>0&&Math.abs(l.b-l.a-l.value)<=Math.max(reach,l.value*.005));
  while(rows.length){
    const knots=[...new Set(rows.flatMap(l=>[l.a,l.b]))].sort((p,q)=>p-q), n=knots.length, at=v=>knots.indexOf(v);
    // Least squares: the sizes count most, then keeping each gap between faces as it was, then where the first one is.
    const A=[...Array(n)].map(()=>Array(n).fill(0)), r=Array(n).fill(0);
    const add=(i,j,want,weight)=>{ // weight × (x[j] - x[i] - want)²; i < 0 ties x[j] to want
      if(i>=0){A[i][i]+=weight;A[i][j]-=weight;A[j][i]-=weight;r[i]-=weight*want;}
      A[j][j]+=weight;r[j]+=weight*want;
    };
    for(const l of rows) add(at(l.a),at(l.b),l.value,1e4);
    for(let i=1;i<n;i++) add(i-1,i,knots[i]-knots[i-1],1);
    add(-1,0,knots[0],1e-3);
    for(let c=0;c<n;c++){ // Gaussian elimination; the matrix is small and well behaved
      const p=A.slice(c).reduce((m,row,i)=>Math.abs(row[c])>Math.abs(A[m][c])?i+c:m,c);
      [A[c],A[p]]=[A[p],A[c]];[r[c],r[p]]=[r[p],r[c]];
      for(let i=c+1;i<n;i++){const f=A[i][c]/A[c][c];for(let j=c;j<n;j++) A[i][j]-=f*A[c][j];r[i]-=f*r[c];}
    }
    const x=Array(n);
    for(let i=n-1;i>=0;i--){let s=r[i];for(let j=i+1;j<n;j++) s-=A[i][j]*x[j];x[i]=s/A[i][i];}
    const miss=rows.map(l=>Math.abs(x[at(l.b)]-x[at(l.a)]-l.value)), worst=miss.indexOf(Math.max(...miss));
    if(miss[worst]>2){rows=rows.filter((_,i)=>i!==worst);continue;} // it disagrees with the others
    const move=v=>{
      const by=knots.findIndex(t=>Math.abs(t-v)<=same);
      if(by>=0) return x[by];
      if(v<=knots[0]) return v+x[0]-knots[0];
      if(v>=knots[n-1]) return v+x[n-1]-knots[n-1];
      let i=1;while(knots[i]<v) i++;
      const t=(v-knots[i-1])/(knots[i]-knots[i-1]);
      return x[i-1]+t*(x[i]-x[i-1]);
    };
    return {move,rows};
  }
  return {move:v=>v,rows:[]};
}
// The geometry found on a picture, fitted to the sizes paired with their lines. k is mm per pixel.
function fitSizes(found,lines,k){
  const boxes=found.walls.filter(Array.isArray), reach=Math.max(3*k,20), same=Math.max(k,10);
  const glass=i=>(found.partitions||[]).filter(({line})=>line[i]===line[i+2]).map(({line})=>line[i]);
  const axis=i=>fitAxis(lines.filter(l=>l.a[1-i]===l.b[1-i]).map(l=>({value:l.value,a:Math.min(l.a[i],l.b[i])*k,b:Math.max(l.a[i],l.b[i])*k})),
    [...new Set([...boxes.flatMap(w=>[w[i],w[i+2]]),...glass(i)])],reach,same);
  const X=axis(0), Y=axis(1), fitted=X.rows.length+Y.rows.length;
  if(!fitted) return {found,fitted,move:p=>p};
  const point=([x,y])=>[Math.round(X.move(x)),Math.round(Y.move(y))];
  const ends=([a,b,c,d])=>[...point([a,b]),...point([c,d])];
  const box=q=>{ // lined up at both sides, a thin piece would vanish: it keeps its size from the side that moved
    const [a,b,c,d]=ends(q);
    return [a,b,c>a?c:a+Math.round(q[2]-q[0]),d>b?d:b+Math.round(q[3]-q[1])];
  };
  const each=o=>({...o,...(o.at?{at:box(o.at)}:{}),...(o.line?{line:ends(o.line)}:{}),...(o.path?{path:o.path.map(point)}:{})});
  return {
    found:{...found,walls:found.walls.map(w=>Array.isArray(w)?box(w):each(w)),...Object.fromEntries(['doors','windows','partitions','stairs'].map(key=>[key,(found[key]||[]).map(each)]))},
    fitted,move:([x,y])=>[X.move(x),Y.move(y)]
  };
}
