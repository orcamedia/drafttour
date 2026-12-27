// Windows and openings that are not a rectangle, ready-made styles of windows, and the frame of glass doors. The same sums as drafttour/shapes.py: keep the two alike.
const WINDOW_SHAPES={oval:'Circle or oval',triangle:'Triangle',slope_left:'Sloped top, higher on the left',slope_right:'Sloped top, higher on the right',diamond:'Diamond',hexagon:'Six sides',octagon:'Eight sides',
  quarter_left:'Quarter circle, high on the left',quarter_right:'Quarter circle, high on the right',l_left:'L, high on the left',l_right:'L, high on the right',l_top_left:'L upside down, down on the left',l_top_right:'L upside down, down on the right'};
const SHAPE_FLIP={slope_right:'slope_left',quarter_right:'quarter_left',l_right:'l_left',l_top_right:'l_top_left'}, SHAPE_ROUND=48, SHAPE_MOST=40;
const SHAPE_CORNERS={triangle:[[0,0],[1,0],[.5,1]],slope_left:[[0,0],[1,0],[1,.5],[0,1]],diamond:[[.5,0],[1,.5],[.5,1],[0,.5]],hexagon:[[.25,0],[.75,0],[1,.5],[.75,1],[.25,1],[0,.5]],
  octagon:[[.3,0],[.7,0],[1,.3],[1,.7],[.7,1],[.3,1],[0,.7],[0,.3]],l_left:[[0,0],[1,0],[1,.5],[.5,.5],[.5,1],[0,1]],l_top_left:[[0,0],[.5,0],[.5,.5],[1,.5],[1,1],[0,1]]};
// The outline in mm from the lower left corner of the opening, from inside, counter-clockwise. Points of your own are stretched to fill it.
function shapePoints(shape,wide,high){
  const r=n=>Math.round(n*10)/10; let out;
  if(Array.isArray(shape)){const [[x0,x1],[y0,y1]]=[0,1].map(k=>[Math.min(...shape.map(p=>p[k])),Math.max(...shape.map(p=>p[k]))]);out=shape.map(([x,y])=>[(x-x0)/(x1-x0)*wide,(y-y0)/(y1-y0)*high]);}
  else if(shape==='oval') out=Array.from({length:SHAPE_ROUND},(_,i)=>{const t=2*Math.PI*i/SHAPE_ROUND;return [wide/2*(1+Math.cos(t)),high/2*(1+Math.sin(t))];});
  else if(SHAPE_FLIP[shape]) return shapePoints(SHAPE_FLIP[shape],wide,high).reverse().map(([x,y])=>[r(wide-x),y]);
  else if(shape==='quarter_left') out=[[0,0],...Array.from({length:SHAPE_ROUND/4+1},(_,i)=>{const t=Math.PI/2*i/(SHAPE_ROUND/4);return [wide*Math.cos(t),high*Math.sin(t)];})];
  else out=SHAPE_CORNERS[shape].map(([x,y])=>[wide*x,high*y]);
  out=out.map(p=>p.map(r));
  return out.reduce((n,[x,y],i)=>{const [a,b]=out[(i+1)%out.length];return n+x*b-a*y;},0)>0?out:out.reverse();
}
const windowLong=o=>{const [a,b,c,d]=(flat(o)?{at:flat(o)}:upright(o)).at;return Math.max(c-a,d-b);};
const crossed=(a,b,c,d)=>{const side=(p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);return side(a,b,c)*side(a,b,d)<0&&side(c,d,a)*side(c,d,b)<0;};
const tangled=q=>q.some((a,i)=>q.some((c,j)=>j>i+1&&!(i===0&&j===q.length-1)&&crossed(a,q[i+1],c,q[(j+1)%q.length])));
// The outline along the wall, as the 3D view takes it, or nothing for a rectangle.
function windowForm(o,free){
  if(!o.shape||shapeFault(o)) return undefined;
  const [sill,head]=windowHeights(o), long=windowLong(o), q=shapePoints(o.shape,long,head-sill), at=windowFacing(isHatch(o)?{...o,inside:undefined}:o,free);
  if(typeof at==='string') return undefined;
  return (at.k===1)!==at.v?q:q.reverse().map(([x,y])=>[Math.round((long-x)*10)/10,y]);
}
// What is wrong with the outline itself.
function shapeFault(o){
  if(!('shape' in o)) return '';
  if('arch' in o) return 'It has a shape and an arch. Leave one out';
  if(o.joints) return 'Its glass is divided in a way that goes with a rectangle. Choose My own design under Panes';
  const [sill,head]=windowHeights(o);
  return outlineFault(o.shape,windowLong(o),head-sill,o.frame_width??45);
}
function outlineFault(v,wide,high,frame){
  if(typeof v==='string'?!WINDOW_SHAPES[v]:!Array.isArray(v)||v.length<3||v.length>SHAPE_MOST) return 'This shape is not known';
  const q=shapePoints(v,wide,high), next=(l,i)=>l[(i+1)%l.length];
  if(q.some(p=>!p.every(Number.isFinite))) return 'The points of its shape are on one line';
  if(q.some((p,i)=>Math.hypot(next(q,i)[0]-p[0],next(q,i)[1]-p[1])<10)) return 'Two corners of its shape are less than 10 mm apart';
  if(tangled(q)) return 'Its outline crosses itself';
  const r=buildScene.inset(q,frame);
  if(tangled(r)||q.some((p,i)=>{const a=next(q,i),b=next(r,i);return (a[0]-p[0])*(b[0]-r[i][0])+(a[1]-p[1])*(b[1]-r[i][1])<=0;})) return 'Its shape is too narrow for its frame somewhere. Make it larger, or the frame thinner';
  return '';
}
function shapeProblem(o,design,free){
  const wrong=shapeFault(o);if(wrong||!o.shape||!design) return wrong;
  const form=windowForm(o,free), half=design.wide/2;
  return form&&design.opens.some((r,j)=>r.some((does,i)=>{
    if(does==='fixed') return false;
    const [x0,x1,y0,y1]=[design.us[i]+half,design.us[i+1]-half,design.zs[j+1]+half,design.zs[j]-half];
    return shapeArea(form,x0,x1,y0,y1)<.999*(x1-x0)*(y1-y0);
  }))?'A pane that opens has to be a whole rectangle, and the shape cuts one. Let that pane be fixed, or change the columns and rows':'';
}
const shapeArea=(form,x0,x1,y0,y1)=>x1-x0<=0||y1-y0<=0?0:buildScene.cells(form,x0,x1,y0,y1).inside.reduce((n,c)=>n+(c.q-c.p)*(c.high[0]+c.high[1]-c.low[0]-c.low[1])/2,0);
// ---------- ready-made styles. Each sets the shape, the panes and the frame, and leaves the place and the size alone
const WINDOW_STYLES={
  picture:['One large pane',{columns:1}], casement:['Two that turn',{columns:2,opens:['left','right']}], sash:['Fixed, and a light on top that opens',{rows:[1,3],opens:[['top'],['fixed']]}],
  french:['Small panes in white',{columns:3,rows:4,frame:'#f4f3ef',frame_width:40}], steel:['Black steel grid',{columns:4,rows:3,frame:'#1d1d1e',frame_width:25}],
  slide:['Two that slide',{columns:2,opens:['slide_right','slide_left']}], louvre:['Louvres',{columns:2,opens:'louvre'}], timber:['Thick timber frame',{columns:2,frame:'#6f4a37',frame_width:80}],
  porthole:['Round, with a cross',{shape:'oval',columns:2,rows:2}], arched:['Round top with bars',{arch:'round',columns:3,rows:4,frame:'#6f4a37'}],
  loft:['Follows a roof',{shape:'slope_left',columns:3,frame_width:50}], corner:['L with glass above',{shape:'l_left',columns:2,rows:2}]};
const STYLE_KEYS=['over','shape','arch','rise','glazed','joints','columns','rows','opens','frame','frame_width'];
function setWindowStyle(a,key){
  const heights=windowHeights(a);
  if(a.glazed) [a.sill,a.head]=heights;
  for(const k of STYLE_KEYS) delete a[k];
  if(isHatch(a)) delete a.glass;
  Object.assign(a,structuredClone(WINDOW_STYLES[key][1]));
}
// ---------- the fields
let shapeDrag=null;
const shapeSize=a=>{if(a.at&&current()?.kind==='sky'){const [x,y,b,d]=a.at;return [b-x,d-y];}const [sill,head]=windowHeights(a);return [windowLong(a),head-sill];};   // an opening in the ceiling is drawn as on the plan
function shapePicture(a){ // the opening from inside, with a handle on every corner of an outline of its own
  const [wide,high]=shapeSize(a), q=shapePoints(a.shape,wide,high), k=Math.max(wide,high)/240, own=Array.isArray(a.shape), at=([x,y])=>[x,high-y].map(n=>Math.round(n*10)/10).join(' ');
  const handle=(p,i,more,r,what)=>`<circle ${more}="${i}" cx="${p[0]}" cy="${high-p[1]}" r="${r*k}" tabindex="0" role="button" aria-label="${what}"/>`;
  return `<svg id="shapeDraw" class="shape-draw" viewBox="${[-12*k,-12*k,wide+24*k,high+24*k].join(' ')}" role="group" aria-label="${current()?.kind==='sky'?'The outline as on the plan':'The outline from inside the room'}" style="--stroke:${k}"><rect x="0" y="0" width="${wide}" height="${high}"/><path d="M${q.map(at).join('L')}Z"/>`+
    (own?q.map((p,i)=>{const n=q[(i+1)%q.length];return handle([(p[0]+n[0])/2,(p[1]+n[1])/2],i,'class="add" data-add',4,'Add a corner here');}).join('')+q.map((p,i)=>handle(p,i,'data-corner',7,`Corner ${i+1}. Drag it, or use the arrow keys. Delete takes it away`)).join(''):'')+'</svg>'+
    (own?'<p class="note">Drag a corner. Tap a small dot to add one, and press Delete or tap twice to take one away. The outline always fills its size.</p>':'<button id="shapeOwn">Change its outline</button>');
}
function windowShapeFields(o){
  if(o.key!=='windows') return '';
  const a=o.obj, now=Array.isArray(a.shape)?'own':a.shape||'';
  return '<label>Style<select id="winStyle"><option value="">Choose a ready-made style…</option>'+Object.entries(WINDOW_STYLES).map(([k,[t]])=>`<option value="${k}">${t}</option>`).join('')+'</select></label>'+
    '<label>Shape<select id="winShape"><option value="">Rectangle'+(a.arch?' with a curved top':'')+'</option>'+Object.entries({...WINDOW_SHAPES,own:'My own outline'}).map(([k,t])=>`<option value="${k}"${k===now?' selected':''}>${t}</option>`).join('')+'</select></label>'+
    (a.shape&&!shapeFault({...a,frame_width:1})?shapePicture(a):'');
}
const ownOutline=a=>shapePoints(a.shape==='oval'?'octagon':a.shape||[[0,0],[1,0],[1,1],[0,1]],...shapeSize(a));
function wireWindowShapes(){
  if($('winStyle')) $('winStyle').onchange=e=>{if(e.target.value) edit(()=>setWindowStyle(current().obj,e.target.value));};
  if($('winShape')) $('winShape').onchange=e=>edit(()=>{const a=current().obj,v=e.target.value;if(v==='own')a.shape=ownOutline(a);else if(v)a.shape=v;else delete a.shape;if(v){for(const k of ['arch','rise','joints','over']) delete a[k];}});
  wireShapePicture();
}
function wireShapePicture(){
  if($('shapeOwn')) $('shapeOwn').onclick=()=>edit(()=>{const a=current().obj;a.shape=ownOutline(a);});
  const svg=$('shapeDraw');if(!svg||!Array.isArray(current().obj.shape)) return;
  const a=current().obj, [wide,high]=shapeSize(a), q=shapePoints(a.shape,wide,high), step=v=>Math.round(v/10)*10, keep=(p)=>[Math.min(wide,Math.max(0,step(p[0]))),Math.min(high,Math.max(0,step(p[1])))];
  const point=e=>{const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());return keep([p.x,high-p.y]);};
  const save=(list,at)=>{edit(()=>{current().obj.shape=list;});if(at!==undefined) document.querySelector(`#shapeDraw [data-corner="${at}"]`)?.focus({preventScroll:true});}, less=i=>{if(q.length>3) save(q.filter((_,j)=>j!==i));};
  const add=i=>{if(q.length<SHAPE_MOST){const n=q[(i+1)%q.length];save(q.toSpliced(i+1,0,[(q[i][0]+n[0])/2,(q[i][1]+n[1])/2].map(v=>Math.round(v))),i+1);}};
  const show=()=>{svg.querySelector('path').setAttribute('d','M'+q.map(([x,y])=>x+' '+(high-y)).join('L')+'Z');const c=svg.querySelector(`[data-corner="${shapeDrag.i}"]`);c.setAttribute('cx',q[shapeDrag.i][0]);c.setAttribute('cy',high-q[shapeDrag.i][1]);};
  svg.onpointerdown=e=>{const {corner,add:extra}=e.target.dataset;if(extra!==undefined){e.preventDefault();add(+extra);return;}if(corner===undefined) return;shapeDrag={i:+corner,moved:false};svg.setPointerCapture(e.pointerId);};
  svg.onpointermove=e=>{if(!shapeDrag) return;const p=point(e);if(p[0]!==q[shapeDrag.i][0]||p[1]!==q[shapeDrag.i][1]){q[shapeDrag.i]=p;shapeDrag.moved=true;show();}};
  svg.onpointerup=svg.onpointercancel=()=>{const was=shapeDrag;shapeDrag=null;if(was?.moved) save(q,was.i);};
  svg.ondblclick=e=>{if(e.target.dataset.corner!==undefined) less(+e.target.dataset.corner);};
  svg.onkeydown=e=>{
    const {corner,add:extra}=e.target.dataset, way={ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,10],ArrowDown:[0,-10]}[e.key];
    if(extra!==undefined&&['Enter',' '].includes(e.key)){e.preventDefault();e.stopPropagation();add(+extra);}
    if(corner===undefined) return;
    if(way){e.preventDefault();e.stopPropagation();q[corner]=keep([q[corner][0]+way[0],q[corner][1]+way[1]]);save(q,+corner);}
    if(['Delete','Backspace'].includes(e.key)){e.preventDefault();e.stopPropagation();less(+corner);}
  };
}
// The frame of a glass door: a colour and how wide its sides are.
const doorTrim=o=>glassDoor(o)&&!o.passage&&(o.frame||o.frame_width)?{trim:{...(o.frame&&{c:o.frame}),...(o.frame_width&&{w:o.frame_width})}}:{};
const doorTrimFields=a=>a.passage||!glassDoor(a)?'':`<div class="numbers"><label>Frame colour<input id="doorFrame" type="color" value="${escapeText(a.frame||all.palette?.frame||'#1d1d1e')}"></label><label>Frame width<input id="doorFrameWide" type="number" data-mm step="any" min="20" max="150" value="${a.frame_width??45}"></label></div>`+(a.frame?'<button id="doorFrameOff">Back to the usual frame colour</button>':'');
function wireDoorTrim(){
  if($('doorFrame')) $('doorFrame').onchange=e=>edit(()=>{current().obj.frame=e.target.value;});
  if($('doorFrameOff')) $('doorFrameOff').onclick=()=>edit(()=>{delete current().obj.frame;});
  if($('doorFrameWide')) $('doorFrameWide').onchange=e=>{const v=e.target.valueAsNumber;if(!(v>=20&&v<=150)){refresh();$('hint').textContent='The frame must be from 20 to 150 mm wide';return;}edit(()=>{const a=current().obj;if(v===45)delete a.frame_width;else a.frame_width=v;});};
}
