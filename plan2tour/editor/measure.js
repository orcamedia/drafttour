// Room boundaries are unions of rectangles. Dimension lines are separate
// annotations, with signed endpoint order and a positive measured length.
let layer='objects';
const dimAxis=d=>d.down?'down':'across';
const sections=()=>plan.rooms.flatMap((room,i)=>room.rects.map((box,j)=>({
  id:'room-'+i+'-'+j, i,j,box,room,
  name:room.name+(room.rects.length>1?' · Part '+(j+1):'')
})));
const annotations=()=>(plan.dimensions||[]).map((dim,i)=>({
  id:'dim-'+i,i,dim,name:(dim.down?'Vertical ':'Horizontal ')+(i+1)
}));
const entries=()=>layer==='rooms'?sections():layer==='dimensions'?annotations():records();
const middle=([x,y,b,d])=>[(x+b)/2,(y+d)/2];
const inBox=([x,y,b,d],[u,v])=>x<=u&&u<=b&&y<=v&&v<=d;
const extent=(rects,k)=>Math.max(...rects.map(r=>r[k+2]))-Math.min(...rects.map(r=>r[k]));
const lengthOf=([a,b])=>Math.round(Math.abs(b-a)*1000)/1000;

// Sweep vertical strips to avoid counting the overlap of two parts twice.
function roomArea(rects){
  const xs=[...new Set(rects.flatMap(([x,,b])=>[x,b]))].sort((a,b)=>a-b);
  let area=0;
  for(let i=1;i<xs.length;i++){
    const strips=rects.filter(([x,,b])=>x<xs[i] && b>xs[i-1]).sort((a,b)=>a[1]-b[1]);
    let bottom=-Infinity;
    for(const [,y,,d] of strips){
      area+=(xs[i]-xs[i-1])*Math.max(0,d-Math.max(y,bottom));
      bottom=Math.max(bottom,d);
    }
  }
  return area/1e6;
}

function updateRoom(before,rects){
  const room={...before,rects};
  if(before.size) room.size=before.size.map((s,k)=>{
    const main=extent([before.rects[0]],k);
    const whole=extent(before.rects,k);
    const value=parseInt(String(s).replace('~',''),10);
    const useMain=Math.abs(value-main)<=Math.abs(value-whole);
    const next=extent(useMain?[rects[0]]:rects,k);
    if(next===(useMain?main:whole)) return s;
    return String(s).startsWith('~')?'~'+Math.round(next):Math.round(next);
  });
  for(const key of ['pin','stand']){
    if(room[key]&&!rects.some(r=>inBox(r,room[key]))) room[key]=middle(rects[0]);
  }
  return room;
}

// Reject corners and cutouts outside the footprint, including a concave
// outline that enters the rectangle between otherwise valid corners.
function withinOutline([x,y,b,d]){
  if(x<0||y<0||b>X||d>Y||x>=b||y>=d) return false;
  const [u,v]=middle([x,y,b,d]);
  let inside=false;
  for(let i=0;i<M.outline.length;i++){
    const [a,c]=M.outline[i], [e,f]=M.outline[(i+1)%M.outline.length];
    if((c>v)!==(f>v)&&u<a+(e-a)*(v-c)/(f-c)) inside=!inside;
    let lo=0,hi=1;
    for(const [start,end,min,max] of [[a,e,x,b],[c,f,y,d]]){
      if(start===end){
        if(start<=min||start>=max) hi=0;
      }else{
        const t=(min-start)/(end-start),s=(max-start)/(end-start);
        lo=Math.max(lo,Math.min(t,s));hi=Math.min(hi,Math.max(t,s));
      }
    }
    if(lo<hi) return false;
  }
  return inside;
}
function setBox(o,box){
  if(!withinOutline(box)) return false;
  const rects=o.room.rects.slice();
  rects[o.j]=box;
  const room=updateRoom(o.room,rects);
  if(box[2]-box[0]===o.box[2]-o.box[0] && box[3]-box[1]===o.box[3]-o.box[1]){
    for(const key of ['pin','stand']){
      if(o.room[key]&&inBox(o.box,o.room[key])){
        room[key]=o.room[key].map((n,k)=>n+box[k]-o.box[k]);
      }
    }
  }
  plan.rooms[o.i]=room;
  return true;
}
function setDimension(o,pair,line){
  const mm=lengthOf(pair);
  if(!mm) return false;
  plan.dimensions[o.i]={...o.dim,[dimAxis(o.dim)]:pair,line,mm};
  return true;
}
function shiftMeasure(o,handle,dx,dy){
  if(o.room){
    const [x,y,b,d]=o.box;
    return setBox(o,handle?[
      x+(handle.includes('w')?dx:0),y+(handle.includes('n')?dy:0),
      b+(handle.includes('e')?dx:0),d+(handle.includes('s')?dy:0)
    ]:slide(o.box,dx,dy));
  }
  const dim=o.dim,pair=dim[dimAxis(dim)].slice();
  let line=dim.line;
  if(handle) pair[Number(handle)]+=dim.down?dy:dx;
  else line+=dim.down?dx:dy;
  return setDimension(o,pair,line);
}
function measureValues(o){
  if(o.room){
    const [left,top,right,bottom]=o.box;
    return {left,top,width:right-left,depth:bottom-top};
  }
  const d=o.dim,[start,end]=d[dimAxis(d)];
  return {start,end,length:d.mm,line:d.line};
}
function syncMeasure(o){
  const values=measureValues(o);
  $('selection').textContent=o.room?values.width+' × '+values.depth+' mm · '+roomArea(o.room.rects).toFixed(2)+' m²':values.length+' mm';
  for(const [key,value] of Object.entries(values)) $('m-'+key).value=value;
}
function measureFields(o){
  const input=k=>'<label>'+title(k)+'<input type="number" step="any" id="m-'+k+'"></label>';
  const keys=Object.keys(measureValues(o));
  $('fields').innerHTML='<div class="numbers">'+keys.map(input).join('')+'</div>'+
    (o.room?'<div class="row"><button id="extend">Add part</button>'+(o.room.rects.length>1?'<button id="remove">Remove part</button>':'')+'</div>':
      '<button id="remove">Delete dimension</button>');
  syncMeasure(o);
  for(const key of keys) $('m-'+key).onchange=()=>{
    const q=current(), values=measureValues(q), value=$('m-'+key).valueAsNumber;
    if(value===values[key]) return;
    const before=snapshot();
    values[key]=value;
    let ok=false;
    if(Number.isFinite(value)){
      if(q.room){
        const {left,top,width,depth}=values;
        ok=setBox(q,[left,top,left+width,top+depth]);
      }else{
        const {start,end,length,line}=values;
        const stop=key==='length'?start+Math.sign(end-start)*length:end;
        ok=length>0 && setDimension(q,[start,stop],line);
      }
    }
    if(ok) remember(before);
    $('hint').textContent=ok?q.name+' updated':measureError(q);
    syncMeasure(current()); historyButtons(); draw();
  };
  if(o.room) $('extend').onclick=()=>edit(()=>{
    const q=current(),[x,y,b,d]=q.box;
    const extra=[x,y,x+Math.max(1,Math.round((b-x)/2)),y+Math.max(1,Math.round((d-y)/2))];
    selected='room-'+q.i+'-'+q.room.rects.length;
    plan.rooms[q.i]=updateRoom(q.room,[...q.room.rects,extra]);
    $('hint').textContent='Drag the new part into position';
  });
  if(!o.room || o.room.rects.length>1) $('remove').onclick=()=>edit(()=>{
    const q=current();
    if(q.room){
      plan.rooms[q.i]=updateRoom(q.room,q.room.rects.filter((_,j)=>j!==q.j));
      selected='room-'+q.i+'-0';
    }else{plan.dimensions.splice(q.i,1);selected='';}
  });
}
const measureError=o=>o.room?'Keep a positive rectangle inside the footprint':'Use distinct endpoints and a positive length';
let dimPadding=0;
function fitDimensions(){
  dimPadding=span*.12;
  for(const dim of plan.dimensions||[]){
    const [a,b]=dim[dimAxis(dim)],size=dim.down?Y:X,cross=dim.down?X:Y;
    dimPadding=Math.max(dimPadding,span*.06+Math.max(-a,-b,a-size,b-size,-dim.line,dim.line-cross));
  }
}
function chooseLayer(next){
  if(next==='dimensions') fitDimensions();
  layer=next;
  selected='';
  if(!walking) mode(false);
  else $('hint').textContent=layerHint();
  refresh();
}
function layerUI(){
  for(const k of ['objects','rooms','dimensions']){
    $('layer-'+k).classList.toggle('active',layer===k);
    $('layer-'+k).setAttribute('aria-pressed',String(layer===k));
  }
  $('tools').hidden=layer!=='objects';
  $('dimTools').hidden=layer!=='dimensions';
  $('heading').textContent=layer==='objects'?'Plan objects':layer==='rooms'?'Room boundaries':'Dimensions';
}
function layerHint(){
  return layer==='rooms'?'Drag a room or resize with the handles · Walls stay fixed':
    layer==='dimensions'?'Drag a line to reposition it or an endpoint to change its length':
    'Drag an object to move · Drag empty space to pan';
}
function addDimension(axis){
  edit(()=>{
    const list=plan.dimensions??=[];
    const across=axis==='across';
    const mid=Math.round(across?cx:cy), line=Math.round(across?cy:cx);
    const half=Math.max(1,Math.round((across?X:Y)/zoom/8));
    selected='dim-'+list.length;
    list.push({[axis]:[mid-half,mid+half],line,mm:half*2});
  });
}
function setupLayers(){
  for(const k of ['objects','rooms','dimensions']) $('layer-'+k).onclick=()=>chooseLayer(k);
  $('across').onclick=()=>addDimension('across');
  $('down').onclick=()=>addDimension('down');
}

function measureOverlay(){
  if(layer==='objects') return '';
  const unit=1/drawing.getScreenCTM().a;
  const handle=(x,y,key,cursor)=>`<circle data-handle="${key}" cx="${x}" cy="${y}" r="${6*unit}" fill="white" stroke="#007462" stroke-width="${2*unit}" style="cursor:${cursor}"/>`;
  const note=(x,y,s)=>`<text x="${x}" y="${y}" text-anchor="middle" font-family="Menlo,monospace" font-size="${12*unit}" fill="#143c51" stroke="white" stroke-width="${4*unit}" paint-order="stroke">${escapeText(s)}</text>`;
  return entries().sort((a,b)=>Number(a.id===selected)-Number(b.id===selected)).map(o=>{
    const active=o.id===selected, color=active?'#007462':'#366388';
    let svg='';
    if(o.room){
      const [x,y,b,d]=o.box,[u,v]=middle(o.box);
      svg=`<rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" stroke="${color}" stroke-width="${unit*(active?3:1.5)}" fill="${color}" fill-opacity="${active ? .16 : .06}"/>`;
      svg+=note(u,v,o.name)+note(u,v+16*unit,(b-x)+' × '+(d-y)+' mm');
      if(active) for(const [h,i,j,c] of [['n',u,y,'ns'],['s',u,d,'ns'],['e',b,v,'ew'],['w',x,v,'ew'],
        ['nw',x,y,'nwse'],['ne',b,y,'nesw'],['se',b,d,'nwse'],['sw',x,d,'nesw']]) svg+=handle(i,j,h,c+'-resize');
    }else{
      const dim=o.dim,[a,b]=dim[dimAxis(dim)],line=dim.line;
      const from=Array.isArray(dim.from)?dim.from:[dim.from??0,dim.from??0];
      const pos=(u,v)=>dim.down?[v,u]:[u,v];
      const first=pos(a,line),last=pos(b,line);
      svg=`<path d="M${pos(a,from[0])}L${first}M${pos(b,from[1])}L${last}" stroke="${color}" opacity=".45" stroke-width="${unit}" pointer-events="none"/>
        <path d="M${first}L${last}" stroke="transparent" stroke-width="${16*unit}"/>
        <path d="M${first}L${last}" stroke="${color}" stroke-width="${unit*(active?3:1.5)}"/>`;
      const [x,y]=pos((a+b)/2,line);
      svg+=`<g transform="translate(${x} ${y}) rotate(${dim.down?-90:0})">${note(0,-5*unit,dim.mm+(dim.suffix||'')+' mm')}</g>`;
      for(const [k,[u,v]] of [first,last].entries()){
        svg+=active?handle(u,v,k,dim.down?'ns-resize':'ew-resize'):`<circle cx="${u}" cy="${v}" r="${3*unit}" fill="${color}"/>`;
      }
    }
    return `<g data-id="${o.id}">${svg}</g>`;
  }).join('');
}
