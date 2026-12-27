// Curtains and blinds on windows and glass doors. The same sums as drafttour/curtains.py: keep the two alike.
const CURTAINS={'':'None',drapes:'Heavy curtains',sheer:'Thin curtains',both:'Thin and heavy curtains',blind:'Roller blind'};
const CURTAIN_SHUT={drapes:0,sheer:1,both:0,blind:.4};
const curtainSet=a=>typeof a.curtains==='string'?{kind:a.curtains}:a.curtains;
const glassDoor=a=>a.glass??!!(a.slide==='panel'||!(a.finish||a.color)&&(onGlass(a)||!a.fold&&a.double)); // a finish or a colour makes it solid
function curtainFree(){ // is a point on the floor of a room, and not in a wall or under the sky
  const rooms=plan.rooms.filter(r=>!r.balcony&&!openToSky(r)), {boxes,parts}=openWalls([]);
  const solid=[...boxes.map(([x,y,b,d])=>[[x,y],[b,y],[b,d],[x,d]]),...parts.map(({pose,box})=>posedBox(pose,box))];
  return p=>rooms.some(r=>inRoom(r,p))&&!solid.some(ring=>insideRing(ring,p));
}
// Where they hang, in the opening's own directions, or why they cannot.
function curtainPlace(o,sill,head,free){
  const c={drawn:CURTAIN_SHUT[curtainSet(o).kind],to:'floor',...curtainSet(o)}, q=flat(o)?{...o,at:flat(o)}:upright(o), [a,b,x1,d1]=q.at, v=!q.pose&&(o.swing?!!unit[o.swing][0]:vertical(q.at));
  const turn=(q.pose?.[2]||0)*Math.PI/180, put=(x,d)=>q.pose?[q.pose[0]+x*Math.cos(turn)-d*Math.sin(turn),q.pose[1]+x*Math.sin(turn)+d*Math.cos(turn)]:[x,d];
  const [mid,half,start,long]=v?[(a+x1)/2,(x1-a)/2,b,d1-b]:[(b+d1)/2,(d1-b)/2,a,x1-a];
  const spot=(u,k)=>v?put(mid+k*(half+60),start+u):put(start+u,mid+k*(half+60));
  let sides=[1,-1].filter(k=>free(spot(long/2,k)));
  if(c.side){
    const t=v?[1,0]:q.pose?[-Math.sin(turn),Math.cos(turn)]:[0,1], toward=dot(unit[c.side],t);
    if(Math.abs(toward)<.2) return `Curtains cannot hang ${c.side} of it, that is along the wall`;
    sides=[toward>0?1:-1];
    if(!free(spot(long/2,sides[0]))) return `There is no room ${c.side} of it to hang curtains in`;
  }
  if(!sides.length) return 'There is no room beside it to hang curtains in';
  if(sides.length>1) return 'There is a room on both sides. Choose where the curtains hang';
  const [k]=sides, past=c.kind==='blind'?50:150, reach=(u,n)=>{let r=0;while(r<past&&free(spot(u+n*(r+10),k))) r+=10;return r;};
  const u0=-reach(0,-1), u1=long+reach(long,1), high=Math.min(...[0,long].map(u=>ceilingOver(spot(u,k))));
  const top=c.kind==='blind'?Math.min(high,head+80):high-head<=600?high:head+200;
  const foot=Math.max(...[0,long].map(u=>heightIn(uneven(),...spot(u,k))));
  const low=c.kind==='blind'?head-c.drawn*(head-sill):c.to==='sill'?Math.max(foot+15,sill-150):foot+15;
  return {pose:q.pose||null,at:q.at,v,k,half,u0:Math.round(u0),u1:Math.round(u1),top,low,kind:c.kind,drawn:c.drawn,color:c.color};
}
function curtainProblem(o,key,free=curtainFree()){
  const q=curtainPlace(o,...curtainHeights(o,key),free);
  if(typeof q==='string') return q;
  if(key!=='doors') return '';
  if(!glassDoor(o)) return 'Curtains are for a glass door';
  const s=unit[(flat(o)?o:upright(o)).swing];
  return !['panel','pocket'].includes(o.slide)&&s[0]+s[1]===q.k?'This door opens into its curtains. Use Other side, or let it slide':'';
}
const curtainHeights=(o,key)=>key==='doors'?(b=>[b,b+(o.height??M.doorH)])(uneven()?.base[(plan.doors||[]).indexOf(o)]||0):[o.sill??(o.glazed?100:900),o.head??(o.glazed?M.ceil-200:M.doorH)];
function curtainsHung(){
  const hung=['windows','doors'].flatMap(key=>(plan[key]||[]).filter(o=>o.curtains).map(o=>[o,key]));
  if(!hung.length) return [];
  const free=curtainFree();
  return hung.filter(([o,key])=>!curtainProblem(o,key,free)).map(([o,key])=>curtainPlace(o,...curtainHeights(o,key),free));
}
function curtainCloths({kind,drawn,u0,u1}){
  const W=u1-u0,out=[];
  for(const [thin,off,shut] of [...(kind==='sheer'||kind==='both'?[[true,60,kind==='sheer'?drawn:1]]:[]),...(kind==='drapes'||kind==='both'?[[false,kind==='both'?150:60,drawn]]:[])]){
    const folds=Math.max(3,Math.round(W/2/(thin?90:120))), stack=Math.min(W/2,Math.max(120,W*(thin?.08:.14))), wide=stack+shut*(W/2-stack);
    for(const a of [u0,u1-wide]) out.push([a,a+wide,off,folds,thin?18:40-14*shut]);
  }
  return out;
}
function curtainLines(q){ // points along the opening: a wave for each piece of cloth, a straight line for a blind
  const [a,b,x1,d1]=q.at, mid=q.v?(a+x1)/2:(b+d1)/2, start=q.v?b:a, spot=(u,off)=>{const t=mid+q.k*(q.half+off);return (q.v?[t,start+u]:[start+u,t]).map(n=>+n.toFixed(1));};
  return q.kind==='blind'?[[spot(q.u0,30),spot(q.u1,30)]]:curtainCloths(q).map(([p,r,off,folds,deep])=>Array.from({length:folds*6+1},(_,i)=>spot(p+(r-p)*i/(folds*6),off+deep*Math.sin(Math.PI*i/3))));
}
function curtainInk(){ // on the plan, as the drawing has them
  return curtainsHung().map(q=>`<path pointer-events="none" fill="none" stroke="#7d6a86" stroke-width="12"${q.pose?` transform="translate(${q.pose[0]} ${q.pose[1]}) rotate(${q.pose[2]})"`:''} d="${curtainLines(q).map(l=>'M'+l.map(p=>p.join(' ')).join('L')).join('')}"/>`).join('');
}
function curtainData(){ // for a tour made here, with their lines where they stand on the plan
  return curtainsHung().map(q=>{
    const [x,d,turn]=q.pose||[0,0,0], c=Math.cos(turn*Math.PI/180), s=Math.sin(turn*Math.PI/180);
    return {...q,lines:curtainLines(q).map(l=>l.map(([u,t])=>[x+u*c-t*s,d+u*s+t*c].map(Math.round)))};
  });
}
function curtainFields(o){
  if(isHatch(o.obj)) return '';
  if(o.key!=='windows'&&(o.key!=='doors'||!o.obj.curtains&&!glassDoor(o.obj))) return '';
  const c=o.obj.curtains?curtainSet(o.obj):{kind:''}, pick=(id,text,list,value)=>`<label>${text}<select id="${id}">`+list.map(([k,t])=>`<option value="${k}"${k===value?' selected':''}>${t}</option>`).join('')+'</select></label>';
  let out=pick('curtainKind','Curtains',Object.entries(CURTAINS),c.kind);
  if(!c.kind) return out;
  const wrong=curtainProblem(o.obj,o.key), across=['up','down','left','right'].filter(s=>typeof curtainPlace({...o.obj,curtains:{...c,side:s}},...curtainHeights(o.obj,o.key),curtainFree())!=='string');
  out+=`<label>Drawn<input id="curtainDrawn" type="range" min="0" max="100" step="5" value="${Math.round((c.drawn??CURTAIN_SHUT[c.kind])*100)}" aria-label="How far they are drawn, in percent"></label>`;
  if(c.kind!=='sheer') out+=`<label>Curtain colour<input id="curtainColor" type="color" value="${escapeText(c.color||all.palette?.linen||'#e6dfd3')}"></label>`;
  if(c.kind!=='blind'&&o.key==='windows') out+=pick('curtainTo','Hang to',[['floor','The floor'],['sill','Just under the window']],c.to||'floor');
  if(across.length>1||c.side) out+=pick('curtainSide','Which side',[['','The side with a room'],...[...new Set([...across,...(c.side?[c.side]:[])])].map(s=>[s,{up:'Above',down:'Below',left:'Left',right:'Right'}[s]])],c.side||'');
  return out+(wrong?`<p class="note" role="alert" id="curtainWrong">${escapeText(wrong)}</p>`:'');
}
function wireCurtains(){
  if(!$('curtainKind')) return;
  const set=(k,v)=>edit(()=>{
    const a=current().obj, c={...(a.curtains?curtainSet(a):{}),[k]:v};
    if(k==='kind'){delete c.drawn;if(v==='blind')delete c.to;if(v==='sheer')delete c.color;}
    if(!c.kind){delete a.curtains;return;}
    if(c.drawn===CURTAIN_SHUT[c.kind]) delete c.drawn;
    if(c.to==='floor') delete c.to;
    if(!c.side) delete c.side;
    a.curtains=Object.keys(c).length>1?c:c.kind;
  });
  $('curtainKind').onchange=()=>set('kind',$('curtainKind').value);
  if($('curtainDrawn')) $('curtainDrawn').onchange=()=>set('drawn',$('curtainDrawn').valueAsNumber/100);
  if($('curtainColor')) $('curtainColor').onchange=()=>set('color',$('curtainColor').value);
  if($('curtainTo')) $('curtainTo').onchange=()=>set('to',$('curtainTo').value);
  if($('curtainSide')) $('curtainSide').onchange=()=>set('side',$('curtainSide').value);
}
