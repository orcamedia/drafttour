(async()=>{
  // Every sample plan, turned around both ways. Doing it twice gives the plan back, one undo too, and test_mirror.py builds what comes out.
  // The 3D of the mirrored plan is the mirror image of the 3D: compared in cells of 40 mm, which may be one cell off.
  const first=structuredClone(all), opened=yaml(), out={plan:first,mirrored:[],twice:[],models:[],off:[],rails:[],sofas:[]};
  for(const model of ['corner_sofa','cove_sectional']) for(const flipped of [false,true]) for(const [w,l] of [[2702,1589.9],[1800,1400],[3010.5,1000]])
    out.sofas.push([model,flipped,w,l,cornerSofa({type:'sofa',model,flipped},w,l)]);
  const cells=(geos,k,sum)=>{
    const set=new Set();
    for(const g of geos){
      const p=g.attributes.position.array, q=g.index?.array||Array.from({length:p.length/3},(_,i)=>i);
      for(let i=0;i<q.length;i+=3){
        const [a,b,c]=[0,1,2].map(n=>[0,1,2].map(j=>p[q[i+n]*3+j]-(j===k*2?sum/2000:0))), far=(u,v)=>Math.hypot(u[0]-v[0],u[1]-v[1],u[2]-v[2]);
        const n=Math.min(60,Math.ceil(Math.max(far(a,b),far(b,c),far(c,a))/.05));
        for(let s=0;s<=n;s++) for(let t=0;t<=n-s;t++) set.add([0,1,2].map(j=>Math.floor((a[j]+(b[j]-a[j])*s/n+(c[j]-a[j])*t/n)/.04)).join());
      }
    }
    return set;
  };
  const turned=(set,k)=>new Set([...set].map(c=>c.split(',').map((v,j)=>j===k*2?-1-v:+v).join()));
  const near=(set,cell)=>{const [x,y,z]=cell.split(',').map(Number);for(let a=-1;a<2;a++)for(let b=-1;b<2;b++)for(let c=-1;c<2;c++)if(set.has([x+a,y+b,z+c].join()))return true;return false;};
  const apart=(a,b)=>Math.max(...[[a,b],[b,a]].map(([p,q])=>p.size?[...p].filter(c=>!near(q,c)).length/p.size:0));
  const world=()=>tourData().floors.map(f=>{
    const s=buildScene(THREE,{...f,items:[]});
    return {building:s.parts.map(p=>p.geo),items:f.items.filter(i=>i.model||i.units||i.parametric||i.type==='shower').map(i=>({name:i.type+' '+(i.model||''),
      geos:[...buildThings(THREE,{...f,items:[i]},library).map(t=>t.geo.clone().applyMatrix4(t.matrix)),...(i.model||i.units?[]:buildScene(THREE,{...EMPTY(f),items:ownItems([i],[],f.doorH,f.palette)}).parts.map(p=>p.geo))]}))};
  });
  const EMPTY=f=>({...f,doors:[],windows:[],columns:[],hoods:[],stairs:[],lifts:[],fittings:[],walls:[],bands:[],rooms:[],partitions:[]});
  const was=world();
  for(const k of [0,1]){
    const [lo,hi]=[Math.min,Math.max].map(f=>f(...(all.floors||[all]).flatMap(l=>l.outline.map(p=>p[k])))), sum=lo+hi;
    await mirrorFloor(k,true);
    assert.ok($('noticeText').textContent.includes('mirrored'),$('noticeText').textContent);
    out.mirrored.push(structuredClone(all));out.models.push(structuredClone(models));
    out.rails.push(tourData().floors.map(f=>[f.stairs.map(s=>s.rails),f.voids.map(v=>v.rails)]));
    const now=world();
    was.forEach((f,n)=>{
      out.off.push([k,n,'building',apart(turned(cells(f.building,k,sum),k),cells(now[n].building,k,sum))]);
      f.items.forEach((i,j)=>out.off.push([k,n,i.name,apart(turned(cells(i.geos,k,sum),k),cells(now[n].items[j].geos,k,sum))]));
    });
    await mirrorFloor(k,true);
    out.twice.push(structuredClone(all));
    for(let i=0;i<2;i++) $('undo').click();
    assert.equal(yaml(),opened);
  }
  return JSON.stringify(out);
})()
