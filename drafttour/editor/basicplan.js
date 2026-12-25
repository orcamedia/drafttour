// Furniture without a model as the drawings show it, the same as desk, bench, sofa, table, bed and bar in symbols.py. Drawn again for
// every size and setting, so that a chair stays a chair when its table grows. x to the right, y up, the front at -y. Nothing for other types.
const BASIC_PLAN=(()=>{
  const bend=Math.tan(Math.PI/8),every=(n,f)=>Array.from({length:n},(_,i)=>f(i));
  const poly=(points,shut=true)=>({points:points.map(([x,y,b=0])=>[x,y,b]),shut});
  const line=(a,b,c,d)=>poly([[a,b],[c,d]],false),rect=(a,b,c,d)=>poly([[a,b],[c,b],[c,d],[a,d]]);
  const rounded=(a,b,c,d,r)=>poly([[a+r,b],[c-r,b,bend],[c,b+r],[c,d-r,bend],[c-r,d],[a+r,d,bend],[a,d-r],[a,b+r,bend]]);
  const box=(w,l)=>rect(-w/2,-l/2,w/2,l/2);
  const chair=(x,y,s=1)=>{
    const k=.35*s,Y=v=>y-s*v;
    return [poly([[x-220,Y(0)],[x-220,Y(380),k],[x+220,Y(380)],[x+220,Y(0)]],false),poly([[x-235,Y(330)],[x-235,Y(400),k],[x+235,Y(400)],[x+235,Y(330)]],false),
      ...[-290,230].map(a=>rounded(x+a,Math.min(Y(350),Y(60)),x+a+60,Math.max(Y(350),Y(60)),25))];
  };
  const turned=(q,k)=>({...q,points:q.points.map(([x,y,b])=>[-k*y,k*x,b])});
  const computer=[[[-225,-50],[-45,-50],[-45,-220],[-165,-220],[-225,-270]],[[15,-230],[135,-110],[385,-380],[265,-500]],[[95,-240],[150,-190],[310,-370],[255,-420]],[[175,-90],[235,-35],[500,-310],[440,-365]]];
  return {
    desk(w,l,o){
      const t=l/2,k={left:-1,right:1}[o.drawers]||0,[a,b]=[k*w/2,k*(w/2-300)].sort((p,q)=>p-q);
      return [rounded(-w/2,-t,w/2,t,70),[...(l>=550&&w>=1050&&!k?computer.map(p=>poly(p.map(([x,y])=>[x,y+t]))):[]),
        ...(k?[rect(a,-t,b,t),...[1,2].map(n=>line(a,t-2*t*n/3,b,t-2*t*n/3))]:[]),...(o.chairs==='none'?[]:chair(-5-150*k,-t))]];
    },
    bench(w,l,o){const n=o.seats||usualSeats('bench',w);return [box(w,l),[line(-w/2,0,w/2,0),...every(n-1,i=>line(-w/2+w*(i+1)/n,-l/2,-w/2+w*(i+1)/n,l/2))]];},
    sofa(w,l,o){
      const a=172,b=175,n=o.seats||Math.max(1,Math.round((w-344)/560));
      return [rounded(-w/2,-l/2,w/2,l/2,90),[line(-w/2+a,-l/2,-w/2+a,l/2),line(w/2-a,-l/2,w/2-a,l/2),line(-w/2+a,l/2-b,w/2-a,l/2-b),
        ...every(n-1,i=>-w/2+a+(w-2*a)*(i+1)/n).map(x=>line(x,-l/2,x,l/2-b))]];
    },
    table(w,l,o){
      const n=o.seats??usualSeats('table',w);
      return [box(w,l),[...every(n,i=>-w/2+w*(i+.5)/n).flatMap(x=>[...chair(x,-l/2),...chair(x,l/2,-1)]),...(o.ends?[-1,1].flatMap(k=>chair(0,-w/2).map(q=>turned(q,k))):[])]];
    },
    bed(w,l,o){
      const t=l/2,n=o.pillows??(w>1200?2:1),p=Math.min(n?(w-100*(n+1))/n:0,o.pillows===undefined?Infinity:750);
      return [box(w,l),[line(-w/2,t-600,w/2,t-600),...every(n,i=>(i-n/2)*(p+100)+50).map(x=>rounded(x,t-480,x+p,t-100,60))]];
    },
    bar(w,l,o){const n=o.seats??usualSeats('bar',w);return [box(w,l),every(n,i=>({circle:[-w/2+w*(i+.5)/n,-l/2-260,165]}))];},
  };
})();
// How many seats a piece this wide gets by itself, as usual_seats in basics.py
const usualSeats=(type,w)=>Math.max(1,Math.round(type==='sofa'?(w-400)/560:w/{table:850,bench:1200,bar:480}[type]));
function basicPlan(item,w,l){
  if(item.model||item.parametric||!Object.hasOwn(BASIC_PLAN,item.type)) return null;
  const at=(x,y)=>tenth(x)+' '+tenth(-y);
  const svg=list=>list.map(({points,shut,circle})=>{
    if(circle){const [x,y,r]=circle;return `M${at(x-r,y)}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0`;}
    return 'M'+at(...points[0])+[...points.slice(1),...(shut?[points[0]]:[])].map((q,i)=>{
      const p=points[i],b=p[2];
      if(!b) return 'L'+at(...q);
      const r=tenth(Math.hypot(q[0]-p[0],q[1]-p[1])*(1+b*b)/(4*Math.abs(b)));
      return `A${r} ${r} 0 ${+(Math.abs(b)>1)} ${+(b<0)} ${at(...q)}`;
    }).join('');
  }).join('');
  const [outline,detail]=BASIC_PLAN[item.type](w,l,item);
  return {svg:svg([outline]),detail:svg(detail)};
}
