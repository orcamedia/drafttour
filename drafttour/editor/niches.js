// Niches: recesses in a straight wall. They are one of the tools of the layer Structure: see structure.js, which moves, copies and deletes them.
// The same rules as in drafttour/niches.py. The 3D view and the tour draw them with viewer/scene.js, and their lining is a finish like those on walls.
const NICHE=DATA.niches, nicheTurned=v=>v.face==='left'||v.face==='right';
const nicheSill=v=>v.sill??NICHE.usual.sill, nicheHead=v=>v.head??NICHE.usual.head, nicheLong=({at:[a,b,c,d],face})=>nicheTurned({face})?d-b:c-a, nicheDeep=({at:[a,b,c,d],face})=>nicheTurned({face})?c-a:d-b;
const nicheTop=v=>nicheHead(v)-(archOf(v,nicheLong(v))?.rise||0);                           // where its curve starts
const nicheShelves=v=>Array.isArray(v.shelves)?v.shelves.slice().sort((a,b)=>a-b):Array.from({length:v.shelves||0},(_,k)=>Math.round(nicheSill(v)+(nicheTop(v)-nicheSill(v))*(k+1)/((v.shelves||0)+1)));
// The strips of the wall around it: in front of its open side, behind it, and at both ends
function nicheSides({at:[a,b,c,d],face},t){
  const left=[a-t,b,a,d], top=[a,b-t,c,b], right=[c,b,c+t,d], low=[a,d,c,d+t];
  return {down:[low,top,left,right],up:[top,low,left,right],right:[right,left,top,low],left:[left,right,top,low]}[face];
}
const nicheWalls=()=>[...boxWalls(),...(plan.windows||[]).map(o=>flat(o)).filter(Boolean)];
const boxSize=([a,b,c,d])=>Math.max(0,c-a)*Math.max(0,d-b);
const bareShare=(box,walls)=>walls.reduce((left,w)=>left.flatMap(q=>cut(q,w)),[box]).reduce((n,q)=>n+boxSize(q),0)/boxSize(box);   // how much of a rectangle no wall covers
function nicheProblem(v,i=(plan.niches||[]).length,all){         // why it cannot be, or nothing. i: its place in the list. all: also look at those after it
  const sill=nicheSill(v), head=nicheHead(v), n=nicheShelves(v), top=nicheTop(v), left=NICHE.left;
  if(![...v.at,sill,head,...n,...(v.rise===undefined?[]:[v.rise])].every(k=>Number.isFinite(k)&&Math.abs(k)<=200000)) return 'Use numbers within 200000 mm';
  for(const [k,size,word] of [['long',nicheLong(v),'wide'],['deep',nicheDeep(v),'deep'],['high',head-sill,'high']]) if(size<NICHE.limits[k][0]||size>NICHE.limits[k][1]) return 'A niche is '+NICHE.limits[k].join(' to ')+' mm '+word;
  if(sill<0) return 'Its bottom cannot be below the floor';
  if(head>M.ceil-left) return 'Its top stays '+left+' mm below the ceiling at '+M.ceil+' mm';
  const arch=archOf(v,nicheLong(v)), span=nicheLong(v), low=arch?.shape==='pointed'?span/2:20, most=['shallow','corners'].includes(arch?.shape)?span/2:span;
  if(arch&&!(arch.rise>=low-.1&&arch.rise<=most+.1)) return 'The rise of this arch must be from '+Math.round(low)+' to '+Math.round(most)+' mm';
  if(arch&&top<sill) return 'The curve is higher than the niche. Give it less rise, or make the niche higher';
  if(n.length>NICHE.limits.shelves) return 'A niche has '+NICHE.limits.shelves+' shelves at most';
  if([sill,...n].some((z,k)=>[...n,top][k]-z<NICHE.apart)) return 'Its shelves need '+NICHE.apart+' mm between them, above its bottom and below '+(arch?'its curve':'its top');
  const walls=nicheWalls(), [front,back,...ends]=nicheSides(v,left);
  if(bareShare(v.at,walls)>.01) return 'A niche lies in a straight wall';
  if(bareShare(front,walls)<.99) return 'Its open side has to be on the face of the wall';
  if(bareShare(back,walls)>.01) return 'Leave '+left+' mm of wall behind it, or make the wall thicker';
  if(ends.some(e=>bareShare(e,walls)>.01)) return 'Leave '+left+' mm of wall at both of its ends';
  const [a,b,c,d]=v.at, around=[a-left+1,b-left+1,c+left-1,d+left-1];
  const taken=[...allDoors().map(o=>{const g=doorGeometry(o);return g.pose?null:[g.hole,0,o.height??M.doorH];}),...(plan.windows||[]).map(o=>{const at=flat(o);return at&&[at,...windowHeights(o)];}),...(plan.niches||[]).filter((_,k)=>all?k!==i:k<i).map(q=>[q.at,nicheSill(q),nicheHead(q)])].filter(Boolean);
  return taken.some(([box,z0,z1])=>z0<head+left&&z1>sill-left&&overlaps(around,box))?'A door, a window or another niche is in the way':'';
}
const nichesHere=()=>(plan.niches||[]).filter((v,i)=>!nicheProblem(v,i));                     // one whose wall has gone is left out
// What the 3D view and the tour draw. cap: the height at which the walls are cut
function nicheData(cap=Infinity){
  const list=nichesHere().filter(v=>nicheSill(v)<cap-50).map(v=>{
    const sill=nicheSill(v), head=nicheHead(v), whole=head<=cap, arch=archOf(v,nicheLong(v)), glass=v.shelf==='glass';
    return {at:v.at,face:v.face,v:nicheTurned(v),sill,head:whole?head:cap,shelves:nicheShelves(v).filter(z=>z<cap),thick:NICHE.thick[v.shelf||NICHE.usual.shelf],color:(v.shelf_color||NICHE.usual.shelf_color).toLowerCase(),
      ...(arch&&whole&&{arch}),...(glass&&{glass:1}),...(v.light&&whole&&{light:v.light}),...(v.lining&&{lined:wallFinishLook(v.lining,[]).color}),...(cap<Infinity&&{cap})};
  });
  return list.length?list:undefined;
}
// Its back and its two ends, as the runs of a finish
function nicheRuns(v,cap=Infinity){
  const [a,b,c,d]=v.at, n={up:[0,-1],down:[0,1],left:[-1,0],right:[1,0]}[v.face], sill=nicheSill(v);
  return [[n,nicheHead(v)],[[-n[1],n[0]],nicheTop(v)],[[n[1],-n[0]],nicheTop(v)]].map(([m,high])=>{
    const t=[m[1],-m[0]], on=m[0]>0?a:m[0]<0?c:m[1]>0?b:d, us=[[a,b],[c,d]].map(([x,y])=>t[0]*x+t[1]*y).sort((p,q)=>p-q), at=u=>m[0]?[on,t[1]*u]:[t[0]*u,on];
    return [...at(us[0]),...at(us[1]),sill,Math.min(high,cap)];
  }).filter(r=>r[5]-r[4]>1);
}
const nicheLinings=(cap=Infinity)=>nichesHere().filter(v=>v.lining&&nicheSill(v)<cap-50).map(v=>wallFinishLook(v.lining,nicheRuns(v,cap)));
// The face of a straight wall nearest to a point: where it is, which way it looks, and how thick the wall is there
function wallFaceAt(p){
  const walls=nicheWalls(), free=q=>!walls.some(([a,b,c,d])=>q[0]>a&&q[0]<c&&q[1]>b&&q[1]<d);
  let best=null;
  for(const [a,b,c,d] of walls) for(const [face,k,lo,hi,line,out] of [['up',0,a,c,b,-1],['down',0,a,c,d,1],['left',1,b,d,a,-1],['right',1,b,d,c,1]]){
    const along=Math.max(lo+1,Math.min(hi-1,p[k])), off=Math.hypot(p[k]-along,p[1-k]-line), spot=u=>k?[line+out*u,along]:[along,line+out*u];
    if(hi-lo<200||off>Math.max(400,snapRadius())||best&&best.off<=off||!free(spot(20))) continue;
    let thick=5;while(thick<1200&&!free(spot(-thick))) thick+=5;
    best={off,face,k,line,out,along:p[k],thick};
  }
  return best;
}
function nicheFor(p){
  const f=wallFaceAt(p);
  if(!f) return 'Tap the face of a straight wall';
  const deep=Math.min(120,Math.floor((f.thick-NICHE.left-5)/10)*10);
  if(deep<NICHE.limits.deep[0]) return 'This wall is '+f.thick+' mm thick, too thin for a niche';
  let why='';
  for(const wide of [600,400,250]){
    const far=f.line-f.out*deep, near=[Math.min(f.line,far),Math.max(f.line,far)], u=Math.round(f.along/10)*10, at=f.k?[near[0],u-wide/2,near[1],u+wide/2]:[u-wide/2,near[0],u+wide/2,near[1]];
    const v={at:at.map(tenth),face:f.face,...(M.ceil-NICHE.left<NICHE.usual.head&&{head:M.ceil-300})};
    why=nicheProblem(v);
    if(!why) return v;
  }
  return why;
}
// A niche goes along with the wall it lies in
const inThisWall=(wall,v)=>Array.isArray(wall)&&v.at[0]>=wall[0]-1&&v.at[1]>=wall[1]-1&&v.at[2]<=wall[2]+1&&v.at[3]<=wall[3]+1;
const ridingNiches=(wall,level)=>(level.niches||[]).flatMap((v,n)=>inThisWall(wall,v)?['niches-'+n]:[]);

// ---------- the panel
const nicheValues=v=>{const [a,b]=v.at;return {left:a,top:b,width:nicheLong(v),deep:nicheDeep(v),bottom:nicheSill(v),high:nicheHead(v),...(v.arch&&{rise:archOf(v,nicheLong(v)).rise})};};
const nicheTidy=v=>Object.fromEntries(Object.entries(v).filter(([k,n])=>n!==undefined&&n!==''&&n!==0&&!(NICHE.usual[k]===n)||k==='sill'&&n===0));
function nicheFrom(v,q){                                         // its back moves when its depth changes, and its open side stays
  const was=v.at, turned=nicheTurned(v), dx=q.left-was[0], dy=q.top-was[1];
  let [a,b,c,d]=[was[0]+dx,was[1]+dy,was[2]+dx,was[3]+dy];
  if(turned){d=b+q.width;if(v.face==='right')a=c-q.deep;else c=a+q.deep;}else{c=a+q.width;if(v.face==='down')b=d-q.deep;else d=b+q.deep;}
  return nicheTidy({...v,at:[a,b,c,d].map(tenth),sill:q.bottom,head:q.high,...(v.arch&&q.rise!==archOf(v,nicheLong(v)).rise&&{rise:q.rise})});
}
function nicheSlid(v,dx,dy){                                     // along its wall
  return {...v,at:slide(v.at,nicheTurned(v)?0:dx,nicheTurned(v)?dy:0)};
}
function nicheFields(v){
  const choice=(id,label,list,now)=>'<label>'+label+'<select id="'+id+'">'+Object.entries(list).map(([k,t])=>'<option value="'+k+'"'+(k===now?' selected':'')+'>'+t+'</option>').join('')+'</select></label>';
  const paint=(id,label,now)=>'<label>'+label+'<input id="'+id+'" type="color" value="'+escapeText(now)+'"></label>', l=v.lining, kind=l&&(l.kind||'paint'), n=nicheShelves(v).length;
  return choice('st-arch','Its top',{'':'Flat',...ARCHES},v.arch||'')+
    '<div class="serviceGrid"><label>Shelves<input id="st-shelves" type="number" min="0" max="'+NICHE.limits.shelves+'" step="1" value="'+n+'"></label>'+(n?choice('st-shelf','Made of',NICHE.shelf,v.shelf||NICHE.usual.shelf):'')+'</div>'+
    (n||l?paint('st-shelf_color',n?'Colour of the shelves':'Colour of its bottom',v.shelf_color||NICHE.usual.shelf_color):'')+
    choice('st-light','Light',{'':'No light',...NICHE.lit},v.light||'')+
    choice('st-lining','Lining',{'':'As the wall',...Object.fromEntries(Object.entries(WALL_FINISH.kinds).map(([k,q])=>[k,q[0]]))},kind||'')+
    (l?'<div class="serviceGrid">'+paint('st-liningColor','Colour',l.color||wallFinishKind(l)[1])+(DATA.tilings[kind]?paint('st-liningSecond','Second colour',l.second||DATA.tilings[kind].second):'')+'</div>':'');
}
function wireNiche(change){                                      // change(value, what was done)
  const now=()=>current().value, set=more=>{change(nicheTidy({...now(),...more}),'Niche '+(current().i+1)+' updated');if(structWrong) fields();};
  $('st-arch').onchange=()=>set({arch:$('st-arch').value,rise:undefined});
  $('st-shelves').onchange=()=>set({shelves:Math.round($('st-shelves').valueAsNumber)||undefined});
  for(const k of ['shelf','shelf_color','light']) if($('st-'+k)) $('st-'+k).onchange=()=>set({[k]:$('st-'+k).value});
  $('st-lining').onchange=()=>set({lining:$('st-lining').value?{kind:$('st-lining').value}:undefined});
  if($('st-liningColor')) $('st-liningColor').onchange=()=>set({lining:{...now().lining,color:$('st-liningColor').value}});
  if($('st-liningSecond')) $('st-liningSecond').onchange=()=>set({lining:{...now().lining,second:$('st-liningSecond').value}});
}
function nicheNote(v,i){
  const why=nicheProblem(v,i);
  return (why?'<b>'+why+', so it is left out.</b> ':'')+'Drag it along its wall. Its depth goes into the wall from the open side. Things to stand in it are furniture with a height above the floor.';
}
function nicheInk(){                                             // on every layer: dashed in the wall
  if(!plan.niches?.length||isHidden('walls')) return '';
  return '<g pointer-events="none">'+plan.niches.map(({at:[a,b,c,d]})=>`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}" fill="#fff" fill-opacity=".85" stroke="#4f4a45" stroke-width="10" stroke-dasharray="50 30"/>`).join('')+'</g>';
}
