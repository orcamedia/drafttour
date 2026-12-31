// Windows with a design of their own, and panels, height and glass of doors. The same sums as drafttour/openings.py: keep the two alike.
const PANES={fixed:'Fixed',left:'Turns, hinges left',right:'Turns, hinges right',top:'Turns, hinges on top',bottom:'Turns, hinges below',slide_left:'Slides left',slide_right:'Slides right',louvre:'Louvre'};
const GLAZING={clear:'Clear',frosted:'Frosted',tinted:'Tinted',ribbed:'Ribbed'};
const WINDOW_KEYS=['columns','rows','opens','frame','frame_width','glass','opens_in','inside'];
const isHatch=o=>o.glass==='none';   // only an opening in the wall, with a sill
const ownWindow=o=>{o=styledWindow(o);return !isHatch(o)&&WINDOW_KEYS.some(k=>k in o);};
const paneShares=(v=1)=>Array.isArray(v)?v:Array(v).fill(1);
function paneGrid(o){ // what every pane does, row by row from the top
  const cols=paneShares(o.columns), rows=paneShares(o.rows); let q=o.opens??'fixed';
  if(typeof q==='string') q=cols.map(()=>q);
  if(q.every(k=>typeof k==='string')){const main=rows.indexOf(Math.max(...rows));q=rows.map((_,j)=>j===main?q:cols.map(()=>'fixed'));}
  return q;
}
function splitPanes(size,parts,wide){
  const free=size-wide*(parts.length+1), all=parts.reduce((a,b)=>a+b,0), out=[wide/2]; let at=wide/2;
  for(const p of parts){at+=wide+free*p/all;out.push(at);}
  return out.map(n=>Math.round(n*10)/10);
}
function windowFacing(o,free){ // the side of the wall where the room is, as facing() in openings.py, or what is wrong
  const q=flat(o)?{at:flat(o)}:upright(o), [a,b,x1,d1]=q.at, v=!q.pose&&vertical(q.at), turn=(q.pose?.[2]||0)*Math.PI/180;
  const put=(x,d)=>q.pose?[q.pose[0]+x*Math.cos(turn)-d*Math.sin(turn),q.pose[1]+x*Math.sin(turn)+d*Math.cos(turn)]:[x,d];
  const [mid,half,start,long]=v?[(a+x1)/2,(x1-a)/2,b,d1-b]:[(b+d1)/2,(d1-b)/2,a,x1-a], spot=k=>v?put(mid+k*(half+60),start+long/2):put(start+long/2,mid+k*(half+60));
  let k;
  if(o.inside){
    const toward=dot(unit[o.inside],q.pose?[-Math.sin(turn),Math.cos(turn)]:v?[1,0]:[0,1]);
    if(Math.abs(toward)<.2) return 'Inside cannot be '+o.inside+', that is along the wall';
    k=toward>0?1:-1;
  }else k=free(spot(1))||!free(spot(-1))?1:-1;
  return {k,v,long,at:q.at};
}
// Where the glass of two windows meets at a corner of the building, as corners() in openings.py: for each window what is left out at its two ends, and the wall under it
function windowCorners(list){
  list=list.map(styledWindow);
  const out=list.map(()=>null), plain=o=>(ownWindow(o)||isHatch(o))&&!o.shape&&!o.arch&&flat(o), wide=o=>isHatch(o)?0:o.frame_width??45, half=30;
  list.forEach((a,i)=>list.forEach((b,j)=>{
    if(i===j||!plain(a)||!plain(b)) return;
    const p=flat(a), q=flat(b), l=Math.abs(p[0]-q[0])<1, t=Math.abs(p[1]-q[1])<1;
    if(vertical(p)||!vertical(q)||isHatch(a)!==isHatch(b)||wide(a)!==wide(b)||windowHeights(a).some((v,k)=>v!==windowHeights(b)[k])||!(l||Math.abs(p[2]-q[2])<1)||!(t||Math.abs(p[3]-q[3])<1)||p[2]-p[0]<=q[2]-q[0]||q[3]-q[1]<=p[3]-p[1]) return;
    for(const [n,end,gone] of [[i,l?0:1,(q[2]-q[0])/2-half],[j,t?0:1,Math.max((p[3]-p[1])/2+half-wide(b),(p[3]-p[1])/2-half)]]) (out[n]||={gone:[0,0],wall:[...flat(list[n])]}).gone[end]=tenth(Math.max(0,gone));
    out[j].wall[t?1:3]=t?p[3]:p[1];
  }));
  return out;
}
function windowDesign(o,sill,head,free,corner){ // as place() in openings.py: numbers for the tour, or what is wrong
  if(!ownWindow(o)) return null;
  o=styledWindow(o);
  const side=windowFacing(o,free);if(typeof side==='string') return side;
  const {k,v,long:whole,at}=side, [g0,g1]=corner?.gone||[0,0], long=whole-g0-g1;
  const same=(k===1)!==v, order=r=>same?[...r]:[...r].reverse(), other=same?{}:{left:'right',right:'left',slide_left:'slide_right',slide_right:'slide_left'};
  const cols=paneShares(o.columns), rows=paneShares(o.rows), wide=o.frame_width??45, high=head-sill;
  if(long-wide*(cols.length+1)<100*cols.length||high-wide*(rows.length+1)<100*rows.length) return 'Its panes are less than 100 mm. Take fewer, or a thinner frame';
  const design={us:splitPanes(long,order(cols),wide).map(u=>tenth(u+g0)),zs:splitPanes(high,rows,wide).map(z=>Math.round((high-z)*10)/10),opens:paneGrid(o).map(r=>order(r).map(w=>other[w]||w)),wide,k,
    ...(corner?{ends:[g0,tenth(whole-g1)]}:{}),...(o.opens_in?{inward:1}:{}),...(o.frame?{frame:o.frame}:{}),...(o.glass&&o.glass!=='clear'?{glass:o.glass}:{})};
  return {...design,...windowLines(at,v,design)};
}
function windowLines([a,b,x1,d1],v,q){ // strokes on the glass, and where panes turn or slide to
  const [s0,s1,start]=v?[a,x1,b]:[b,d1,a], mid=(s0+s1)/2, out=-q.k*(q.inward?-1:1), P=(u,s)=>(v?[s,start+u]:[start+u,s]).map(n=>Math.round(n*10)/10), half=q.wide/2, us=q.us, glass=[], moves=[];
  for(const u of us) for(const e of [-half,half]) if(u+e>0&&u+e<us.at(-1)+half) glass.push([P(u+e,s0),P(u+e,s1)]);
  const high=q.opens.map((_,j)=>q.zs[j]-q.zs[j+1]), main=high.indexOf(Math.max(...high));
  us.slice(1).forEach((u1,i)=>{
    const does=[q.opens[main],...q.opens].map(r=>r[i]).find(w=>w!=='fixed')||'fixed', p0=us[i]+half, p1=u1-half, shift=does.startsWith('slide')?22*q.k:0, face=out<0?s0:s1;
    glass.push([P(p0,mid+shift),P(p1,mid+shift)]);
    if(does==='left'||does==='right'){
      const [hinge,n]=does==='left'?[p0,1]:[p1,-1], L=p1-p0;
      moves.push([P(hinge,face),P(hinge,face+out*L),...Array.from({length:12},(_,j)=>{const t=Math.PI*(j+1)/24;return P(hinge+n*L*Math.sin(t),face+out*L*Math.cos(t));})]);
    }else if(does==='top'||does==='bottom') moves.push([P(p0,face),P(p0,face+out*200),P(p1,face+out*200),P(p1,face)]);
    else if(does.startsWith('slide')){
      const n=does==='slide_left'?-1:1, e=(p0+p1)/2, tip=e+n*150, side=mid+80*q.k+(s1-s0)/2*q.k;
      moves.push([P(e-n*150,side),P(tip,side)],[P(tip-n*60,side-40),P(tip,side),P(tip-n*60,side+40)]);
    }
  });
  return {glassLines:glass,moves};
}
const windowHeights=o=>[o.sill??(o.glazed?100:900),o.head??(o.over!==undefined?M.ceil:o.glazed?M.ceil-200:M.doorH)];
function designsOf(list){ // the design of every window that has one, worked out once
  if(!list.some(ownWindow)) return list.map(()=>null);
  const free=curtainFree(), corners=windowCorners(list);
  return list.map((o,i)=>{const q=windowDesign(o,...windowHeights(o),free,corners[i]);return typeof q==='string'?null:q;});
}
function sashInk(){ // on the plan, over the plain window
  const list=plan.windows||[];
  return designsOf(list).map((q,i)=>{
    if(!q) return '';
    const {pose}=flat(list[i])?{}:upright(list[i]), path=l=>l.map(p=>'M'+p.map(n=>n.join(' ')).join('L')).join('');
    return `<path pointer-events="none" fill="none" stroke="#297da1" stroke-width="12"${pose?` transform="translate(${pose[0]} ${pose[1]}) rotate(${pose[2]})"`:''} d="${path(q.glassLines)+path(q.moves)}"/>`;
  }).join('');
}
function openingProblem(o,key){
  const bent=archProblem(o,key);if(bent) return bent;
  if(key==='windows'){
    const [sill,head]=windowHeights(o);
    if(!(0<=sill&&sill<head&&head<=M.ceil)) return 'Sill and head must fit under the ceiling at '+M.ceil+' mm, with the sill lower';
    const free=curtainFree(), q=windowDesign(o,sill,head,free); return typeof q==='string'?q:shapeProblem(o,q,free)||overProblem(o,plan.windows?.indexOf(o)>=0?plan.windows.indexOf(o):undefined);
  }
  const at=(flat(o)?{at:flat(o)}:upright(o)).at, thick=!o.line&&['left','right'].includes(o.swing)?at[2]-at[0]:at[3]-at[1];
  if(o.height!==undefined&&onGlass(o)) return 'A door in a glass wall is as high as the doors of its floor';
  if(o.height!==undefined&&(o.height<1800||o.height>M.ceil)) return 'The height must be from 1800 mm to the ceiling at '+M.ceil+' mm';
  if(o.slide==='panel'&&thick<Math.max(90,44*doorPanels(o,thick)[1])) return `The wall is ${Math.round(thick)} mm thick. ${doorPanels(o,thick)[1]} tracks need ${Math.max(90,44*doorPanels(o,thick)[1])} mm`;
  return '';
}
function openingFields(o){
  if(!['windows','doors'].includes(o.key)) return '';
  const a=o.obj, wrong=openingProblem(a,o.key), num=(id,text,v,more='')=>`<label>${text}<input id="${id}" type="number" data-mm step="any" value="${v}" ${more}></label>`;
  const pick=(id,text,list,value)=>`<label>${text}<select id="${id}">`+list.map(([k,t])=>`<option value="${k}"${String(k)===String(value)?' selected':''}>${t}</option>`).join('')+'</select></label>';
  let out='';
  if(o.key==='windows'){
    const [sill,head]=windowHeights(a), look=styledWindow(a), styled=!!windowStyleOf(a), own=!styled&&ownWindow(a);
    out='<div class="numbers">'+num('winSill','Sill height',sill,'min="0"')+num('winHead','Top height',head,'min="0"')+'</div>'+pick('winDesign','Panes',[['',styled?'As its style':'Automatic'],['own','My own design'],['none','No glass, only an opening']],isHatch(a)?'none':own?'own':'');
    if(own){
      const text=(v=1)=>Array.isArray(v)?v.join(', '):v, grid=paneGrid(a), cols=grid[0].length;
      out+=`<div class="numbers"><label>Columns<input id="winCols" value="${text(a.columns)}" title="A number, or how wide each is: 1, 2, 1"></label><label>Rows<input id="winRows" value="${text(a.rows)}" title="A number, or how high each is from the top: 1, 3"></label></div>`+
        `<div class="panes" id="winPanes" role="group" aria-label="What each pane does, as you see it from inside" style="display:grid;gap:4px;grid-template-columns:repeat(${Math.min(cols,3)},minmax(0,1fr))">`+
        grid.map((r,j)=>r.map((w,i)=>`<select data-pane="${j},${i}" aria-label="Row ${j+1}, column ${i+1}" title="Row ${j+1}, column ${i+1}">`+Object.entries(PANES).map(([k,t])=>`<option value="${k}"${k===w?' selected':''}>${t}</option>`).join('')+'</select>').join('')).join('')+'</div>';
    }
    if(own||styled){
      out+=        '<div class="numbers">'+`<label>Frame colour<input id="winFrame" type="color" value="${escapeText(look.frame||'#1d1d1e')}"></label>`+num('winWide','Frame width',look.frame_width??45,'min="20" max="150"')+'</div>'+
        pick('winGlass','Glass',Object.entries(GLAZING),look.glass||'clear')+`<label class="check setLine"><input id="winIn" type="checkbox"${a.opens_in?' checked':''}> Opens into the room</label>`;
    }
    if(!isHatch(a)&&!a.shape&&!a.arch) out+=num('winOver','Glass goes on into the ceiling, mm from the wall',a.over??0,'min="0" max="6000"');
  }else{
    const [each,tracks]=doorPanels(a);
    out=num('doorHigh','Height',a.height??M.doorH,'min="1800"')+(a.passage?'':'<label>Made of<select id="doorGlass">'+doorChoices(doorMade(styledDoor(a)),a.slide!=='panel')+'</select></label>')+
      doorTrimFields(a)+(a.passage||glassDoor(a)?'':`<label>Colour, with its frame<input id="doorTint" type="color" value="${escapeText(doorColour(styledDoor(a)))}"></label>`+(a.color?'<button id="doorTintOff">Back to its usual colour</button>':'')+(a.fold?'':pick('doorRelief','Carved',[['','Flat'],...Object.entries(DATA.doorReliefs)],styledDoor(a).relief||'')))+doorPartFields(a);
    if(a.slide==='panel'){
      const halves=a.double?2:1;
      out+='<div class="numbers">'+pick('doorPanels','Panels',[2,3,4,5,6].map(n=>[n*halves,n*halves]),each*halves)+pick('doorTracks','Tracks',Array.from({length:Math.min(each,4)-1},(_,i)=>[i+2,i+2]),tracks)+'</div>'+
        `<p class="note">${(tracks-1)*halves} of ${each*halves} panels slide, ${Math.round((tracks-1)/each*100)}% of the width opens</p>`;
    }
  }
  return windowShapeFields(o)+out+(wrong?`<p class="note" role="alert" id="openingWrong">${escapeText(wrong)}</p>`:'');
}
// Why a window cannot have these heights, or nothing. key: the one that was changed.
function heightProblem(o,key){
  const [sill,head]=windowHeights(o);
  return sill<0?'The sill cannot be below the floor':head>M.ceil?'The top cannot be above the ceiling at '+M.ceil+' mm':
    sill>=head?(key==='sill'?'The sill has to be below the top at '+head:'The top has to be above the sill at '+sill)+' mm':'';
}
function wireOpenings(){
  wireWindowShapes();
  wireDoorTrim();wireDoorParts();
  const on=(id,fn)=>{if($(id)) $(id).onchange=()=>fn($(id));}, set=(k,v,usual)=>edit(()=>{const a=current().obj;if(v===usual)delete a[k];else a[k]=v;});
  const size=(id,k,usual)=>on(id,el=>{if(Number.isFinite(el.valueAsNumber)) set(k,el.valueAsNumber,usual?.());else refresh();});
  const within=(id,k,usual,wrong)=>on(id,el=>{ // a height that cannot be built is refused here, not when the plan is saved
    const v=el.valueAsNumber, no=Number.isFinite(v)?wrong(v):'Use a number';
    if(no){refresh();$('hint').textContent=no;}else set(k,v,usual?.());
  });
  for(const [id,k] of [['winSill','sill'],['winHead','head']]) within(id,k,null,v=>heightProblem({...current().obj,[k]:v},k));
  on('winOver',el=>{
    const v=el.valueAsNumber, next={...current().obj,over:v};delete next.head;
    if(!(v>=0)){refresh();return;}
    if(!v){edit(()=>{delete current().obj.over;});return;}
    const wrong=overProblem(next,current().i);if(wrong){refresh();$('hint').textContent=wrong;return;}
    edit(()=>{const a=current().obj;delete a.head;a.over=v;});
  });
  size('winWide','frame_width',()=>usualLook(current().obj,'frame_width')??45);
  within('doorHigh','height',()=>M.doorH,v=>v<1800||v>M.ceil?'The height must be from 1800 mm to the ceiling at '+M.ceil+' mm':'');
  on('winDesign',el=>edit(()=>{const a=current().obj, look=windowStyleOf(a)?styledWindow(a):{};delete a.style;for(const k of WINDOW_KEYS) delete a[k];if(el.value==='own'){a.columns=2;for(const k of WINDOW_KEYS) if(k in look) a[k]=look[k];}if(el.value==='none'){for(const k of ['glazed','joints','curtains']) delete a[k];delete a.over;a.glass='none';}}));
  for(const [id,k] of [['winCols','columns'],['winRows','rows']]) on(id,el=>{
    const v=el.value.split(/[,;\s]+/).filter(Boolean).map(Number), good=v.length&&v.length<=12&&v.every(n=>n>0&&Number.isFinite(n))&&(v.length>1||Number.isInteger(v[0])&&v[0]<=12);
    if(!good){refresh();$('hint').textContent='Use a number from 1 to 12, or sizes such as 1, 2, 1';return;}
    edit(()=>{const a=current().obj, was=paneGrid(a);a[k]=v.length>1?v:v[0];keepPanes(a,paneShares(a.rows).map((_,j)=>paneShares(a.columns).map((_,i)=>was[j]?.[i]||'fixed')));});
  });
  if($('winPanes')) $('winPanes').onchange=({target:el})=>edit(()=>{const a=current().obj,[j,i]=el.dataset.pane.split(',').map(Number),q=paneGrid(a).map(r=>[...r]);q[j][i]=el.value;keepPanes(a,q);});
  on('winFrame',el=>set('frame',el.value));on('winGlass',el=>set('glass',el.value,usualLook(current().obj,'glass')||'clear'));on('winIn',el=>set('opens_in',el.checked,false));
  on('doorGlass',el=>edit(()=>makeDoor(current().obj,el.value)));
  on('doorTint',el=>set('color',el.value));
  if($('doorTintOff')) $('doorTintOff').onclick=()=>edit(()=>plainDoor(current().obj));
  on('doorRelief',el=>set('relief',el.value||(all.door_style?.relief?'none':''),all.door_style?.relief||''));
  on('doorPanels',el=>edit(()=>{const a=current().obj;delete a.tracks;if(+el.value===(a.double?4:2))delete a.panels;else a.panels=+el.value;}));
  on('doorTracks',el=>edit(()=>{const a=current().obj;delete a.tracks;if(doorPanels(a)[1]!==+el.value)a.tracks=+el.value;}));
}
function keepPanes(a,grid){ // written as short as it can be
  const rows=paneShares(a.rows), main=rows.indexOf(Math.max(...rows)), still=r=>r.every(w=>w==='fixed');
  if(a.columns===undefined) a.columns=1;
  if(grid.every(still)) delete a.opens;
  else a.opens=grid.every((r,j)=>j===main||still(r))?(new Set(grid[main]).size===1?grid[main][0]:grid[main]):grid;
}
