// Drawing straight on the plan: choose Wall, Partition, Door or Window and tap the plan. The tool stays in the hand
// until Escape, so one door follows another. Sizes come from the field beside the tools.
let directTool=null; // {kind, points, hover, floor}
const DIRECT={
  wall:{name:'Wall',label:'Thickness (mm)',size:150,min:20,max:2000},
  partition:{name:'Partition',label:'Thickness (mm)',size:0},
  door:{name:'Door',label:'Width (mm)',size:900,min:500,max:6000},
  window:{name:'Window',label:'Width (mm)',size:1200,min:300,max:12000},
  opening:{name:'Opening',label:'Width (mm)',size:1200,min:300,max:12000}, // a hole in the wall with a sill: a window without glass
};
const directSizes=Object.fromEntries(Object.entries(DIRECT).map(([k,v])=>[k,v.size]));
const directSize=()=>directTool.kind==='partition'?+$('directScreen').value:directSizes[directTool.kind];
// The line down the middle of each wall, where another wall joins it.
const wallAxes=w=>w.path?pieces(w):[vertical(w)?[[middle(w)[0],w[1]],[middle(w)[0],w[3]]]:[[w[0],middle(w)[1]],[w[2],middle(w)[1]]]];
const wallThick=w=>w.path?w.thickness||100:Math.min(w[2]-w[0],w[3]-w[1]);
// Where a tap puts a corner: on the grid, straight up or across from the last corner unless that is switched off, and
// onto the middle line of a wall nearby, so that walls join. Alt leaves the walls out of it.
function directPoint(e){
  const {x,y}=point(e), raw=[x,y], step=+$('snap').value||1, {points,kind}=directTool, last=points.at(-1);
  let at=raw.map(v=>Math.round(v/step)*step), hit='';
  const lock=!!last&&kind==='wall'&&($('directStraight').checked||e.shiftKey), k=last&&Math.abs(at[0]-last[0])>Math.abs(at[1]-last[1])?1:0;
  if(lock) at[k]=last[k];
  if(!$('magnet').checked||e.altKey) return {at,hit};
  let best=snapRadius();
  const first=points[0];
  if(kind==='wall'&&points.length>2&&gapTo(raw,first)<=best&&(!lock||Math.abs(first[k]-last[k])<.5)) return {at:first.slice(),hit:'Closes the walls'};
  for(const w of plan.walls) for(const [a,b] of wallAxes(w)){
    if(lock){ // where the straight line from the last corner meets the middle of this wall
      const da=a[k]-last[k], db=b[k]-last[k];
      if(da===db||da*db>0) continue;
      const t=da/(da-db), meet=a.map((v,j)=>tenth(v+(b[j]-v)*t));
      meet[k]=last[k];
      const far=Math.abs(meet[1-k]-raw[1-k]);
      if(far<=best&&Math.abs(raw[k]-last[k])<=snapRadius()*4){best=far;at=meet;hit='Joins a wall';}
    }else{
      const {l,along}=beside(raw,a,b), t=Math.max(0,Math.min(1,along/l)), near=a.map((v,j)=>tenth(v+(b[j]-v)*t)), far=gapTo(raw,near);
      if(far<=best){best=far;at=near;hit='Joins a wall';}
    }
  }
  return {at,hit};
}
// The walls of a line of corners. A wall straight up or across is a box, as the other walls of a plan: where the line
// turns, and where it starts or ends on the end of a wall that is there, the box runs on to fill the corner. Walls at
// an angle that follow each other are one wall with a bend.
function chainWalls(points,t){
  draftWalls(points,t,M.ceil); // refuses what is too short, outside the building or along another wall
  const n=points.length-1, closed=n>2&&gapTo(points[0],points[n])<1, out=[];
  const level=i=>points[i][0]===points[i+1][0]||points[i][1]===points[i+1][1];
  const turns=(i,j)=>{const [a,b,c,d]=[points[i],points[i+1],points[j],points[j+1]];return Math.abs((b[0]-a[0])*(d[1]-c[1])-(b[1]-a[1])*(d[0]-c[0]))>1e-6;};
  const onEnd=p=>Math.max(0,...plan.walls.filter(w=>wallAxes(w).some(ends=>ends.some(q=>gapTo(p,q)<1))).map(wallThick))/2;
  let run=null;
  for(let i=0;i<n;i++){
    const [a,b]=[points[i],points[i+1]];
    if(!level(i)){
      (run??=[a]).push(b);
      if(i===n-1||level(i+1)){out.push({path:run,thickness:t});run=null;}
      continue;
    }
    const before=i?i-1:closed?n-1:-1, after=i<n-1?i+1:closed?0:-1;
    const more=[before<0?onEnd(a):turns(before,i)?t/2:0,after<0?onEnd(b):turns(i,after)?t/2:0];
    const k=a[1]===b[1]?0:1, up=a[k]<=b[k], from=Math.min(a[k],b[k])-more[up?0:1], to=Math.max(a[k],b[k])+more[up?1:0], c=a[1-k];
    out.push((k?[c-t/2,from,c+t/2,to]:[from,c-t/2,to,c+t/2]).map(tenth));
  }
  return out;
}
const inWall=kind=>['door','window','opening'].includes(kind), directList=kind=>kind==='opening'?'windows':kind+'s';
// A door or window under the pointer, fitted into the nearest wall as a door is when it is dragged near one. A door
// opens to the side of the wall the pointer is on.
function directFit(kind,[x,y],size){
  const box=[x-size/2,y-75,x+size/2,y+75], taken=[...(plan.doors||[]),...(plan.windows||[])];
  const fit=fitDoor({at:box,swing:'down',hinge:'left'},box,kind==='door'?doorWalls(plan):plan.walls,taken,Math.max(snapRadius(),250));
  if(!fit) return null;
  const {door,guides}=fit;
  if(kind!=='door') return {obj:{...(door.line?{line:door.line}:{at:door.at}),...(kind==='opening'?{sill:900,glass:'none'}:{})},guides};
  if(door.at){
    const [u,v]=middle(door.at);
    door.swing=['left','right'].includes(door.swing)?(x<u?'left':'right'):(y<v?'up':'down');
  }
  return {obj:door,guides};
}
function directUI(){
  const kind=directTool?.kind;
  drawing.classList.toggle('directing',!!kind);
  $('stage').classList.toggle('directing',!!kind);
  for(const k in DIRECT){
    $('direct-'+k).classList.toggle('active',kind===k);
    $('direct-'+k).setAttribute('aria-pressed',String(kind===k));
  }
  $('directOptions').hidden=!kind;
  if(!kind) return;
  const {label,min,max}=DIRECT[kind];
  $('directSizeLabel').hidden=kind==='partition';
  $('directScreenLabel').hidden=kind!=='partition';
  $('directStraightLabel').hidden=kind!=='wall';
  $('directSizeText').textContent=label;
  Object.assign($('directSize'),{min,max,value:directSizes[kind]});
}
function startDirect(kind){
  if(drag) return;
  if(directTool?.kind===kind) return stopDirect(); // the same tool again puts it down
  if(ruler) stopRuler();
  if(floorsOpen) showLevels(false);
  if(libraryOpen) showFurniture(false);
  if(placing) togglePlacement(false);
  if(layer!=='objects'||!canvas.hidden&&!walking&&!modelView()) chooseLayer('objects'); // the 3D model can be drawn in as well
  const hold=holdOf(directList(kind));
  lockedKinds[hold]=hiddenKinds[hold]=false; // what is drawn has to show
  directTool={kind,points:[],hover:null,floor};
  selected='';picked=[];tracing=false;firstPoint=null;
  directUI();refresh();
  $('stage').focus({preventScroll:true});
}
function stopDirect(){
  if(!directTool) return;
  directTool=null;directUI();
  $('hint').textContent=layerHint();
  draw();
}
function directPaint(){
  const inModel=modelView(), ink=$(inModel?'modelDirect':'directInk');
  if(!ink||!directTool) return;
  const {kind,points,hover}=directTool, px=planPixel(), size=directSize(), line=kind==='wall'||kind==='partition';
  if(inModel) $('modelDirectTop').innerHTML='';
  let svg='', hint=kind==='wall'?(points.length?'Tap the next corner · Enter, or a second tap on the last corner, ends the wall':'Tap where the wall starts'):
    kind==='partition'?(points.length?'Tap where the partition ends':'Tap where the partition starts'):'Point at a wall and tap to put the '+kind+' in it';
  if(line){
    const path=hover?[...points,hover.at]:points;
    if(path.length>1) svg+='<polyline points="'+path.join(' ')+'" fill="none" stroke="#8a5236" stroke-opacity=".28" stroke-width="'+(size||60)+'" stroke-linecap="'+(kind==='wall'?'square':'butt')+'"/>'+
      '<polyline points="'+path.join(' ')+'" fill="none" stroke="#8a5236" stroke-width="'+2*px+'"/>';
    for(const [x,y] of points) svg+='<circle cx="'+x+'" cy="'+y+'" r="'+5*px+'" fill="white" stroke="#8a5236" stroke-width="'+2*px+'"/>';
    if(hover){
      const [x,y]=hover.at, last=points.at(-1);
      svg+='<path stroke="#ae4800" stroke-width="'+2*px+'" d="M'+(x-10*px)+' '+y+'h'+20*px+'M'+x+' '+(y-10*px)+'v'+20*px+'"/>';
      if(last&&gapTo(last,hover.at)>=1){
        const [u,v]=middle([...last,...hover.at]), long=tenth(gapTo(last,hover.at));
        svg+='<text x="'+u+'" y="'+(v-10*px)+'"'+(inModel&&Math.cos(angle)<0?' transform="rotate(180 '+u+' '+(v-14*px)+')"':'')+' text-anchor="middle" font-family="Menlo,monospace" font-size="'+13*px+'" fill="#6f4a37" stroke="white" stroke-width="'+4*px+'" paint-order="stroke">'+showLength(long)+'</text>';
        hint=long+' mm · '+hint;
      }
      if(hover.hit) hint=hover.hit+' · '+hint;
    }
  }else if(hover?.fit){
    const {obj,guides}=hover.fit;
    const shape=obj.at?'<rect x="'+obj.at[0]+'" y="'+obj.at[1]+'" width="'+(obj.at[2]-obj.at[0])+'" height="'+(obj.at[3]-obj.at[1])+'" fill="#ffb04799" stroke="#ae4800" stroke-width="'+2*px+'"/>':
      '<line x1="'+obj.line[0]+'" y1="'+obj.line[1]+'" x2="'+obj.line[2]+'" y2="'+obj.line[3]+'" stroke="#ae4800" stroke-opacity=".7" stroke-width="120"/>';
    svg+=snapGuides(guides)+shape;
    if(inModel) $('modelDirectTop').innerHTML=shape;       // on the wall as well as under it
    hint='Tap to put the '+kind+' here'+(kind==='door'&&obj.at?' · It opens to the side the pointer is on':'');
  }
  ink.innerHTML=svg;
  $('hint').textContent=directTool.said||hint;
}
function directHover(e){
  const {kind}=directTool, found=directPoint(e);
  directTool.said='';
  directTool.hover=inWall(kind)?{at:found.at,fit:directFit(kind,[point(e).x,point(e).y],directSize())}:found;
  directPaint();
}
function directSay(text){directTool.said=text;directPaint();}
// The walls drawn so far become walls of the plan, in one step for Undo.
function finishWalls(){
  const {points}=directTool;
  if(points.length<2){directTool.points=[];directTool.hover=null;return directPaint();}
  try{
    const walls=chainWalls(points,directSize());
    directTool.points=[];directTool.hover=null;
    edit(()=>{plan.walls.push(...walls);selected='walls-'+(plan.walls.length-1);});
    directSay(walls.length===1?'Wall added · Tap to start another, or Escape to finish':walls.length+' walls added · Tap to start more, or Escape to finish');
  }catch(e){directSay(e.message+' · Backspace takes the last corner back');}
}
function directPick(e){
  const {kind,points}=directTool, size=directSize();
  directTool.said='';
  $('stage').focus({preventScroll:true});
  if(inWall(kind)){
    const p=point(e), fit=directFit(kind,[p.x,p.y],size), key=directList(kind);
    if(!fit) return directSay('No wall here that the '+kind+' fits in · Point at a wall'+(kind==='door'?' or partition':''));
    edit(()=>{const list=plan[key]??=[];selected=key+'-'+list.length;list.push(fit.obj);});
    return directSay(DIRECT[kind].name+' added · Tap for another, or Escape to finish');
  }
  const {at}=directPoint(e), last=points.at(-1);
  if(kind==='partition'){
    if(!last){points.push(at);return directPaint();}
    try{
      const made=drawnPartition(last,at,size,0);
      directTool.points=[];directTool.hover=null;
      edit(()=>{const list=plan.partitions??=[];selected='partitions-'+list.length;list.push(made);});
      directSay('Partition added · Tap to start another, or Escape to finish');
    }catch(error){directSay(error.message);}
    return;
  }
  if(last&&gapTo(at,last)<1) return finishWalls(); // a second tap on the last corner
  if(last) try{draftWalls([last,at],size,M.ceil);}catch(error){return directSay(error.message);}
  if(points.length>=128) return directSay('End this wall before adding more corners');
  points.push(at);
  directTool.hover=null;
  if(points.length>3&&gapTo(at,points[0])<1) return finishWalls(); // back at the start: the walls close
  directPaint();
}
// Keys while a tool is in the hand. True when the key was used.
function directKey(e){
  const typing=['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName), chain=directTool.kind==='wall'&&directTool.points.length;
  if(e.key==='Escape'){
    if(chain>1) finishWalls();
    else if(directTool.points.length){directTool.points=[];directTool.hover=null;directPaint();}
    else stopDirect();
    return true;
  }
  if(typing) return false;
  if(e.key==='Enter'&&chain){e.preventDefault();finishWalls();return true;}
  if((e.key==='Backspace'||(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z')&&directTool.points.length){
    e.preventDefault();directTool.points.pop();directTool.said='';directPaint();return true;
  }
  return false;
}
function setupDirect(){
  for(const k in DIRECT) $('direct-'+k).onclick=()=>startDirect(k);
  $('directDone').onclick=()=>{if(directTool?.kind==='wall'&&directTool.points.length>1) finishWalls();stopDirect();};
  $('directSize').onchange=()=>{
    const {min,max}=DIRECT[directTool.kind], value=$('directSize').valueAsNumber;
    if(value>=min&&value<=max) directSizes[directTool.kind]=value;
    else{$('directSize').value=directSizes[directTool.kind];directSay('Use a size from '+min+' to '+max+' mm');}
    directPaint();
  };
  $('directScreen').onchange=()=>directPaint();
  directUI();
}
