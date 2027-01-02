// Check the layout: what is tight, blocked or in the way on the plan, as numbered pins with a list beside it. Studio measures it
// (drafttour/layoutcheck.py), so an editor file opened from disk does not have it. While the list is open it is measured again after
// each change. How the plan is judged and what was set aside are kept on this computer, for each project, and are not in the plan.
const LAYOUT_LEVELS={problem:['Problem','#a3261b'],better:['Could be better','#8a5a12'],note:['Good to know','#4b5a66']};
const LAYOUT_GROUPS={access:'Safety and access',daily:'What gets in the way every day',more:'What the rooms could give'};
let checkOpen=false,layoutResult=null,layoutChecked='',layoutBusy=false,layoutTimer=null,layoutAt='',layoutFirst=null,layoutWhy='';
let layoutPrefs={judge:'',visitors:'',aside:[],floor:true};
const layoutStore=()=>'drafttour.layout.'+(DATA.studio?.folder||all.name);
const layoutKey=f=>f.key;                                      // the same finding after a small change, from Studio
function keepLayoutPrefs(){try{localStorage.setItem(layoutStore(),JSON.stringify(layoutPrefs));}catch{}}
const layoutFindings=()=>(layoutResult?.findings||[]).filter(f=>!layoutPrefs.aside.includes(layoutKey(f)));
const layoutMeasure=(value,unit)=>unit==='mm'?lengthText(value):unit==='m'&&units==='ft'?Math.round(value*3.28084)+"'":value+(unit?' '+unit:'');
function layoutSize(f){
  if(f.mm===null||!f.good) return '';
  return f.kind==='exit'?layoutMeasure(Math.round(f.mm/1000),'m')+' · aim for at most '+layoutMeasure(f.good/1000,'m'):lengthText(f.mm)+' · aim for '+lengthText(f.good);
}
// The floor coloured by how much room there is to walk, and the pins. Both lie over the plan and are not part of it.
function layoutInk(){
  if(!checkOpen||!layoutResult) return '';
  const px=1/drawing.getScreenCTM().a,ground=layoutPrefs.floor&&layoutResult.floors[floor],list=layoutFindings();
  return (ground?`<image href="${ground[0]}" x="0" y="0" width="${ground[1]}" height="${ground[2]}" preserveAspectRatio="none" opacity=".45" style="image-rendering:pixelated;mix-blend-mode:multiply" pointer-events="none"/>`:'')+
    list.map((f,i)=>{
      if(f.story!==floor||!f.at) return '';
      const on=layoutKey(f)===layoutAt,[x,y]=f.at;
      return `<g data-finding="${i}" style="cursor:pointer"><title>${escapeText((i+1)+'. '+f.text)}</title><circle cx="${x}" cy="${y}" r="${(on?14:11)*px}" fill="${LAYOUT_LEVELS[f.level][1]}" stroke="${on?'#ffd675':'white'}" stroke-width="${(on?3:2)*px}"/>`+
        `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-family="Menlo,monospace" font-weight="700" font-size="${11*px}" fill="white" pointer-events="none">${i+1}</text></g>`;
    }).join('');
}
// From the list: its floor comes on screen, the plan is centred on it, and what it is about is selected. From a pin: only the list follows.
function showFinding(i,centre){
  const f=layoutFindings()[i];
  if(!f) return;
  layoutAt=layoutKey(f);
  if(centre){
    if(!canvas.hidden&&!walking) mode(false);
    if(f.story!==floor){floor=f.story;selected='';tracing=false;firstPoint=null;show();}
    if(f.at){[cx,cy]=f.at;zoom=Math.max(zoom,1.6);}
    const id=layer==='objects'&&f.ids.find(k=>records().some(o=>o.id===k));
    selected=id||'';
    refresh();
  }else draw();
  listFindings();
  if(!centre) $('layoutList').querySelector('[aria-current]')?.scrollIntoView({block:'nearest'});
}
function layoutRow(f,i){
  const make=(tag,set,...inside)=>{const e=Object.assign(document.createElement(tag),set);e.append(...inside);return e;};
  const row=make('li',{}),aside=i===null,[word,colour]=LAYOUT_LEVELS[f.level],size=layoutSize(f);
  if(!aside){
    const pin=make('span',{className:'pin',textContent:i+1});
    pin.style.background=colour;pin.style.color='white';
    const open=make('button',{type:'button',onclick:()=>showFinding(i,true)},f.text);
    open.setAttribute('aria-label',word+' '+(i+1)+': '+f.text);
    row.append(pin,open);
    if(layoutKey(f)===layoutAt) row.setAttribute('aria-current','true');
    const fresh=layoutFirst&&!layoutFirst.has(layoutKey(f));
    row.append(make('small',{},[word,models.length>1&&f.story!==floor?models[f.story]?.title||'Floor '+(f.story+1):'',size,fresh?'new since you started':''].filter(Boolean).join(' · ')));
    if(f.fix) row.append(make('p',{textContent:f.fix}));
  }else row.append(make('span',{textContent:f.text}));
  const put=make('button',{type:'button',className:'aside',textContent:aside?'Bring back':'Set aside',onclick:()=>{
    const key=layoutKey(f);
    layoutPrefs.aside=aside?layoutPrefs.aside.filter(k=>k!==key):[...layoutPrefs.aside,key];
    keepLayoutPrefs();listFindings();draw();
  }});
  put.setAttribute('aria-label',put.textContent+': '+f.text);
  row.append(put);
  return row;
}
function listFindings(){
  if(!layoutResult) return;
  const list=layoutFindings(),aside=layoutResult.findings.filter(f=>!list.includes(f)),count=k=>list.filter(f=>f.level===k).length;
  const some=(n,one,more)=>n?n+' '+(n===1?one:more):'',now=new Set(layoutResult.findings.map(layoutKey));
  const solved=layoutFirst?[...layoutFirst].filter(k=>!now.has(k)).length:0;
  $('layoutState').textContent=([some(count('problem'),'problem','problems'),some(count('better'),'thing could be better','things could be better')].filter(Boolean).join(' · ')||'Nothing is in the way')+(solved?' · '+solved+' solved since you started':'');
  $('layoutBadge').textContent=count('problem')?some(count('problem'),'problem','problems'):'';
  menuNotes();
  $('layoutList').replaceChildren(...Object.entries(LAYOUT_GROUPS).flatMap(([group,title])=>{
    const rows=list.map((f,i)=>f.group===group?layoutRow(f,i):null).filter(Boolean);
    if(!rows.length) return [];
    const head=document.createElement('h3'),ol=document.createElement('ol');
    head.textContent=title;ol.append(...rows);
    return [head,ol];
  }));
  $('layoutFineBox').hidden=!layoutResult.fine.length;
  $('layoutFine').replaceChildren(...layoutResult.fine.map(text=>Object.assign(document.createElement('li'),{textContent:showUnits(text)})));
  $('layoutAsideBox').hidden=!aside.length;
  $('layoutAsideTitle').textContent='Set aside ('+aside.length+')';
  $('layoutAside').replaceChildren(...aside.map(f=>layoutRow(f,null)));
  $('layoutSizes').replaceChildren(...layoutResult.measures.flatMap(([what,value,unit])=>[Object.assign(document.createElement('dt'),{textContent:what}),Object.assign(document.createElement('dd'),{textContent:layoutMeasure(value,unit)})]));
  $('layoutLegend').hidden=!layoutPrefs.floor;
  const {low,good}=layoutResult.targets;
  $('layoutLow').textContent='less than '+lengthText(low);$('layoutTight').textContent='less than '+lengthText(good);$('layoutGood').textContent=lengthText(good)+' or more';
  $('layoutJudge').options[0].textContent='By what is in it ('+(layoutResult.home?'a home':'a workplace')+')';
  const rooms=[...new Set(models.flatMap(m=>m.rooms.map(r=>r.name)))];
  $('layoutVisitors').replaceChildren(new Option('Meeting rooms',''),...rooms.map(n=>new Option(n,n)));
  $('layoutVisitors').value=rooms.includes(layoutPrefs.visitors)?layoutPrefs.visitors:'';
  $('layoutVisitorsRow').hidden=layoutResult.home;
}
async function checkLayout(force){
  clearTimeout(layoutTimer);
  if(!checkOpen) return;
  if(layoutBusy||dragging()) return checkSoon();
  const draft=yaml(),how=JSON.stringify([layoutPrefs.judge,layoutPrefs.visitors]),asked=how+draft;
  if(!force&&asked===layoutChecked) return;
  layoutBusy=true;$('layoutPanel').setAttribute('aria-busy','true');
  if(!layoutResult) $('layoutState').textContent='Measuring the plan…';
  try{
    const next=await (await studioRequest('layout',JSON.stringify({draft,judge:layoutPrefs.judge,visitors:layoutPrefs.visitors}))).json();
    layoutResult=next;layoutWhy='';
    if(!layoutFirst||how!==layoutFirst.how) layoutFirst=Object.assign(new Set(next.findings.map(layoutKey)),{how});
    listFindings();
  }catch(e){
    layoutWhy=e instanceof TypeError?'Studio is not running. Start it again, then check again.':e.message;
    $('layoutState').textContent='Not checked. '+layoutWhy;
  }finally{
    layoutChecked=asked;                                       // also after an error: the same plan would only fail again
    layoutBusy=false;$('layoutPanel').removeAttribute('aria-busy');
    if(checkOpen&&!dragging()&&canvas.hidden) draw();
  }
}
function checkSoon(){clearTimeout(layoutTimer);layoutTimer=setTimeout(checkLayout,700);}
function showLayoutCheck(open){
  checkOpen=open;
  $('layoutPanel').hidden=!open;
  $('properties').hidden=open;
  $('browseLayout').setAttribute('aria-expanded',String(open));
  panelTop();
  if(open){
    if(walking) stopSteps();
    if(!canvas.hidden) mode(false);
    layoutFirst=null;layoutAt='';
    checkLayout(true);
  }else clearTimeout(layoutTimer);
  draw();
  (open?$('closeLayout'):launcher('browseLayout')).focus({preventScroll:true});
}
function setupLayoutCheck(){
  $('browseLayout').hidden=!DATA.studio?.save;
  if($('browseLayout').hidden) return;
  try{
    const kept=JSON.parse(localStorage.getItem(layoutStore())||'{}');
    layoutPrefs={judge:['home','work'].includes(kept.judge)?kept.judge:'',visitors:typeof kept.visitors==='string'?kept.visitors:'',aside:Array.isArray(kept.aside)?kept.aside.filter(k=>typeof k==='string').slice(0,500):[],floor:kept.floor!==false};
  }catch{}
  $('layoutJudge').value=layoutPrefs.judge;$('layoutFloor').checked=layoutPrefs.floor;
  $('browseLayout').onclick=()=>{if(guidesOpen) showGuidelines(false);showLayoutCheck(true);};
  $('closeLayout').onclick=()=>showLayoutCheck(false);
  $('layoutFloor').onchange=()=>{layoutPrefs.floor=$('layoutFloor').checked;keepLayoutPrefs();listFindings();draw();};
  $('layoutJudge').onchange=()=>{layoutPrefs.judge=$('layoutJudge').value;keepLayoutPrefs();checkLayout(true);};
  $('layoutVisitors').onchange=()=>{layoutPrefs.visitors=$('layoutVisitors').value;keepLayoutPrefs();checkLayout(true);};
}
