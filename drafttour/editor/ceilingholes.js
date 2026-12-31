// Openings in a ceiling and the roof over it, and windows whose glass goes on into the ceiling. The same sums as drafttour/ceilingholes.py: keep the two alike.
const SKY={up:80,mostUp:1500,small:200,large:12000,rim:50,wide:45,lid:150,over:[300,6000]};
const skyRing=o=>{const [a,,c,e]=o.at, b=o.at[1];return shapePoints(o.shape||[[0,0],[1,0],[1,1],[0,1]],c-a,e-b).map(([x,y])=>[tenth(a+x),tenth(e-y)]);};   // its top is the top of the plan
const skyLook=(o,wide=o.frame_width??SKY.wide)=>({wide,...(o.frame&&{frame:o.frame}),...(o.glass in GLAZING&&o.glass!=='clear'&&{glass:o.glass}),...(o.glass==='none'&&{hatch:1})});
// What is wrong with the settings of one itself.
function skyFault(o){
  const [a,b,c,e]=o.at, wide=o.frame_width??SKY.wide;
  if(![a,b,c,e].every(Number.isFinite)||Math.min(c-a,e-b)<SKY.small||Math.max(c-a,e-b)>SKY.large) return `An opening is from ${SKY.small} to ${SKY.large} mm wide and deep`;
  if(!((o.up??SKY.up)>=0&&(o.up??SKY.up)<=SKY.mostUp)) return `The glass is from 0 to ${SKY.mostUp} mm above the roof`;
  if(!(wide>=20&&wide<=150)) return 'The frame must be from 20 to 150 mm wide';
  const cols=paneShares(o.columns).length, rows=paneShares(o.rows).length;
  if(o.glass!=='none'&&(c-a-wide*(cols+1)<100*cols||e-b-wide*(rows+1)<100*rows)) return 'Its panes are less than 100 mm. Take fewer, or a thinner frame';
  return o.shape?outlineFault(o.shape,c-a,e-b,wide):'';
}
function skyOwn(o,i){
  const [a,b,c,e]=o.at, wide=o.frame_width??SKY.wide, half=wide/2, bar=q=>[[leftTurning(boxRing(q))]];
  return {i,hole:[[leftTurning(skyRing(o))]],up:o.up??SKY.up,look:skyLook(o),bars:o.glass==='none'?[]:[...splitPanes(c-a,paneShares(o.columns),wide).slice(1,-1).map(u=>bar([a+u-half,b,a+u+half,e])),...splitPanes(e-b,paneShares(o.rows),wide).slice(1,-1).map(u=>bar([a,b+u-half,c,b+u+half]))]};
}
function skyOfWindow(o,w,free){                                     // from the middle of its wall into the room
  const side=windowFacing(o,free);if(typeof side==='string') return null;
  const q=flat(o)?{at:flat(o)}:upright(o), {k,v,at:[a,b,c,e]}=side, design=windowDesign(o,...windowHeights(o),free,windowCorners(plan.windows||[])[w]), [s0,s1,u0,u1]=v?[a,c,b,e]:[b,e,a,c], mid=(s0+s1)/2, face=k>0?s1:s0, end=face+k*o.over;
  const P=(u,s)=>{const p=v?[s,u]:[u,s];return q.pose?posed(q.pose,p):p;}, area=(p,r,s,t)=>[[leftTurning([P(p,s),P(r,s),P(r,t),P(p,t)])]], wide=design?.wide??SKY.wide;
  return {w,hole:area(u0,u1,mid,end),up:SKY.up,front:[P(u0,mid),P(u1,mid)],wall:area(u0,u1,mid,face),bars:(design?.us||[]).slice(1,-1).map(u=>area(u0+u-wide/2,u0+u+wide/2,mid,end)),look:skyLook({frame:o.frame,glass:o.glass},wide)};
}
const skyWindow=o=>o.over!==undefined&&!isHatch(o)&&!o.shape&&!o.arch;
function onFloor(i,fn){                                             // with another floor as the one that is open
  const saved={floor,M,plan};
  try{floor=i;M=models[i];plan=planAt(i);return fn();}finally{({floor,M,plan}=saved);}
}
function skyHoles(i){
  const level=planAt(i), windows=(level.windows||[]).filter(skyWindow);
  return [...(level.ceiling_openings||[]).flatMap((o,n)=>skyFault(o)?[]:[skyOwn(o,n)]),...(windows.length?onFloor(i,()=>{const free=curtainFree();return level.windows.flatMap((o,n)=>skyWindow(o)?skyOfWindow(o,n,free)||[]:[]);}):[])];
}
const skyKey=i=>{const l=planAt(i), w=(l.windows||[]).filter(skyWindow);return l.ceiling_openings?.length||w.length?JSON.stringify([l.ceiling_openings,w,all.window_style,all.outside?.roof,models.length,models[i+1]&&planAt(i+1).outline]):'';};
function skyRoof(i){                                                // the faces of the roof right over this floor
  if(!all.outside||i!==roofLevel(all.outside,models.length)) return null;
  try{return roofFaces(all.outside,planAt(i));}catch{return null;}
}
const skyBase=new WeakMap();                                        // the ceilings of a floor before they are cut
// The ceilings with these openings cut out, the shafts, what the tour draws, and why some of them cannot be
function skyCut(i,holes){
  const m=models[i], base=skyBase.get(m), out={roof:base.roof,tops:base.tops,rises:[...base.rises],skyholes:[],wrong:[]}, roof=skyRoof(i), above=models[i+1]&&[[leftTurning(models[i+1].outline)]];
  const faces=(roof?.faces||[]).map(f=>({shape:f.polys,plane:[roof.base+roof.thick+f.plane[0],f.plane[1],f.plane[2]]})), within=(q,s)=>regionArea(cutRegion(q,[s]))<Math.max(100,regionEdges(q).reduce((n,[a,b])=>n+gapTo(a,b),0));
  holes.forEach((o,n)=>{
    const no=text=>out.wrong.push({o,text}), room=o.wall?cutRegion(o.hole,[o.wall]):o.hole, top=base.tops.find(t=>within(room,t.polys));
    const under=top?.plane||(within(room,base.roof)?[m.ceil,0,0]:null);
    if(!under) return no('It has to lie in one room, away from its walls, and under one slope of the ceiling'+(o.wall?'. Let the glass reach less far':''));
    if(above&&regionArea(sharedRegion(o.hole,above))>100) return no('There is a floor above it. It can only open where the roof is right over this floor');
    if(holes.slice(0,n).some(q=>regionArea(sharedRegion(growRegion(o.hole,2*SKY.rim,true),q.hole))>1)) return no(`It is less than ${2*SKY.rim} mm from another one`);
    let over=faces.find(f=>within(o.hole,f.shape))?.plane;
    if(!over&&faces.some(f=>regionArea(sharedRegion(o.hole,f.shape))>100)) return no('The roof over it has a ridge or an edge there. Keep it under one slope');
    over||=top?[top.plane[0]+SKY.lid,top.plane[1],top.plane[2]]:[m.ceil+SKY.lid,0,0];
    const lid=[over[0]+o.up,over[1],over[2]], ring=o.hole[0][0];
    if(ring.some(p=>planeHeight(lid,p)<planeHeight(under,p)+20)) return no('The roof over it is lower than its ceiling');
    out.tops=out.tops.map(t=>({...t,polys:cutRegion(t.polys,[room])})).filter(t=>t.polys.length);out.roof=cutRegion(out.roof,[room]);
    if(o.front) out.rises=out.rises.flatMap(r=>riseBeside(r,o.hole));     // the strip of wall between the window and a higher ceiling
    for(const [a,b] of regionEdges(o.hole)){
      if(o.front&&[a,b].every(p=>segmentGap(p,...o.front)<1)) continue;     // glass
      const put=t=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t], walled=o.wall?lineIn(o.wall,a,b).filter(([s,t])=>(t-s)*gapTo(a,b)>1):[], free=walled.length?[[0,walled[0][0]],[walled.at(-1)[1],1]]:[[0,1]];
      for(const [list,p] of [[free,under],[walled,[m.ceil,0,0]]]) for(const [s,t] of list){
        const c=put(s), e=put(t);if(gapTo(c,e)<1) continue;
        out.rises.push([...c,...e,planeHeight(p,c),planeHeight(p,e),planeHeight(lid,e),planeHeight(lid,c)].map(tenth));
      }
    }
    out.skyholes.push({ring:ring.map(p=>p.map(tenth)),plane:[+lid[0].toFixed(2),+lid[1].toFixed(7),+lid[2].toFixed(7)],rim:regionRound(cutRegion(growRegion(o.hole,SKY.rim),[o.hole])),high:o.up,
      ...(o.look.hatch?{hatch:1}:{frame:regionRound(joinRegions([cutRegion(o.hole,[growRegion(o.hole,-o.look.wide)]),...o.bars.map(b=>sharedRegion(b,o.hole))]))}),...(o.look.frame&&{color:o.look.frame}),...(o.look.glass&&{glass:o.look.glass}),
      ...(o.front&&{front:[...o.front.map(p=>p.map(tenth)),m.ceil]})});
  });
  return out;
}
function riseBeside(r,hole){                                        // what is left of an upright face [x, d, x, d, four heights] beside an opening
  const a=r.slice(0,2), b=r.slice(2,4), long=gapTo(a,b), inner=lineIn(hole,a,b).filter(([s,t])=>(t-s)*long>1&&regionHas(hole,...[0,1].map(k=>a[k]+(b[k]-a[k])*(s+t)/2)));
  if(!inner.length) return [r];
  const at=(p,q,k)=>tenth(p+(q-p)*k), out=[];let from=0;
  for(const [s,t] of [...inner,[1,1]]){if((s-from)*long>1) out.push([at(r[0],r[2],from),at(r[1],r[3],from),at(r[0],r[2],s),at(r[1],r[3],s),at(r[4],r[5],from),at(r[4],r[5],s),at(r[7],r[6],s),at(r[7],r[6],from)]);from=t;}
  return out;
}
function syncSky(i){                                                // after syncCeilings() has made the ceilings anew
  const m=models[i], holes=skyHoles(i);
  delete m.skyholes;
  if(!holes.length){skyBase.delete(m);return;}
  skyBase.set(m,{roof:m.roof,tops:m.tops||[],rises:m.rises||[]});
  const {roof,tops,rises,skyholes}=skyCut(i,holes);
  Object.assign(m,{roof:regionRound(roof),rises,skyholes});
  if(m.tops) m.tops=tops.map(t=>({...t,polys:regionRound(t.polys)}));
}
// The roof of the outside has them too
function skyThroughRoof(data){
  const i=roofLevel(all.outside,models.length), holes=(models[i]?.skyholes||[]).map(q=>[[leftTurning(q.ring)]]);
  if(!data?.roof||!holes.length) return data;
  const cut=polys=>regionRound(cutRegion(polys,holes));
  return {...data,roof:{...data.roof,faces:data.roof.faces.map(f=>({...f,polys:cut(f.polys),...(f.tiles&&{tiles:cut(f.tiles)})}))}};
}
// Why this one cannot be where it is, or nothing. at: { i } for an opening of the ceiling, { w } for a window. value: as it would become
function skyProblem(at,value){
  const own=at.i!==undefined, wrong=own?skyFault(value):'';
  if(wrong) return wrong;
  if(!skyBase.has(M)) skyBase.set(M,{roof:M.roof,tops:M.tops||[],rises:M.rises||[]});
  const mine=own?skyOwn(value,at.i):skyOfWindow(value,at.w,curtainFree()), rest=skyHoles(floor).filter(q=>own?q.i!==at.i:q.w!==at.w);
  return mine?skyCut(floor,[...rest,mine]).wrong.find(q=>q.o===mine)?.text||'':'';
}
function overProblem(o,i){                                          // of a window whose glass goes on into the ceiling
  if(o.over===undefined) return '';
  if(isHatch(o)||o.shape||o.arch) return 'Glass that goes on into the ceiling needs a window with glass and a straight top';
  if(!(o.over>=SKY.over[0]&&o.over<=SKY.over[1])) return `The glass goes from ${SKY.over[0]} to ${SKY.over[1]} mm into the ceiling`;
  if(windowHeights(o)[1]!==M.ceil) return 'The top of this window has to be the ceiling at '+M.ceil+' mm';
  return i===undefined?'':skyProblem({w:i},o);
}
const inSky=f=>{const holes=skyHoles(floor).map(q=>growRegion(q.hole,80,true)), points=f.line?[f.line.slice(0,2),f.line.slice(2)]:f.at.length===2?[f.at]:[f.at.slice(0,2),f.at.slice(2)];return holes.some(q=>regionHas(q,...points[0])||(points[1]&&lineIn(q,...points).length>0));};
// ---------- on the plan: dashed, as what lies above the cut
const skyPath=region=>region.map(q=>q.map(r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z').join('')).join('');
function skyInk(){
  const holes=skyHoles(floor);
  return holes.length?'<g pointer-events="none" fill="none" stroke="#297da1" stroke-width="12" stroke-dasharray="90 60">'+holes.map(q=>`<path${q.look.hatch?'':' fill="#297da1" fill-opacity=".08"'} d="${skyPath(q.hole)}"/>`+q.bars.map(b=>`<path stroke-width="6" d="${skyPath(sharedRegion(b,q.hole))}"/>`).join('')).join('')+'</g>':'';
}
// ---------- its fields. The place and the size are with those of the other shapes, in structure.js
function skyFields(a){
  const own=Array.isArray(a.shape), glass=a.glass!=='none', text=(v=1)=>Array.isArray(v)?v.join(', '):v, wrong=skyProblem({i:current().i},a);
  return '<label>Shape<select id="skyShape"><option value="">Rectangle</option>'+Object.entries({...WINDOW_SHAPES,own:'My own outline'}).map(([k,t])=>`<option value="${k}"${k===(own?'own':a.shape)?' selected':''}>${t}</option>`).join('')+'</select></label>'+
    (a.shape&&!outlineFault(a.shape,a.at[2]-a.at[0],a.at[3]-a.at[1],1)?shapePicture(a):'')+
    '<label>Glass<select id="skyGlass">'+Object.entries({...GLAZING,none:'No glass, only an opening'}).map(([k,t])=>`<option value="${k}"${k===(a.glass||'clear')?' selected':''}>${t}</option>`).join('')+'</select></label>'+
    (glass?`<div class="numbers"><label>Columns<input id="skyCols" value="${text(a.columns)}" title="A number, or how wide each is: 1, 2, 1"></label><label>Rows<input id="skyRows" value="${text(a.rows)}" title="A number, or how deep each is from the top of the plan: 1, 3"></label></div>`:'')+
    `<div class="numbers"><label>Frame colour<input id="skyFrame" type="color" value="${escapeText(a.frame||'#1d1d1e')}"></label>`+(glass?`<label>Frame width<input id="skyWide" type="number" data-mm step="any" min="20" max="150" value="${a.frame_width??SKY.wide}"></label>`:'')+'</div>'+
    `<label>${glass?'Glass':'Edge'} above the roof<input id="skyUp" type="number" data-mm step="any" min="0" max="${SKY.mostUp}" value="${a.up??SKY.up}"></label>`+(wrong?`<p class="note" role="alert" id="skyWrong">${escapeText(wrong)}</p>`:'');
}
function paneNumbers(text){                                         // 3, or 1, 2, 1. Nothing when it is neither
  const v=text.split(/[,;\s]+/).filter(Boolean).map(Number);
  return v.length&&v.length<=12&&v.every(n=>n>0&&Number.isFinite(n))&&(v.length>1||Number.isInteger(v[0])&&v[0]<=12)?v.length>1?v:v[0]:undefined;
}
function wireSky(){
  const set=(change)=>{                                             // refused here when it cannot be built, not when the plan is saved
    const o=current(), next=structuredClone(o.obj);change(next);
    const wrong=skyFault(next);if(wrong){refresh();$('hint').textContent=wrong;return;}
    edit(()=>putStruct('sky',o.i,next));
  }, on=(id,fn)=>{if($(id)) $(id).onchange=()=>set(a=>fn(a,$(id)));}, put=(a,k,v,usual)=>{if(v===usual||v===undefined) delete a[k];else a[k]=v;};
  on('skyShape',(a,el)=>put(a,'shape',el.value==='own'?ownOutline(a):el.value,''));
  on('skyGlass',(a,el)=>{put(a,'glass',el.value,'clear');if(el.value==='none') for(const k of ['columns','rows']) delete a[k];});
  for(const [id,k] of [['skyCols','columns'],['skyRows','rows']]) on(id,(a,el)=>{const v=paneNumbers(el.value);if(v!==undefined) put(a,k,v,1);});
  on('skyFrame',(a,el)=>put(a,'frame',el.value));
  on('skyWide',(a,el)=>put(a,'frame_width',el.valueAsNumber,SKY.wide));on('skyUp',(a,el)=>put(a,'up',el.valueAsNumber,SKY.up));
  wireShapePicture();
}
