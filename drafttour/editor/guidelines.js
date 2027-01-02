// Building guidelines: the rules of a place, from files that people add, beside what the plan measures. Studio measures it
// (drafttour/guidelines.py), so an editor file opened from disk does not have it. Which guidelines a plan follows, the answers that
// no drawing gives and what a person ticked off are kept in the plan. The files themselves stay on this computer.
const GUIDE_STATES=[['fails','Does not fit'],['ask','Needs an answer'],['self','Check yourself'],['fits','Fits the measured rules'],['away','Not about this plan']];
const GUIDE_ANSWERS={top:'Top',bottom:'Bottom',left:'Left',right:'Right',all:'All of it',half:'Half of it',none:'None of it'};
let guidesOpen=false,guidesResult=null,guidesAsked='',guidesBusy=false,guidesTimer=null,guideAt='',guidesSaid='';
const guideMake=(tag,set,...inside)=>{const e=Object.assign(document.createElement(tag),set);e.append(...inside.filter(x=>x!==''&&x!==null&&x!==undefined));return e;};
const guideOwn=(tag,text,set={})=>{const e=guideMake(tag,{...set,textContent:text,dir:'auto'});e.setAttribute('translate','no');return e;}; // the words of the file, in its language
const guideValue=(v,unit)=>unit==='mm'?lengthText(v):unit==='floors'?v+' '+(v===1?'floor':'floors'):v.toLocaleString('en')+(unit==='%'?'%':unit?' '+unit:'');
const guideLimit=r=>[r.min!==null?'at least '+guideValue(r.min,r.unit):'',r.max!==null?'at most '+guideValue(r.max,r.unit):''].filter(Boolean).join(', ');
const guideTicked=(g,r)=>!!(all.guidelines||[]).find(q=>q.id===g.id)?.checked?.includes(r.id);
// Every place that does not fit, in the order of the list: these are the pins
const guidePlaces=()=>(guidesResult?.results||[]).flatMap(g=>g.rules.filter(r=>r.state==='fails').flatMap(r=>r.places.filter(p=>!p.ok).map((p,i)=>({...p,rule:r,key:g.id+'/'+r.id+'/'+i}))));
function keepGuides(change){ // one step for Undo
  remember();
  const list=JSON.parse(JSON.stringify(all.guidelines||[]));
  const next=change(list)||list;
  if(next.length) all.guidelines=next;else delete all.guidelines;
  refresh();
  checkGuides();
}
function guideAnswer(id,key,value){
  keepGuides(list=>{
    const q=list.find(o=>o.id===id);if(!q) return;
    const answers={...q.answers};
    if(value===''||value===null) delete answers[key];else answers[key]=value;
    if(Object.keys(answers).length) q.answers=answers;else delete q.answers;
  });
}
function guideTick(id,rule,on){
  keepGuides(list=>{
    const q=list.find(o=>o.id===id);if(!q) return;
    const checked=(q.checked||[]).filter(k=>k!==rule);
    if(on) checked.push(rule);
    if(checked.length) q.checked=checked;else delete q.checked;
  });
}
function guideInk(){
  if(!guidesOpen||!guidesResult) return '';
  const px=1/drawing.getScreenCTM().a;
  return guidePlaces().map((p,i)=>{
    if(!p.at||p.story!==floor) return '';
    const on=p.key===guideAt,[x,y]=p.at;
    return `<g data-guide="${i}" style="cursor:pointer"><title>${escapeText((i+1)+'. '+p.rule.title)}</title><circle cx="${x}" cy="${y}" r="${(on?14:11)*px}" fill="#a3261b" stroke="${on?'#ffd675':'white'}" stroke-width="${(on?3:2)*px}"/>`+
      `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-family="Menlo,monospace" font-weight="700" font-size="${11*px}" fill="white" pointer-events="none">${i+1}</text></g>`;
  }).join('');
}
function showGuidePlace(i,centre){
  const p=guidePlaces()[i];
  if(!p) return;
  guideAt=p.key;
  if(centre){
    if(!canvas.hidden&&!walking) mode(false);
    if(p.story!==floor){floor=p.story;tracing=false;firstPoint=null;show();}
    selected='';
    if(p.at){[cx,cy]=p.at;zoom=Math.max(zoom,1.6);}
    refresh();
  }else draw();
  listGuides();
  if(!centre) $('guideResults').querySelector('[aria-current]')?.scrollIntoView({block:'nearest'});
}
function guideRule(g,r,places){
  const row=guideMake('li',{},guideOwn('b',r.title));
  const number=r.article?guideOwn('bdi',''):null;              // each number by itself, or letters of another script turn the order around
  if(number) number.replaceChildren(...r.article.split(', ').flatMap((a,i)=>[i?', ':'',guideMake('bdi',{dir:'ltr'},a)]));
  row.append(guideMake('small',{},number?'Article ':'',number,[r.page?'page '+r.page:'',guideLimit(r)].filter(Boolean).map((t,i)=>(number||i?' · ':'')+t).join('')));
  row.append(guideOwn('p',r.text));
  if(r.why) row.append(guideMake('small',{},r.why));
  if(r.state==='ask') row.append(guideMake('small',{},r.needs.includes('plot')?'Draw the plot under Project, Outside.':'Answer the questions above.'));
  const wrong=r.places.filter(p=>!p.ok),shown=r.state==='fails'?wrong:r.places.slice(0,1);
  for(const p of shown){
    const i=places.findIndex(q=>q.key===g.id+'/'+r.id+'/'+wrong.indexOf(p)),words=p.text+(p.value===null?'':': '+guideValue(p.value,r.unit));
    if(r.state!=='fails'||i<0){row.append(guideMake('small',{},words));continue;}
    const go=guideMake('button',{type:'button',className:'guidePlace',onclick:()=>showGuidePlace(i,true)},guideMake('span',{className:'pin',textContent:i+1}),guideMake('span',{},words));
    go.setAttribute('aria-label',(i+1)+': '+words);
    if(places[i].key===guideAt) go.setAttribute('aria-current','true');
    row.append(go);
  }
  if(r.question||r.note) row.append(guideOwn('p',[r.question,r.note].filter(Boolean).join(' '),{className:'guideDoubt'}));
  if(r.state==='self'){
    const tick=guideMake('input',{type:'checkbox',checked:guideTicked(g,r),onchange:()=>guideTick(g.id,r.id,tick.checked)});
    row.append(guideMake('label',{className:'guideTick'},tick,'I checked this'));
  }
  if(r.original) row.append(guideMake('details',{},guideMake('summary',{},'Original text'),guideOwn('p',r.original,{className:'guideOriginal',lang:g.language||''})));
  return row;
}
function guideQuestion(g,q){
  const id='guide-ask-'+g.id+'-'+q.id,drawn=q.drawn!==null,label=guideMake('label',{},guideOwn('span',q.text+(q.id==='plot_area'?' ('+g.areas+')':'')));
  let field;
  if(q.choices){
    field=guideMake('select',{id,onchange:()=>guideAnswer(g.id,q.id,field.value===''?'':q.choices[+field.value])},new Option('Choose…',''),...q.choices.map((c,i)=>new Option(GUIDE_ANSWERS[c]||c,i)));
    field.value=q.value===null?'':String(q.choices.indexOf(q.value));
  }else{
    field=guideMake('input',{id,type:'number',min:0,step:'any',placeholder:drawn?(q.mm?lengthText(q.drawn):q.drawn.toLocaleString('en'))+', as drawn':''});
    if(q.mm) field.dataset.mm='';
    if(q.value!==null) field.value=q.value;
    field.onchange=()=>guideAnswer(g.id,q.id,Number.isFinite(field.valueAsNumber)&&field.valueAsNumber>=0?field.valueAsNumber:'');
  }
  if(q.value===null&&!drawn) label.className='guideOpen';
  label.append(field);
  return label;
}
function guideSection(g,places){
  const box=guideMake('section',{},guideOwn('h3',g.name));
  box.append(guideMake('small',{},[g.source.number,g.edition&&'edition '+g.edition].filter(Boolean).join(' · ')));
  if(g.status) box.append(guideOwn('p',g.status,{className:'guideDoubt'}));
  if(g.chosen&&g.chosen!==g.edition) box.append(guideMake('p',{className:'guideDoubt'},'The plan was checked with edition '+g.chosen+' before. This computer has edition '+g.edition+'.',' ',
    guideMake('button',{type:'button',className:'aside',textContent:'Use this edition',onclick:()=>keepGuides(list=>{const q=list.find(o=>o.id===g.id);if(q) q.edition=g.edition;})})));
  if(g.covers) box.append(guideOwn('p',g.covers));
  if(g.source.link){const a=guideMake('a',{href:g.source.link,target:'_blank',rel:'noopener noreferrer',textContent:'Official text'});box.append(a);}
  if(g.questions.length) box.append(guideMake('div',{className:'guideQuestions'},...g.questions.map(q=>guideQuestion(g,q))));
  if(!g.plot) box.append(guideMake('p',{className:'guideDoubt'},'The plan has no plot, so nothing that is measured from its edges is checked. Draw it under Project, Outside.'));
  for(const [state,title] of GUIDE_STATES){
    const rules=g.rules.filter(r=>r.state===state);
    if(!rules.length) continue;
    const ticked=state==='self'?rules.filter(r=>guideTicked(g,r)).length:0,key=g.id+'/'+state;
    const fold=guideMake('details',{open:guidesFold.get(key)??(state==='fails'||state==='ask')},guideMake('summary',{},title+' ('+(ticked?ticked+' of '+rules.length+' done':rules.length)+')'),guideMake('ol',{},...rules.map(r=>guideRule(g,r,places))));
    fold.ontoggle=()=>guidesFold.set(key,fold.open);
    fold.className='guide-'+state;
    box.append(fold);
  }
  return box;
}
const guidesFold=new Map();                                    // which parts a person opened or closed
function listGuides(){
  if(!guidesResult) return;
  const {known,results,lost,wrong}=guidesResult,chosen=(all.guidelines||[]).map(q=>q.id),places=guidePlaces(),fails=results.reduce((n,g)=>n+g.rules.filter(r=>r.state==='fails').length,0),asks=results.reduce((n,g)=>n+g.rules.filter(r=>r.state==='ask').length,0);
  const say=[fails?fails+' '+(fails===1?'rule does not fit':'rules do not fit'):'',asks?asks+' '+(asks===1?'rule needs an answer':'rules need an answer'):''].filter(Boolean).join(' · ');
  $('guideState').textContent=!known.length?'Add a guideline to begin.':!results.length?'Choose the guidelines that this plan follows.':say||'The plan fits the measured rules. Some you still check yourself.';
  $('guideBadge').textContent=fails?fails+' '+(fails===1?'does not fit':'do not fit'):'';
  menuNotes();
  $('guideKnown').replaceChildren(...known.map(g=>{
    const on=chosen.includes(g.id),tick=guideMake('input',{type:'checkbox',checked:on,onchange:()=>keepGuides(list=>tick.checked?[...list,{id:g.id,...(g.edition?{edition:g.edition}:{})}]:list.filter(q=>q.id!==g.id))});
    const copy=guideMake('button',{type:'button',className:'aside',textContent:'Save a copy',onclick:()=>saveGuide(g.id)}),away=guideMake('button',{type:'button',className:'aside',textContent:'Remove',onclick:()=>{
      if(away.dataset.sure){checkGuides({remove:g.id});return;}
      away.dataset.sure='yes';away.textContent='Remove it from this computer?';
    }});
    copy.setAttribute('aria-label','Save a copy: '+g.name);away.setAttribute('aria-label','Remove: '+g.name);
    return guideMake('li',{},guideMake('label',{className:'guideTick'},tick,guideOwn('span',g.name)),guideMake('small',{},g.rules+' '+(g.rules===1?'rule':'rules')),copy,away);
  }));
  const notes=[...lost.map(id=>'The plan follows '+id+', which is not on this computer. Add its file to check it.'),...wrong];
  $('guideNotes').replaceChildren(...notes.map(t=>guideMake('p',{className:'guideDoubt'},t)));
  const at=document.activeElement?.id;
  $('guideResults').replaceChildren(...results.map(g=>guideSection(g,places)));
  if(at?.startsWith('guide-ask-')) $(at)?.focus({preventScroll:true});
}
async function checkGuides(more={}){
  clearTimeout(guidesTimer);
  const act=!!Object.keys(more).length;
  if(!guidesOpen) return null;
  if(guidesBusy||dragging()){
    if(act) sayWrong('Studio is still measuring. Try again in a moment.');else guidesSoon();
    return null;
  }
  const draft=yaml();
  if(!act&&draft===guidesAsked) return null;
  guidesBusy=true;$('guidePanel').setAttribute('aria-busy','true');
  if(!guidesResult) $('guideState').textContent='Measuring the plan…';
  try{
    const next=await (await studioRequest('guidelines',JSON.stringify({draft,...more}))).json();
    if(more.copy!==undefined) return next;
    guidesResult=next;
    listGuides();
    return next;
  }catch(e){
    const why=e instanceof TypeError?'Studio is not running. Start it again, then check again.':e.message;
    if(act) $('guideNotes').replaceChildren(...why.split('\n').map(t=>guideMake('p',{className:'guideDoubt'},t)));
    else $('guideState').textContent='Not checked. '+why;
    return null;
  }finally{
    guidesAsked=draft;
    guidesBusy=false;$('guidePanel').removeAttribute('aria-busy');
    if(guidesOpen&&!dragging()&&canvas.hidden) draw();
  }
}
function guidesSoon(){clearTimeout(guidesTimer);guidesTimer=setTimeout(checkGuides,700);}
async function addGuide(file){
  if(!file) return;
  if(file.size>2e6){sayWrong('This file is too large for a guideline.');return;}
  const next=await checkGuides({add:await file.text()});
  if(!next?.added) return;
  const g=next.known.find(k=>k.id===next.added);
  if((all.guidelines||[]).some(q=>q.id===g.id)) return;
  keepGuides(list=>[...list,{id:g.id,...(g.edition?{edition:g.edition}:{})}]);
}
async function saveGuide(id){ // '': an example to begin with
  const next=await checkGuides({copy:id});
  if(!next) return;
  const a=document.createElement('a'),url=URL.createObjectURL(new Blob([next.text],{type:'text/yaml'}));
  a.href=url;a.download=next.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function showGuidelines(open){
  guidesOpen=open;
  $('guidePanel').hidden=!open;
  $('properties').hidden=open;
  $('browseGuides').setAttribute('aria-expanded',String(open));
  panelTop();
  if(open){
    if(walking) stopSteps();
    if(!canvas.hidden) mode(false);
    guideAt='';guidesAsked='';
    checkGuides();
  }else clearTimeout(guidesTimer);
  draw();
  (open?$('closeGuides'):launcher('browseGuides')).focus({preventScroll:true});
}
function setupGuidelines(){
  $('browseGuides').hidden=!DATA.studio?.save;
  if($('browseGuides').hidden) return;
  $('browseGuides').onclick=()=>{closeLists();showGuidelines(true);};
  $('closeGuides').onclick=()=>showGuidelines(false);
  $('guideAdd').onclick=()=>$('guideFile').click();
  $('guideFile').onchange=()=>{const file=$('guideFile').files[0];$('guideFile').value='';addGuide(file);};
  $('guideExample').onclick=()=>saveGuide('');
}
