// Skirting along the foot of the walls: the same sums as drafttour/skirting.py, and its settings beside the materials.
const SKIRTING=DATA.skirting;                              // styles, usual, limits, over, fitted, reach
let skirtingRoom='';
// What a room has: its own settings on top of those of the home, or nothing.
function skirtingOf(room,home=skirtingHome()){
  const o=room.skirting;
  if(o===false||balconyOf(room)||openToSky(room)) return null;
  return o&&o!==true?{...(home||SKIRTING.usual),...o}:o?home||SKIRTING.usual:home;
}
const skirtingHome=()=>all.skirting?{...SKIRTING.usual,...(all.skirting===true?{}:all.skirting)}:null;
const skirtingCovered=f=>wallFinishKind(f)&&!(f.from>0)&&(wallFinishKind(f)[4]>=SKIRTING.over||SKIRTING.formed.includes(f.kind)||f.glow||wfIsBoard(f));
function skirtingLess(runs){
  const fitted=(plan.items||[]).filter(o=>o.at?.length===4&&(SKIRTING.fitted.includes(o.type)||o.type==='cupboard'&&o.parametric)&&!o.above_floor).map(o=>{
    const [x,y,b,d]=o.at, c=[(x+b)/2,(y+d)/2];
    return posedBox([...c,o.angle||0],[x-c[0],y-c[1],b-c[0],d-c[1]]);
  });
  return runs.flatMap(([x0,d0,x1,d1,low,high])=>{
    const long=Math.hypot(x1-x0,d1-d0), t=[(x1-x0)/long,(d1-d0)/long], p=[x0-t[1]*SKIRTING.reach,d0+t[0]*SKIRTING.reach];
    let spans=[[0,long]];
    for(const ring of fitted){
      const cut=wfClip(ring,p,t,0,long);
      if(cut&&cut[1]-cut[0]>=1) spans=spans.flatMap(([u,v])=>[[u,Math.min(v,cut[0])],[Math.max(u,cut[1]),v]].filter(([a,b])=>b-a>=5));
    }
    return spans.map(([a,b])=>[...[x0+t[0]*a,d0+t[1]*a,x0+t[0]*b,d0+t[1]*b].map(tenth),low,high]);
  });
}
// What the 3D view and a tour made here draw, as data() in skirting.py gives it.
function skirtingData(){
  const home=skirtingHome(), rooms=plan.rooms.map(room=>({room,s:skirtingOf(room,home)})).filter(q=>q.s), out=new Map();
  if(!rooms.length) return [];
  const list=[...rooms.map(({room,s})=>({room:room.name,to:s.height})),...(plan.wall_finishes||[]).filter(skirtingCovered)];
  wallFinishRuns(Infinity,list).slice(0,rooms.length).forEach((q,i)=>{
    const {room,s}=rooms[i], low=room.level||0, runs=skirtingLess(q.runs.filter(r=>r[4]===low&&r[5]-r[4]>=20));
    if(!runs.length) return;
    const color=s.color.toLowerCase(), key=[s.style,color,s.depth].join();
    if(!out.has(key)) out.set(key,{style:s.style,color,deep:s.depth,runs:[]});
    out.get(key).runs.push(...runs);
  });
  return [...out.values()];
}
const skirtingLength=()=>skirtingData().reduce((n,s)=>n+s.runs.reduce((n,r)=>n+Math.hypot(r[2]-r[0],r[3]-r[1]),0),0)/1000;

// ---------- the settings: for the whole home, or for one room that differs from it
const skirtingRoomNow=()=>skirtingRoom?plan.rooms.find(r=>String(r.name)===skirtingRoom):undefined;
function syncSkirting(){
  if(skirtingRoom&&!skirtingRoomNow()) skirtingRoom='';
  const room=skirtingRoomNow(), home=skirtingHome(), now=room?skirtingOf(room,home):home, own=room&&room.skirting!==undefined;
  $('skirtingRoom').innerHTML='<option value="">The whole home</option>'+plan.rooms.filter(r=>!balconyOf(r)&&!openToSky(r)).map(r=>'<option value="'+escapeText(r.name)+'">'+escapeText(r.name+(r.skirting===undefined?'':r.skirting===false?' · None':' · Its own'))+'</option>').join('');
  $('skirtingRoom').value=skirtingRoom;
  $('skirtingStyle').innerHTML=(room?'<option value="home">As the whole home</option>':'')+'<option value="none">None</option>'+Object.entries(SKIRTING.styles).map(([key,name])=>'<option value="'+key+'">'+name+'</option>').join('');
  $('skirtingStyle').value=room&&!own?'home':now?now.style:'none';
  $('skirtingMore').hidden=!now||room&&!own;
  if(now){$('skirtingHeight').value=now.height;$('skirtingDepth').value=now.depth;$('skirtingColor').value=now.color;}
  const long=skirtingLength();
  $('skirtingNote').textContent=long?(all.floors?'This floor has ':'')+long.toFixed(1)+' m of skirting. It stops at doors, fitted cabinets and tiled walls.':'No skirting'+(all.floors?' on this floor':'')+' yet.';
}
function setSkirting(value,gesture=null){                  // undefined: none for the home, and as the home for a room
  const room=skirtingRoomNow();
  if(!gesture||finishGesture!==gesture) remember();
  finishGesture=gesture;
  if(room){
    const {skirting,...rest}=room;
    plan.rooms[plan.rooms.indexOf(room)]=value===undefined?rest:{...room,skirting:value};
  }else if(value===undefined) delete all.skirting;
  else all.skirting=value;
  refresh();syncSkirting();
}
function setupSkirting(){
  const settings=()=>({...skirtingHome(),...(skirtingRoomNow()?skirtingOf(skirtingRoomNow()):{})});
  $('skirtingRoom').onchange=e=>{finishGesture=null;skirtingRoom=e.target.value;syncSkirting();};
  $('skirtingStyle').onchange=e=>{
    const v=e.target.value;
    setSkirting(v==='home'?undefined:v==='none'?(skirtingRoomNow()?false:undefined):{...SKIRTING.usual,...settings(),style:v});
  };
  for(const [id,key] of [['skirtingHeight','height'],['skirtingDepth','depth']]) $(id).onchange=e=>{
    const [low,high]=SKIRTING.limits[key], v=Math.round(Number(e.target.value));
    if(!(v>=low&&v<=high)){$('skirtingNote').textContent='Choose '+low+' to '+high+' mm.';return;}
    setSkirting({...SKIRTING.usual,...settings(),[key]:v});
  };
  $('skirtingColor').oninput=e=>setSkirting({...SKIRTING.usual,...settings(),color:e.target.value},e.target);
  $('skirtingColor').onchange=()=>{finishGesture=null;};
}
