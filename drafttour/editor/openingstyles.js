// One look for all the windows of a plan, and one for all its doors, under what each says itself. The same sums as
// drafttour/openingstyles.py: keep the two alike. Its settings are beside the materials, and with a window or a door chosen.
const OPENING_STYLES=DATA.openingStyles;                   // styles, vent, own, on_top
const ownPanes=a=>[...OPENING_STYLES.own,'joints'].some(k=>k in a);
const planWindows=()=>typeof all.window_style==='string'?{style:all.window_style}:all.window_style||null;
const windowStyleOf=a=>isHatch(a)||ownPanes(a)?null:a.style||planWindows()?.style||null;
function stylePanes(name,wide,high,frame,still){
  const q=OPENING_STYLES.styles[name], fits=(size,n)=>size-frame*(n+1)>=100*n;
  if(!fits(wide,1)||!fits(high,1)) return null;
  const many=(size,each)=>{let n=Math.max(1,Math.min(12,Math.floor(size/each+.5)));while(!fits(size,n)) n--;return n;};
  if(name==='grid'){
    let rows=high>1900?4:high>1000?3:1;while(!fits(high,rows)) rows--;
    return {columns:Math.max(many(wide,high>1800?550:400),fits(wide,2)?2:1),rows};
  }
  let cols=many(wide,q.pane);
  const turn=still?null:q.turn, out={columns:cols}, each=fn=>Array.from({length:cols},(_,i)=>fn(i));
  if(q.tall) out.rows=many(high,q.tall);
  if(turn==='sides') out.opens=each(i=>i===0?'left':i===cols-1?'right':'fixed');
  if(turn==='louvre') out.opens=each(()=>'louvre');
  if(turn==='slide'){
    cols=out.columns=cols>2&&fits(wide,4)?4:fits(wide,2)?2:1;
    out.opens=cols===4?['fixed','slide_left','slide_right','fixed']:cols===2?['slide_right','slide_left']:['top'];
  }
  if(turn==='top'){
    out.opens=[each(()=>'top')];
    const [most,light]=OPENING_STYLES.vent;
    if(high>most){out.rows=[light,high-light];out.opens.push(each(()=>'fixed'));}
  }
  return out;
}
function styledWindow(o){ // the window with its style worked out into columns, rows, opens and a frame
  const name=windowStyleOf(o);
  if(!name) return o;
  const {style,...out}=o, plan=o.style?null:planWindows(), said={}, base=OPENING_STYLES.styles[name];
  for(const k of OPENING_STYLES.on_top){if(plan&&k in plan) said[k]=plan[k];if(k in o) said[k]=o[k];}
  if(name==='grid'&&!Object.keys(said).length) return out;
  const look={frame:base.frame,...(base.frame_width&&{frame_width:base.frame_width}),...said}, [sill,head]=windowHeights(o);
  const made=stylePanes(name,windowLong(o),head-sill,look.frame_width??45,'arch' in o||'shape' in o||'over' in o);
  return made?{...out,...made,...look}:out;
}
function windowTrim(){ // the frame colour that glass doors take from the windows
  const p=planWindows();
  return !p||p.style==='grid'&&!p.frame?null:p.frame||OPENING_STYLES.styles[p.style].frame;
}
function styledDoor(o){
  const p=all.door_style||{}, colour=windowTrim(), out={...o};
  if(o.passage) return o;
  if(glassDoor(o)){
    for(const k of ['handle','metal']) if(p[k]!==undefined&&!(k in o)) out[k]=p[k];
    if(onGlass(o)) return out;                             // in a glass partition it has the frame of the partition
    for(const k of ['frame','frame_width','bars','solid_below']) if(p[k]!==undefined&&!(k in o)) out[k]=p[k];
    if(colour&&!out.frame) out.frame=colour;
    if(out.frame&&!o.frame) out.jamb=out.frame;            // and the frame around it
  }else{
    for(const k of ['handle','metal']) if(p[k]!==undefined&&!(k in o)) out[k]=p[k];
    if(!o.finish&&!o.color) for(const k of ['finish','color']) if(p[k]) out[k]=p[k];
    if(p.relief&&!('relief' in o)&&!o.fold&&o.slide!=='panel') out.relief=p.relief;
  }
  if(out.relief==='none') delete out.relief;
  return out;
}
// What the 3D view needs to know about the look of a door
function joinShapes(T,list){
  const flat=list.map(g=>g.index?g.toNonIndexed():g), out=new T.BufferGeometry();
  for(const k of ['position','normal']){
    const all=new Float32Array(flat.reduce((n,g)=>n+g.attributes[k].count*3,0));let at=0;
    for(const g of flat){all.set(g.attributes[k].array,at);at+=g.attributes[k].count*3;}
    out.setAttribute(k,new T.BufferAttribute(all,3));
  }
  return out;
}
function doorDress(o){
  const kind=o.handle||(o.metal?'bar':null);
  const parts={...(o.bars&&{bars:o.bars}),...(o.solid_below&&{below:o.solid_below}),...(kind&&{handle:kind,metal:o.metal||'black'})};
  return {...(o.relief&&o.relief!=='none'&&{relief:o.relief}),...(o.jamb?{paint:o.jamb}:doorLook(o)),...doorTrim(o),...(Object.keys(parts).length&&{parts})};
}
// ---------- the choices
const DOOR_READY={
  white:['White Shaker, steel handles',{color:'#f1efe9',relief:'shaker',handle:'lever',metal:'chrome'}], classic:['White with six panels, brass knobs',{color:'#f1efe9',relief:'six',handle:'knob',metal:'brass'}],
  oak:['Plain oak, black handles',{finish:'oak_planks',handle:'lever',metal:'black'}], walnut:['Walnut, long brass pulls',{finish:'walnut_veneer',handle:'pull',metal:'brass'}],
  cottage:['Sage boards, black handles',{color:'#8b9c8e',relief:'grooves',handle:'lever',metal:'black'}], tropical:['White louvres, brass knobs',{color:'#f4f3ef',relief:'louvred',handle:'knob',metal:'brass'}],
  dark:['Charcoal, steel handles',{color:'#34383c',relief:'three',handle:'lever',metal:'chrome'}]};
const optionList=(list,now)=>list.map(([k,t])=>`<option value="${k}"${String(k)===String(now)?' selected':''}>${t}</option>`).join('');
const handleOptions=now=>optionList([['','Usual handle'],...Object.entries(DATA.doorHandles.kinds)],now);
const metalOptions=now=>optionList(Object.entries(DATA.doorHandles.metals),now);
const barOptions=now=>optionList([['','One pane'],...[[1,3],[1,4],[1,5],[2,3],[2,4],[2,5],[3,5],...(now&&!['1,3','1,4','1,5','2,3','2,4','2,5','3,5','1,1'].includes(String(now))?[now]:[])].map(q=>[q.join(),q[0]*q[1]+' panes, '+q[0]+' × '+q[1]])],now&&String(now)!=='1,1'?now:'');
const belowOptions=now=>optionList([['','Glass to the bottom'],...[...new Set([300,600,800,1000,...(now?[now]:[])])].sort((a,b)=>a-b).map(v=>[v,'Solid up to '+v+' mm'])],now||'');
function putPart(a,k,value,plan={}){ // for a door, with what the plan has, or for the plan
  if(value===''){if(k==='bars'&&plan.bars) a.bars=[1,1];else delete a[k];if(k==='handle'&&!plan.handle) delete a.metal;return;}
  a[k]=k==='bars'?value.split(',').map(Number):k==='solid_below'?+value:value;
  if(String(a[k])===String(plan[k])) delete a[k];
}
function doorPartFields(a){
  if(a.passage) return '';
  const look=styledDoor(a), kind=look.handle||(look.metal?'bar':''), field=(id,text,html)=>`<label>${text}<select id="${id}">${html}</select></label>`;
  return (glassDoor(a)?field('doorBars','Bars in the glass',barOptions(look.bars))+field('doorBelow','Lower part',belowOptions(look.solid_below)):'')+
    '<div class="numbers">'+field('doorHandle','Handle',handleOptions(kind))+(kind&&kind!=='none'?field('doorMetal','Metal',metalOptions(look.metal||'black')):'')+'</div>';
}
const canCarve=a=>!glassDoor(a)&&!a.fold;
function manyDoorParts(list){ // for several doors: empty where they differ
  const look=list.map(o=>styledDoor(o.obj)), differ=v=>v===null?'<option value="?" selected disabled>They differ</option>':'';
  const kind=sharedBy(look.map(q=>q.handle||(q.metal?'bar':''))), metal=sharedBy(look.map(q=>q.metal||'black')), relief=sharedBy(look.map(q=>q.relief&&q.relief!=='none'?q.relief:''));
  return (list.every(o=>canCarve(o.obj))?'<label>Carved<select id="o-relief">'+differ(relief)+optionList([['','Flat'],...Object.entries(DATA.doorReliefs)],relief)+'</select></label>':'')+
    '<div class="numbers"><label>Handle<select id="o-handle">'+differ(kind)+handleOptions(kind)+'</select></label>'+(kind===''||kind==='none'?'':'<label>Metal<select id="o-metal">'+differ(metal)+metalOptions(metal)+'</select></label>')+'</div>';
}
function wireManyDoorParts(change,said){
  const chose=(id,fn)=>{if($(id)) $(id).onchange=e=>{const v=e.target.value, text=e.target.selectedOptions?.[0]?.textContent||v;change(a=>fn(a,v),list=>said(list)+' · '+text);};};
  chose('o-relief',(a,v)=>{const plan=all.door_style?.relief||'';if(v===plan) delete a.relief;else a.relief=v||'none';});
  chose('o-handle',(a,v)=>putPart(a,'handle',v,all.door_style));
  chose('o-metal',(a,v)=>putPart(a,'metal',v,all.door_style));
}
function wireDoorParts(){
  for(const [id,k] of [['doorHandle','handle'],['doorMetal','metal'],['doorBars','bars'],['doorBelow','solid_below']]) if($(id)) $(id).onchange=e=>edit(()=>putPart(current().obj,k,e.target.value,all.door_style));
}
const styleOptions=(now,first)=>first.map(([k,t])=>`<option value="${k}"${k===now?' selected':''}${k==='?'?' disabled':''}>${escapeText(t)}</option>`).join('')+
  '<optgroup label="Fits every size">'+Object.entries(OPENING_STYLES.styles).map(([k,q])=>`<option value="${k}"${k===now?' selected':''}>${q.name}</option>`).join('')+'</optgroup>';
const planWindowName=()=>OPENING_STYLES.styles[planWindows()?.style||'grid'].name;
function windowStyleField(a){
  const now=isHatch(a)||ownPanes(a)?'?':a.style||'';
  return '<label>Style<select id="winStyle">'+styleOptions(now,[...(now==='?'?[['?',isHatch(a)?'No glass':'My own panes']]:[]),['','As the whole plan: '+planWindowName()]])+
    '<optgroup label="With a shape">'+Object.entries(WINDOW_STYLES).map(([k,[t]])=>`<option value="${k}">${t}</option>`).join('')+'</optgroup></select></label>';
}
function dressWindow(a,key){ // '': as the whole plan. Its place, size, shape and glass stay
  if(WINDOW_STYLES[key]){setWindowStyle(a,key);return;}
  if(isHatch(a)) delete a.glass;
  for(const k of ['style','joints','columns','rows','opens','frame','frame_width']) delete a[k];
  if(key) a.style=key;
}
// What a setting of the look would be without this window's own
const usualLook=(a,k)=>{const {[k]:_,...rest}=a;return styledWindow(rest)[k];};
function setPlanWindows(value,gesture=null){
  if(!gesture||finishGesture!==gesture) remember();
  finishGesture=gesture;
  if(value) all.window_style=value;else delete all.window_style;
  refresh();syncOpeningStyles();
}
function setPlanDoors(change,gesture=null){
  if(!gesture||finishGesture!==gesture) remember();
  finishGesture=gesture;
  const next={...all.door_style};change(next);
  if(Object.keys(next).length) all.door_style=next;else delete all.door_style;
  refresh();syncOpeningStyles();
}
const everyLevel=()=>all.floors||[all];
const windowsApart=()=>everyLevel().flatMap(l=>l.windows||[]).filter(a=>!isHatch(a)&&(a.style||ownPanes(a)||a.frame||a.frame_width));
const DOOR_LOOK=['finish','color','relief','frame','frame_width','bars','solid_below','handle','metal'];
const doorsApart=()=>everyLevel().flatMap(l=>l.doors||[]).filter(a=>!a.passage&&DOOR_LOOK.some(k=>a[k]!==undefined));
const openingCount=(n,word)=>n+' '+word+(n===1?'':'s');
function syncOpeningStyles(){
  const w=planWindows(), d=all.door_style||{}, name=w?.style||'grid', base=OPENING_STYLES.styles[name];
  $('osWindows').innerHTML=styleOptions(name,[]);
  $('osFrame').value=w?.frame||base.frame;$('osFrameWide').value=w?.frame_width??base.frame_width??45;
  $('osMade').innerHTML=doorChoices(d.finish||'wood').replace(/<optgroup label="Glass">.*?<\/optgroup>/,'');
  $('osColour').value=d.color||(d.finish?DATA.photos[d.finish].color:all.palette?.door||'#bd9d78');
  $('osRelief').innerHTML='<option value="">Flat</option>'+Object.entries(DATA.doorReliefs).map(([k,t])=>`<option value="${k}">${t}</option>`).join('');
  $('osRelief').value=d.relief||'';
  $('osReady').value='';
  for(const [id,html] of [['osHandle',handleOptions(d.handle||(d.metal?'bar':''))],['osMetal',metalOptions(d.metal||'black')],['osBars',barOptions(d.bars)],['osBelow',belowOptions(d.solid_below)]]) $(id).innerHTML=html;
  $('osMetal').disabled=!d.handle&&!d.metal||d.handle==='none';
  const [mine,theirs]=[windowsApart().length,doorsApart().length];
  $('osWindowsFollow').hidden=!mine;$('osWindowsFollow').textContent='Let '+openingCount(mine,'window')+' with '+(mine===1?'its':'their')+' own look follow';
  $('osDoorsFollow').hidden=!theirs;$('osDoorsFollow').textContent='Let '+openingCount(theirs,'door')+' with '+(theirs===1?'its':'their')+' own look follow';
}
function setupOpeningStyles(){
  const windows=change=>{const next={...(planWindows()||{style:'grid'})};change(next);const q=Object.keys(next);return next.style==='grid'&&q.length===1?null:q.length===1?next.style:next;};
  $('osWindows').onchange=e=>setPlanWindows(windows(n=>{n.style=e.target.value;delete n.frame;delete n.frame_width;}));
  $('osFrame').oninput=e=>setPlanWindows(windows(n=>{n.frame=e.target.value;}),e.target);
  $('osFrameWide').onchange=e=>{
    const v=e.target.valueAsNumber;
    if(!(v>=20&&v<=150)){syncOpeningStyles();$('hint').textContent='The frame must be from 20 to 150 mm wide';return;}
    setPlanWindows(windows(n=>{if(v===(OPENING_STYLES.styles[n.style].frame_width??45)) delete n.frame_width;else n.frame_width=v;}));
  };
  $('osMade').onchange=e=>setPlanDoors(n=>{delete n.color;if(DATA.photos[e.target.value]) n.finish=e.target.value;else delete n.finish;});
  $('osColour').oninput=e=>setPlanDoors(n=>{n.color=e.target.value;},e.target);
  $('osRelief').onchange=e=>setPlanDoors(n=>{if(e.target.value) n.relief=e.target.value;else delete n.relief;});
  $('osReady').innerHTML='<option value="">Choose a ready-made look…</option>'+Object.entries(DOOR_READY).map(([k,[t]])=>`<option value="${k}">${t}</option>`).join('');
  $('osReady').onchange=e=>{const q=DOOR_READY[e.target.value];if(q) setPlanDoors(n=>{for(const k of DOOR_LOOK) delete n[k];Object.assign(n,structuredClone(q[1]));});};
  for(const [id,k] of [['osHandle','handle'],['osMetal','metal'],['osBars','bars'],['osBelow','solid_below']]) $(id).onchange=e=>setPlanDoors(n=>putPart(n,k,e.target.value));
  for(const id of ['osFrame','osColour']) $(id).onchange=()=>{finishGesture=null;};
  $('osWindowsFollow').onclick=()=>{const list=windowsApart();edit(()=>{for(const a of list) dressWindow(a,'');});syncOpeningStyles();$('hint').textContent=openingCount(list.length,'window')+' now '+(list.length===1?'follows':'follow')+' the plan';};
  $('osDoorsFollow').onclick=()=>{const list=doorsApart();edit(()=>{for(const a of list) followDoor(a);});syncOpeningStyles();$('hint').textContent=openingCount(list.length,'door')+' now '+(list.length===1?'follows':'follow')+' the plan';};
}
function followDoor(a){ // what it is made of comes from the plan. Glass stays glass, and wood stays wood
  const glass=glassDoor(a);
  for(const k of DOOR_LOOK) delete a[k];
  if(glassDoor(a)!==glass) a.glass=glass;
}
// For several windows at once
function manyWindowStyles(list){
  const now=sharedBy(list.map(o=>isHatch(o.obj)||ownPanes(o.obj)?'?':o.obj.style||''));
  return '<label>Style<select id="o-style">'+styleOptions(now===null?'?':now,[...(now===null||now==='?'?[['?',now===null?'Mixed':'Panes of their own']]:[]),['','As the whole plan: '+planWindowName()]])+'</select></label>';
}
function showOpeningStyles(){
  if($("materials").hidden) showMaterials(true);
  syncOpeningStyles();$('openingStyles').open=true;$('openingStyles').scrollIntoView({block:'nearest'});$('osWindows').focus({preventScroll:true});
}
