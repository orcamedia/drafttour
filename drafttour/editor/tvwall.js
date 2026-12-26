// A whole television wall in one go: paint, two reeded panels with a round corner, a cabinet with round ends, the
// television, a light on each panel and hidden light in the ceiling. It is made of ordinary finishes and items, so each piece can be
// changed on its own afterwards. Opened again on the same wall, the dialog reads what is there and puts the new one in its place.
const TV_SIZES=[43,50,55,65,75,85,98], TV_LEAST=2400;
const tvSize=inches=>[inches*22.14,inches*12.45].map(Math.round);          // 16:9, in mm

// The stretches of straight wall in a room that have no door or window: a is their left end as you look at the wall, along the way
// to the right, into the way into the room, and off how far the wall stands from the edge of the room.
function tvStretches(room){
  const walls=wfWalls(), openings=wfOpenings(), out=[];
  for(const [p,q,n] of wfRoomLines(room)){
    if(Math.abs(n[0])>1e-6&&Math.abs(n[1])>1e-6) continue;                              // items stand square, so not on a wall at an angle
    const into=n.map(Math.round), along=[into[1],-into[0]], back=dot([q[0]-p[0],q[1]-p[1]],along)<0, a=back?q:p, b=back?p:q;
    for(const [u0,u1,off,height] of wfFaces(walls,a,b,into)){
      if(height) continue;                                                             // a low wall
      let open=[[u0,u1]];
      for(const o of openings) open=wfWithout(open,wfClip(o.ring,[a[0]-into[0]*40,a[1]-into[1]*40],along,u0,u1));
      for(const [from,to] of open) if(to-from>=TV_LEAST) out.push({a:[a[0]+along[0]*from,a[1]+along[1]*from].map(tenth),along,into,off,long:tenth(to-from),
        face:faces[[[0,1],[1,0],[0,-1],[-1,0]].findIndex(v=>v[0]===into[0]&&v[1]===into[1])]});
    }
  }
  return out;
}
const tvSide={down:'Top wall',left:'Right wall',up:'Bottom wall',right:'Left wall'};
const tvSpot=(w,u0,u1,d0,d1)=>{const p=[u0,d0],q=[u1,d1],at=([u,d])=>[0,1].map(k=>w.a[k]+w.along[k]*u+w.into[k]*(d+w.off)),[a,b]=[at(p),at(q)];
  return [Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])].map(tenth);};
const tvLine=(w,u0,u1)=>[u0,u1].flatMap(u=>[0,1].map(k=>tenth(w.a[k]+w.along[k]*u)));
// Where a rectangle is on a stretch: from and to along it, and how far its back and its front are from the wall.
function tvReach(w,[x,y,b,d]){
  const u=[[x,y],[b,d]].map(p=>dot([p[0]-w.a[0],p[1]-w.a[1]],w.along)).sort((m,n)=>m-n), v=[[x,y],[b,d]].map(p=>dot([p[0]-w.a[0],p[1]-w.a[1]],w.into)-w.off).sort((m,n)=>m-n);
  return [...u,...v];
}
// What stands on a stretch of an earlier television wall, as indices into the plan. Nothing without its cabinet.
function tvFound(w){
  const on=(plan.items||[]).map((o,i)=>{
    if(o.at?.length===2){const [u,,v]=tvReach(w,[...o.at,...o.at]);return {o,i,u0:u,u1:u,back:v};}
    const [u0,u1,back]=tvReach(w,o.at);return {o,i,u0,u1,back};
  }).filter(q=>q.back>-10&&q.u0>-10&&q.u1<w.long+10);
  const cabinet=on.find(({o,back})=>o.type==='cabinet'&&o.parametric?.fronts&&(o.face||'down')===w.face&&back<60);
  if(!cabinet) return null;
  const inside=q=>q.u0>=cabinet.u0-1&&q.u1<=cabinet.u1+1;
  const lights=on.filter(({o,back})=>o.type==='wall_light'&&(o.face||'down')===w.face&&back<60), tv=on.find(q=>q.o.type==='box'&&q.o.material==='screen'&&q.back<80&&inside(q));
  const decor=on.filter(q=>q.o.type==='decor'&&TV_DECOR.includes(q.o.model)&&q.back<700&&inside(q)&&q.o.above_floor>0);
  const finishes=(plan.wall_finishes||[]).map((f,i)=>({f,i})).filter(({f})=>f.line&&String(f.room)===String(w.room)).map(q=>({...q,reach:tvReach(w,q.f.line)}))
    .filter(({reach:[u0,u1,v0,v1]})=>Math.abs(v0+w.off)<60&&Math.abs(v1+w.off)<60&&u1>1&&u0<w.long-1);
  const panels=finishes.filter(({f})=>f.kind==='fluted'&&wfIsBoard(f)), paint=finishes.find(({f,reach:[u0,u1]})=>(f.kind||'paint')==='paint'&&u0<10&&u1>w.long-10);
  return {cabinet,lights,tv,decor,panels,paint};
}
const TV_DECOR=['line_stoneware_vase','line_fruit_bowl'];
const TV_LOOK={wall:'#e6d3bb',panel:'#cdbba5',cabinet:'#e3d3bd',top:'#eeeae3',metal:'brass'};
// What the dialog starts with: the wall that is there, or one that suits the length.
function tvStart(w){
  const found=tvFound(w), width=Math.min(w.long,5700), panel=Math.round(Math.min(900,Math.max(400,width*.16))/10)*10;
  const inner=width-2*panel, fits=TV_SIZES.filter(n=>n<=75&&tvSize(n)[0]<=inner*.62).at(-1)||TV_SIZES[0];
  const s={...TV_LOOK,width,middle:tenth(w.long/2),panels:true,panel,long:Math.min(6000,Math.round((inner+panel*.8)/10)*10),inches:fits,lights:true,under:true,decor:true,led:false};
  if(!found) return s;
  const {cabinet:{o,u0,u1},lights,tv,panels,paint}=found, spec=o.parametric, ends=panels.map(q=>q.reach.slice(0,2));
  const lo=ends.length?Math.min(...ends.map(e=>e[0])):u0, hi=ends.length?Math.max(...ends.map(e=>e[1])):u1, wide=tv&&tv.u1-tv.u0;
  const look=roundFinish(o).parametric;
  return {...s,width:tenth(hi-lo),middle:tenth((lo+hi)/2),panels:!!panels.length,panel:ends.length?tenth(ends[0][1]-ends[0][0]):panel,long:tenth(u1-u0),
    inches:wide?TV_SIZES.reduce((m,n)=>Math.abs(tvSize(n)[0]-wide)<Math.abs(tvSize(m)[0]-wide)?n:m):0,lights:!!lights.length,under:!!spec.light,decor:!!found.decor.length,
    wall:paint?.f.color||s.wall,...(panels[0]?.f.color&&{panelColor:panels[0].f.color}),cabinet:look.color,top:look.top_color,cabinetMade:spec.finish||'',topMade:spec.top_finish||'',
    metal:spec.strip==='black'?'black':'brass'};
}
function tvProblem(w,s){
  const room=s.width-(s.panels?2*s.panel:0);
  for(const [k,name] of [['width','Whole width'],['middle','Middle'],['long','Cabinet width'],...(s.panels?[['panel','Panel width']]:[])]) if(!Number.isFinite(s[k])) return name+' needs a number.';
  if(s.width<1800) return 'The whole width must be 1800 mm or more.';
  if(s.middle-s.width/2<-.5||s.middle+s.width/2>w.long+.5) return 'It reaches past this stretch of wall, which is '+w.long+' mm long. Make it narrower, or move its middle.';
  if(s.panels&&(s.panel<200||room<900)) return 'Each panel must be 200 mm or wider, with 900 mm or more between them.';
  if(s.long<600||s.long>Math.min(6000,s.width)) return 'The cabinet must be between 600 mm and '+Math.min(6000,s.width)+' mm wide.';
  if(s.inches&&tvSize(s.inches)[0]>room-60) return 'The television is wider than the space for it. Choose a smaller one'+(s.panels?', or narrower panels.':'.');
  return '';
}
// How high the wall shows: up to the border of an LED ceiling, when the room has one or gets one.
function tvHigh(room,led){
  const low=editableLights().filter(f=>f.type==='led_ceiling'&&f.form!=='panel'&&f.at&&inRoom(room,middle(f.at))).map(f=>f.drop??DATA.led.drop);
  return M.ceil-Math.max(0,led?DATA.led.drop:0,...low);
}
// What this dialog does not ask for, of the television wall that is there: it stays when the wall is changed, and goes along when it is copied.
function tvLike(w,{cabinet,lights,panels}){
  const {id,at,face,height=420,above_floor:lift=0,parametric:old={},...more}=cabinet.o, [u0,u1,back,front]=tvReach(w,at), {id:own,at:_,face:turned,...lamp}=lights[0]?.o||{};
  const {room,line,corners,to,...panel}=panels[0]?.f||{};
  return structuredClone({deep:front-back,long:u1-u0,height,lift,old,more,...(lights.length&&{lamp}),panel});
}
// A copied television wall on this stretch: in its middle, and smaller where the stretch is short.
function tvFit(w,s){
  const width=Math.min(s.width,w.long), panel=Math.min(s.panel,Math.floor((width-900)/20)*10), panels=s.panels&&panel>=200, room=width-(panels?2*panel:0);
  return {...s,width,middle:tenth(w.long/2),panels,panel:panels?panel:s.panel,long:Math.min(s.long,width),inches:s.inches&&(TV_SIZES.filter(n=>n<=s.inches&&tvSize(n)[0]<=room-60).at(-1)||0)};
}
// The items and finishes of the wall. What was there before keeps the sizes that this dialog does not ask for.
function tvPieces(w,s,room,found=tvFound(w)){
  const high=tvHigh(room,s.led), u=v=>s.middle+v, half=s.width/2, like=s.like||found&&tvLike(w,found), face=w.face==='down'?{}:{face:w.face};
  const deep=like?.deep??450, height=like?.height??420, lift=like?.lift??180, top=lift+height;
  const old=like?.old||{}, radius=Math.min(old.radius??180,deep-20), same=like&&Math.abs(like.long-s.long)<1;
  const fronts=same?old.fronts:Math.max(1,Math.min(10,Math.floor(s.long/Math.max(200,radius+20)),Math.round(s.long/680)));
  const as=(q,item)=>q?.o.id===undefined?item:{...item,id:q.o.id}; // what takes the place of a piece that was here is that piece
  const {finish:f1,top_finish:f2,...kept}=old, made={...(s.cabinetMade&&{finish:s.cabinetMade}),...(s.topMade&&{top_finish:s.topMade})};
  const items=[as(found?.cabinet,{...like?.more,type:'cabinet',at:tvSpot(w,u(-s.long/2),u(s.long/2),0,deep),...face,height,above_floor:lift,
    parametric:{...kept,...made,fronts,radius,top:old.top??40,color:s.cabinet,top_color:s.top,strip:s.metal,light:s.under&&lift>=40}})];
  if(!lift) delete items[0].above_floor;
  if(s.inches){
    const [wide,tall]=tvSize(s.inches), low=Math.round(Math.min(Math.max(top+90,1150-tall/2),high-tall-100));
    items.push(as(found?.tv,{type:'box',at:tvSpot(w,u(-wide/2),u(wide/2),0,55),...face,height:tall,above_floor:low,material:'screen',walk_through:true}));
  }
  if(s.lights){
    const lamp=like?.lamp, tall=lamp?.height??DATA.wallLights.usual.height, low=Math.max(0,Math.min(lamp?.above_floor??DATA.wallLights.usual.above_floor,high-tall-250));
    const lamps=(found?.lights||[]).toSorted((a,b)=>a.u0-b.u0), {metal,...rest}=lamp||{type:'wall_light'}, off=s.panels?half-s.panel/2:Math.min(half-60,(s.inches?tvSize(s.inches)[0]/2:0)+300);
    if(low!==DATA.wallLights.usual.above_floor) rest.above_floor=low;
    for(const k of [-1,1]) items.push(as(lamps[k<0?0:1],{...rest,at:tvSpot(w,u(k*off)-30,u(k*off)+30,0,110),...face,...(s.metal==='brass'?{}:{metal:s.metal})}));
  }
  if(s.decor) for(const [model,k] of [[TV_DECOR[0],-.36],[TV_DECOR[1],.36]]){
    const [x,y,b,d]=tvSpot(w,u(s.long*k),u(s.long*k),deep*.5,deep*.5);items.push(as(found?.decor.find(q=>q.o.model===model),{type:'decor',at:[x,y],model,above_floor:top}));
  }
  const finishes=[{room:room.name,line:tvLine(w,0,w.long),kind:'paint',color:s.wall}];
  if(s.panels) for(const k of [-1,1]) finishes.push({...like?.panel,room:room.name,line:tvLine(w,...(k<0?[u(-half),u(-half)+s.panel]:[u(half)-s.panel,u(half)])),
    kind:'fluted',color:s.panelColor||TV_LOOK.panel,corners:k<0?'top_right':'top_left',edge:s.metal,...(high<M.ceil?{to:high}:{})});
  return {items,finishes};
}
// A border with hidden light around a room of one rectangle, with spots over the wall. The lights that were placed by themselves in it go.
const tvLedFits=room=>room.rects?.length===1&&!room.shape&&!curvesHere(room)&&Math.min(room.rects[0][2]-room.rects[0][0],room.rects[0][3]-room.rects[0][1])>=2000&&
  !editableLights().some(f=>f.type==='led_ceiling'&&overlaps(f.at,room.rects[0]));
function tvCeiling(w,s,room){
  const at=room.rects[0], here=f=>{const p=f.at||[(f.line[0]+f.line[2])/2,(f.line[1]+f.line[3])/2];return p[0]>at[0]&&p[0]<at[2]&&p[1]>at[1]&&p[1]<at[3];};
  plan.fittings??=editableLights().filter(f=>!here(f)||f.type==='aircon');
  plan.fittings.push({type:'led_ceiling',at:at.slice(),width:DATA.led.width,drop:DATA.led.drop});
  for(const k of [-1,0,1]) plan.fittings.push({type:'downlight',at:tvSpot(w,s.middle+k*s.width*.36,s.middle+k*s.width*.36,250,250).slice(0,2)});
}
// Things that stand where the cabinet comes.
const tvInTheWay=(w,at,found)=>(plan.items||[]).filter((o,i)=>o.at.length===4&&!['rug','decor','wall_light'].includes(o.type)&&!o.above_floor&&found?.cabinet.i!==i&&overlaps(o.at,at));
function tvPicture(w,s,room){                                                          // the wall as you look at it
  const {items,finishes}=tvPieces(w,s,room), H=tvHigh(room,s.led), colour={brass:'#b8924f',black:'#1d1d1e'}[s.metal];
  const box=(u0,u1,z0,z1,fill,more='')=>`<rect x="${u0}" y="${H-z1}" width="${u1-u0}" height="${z1-z0}" fill="${escapeText(fill)}" ${more}/>`;
  let art=box(0,w.long,0,H,s.wall);
  for(const f of finishes.slice(1)){
    const [u0,u1]=tvReach(w,f.line), r=Math.min(f.radius??WALL_FINISH.radius,u1-u0), right=f.corners==='top_right';
    art+=`<path d="${right?`M${u0} ${H}V0H${u1-r}A${r} ${r} 0 0 1 ${u1} ${r}V${H}Z`:`M${u1} ${H}V0H${u0+r}A${r} ${r} 0 0 0 ${u0} ${r}V${H}Z`}" fill="${escapeText(f.color)}" stroke="${colour}" stroke-width="14"/>`;
    for(let u=u0+60;u<u1-20;u+=60) art+=`<path d="M${u} ${(right?u>u1-r:u<u0+r)?r-Math.sqrt(Math.max(0,r*r-(right?u-u1+r:u0+r-u)**2)):0}V${H}" stroke="#0002" stroke-width="10"/>`;
  }
  for(const o of items){
    const [u0,u1]=o.at.length===4?tvReach(w,o.at):[], z=o.above_floor??(o.type==='wall_light'?DATA.wallLights.usual.above_floor:0), h=o.height??DATA.wallLights.usual.height;
    if(o.type==='wall_light'){
      const mid=(u0+u1)/2;
      art+=[[z+h,1],[z,-1]].map(([y,k])=>`<path d="M${mid-30} ${H-y}l-130 ${-k*330}h320l-130 ${k*330}Z" fill="#fff3d0" opacity=".5"/>`).join('')+box(u0,u1,z,z+h,colour);
    }else if(o.type==='box') art+=box(u0,u1,z,z+h,'#101214','rx="8"');
    else if(o.type==='cabinet'){
      const p=o.parametric;
      if(p.light) art+=`<ellipse cx="${(u0+u1)/2}" cy="${H-z/2}" rx="${(u1-u0)*.46}" ry="${Math.max(20,z/2)}" fill="#ffe6ad" opacity=".9"/>`;
      art+=box(u0,u1,z,z+h-p.top,p.color)+box(u0,u1,z+h-p.top-18,z+h-p.top,colour)+box(u0,u1,z+h-p.top,z+h,p.top_color);
      for(let k=1;k<p.fronts;k++) art+=box(u0+(u1-u0)*k/p.fronts-4,u0+(u1-u0)*k/p.fronts+4,z,z+h-p.top-18,'#0006');
    }
  }
  const cab=items[0], top=(cab.above_floor||0)+cab.height, [c0,c1]=tvReach(w,cab.at);
  if(s.decor) art+=`<ellipse cx="${(c0+c1)/2-(c1-c0)*.36}" cy="${H-top-110}" rx="75" ry="110" fill="#8a7a66"/><path d="M${(c0+c1)/2+(c1-c0)*.36-140} ${H-top-90}h280a140 90 0 0 1-280 0Z" fill="${colour}"/>`;
  return `<svg aria-hidden="true" viewBox="-20 -20 ${w.long+40} ${H+40}">${art}<path d="M0 ${H}H${w.long}" stroke="#7a6a58" stroke-width="16"/></svg>`;
}
function setupTvWall(){
  const dialog=$('tvDialog'), numbers=['width','middle','panel','long'], ticks=['panels','lights','under','decor','led'], colours={wall:'wall',panelColor:'panel',cabinet:'cabinet',top:'top'};
  const paint=k=>k==='wall'?'tv-wall-colour':'tv-'+k;
  let rooms=[], walls=[], extra={};
  for(const k of ['cabinet','top']){
    $('tv-'+k+'Made').innerHTML=madeOptions('Painted');
    $('tv-'+k+'Made').onchange=()=>{const kind=$('tv-'+k+'Made').value;$('tv-'+k).value=kind?DATA.photos[kind].color:TV_LOOK[k];preview();};
  }
  const room=()=>rooms[$('tv-room').value], wall=()=>walls[$('tv-wall').value];
  dialog.onkeydown=e=>e.stopPropagation();
  $('tv-inches').innerHTML='<option value="0">None</option>'+TV_SIZES.map(n=>`<option value="${n}">${n} inch</option>`).join('');
  function read(){
    const s={...extra,inches:+$('tv-inches').value,metal:$('tv-metal').value,cabinetMade:$('tv-cabinetMade').value,topMade:$('tv-topMade').value};
    for(const k of numbers) s[k]=$('tv-'+k).value===''?NaN:+$('tv-'+k).value;
    for(const k of ticks) s[k]=$('tv-'+k).checked;
    for(const k in colours) s[k]=$(paint(k)).value;
    if(!tvLedFits(room())) s.led=false;
    return s;
  }
  function preview(){
    const s=read(), w=wall(), error=tvProblem(w,s), found=tvFound(w);
    $('tvError').textContent=error;$('tvApply').disabled=!!error;$('tvView').style.opacity=error?.35:1;
    $('tvPanelBox').hidden=!s.panels;$('tvLedBox').hidden=!tvLedFits(room());
    if(error) return false;
    $('tvView').innerHTML=tvPicture(w,s,room());
    const near=tvInTheWay(w,tvPieces(w,s,room()).items[0].at,found);
    $('tvInfo').textContent=near.length?near.map(o=>title(o.type)).join(', ')+(near.length>1?' stand':' stands')+' where the cabinet comes. Move it afterwards.':
      found?'This takes the place of the TV wall that is here now.':'';
    return true;
  }
  function start(){
    fill(tvStart(wall()));
    $('tvCopy').hidden=!tvFound(wall());$('tvPaste').hidden=!copiedWall;$('tvCopies').hidden=$('tvCopy').hidden&&$('tvPaste').hidden;
    $('tvPaste').textContent='Use the copied TV wall'+copySource(copiedWall);
  }
  function fill(s){
    extra=s;
    for(const k of numbers) $('tv-'+k).value=s[k];
    for(const k of ticks) $('tv-'+k).checked=!!s[k];
    for(const k in colours) $(paint(k)).value=s[k]||TV_LOOK[colours[k]];
    for(const k of ['cabinetMade','topMade']) $('tv-'+k).value=s[k]||'';
    $('tv-inches').value=s.inches;$('tv-metal').value=s.metal;$('tvApply').textContent=tvFound(wall())?'Change TV wall':'Add TV wall';
    preview();
  }
  function listWalls(){
    walls=tvStretches(room()).map(w=>({...w,room:room().name})).sort((a,b)=>b.long-a.long);
    const seats=(plan.items||[]).filter(o=>o.type==='sofa'&&o.at.length===4&&inRoom(room(),[(o.at[0]+o.at[2])/2,(o.at[1]+o.at[3])/2])), faced={up:'down',down:'up',left:'right',right:'left'};
    const best=[walls.findIndex(w=>tvFound(w)),walls.findIndex(w=>seats.some(o=>faced[o.face||'down']===w.face))].find(i=>i>=0)??0;
    $('tv-wall').innerHTML=walls.map((w,i)=>`<option value="${i}">${tvSide[w.face]} · ${escapeText(lengthText(w.long))}</option>`).join('');
    $('tv-wall').value=best;start();
  }
  $('tvNew').onclick=()=>{
    rooms=plan.rooms.filter(r=>tvStretches(r).length);
    if(!rooms.length){$('hint').textContent='No room has '+lengthText(TV_LEAST)+' of straight wall without a door or a window';return;}
    const o=current(), at=o?.key==='items'&&[o.x+o.w/2,o.y+o.h/2], best=[r=>at&&inRoom(r,at),r=>tvStretches(r).some(w=>tvFound({...w,room:r.name})),r=>inferUse(String(r.name))==='Lounge'].map(f=>rooms.findIndex(f)).find(i=>i>=0)??0;
    $('tv-room').innerHTML=rooms.map((r,i)=>`<option value="${i}">${escapeText(String(r.name))}</option>`).join('');
    $('tv-room').value=best;listWalls();dialog.showModal();
  };
  $('tvCopy').onclick=()=>{ // as it is on the wall, and not as the fields say
    const w=wall(), found=tvFound(w);
    keepCopy('wall',{look:{...tvStart(w),like:tvLike(w,found)}});
    start();
    $('tvInfo').textContent='Copied. Choose another wall here, or open TV wall in another project.';
  };
  $('tvPaste').onclick=()=>fill(tvFit(wall(),structuredClone(copiedWall.look)));
  $('tv-room').onchange=listWalls;$('tv-wall').onchange=start;$('tvCancel').onclick=()=>dialog.close();
  $('tvForm').oninput=e=>{if(!['tv-room','tv-wall'].includes(e.target?.id)) preview();};
  $('tvForm').onsubmit=e=>{
    e.preventDefault();
    if(!preview()) return;
    const s=read(), w=wall(), r=room(), found=tvFound(w), {items,finishes}=tvPieces(w,s,r,found);
    dialog.close();
    if(layer!=='objects') chooseLayer('objects');
    edit(()=>{
      const gone=new Set(found?[found.cabinet,...found.lights,found.tv,...found.decor].filter(Boolean).map(q=>q.i):[]), off=new Set(found?[found.paint,...found.panels].filter(Boolean).map(q=>q.i):[]);
      plan.items=[...(plan.items||[]).filter((_,i)=>!gone.has(i)),...items];
      plan.wall_finishes=[...(plan.wall_finishes||[]).filter((_,i)=>!off.has(i)),...finishes];
      if(s.led) tvCeiling(w,s,r);
      selected='items-'+(plan.items.length-items.length);
    });
    $('hint').textContent=(found?'TV wall changed':'TV wall added')+' · Open TV wall again to resize it, or select a piece to change it on its own';
  };
}
