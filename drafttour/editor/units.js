// The units that lengths are shown and typed in. The plan, and all code but this file, keeps to mm: a field marked
// data-mm shows feet and inches or metres, and its value and valueAsNumber are mm all the same.
let units='mm';
const unitWords={m:['(m)','· m','in metres'],ft:['(ft in)','· ft in','in feet and inches']};
const unitExample={m:'2.4, 2400mm or 7\' 10"',ft:'5\' 8 1/2", 68.5, 1.74m or 1740mm'};
function showLength(mm){
  if(units==='m')return String(+(mm/1000).toFixed(4));
  if(units!=='ft')return String(mm);
  const parts=Math.round(Math.abs(mm)/25.4*16),feet=Math.floor(parts/192),inches=Math.floor(parts%192/16);
  let top=parts%16,under=16;
  while(top&&top%2===0){top/=2;under/=2;}
  const rest=(inches||!top?inches:'')+(top?(inches?' ':'')+top+'/'+under:'');
  return (mm<0&&parts?'-':'')+(feet?feet+"' ":'')+rest+'"';
}
function lengthText(mm){return showLength(mm)+(units==='ft'?'':' '+units);} // on its own, in a message or on the plan
// What somebody typed, in mm. NaN when it is not a length. A number without a unit is in inches, or in metres.
function readLength(text){
  let s=String(text).trim().toLowerCase().replace(/[′’‘]/g,"'").replace(/''|[″”“]/g,'"').replace(/[−–]/g,'-')
    .replace(/(\d)?\s*([½¼¾⅛⅜⅝⅞])/g,(_,n,f)=>(n?n+' ':'')+{'½':'1/2','¼':'1/4','¾':'3/4','⅛':'1/8','⅜':'3/8','⅝':'5/8','⅞':'7/8'}[f]);
  const sign=s[0]==='-'?-1:1;
  if(sign<0)s=s.slice(1).trim();
  const plain=/^(\d+\.?\d*|\.\d+)\s*(mm|cm|m)?$/.exec(s);
  if(plain&&(plain[2]||units!=='ft'))return sign*plain[1]*{mm:1,cm:10,m:1000}[plain[2]||units];
  const number='(\\d+\\.?\\d*|\\.\\d+)',part='(?:(\\d+)[\\s-]+)?(\\d+)/(\\d+)';
  const q=new RegExp('^(?:'+number+"\\s*(?:'|ft\\.?|foot|feet)\\s*-?\\s*)?(?:(?:"+part+'|'+number+')\\s*("|in\\.?|inch|inches)?)?$').exec(s);
  if(!s||!q||q[4]==='0')return NaN;
  const inches=q[3]?+(q[2]||0)+q[3]/q[4]:+(q[5]||0);
  return sign*(12*(q[1]||0)+inches)*25.4;
}
function showUnits(text){ // a message with its lengths, which the code writes in mm
  if(units==='mm'||!/\bmm\b/.test(text)||/\b(lens|lenses|sheet|grid)\b/i.test(text))return text;
  if(/^\s*mm\s*$/.test(text))return units==='ft'?'':' '+units;      // beside its field
  const number='-?\\d[\\d,]*(?:\\.\\d+)?',[bracket,dot,words]=unitWords[units];
  return text.replace(new RegExp('('+number+'(?:(?: to | × | by |, |–)'+number+')*) mm\\b','g'),(_,list)=>{
    const shown=list.replace(/(\d),(?=\d{3}\b)/g,'$1').replace(/(^|[^\d.])(-?\d+(?:\.\d+)?)/g,(_,before,n)=>before+showLength(+n));
    return shown+(units==='ft'?'':' '+units);
  }).replaceAll('(mm)',bracket).replaceAll('· mm',dot).replace(/\bin mm\b/g,words);
}
const shownTexts=new WeakMap(); // for a text, an attribute or a placeholder: what the code wrote, and what is shown for it
function showIn(owner,key,now,write,change){
  const kept=shownTexts.get(owner)||{},was=kept[key],raw=was&&was.shown===now?was.raw:now,shown=change(raw);
  if(shown===raw&&!was)return;
  shownTexts.set(owner,{...kept,[key]:{raw,shown}});
  if(shown!==now)write(shown);
}
function lengthField(field){
  const native=k=>Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,k),{get,set}=native('value');
  const own=Object.hasOwn(field,'value'),mm=field.value;
  if(units==='mm'){
    if(!own)return;
    delete field.value;delete field.valueAsNumber;
    field.setCustomValidity('');field.type='number';field.title=field.dataset.title||'';field.value=mm;
  }else if(own)field.value=mm;
  else{
    let kept='',shown='';                                     // the last mm the code gave, and how they look
    const round=v=>field.step==='any'?Math.round(v*10)/10:Math.round(v);
    const typed=()=>{
      const text=get.call(field);
      if(!text.trim())return '';
      if(text===shown)return kept;                            // not touched, so not rounded to a sixteenth either
      const v=readLength(text);
      return Number.isFinite(v)?String(round(v)):text;        // what is no length stays as it is, and fails as a number
    };
    const judge=()=>{
      const v=typed(),n=+v,{min,max}=field;
      field.setCustomValidity(v===''?'':Number.isNaN(n)?'Type a length, such as '+unitExample[units]:
        min!==''&&n<+min||max!==''&&n>+max?'Use '+(max===''?lengthText(+min)+' or more':min===''?lengthText(+max)+' or less':lengthText(+min)+' to '+lengthText(+max)):'');
    };
    field.dataset.title=field.title;
    field.type='text';field.autocomplete='off';field.spellcheck=false;
    Object.defineProperty(field,'value',{configurable:true,get:typed,set(v){
      const next=v===null||v===undefined||v===''||!Number.isFinite(+v)?'':String(+(+v).toFixed(3)); // without the noise of sums
      if(next&&next===typed()&&document.activeElement===field&&get.call(field)!==shown)return; // it is being typed
      kept=next;shown=next===''?'':showLength(+next);
      set.call(field,shown);judge();
    }});
    Object.defineProperty(field,'valueAsNumber',{configurable:true,get(){const v=typed();return v===''?NaN:+v;},set(v){field.value=v;}});
    field.settle=()=>{const v=typed();if(v!==''&&Number.isFinite(+v)){kept=v;shown=showLength(+v);set.call(field,shown);}judge();};
    field.judge=judge;
    field.value=mm;
  }
  if(units!=='mm')field.title='A length, such as '+unitExample[units];
  showIn(field,'placeholder',field.placeholder,v=>{field.placeholder=v;},v=>/^\d+$/.test(v)&&units!=='mm'?showLength(+v):v);
}
const keepsUnits='svg,script,style,textarea,code,[data-units=keep]'; // drawings write their own lengths; the rest is not ours
function showLengths(root){
  if(root.nodeType===3){
    if(root.parentElement&&!root.parentElement.closest(keepsUnits))showIn(root,'data',root.data,v=>{root.data=v;},showUnits);
    return;
  }
  if(root.nodeType!==1||root.closest(keepsUnits))return;
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
  for(let text;(text=walker.nextNode());)showLengths(text);
  for(const e of [root,...root.querySelectorAll('[aria-label],input[data-mm]')]){
    if(e.hasAttribute('aria-label')&&!e.closest(keepsUnits))showIn(e,'label',e.getAttribute('aria-label'),v=>e.setAttribute('aria-label',v),showUnits);
    if(e.matches('input[data-mm]'))lengthField(e);
  }
}
let unitWatch=null;
function useUnits(next){
  units=['m','ft'].includes(next)?next:'mm';
  if(!document.body)return;
  document.body.dataset.shows=units;
  unitWatch?.disconnect();
  showLengths(document.body);
  if(units==='mm')return;
  unitWatch??=new MutationObserver(changes=>{
    for(const c of changes)if(c.type==='characterData')showLengths(c.target);else for(const node of c.addedNodes)if(node.isConnected)showLengths(node);
  });
  unitWatch.observe(document.body,{subtree:true,childList:true,characterData:true});
}
function keptUnits(){try{return localStorage.getItem('drafttour.units')||'mm';}catch{return 'mm';}}
function setupUnits(changed){ // the choice is the person's, not the project's, so this computer keeps it
  const choice=$('rulerUnits'),kept=keptUnits();
  choice.onchange=()=>{
    useUnits(choice.value);
    try{localStorage.setItem('drafttour.units',units);}catch{}
    changed?.();
  };
  watchLengths();
  if(kept!=='mm'){choice.value=kept;useUnits(kept);}
}
function watchLengths(){
  const ours=e=>e.target?.dataset?.mm!==undefined&&units!=='mm'&&e.target;
  window.addEventListener('input',e=>ours(e)&&e.target.judge?.(),true);
  let wrong=false;
  window.addEventListener('change',e=>{                                          // before the field's own code
    if(!ours(e))return;
    e.target.settle?.();wrong=Number.isNaN(+e.target.value);
  },true);
  window.addEventListener('change',e=>{                                          // and after it, to say what was wrong
    if(ours(e)&&wrong&&$('hint'))$('hint').textContent='That is not a length. Type one such as '+unitExample[units];
  });
  window.addEventListener('keydown',e=>{                                         // the arrows step, as they do in a number field
    const way={ArrowUp:1,ArrowDown:-1}[e.key],field=way&&ours(e);
    if(!field||!Number.isFinite(field.valueAsNumber)||field.readOnly)return;
    e.preventDefault();
    const step=units==='ft'?25.4:10,least=field.min===''?-Infinity:+field.min,most=field.max===''?Infinity:+field.max;
    field.value=Math.round(Math.min(most,Math.max(least,field.valueAsNumber+way*step*(e.shiftKey?units==='ft'?12:10:1)))*10)/10;
    for(const kind of ['input','change'])field.dispatchEvent(new Event(kind,{bubbles:true}));
  },true);
}
// A model file that does not say its units: which size is right? ways: as Studio gives them. choose(way) saves the answer.
function unitQuestion(name,ways,choose){
  const box=document.createElement('span'),told=document.createElement('span');
  box.className='unitQuestion';box.setAttribute('role','group');box.setAttribute('aria-label','Size of '+name);
  told.setAttribute('role','status');
  const buttons=ways.map(way=>{
    const button=document.createElement('button');
    button.type='button';button.textContent=lengthText(Math.round(way.longest))+' ('+way.unit+')';
    button.setAttribute('aria-pressed',String(way.now));
    button.onclick=async()=>{
      if(button.getAttribute('aria-pressed')==='true') return;
      for(const b of buttons) b.disabled=true;
      try{
        await choose(way);
        for(const b of buttons) b.setAttribute('aria-pressed',String(b===button));
        told.textContent='Saved.';
      }catch(error){told.textContent=error.message;}
      for(const b of buttons) b.disabled=false;
      button.focus();
    };
    return button;
  });
  box.append('The file does not say its units. How long is the longest side of '+name+'? ',...buttons,' ',told);
  return box;
}
