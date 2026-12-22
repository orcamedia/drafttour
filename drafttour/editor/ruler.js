// Temporary measurements live outside the plan. Only a placed dimension
// enters the undo stack, using the same millimetre coordinates as the CAD sheet.
let ruler=null;
const rulerTools={tape:'Tape',area:'Area',across:'Horizontal',down:'Vertical',between:'Aligned',note:'Text note',arrow:'Note with arrow'};
function rulerLength(mm){
  if($('rulerUnits').value==='m')return +(mm/1000).toFixed(4)+' m';
  if($('rulerUnits').value==='ft'){
    const inches=Math.round(Math.abs(mm)/25.4*10);
    return (mm<0?'−':'')+Math.floor(inches/120)+'′ '+inches%120/10+'″';
  }
  return tenth(mm)+' mm';
}
function rulerTargets(){
  const vertices=[],edges=[];
  function add(points,closed=true){
    vertices.push(...points);
    points.forEach((p,i)=>{
      if(i||closed)edges.push([points.at(i-1),p]);
    });
  }
  add(plan.outline);
  for(const w of plan.walls){
    if(!w.path)add(posedBox([0,0,0],w));
    else{
      add(w.path,false);
      for(const [p,q] of pieces(w)){
        const half=(w.thickness||100)/2;
        add(posedBox([...p,heading(p,q)],[0,-half,gapTo(p,q),half]));
      }
    }
  }
  for(const room of plan.rooms)for(const ring of roomRings(room))add(ring);
  for(const key of ['doors','windows','partitions','items'])for(const o of plan[key]||[]){
    if(o.line)add([o.line.slice(0,2),o.line.slice(2)],false);
    else if(o.at?.length===4)add(posedBox([0,0,0],o.at));
  }
  for(const dim of plan.dimensions||[]){
    if(dim.between)vertices.push(...between(dim).ends);
    else for(const a of dim[dimAxis(dim)])vertices.push(dim.down?[dim.line,a]:[a,dim.line]);
  }
  return {vertices,edges};
}
function rulerPoint(e,tool=ruler){
  const {points,kind,vertices,edges}=tool;
  const {x,y}=point(e),raw=[x,y],step=+$('snap').value||1;
  let at=raw.map(v=>Math.round(v/step)*step),hit='';
  const placing=points.length===2&&kind!=='area'&&kind!=='tape'||kind==='note'||kind==='arrow'&&points.length===1; // a line or a text is put down freely
  if(!placing&&$('rulerSnap').checked&&!e.altKey){
    let best=snapRadius();
    for(const p of vertices){
      const distance=gapTo(raw,p);
      if(distance<=best){best=distance;at=p.slice();hit='Corner';}
    }
    if(!hit)for(const [p,q] of edges){
      const {along,l,off}=beside(raw,p,q);
      if(off>best||along<0||along>l)continue;
      best=off;at=p.map((v,k)=>tenth(v+(q[k]-v)*along/l));hit='Edge';
    }
  }
  if(!placing&&points.length&&e.shiftKey){
    const p=points.at(-1),k=Math.abs(at[0]-p[0])>Math.abs(at[1]-p[1])?1:0;
    at[k]=p[k];hit='Orthogonal';
  }
  return {at,hit};
}
function rulerDimension(kind,p,q,line){
  if(kind==='between'){
    const mm=Math.round(gapTo(p,q));
    if(!mm)return null;
    const dim={between:[...p,...q],mm};
    const {out}=between(dim);
    dim.offset=tenth(dot(out,line.map((v,k)=>v-p[k])));
    return dim;
  }
  const k=kind==='down'?1:0,pair=[p[k],q[k]],mm=lengthOf(pair);
  return mm?{[kind]:pair,line:line[1-k],from:[p[1-k],q[1-k]],mm}:null;
}
function rulerUI(){
  const kind=ruler?.kind,n=ruler?.points.length||0;
  drawing.classList.toggle('ruling',!!ruler);
  for(const k in rulerTools){
    const button=$('ruler-'+k);
    button.classList.toggle('active',kind===k);
    button.setAttribute('aria-pressed',String(kind===k));
  }
  $('rulerActions').hidden=!ruler;
  $('rulerBack').disabled=!n;
  $('rulerKeep').hidden=kind!=='tape'||n!==2;
  $('rulerFinish').hidden=kind!=='area'||n<3||ruler.done;
}
function startRuler(kind){
  if(drag)return;
  if(floorsOpen)showLevels(false);
  if(libraryOpen)showFurniture(false);
  if(placing)togglePlacement(false);
  ruler={kind,points:[],target:plan,...rulerTargets()};
  selected='';rulerUI();refresh();
  $('stage').focus({preventScroll:true});
}
function stopRuler(){
  ruler=null;rulerUI();$('hint').textContent=layerHint();
}
function rulerPaint(){
  if(!ruler)return;
  if(noteTools.includes(ruler.kind))return notePaint();
  const {points,kind,hover,done}=ruler,n=points.length,px=1/drawing.getScreenCTM().a;
  const area=kind==='area',tape=kind==='tape',placingLine=!area&&!tape&&n===2;
  const atCorner=area&&hover&&n&&[points[0],points.at(-1)].some(p=>gapTo(p,hover.at)<1);
  const path=hover&&!done&&!placingLine&&!atCorner?[...points,hover.at]:points;
  const [p,q]=path;
  let ink='',summary='',hint=!n?'Pick the first point':placingLine?'Tap to place the dimension line':area?'Add a corner or finish the area':'Pick the second point';
  const mark=(s,t)=>'<path d="M'+s+'L'+t+'" stroke-dasharray="'+4*px+' '+3*px+'"/>';
  if(area&&path.length>=3){
    const valid=simpleRing(path);
    const perimeter=path.reduce((sum,p,i)=>sum+gapTo(path.at(i-1),p),0);
    const imperial=$('rulerUnits').value==='ft';
    summary=valid?(ringArea(path)*(imperial?10.7639104:1)).toFixed(2)+(imperial?' ft²':' m²')+' · Perimeter '+rulerLength(perimeter):'Avoid crossing edges or repeating corners';
    ink+='<polygon points="'+path.join(' ')+'" fill="'+(valid?'#00897725':'#c44f3c25')+'"/>';
    if(done)hint='Area measured · Choose another tool or clear';
  }else if(path.length>=2){
    let a=p,b=q;
    if(!tape&&!area){
      const dim=rulerDimension(kind,p,q,placingLine&&hover?hover.at:q);
      if(!dim)hint='Choose a different endpoint';
      if(dim){
        if(dim.between)[a,b]=between(dim).drawn;
        else if(dim.down){a=[dim.line,p[1]];b=[dim.line,q[1]];}
        else{a=[p[0],dim.line];b=[q[0],dim.line];}
        ink+=mark(p,a)+mark(q,b);
      }
    }
    const length=rulerLength(gapTo(a,b));
    summary=length;
    if(tape){
      summary+=' · ΔX '+rulerLength(q[0]-p[0])+' · ΔY '+rulerLength(q[1]-p[1])+' · '+tenth(heading(p,q))+'°';
      if(done)hint='Tap to measure again or choose Place line';
    }
    const [x,y]=middle([...a,...b]);
    ink+='<path d="M'+a+'L'+b+'"/><text x="'+x+'" y="'+(y-10*px)+'" text-anchor="middle" fill="#005f55" stroke="white" stroke-width="'+4*px+'" font-size="'+14*px+'" paint-order="stroke">'+length+'</text>';
  }
  for(const p of path)ink+='<circle cx="'+p[0]+'" cy="'+p[1]+'" r="'+5*px+'" fill="white"/>';
  if(hover&&!done){
    const [x,y]=hover.at;
    ink+='<path stroke="#ae4800" d="M'+(x-10*px)+' '+y+'h'+20*px+'M'+x+' '+(y-10*px)+'v'+20*px+'"/>';
    if(hover.hit)hint=hover.hit+' · '+hint;
  }
  $('rulerInk').innerHTML='<g stroke="#00796b" fill="none" stroke-width="'+2*px+'">'+ink+'</g>';
  $('rulerPrompt').textContent=summary?hint:'';
  $('rulerReadout').textContent=summary||hint;
  $('hint').textContent=hint;
}
function rulerPick(e){
  const {kind,points}=ruler;
  if(ruler.done){points.length=0;ruler.done=false;}
  const {at}=rulerPoint(e);
  ruler.hover=null;
  if(noteTools.includes(kind))return notePick(at);
  if(kind==='area'&&points.length>=3&&gapTo(at,points[0])<snapRadius())return finishArea();
  if(points.length===2&&kind!=='area'){
    const dim=rulerDimension(kind,...points,at);
    if(!dim)return;
    stopRuler();
    edit(()=>{
      const list=plan.dimensions??=[];
      selected='dim-'+list.length;list.push(dim);
    });
    $('hint').textContent='Dimension placed · Drag the line or its endpoints';
    return;
  }
  if(points.length&&gapTo(at,points.at(-1))<1||
      points.length===1&&['across','down'].includes(kind)&&!rulerDimension(kind,points[0],at,at)){
    $('rulerReadout').textContent=$('hint').textContent='Choose a different endpoint';return;
  }
  if(points.length>=128){$('hint').textContent='Finish the area before adding more points';return;}
  points.push(at);
  ruler.done=kind==='tape'&&points.length===2;
  rulerUI();rulerPaint();
}
function finishArea(){
  if(!simpleRing(ruler.points)){$('hint').textContent='Use at least three corners without crossings';return;}
  ruler.done=true;ruler.hover=null;rulerUI();rulerPaint();
}
function setupRuler(){
  $('measureNow').onclick=()=>{
    if(drag)return;
    chooseLayer('dimensions');startRuler('tape');
    $('dimTools').scrollIntoView?.({block:'nearest'});
  };
  for(const k in rulerTools)$('ruler-'+k).onclick=()=>startRuler(k);
  $('rulerCancel').onclick=()=>{stopRuler();draw();};
  $('rulerBack').onclick=()=>{ruler.points.pop();ruler.hover=null;ruler.done=false;rulerUI();rulerPaint();};
  $('rulerFinish').onclick=finishArea;
  $('rulerKeep').onclick=()=>{
    ruler.kind='between';ruler.done=false;rulerUI();rulerPaint();
  };
  rulerUI();
  $('rulerUnits').onchange=()=>{draw();if(current()?.dim)syncMeasure(current());};
  drawing.onpointerleave=()=>{
    pointerAt=null; // paste then goes to the middle of the view
    if(ruler){ruler.hover=null;rulerPaint();}
  };
}

// The round handles on the dimension line edit its span. The orange anchors
// sit on the measured objects and move the extension lines as well.
function dimensionAnchors(dim){
  if(dim.between)return between(dim).ends;
  const k=dim.down?0:1,box=bounds(M.outline);
  const edge=dim.from??box[dim.line>box[k+2]?k+2:k];
  return dim[dimAxis(dim)].map((v,i)=>{
    const cross=Array.isArray(edge)?edge[i]:edge;
    return dim.down?[cross,v]:[v,cross];
  });
}
function moveAnchor(o,index,p){
  const ends=dimensionAnchors(o.dim);
  ends[index]=p;
  if(o.dim.between)return setBetween(o,ends.flat(),between(o.dim).off);
  const k=o.dim.down?1:0;
  return setDimension({...o,dim:{...o.dim,from:ends.map(p=>p[1-k])}},ends.map(p=>p[k]),o.dim.line);
}
