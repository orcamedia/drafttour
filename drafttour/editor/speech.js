// Studio and the editor in other languages. The code writes English everywhere: this one place says each text in the chosen language as it comes on the
// page, so no other script needs to know of it. A text without a translation stays in English, and so does what the plan itself says, except usual
// names of rooms. drafttour/languages has the words, and tools/texts.py finds the texts. What is typed into a field is never touched.
const TALK=(()=>{
  const kept='drafttour-studio-language',spoken='title,aria-label,placeholder,data-tip,data-name,data-head,alt'.split(','),quiet='script,style,textarea,code,[translate=no],[contenteditable]',still='script,style,[translate=no]';
  const first=new WeakMap();                                  // for a node: what the code wrote, and what is shown for it, by the name of the attribute
  let chosen='en',now='en',names=[],words=null,shapes=[],said=new Map(),lengths=null,length=null,watch=null;
  const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  function learn(table){
    words=new Map(Object.entries(table||{}).filter(([,t])=>t));said=new Map();shapes=[];
    for(const [text,to] of words){                             // {1} stands for what the code put in
      if(!/\{\d\}/.test(text))continue;
      const bits=text.split(/\{\d\}/),fixed=bits.join('').replace(/[^\p{L}]/gu,'').length;
      // A single word like "Download" or "photo" can otherwise capture an untranslated phrase.
      const ambiguous=fixed<5||bits.length===2&&/^[a-z]+$/i.test(bits.join('').trim());
      shapes.push({to,fixed,bits,ambiguous,test:new RegExp('^'+bits.map(escape).join('(.*?)')+'$','s')});
    }
    shapes.sort((a,b)=>b.fixed-a.fixed);                       // the one that says most itself comes first
  }
  // Walls is known when walls is, and the other way round. German needs its capitals
  const turn=(t,up)=>t[0][up?'toUpperCase':'toLowerCase']()+t.slice(1);
  const whole=t=>{
    if(words.has(t))return words.get(t);
    const up=/^\p{Lu}\p{Ll}/u.test(t),low=/^\p{Ll}{2}/u.test(t),hit=(up||low)&&words.get(turn(t,low));
    return hit?up?turn(hit,true):now==='de'?hit:turn(hit,false):undefined;
  };
  function shaped(text,deep){
    for(const s of shapes){
      if(!text.startsWith(s.bits[0])||!text.endsWith(s.bits.at(-1)))continue;
      const found=s.test.exec(text);
      if(!found)continue;
      // A text that is little more than places says nothing of what is in them, so there must be a number or a word that is known
      if(s.ambiguous&&!found.slice(1).every(v=>/\d|\.\w+$/.test(v)||!v.trim()||say(v,deep+1)!==v))continue;
      // an s alone is the English plural
      return s.to.replace(/\{(\d)\}/g,(all,k)=>found[k]===undefined?all:found[k]==='s'?'':put(say(found[k],deep+1)));
    }
  }
  const put=v=>right()&&/^[\d\s.,×–-]+( ?(mm|m|m²))?$/.test(v)?'\u2068'+v+'\u2069':v; // sizes in an Arabic sentence still read from left to right
  const right=()=>['ar','dv','fa','ps','ur'].includes(now);
  function say(text,deep=0){
    if(!words||!/\p{L}{2}/u.test(text)||deep>6)return text;
    const known=said.get(text);
    if(known!==undefined)return known;
    const [,before,middle,after]=/^(\s*)(.*?)(\s*)$/s.exec(text),plain=middle.replace(/\s+/g,' ');
    const got=before+(find(plain,deep)??middle)+after;
    if(said.size>6000)said.clear();                            // while something is dragged, its numbers are new each time
    said.set(text,got);
    return got;
  }
  function find(t,deep){
    let hit=whole(t);
    if(hit)return hit;
    if(/ · |^· | ·$/.test(t))return t.split(/( · |^· | ·$)/).map(v=>say(v,deep+1)).join('');
    hit=shaped(t,deep);
    if(hit)return hit;
    const number=/^(.*?\p{L})((?: (?:\d+|[A-Z]))+|\d+)$/u.exec(t);// Bedroom 2 is known when Bedroom is
    if(number&&(hit=whole(number[1])))return hit+number[2];
    const edge=/^([\s,.;:–—(]*)(.*?)([\s,.;:)]*)$/s.exec(t);    // a part of a sentence that the code adds at the end of another
    if(edge[1]+edge[3]&&edge[2]){
      hit=whole(edge[2]+(edge[3][0]||''))||whole(edge[2]);
      if(hit)return edge[1]+hit+(whole(edge[2]+(edge[3][0]||''))?edge[3].slice(1):edge[3]);
    }
    const parts=t.split(/(?<=[.!?]) (?=\p{Lu})/u);              // several sentences
    if(parts.length>1&&parts[0]==='.')return '. '+say(t.slice(2),deep+1);
    if(parts.length>1){const all=parts.map(v=>say(v,deep+1));if(all.some((v,i)=>v!==parts[i]))return all.join(' ');}
    const list=t.split(', ');
    if(list.length>1){const all=list.map(v=>say(v,deep+1));if(all.some((v,i)=>v!==list[i]))return all.join(right()?'، ':', ');}
  }
  // ---------- the page
  function show(owner,key,text,write,change){
    const all=first.get(owner),was=all?.[key],raw=was&&was.shown===text?was.raw:text,next=change(raw);
    if(next===raw&&!was)return;
    first.set(owner,{...all,[key]:{raw,shown:next}});
    if(next!==text)write(next);
  }
  const both=t=>lengths?lengths(t,say(t)):say(t);
  // A short word can mean two things. data-sense on the element, or around it, says which: the words then have an entry such as Clear#delete
  const sense=(text,key,change=say)=>words?.get(text.trim()+'#'+key)||change(text);
  const meant=(e,change)=>{const key=e.closest('[data-sense]')?.dataset.sense;return key?t=>sense(t,key,change):change;};
  function one(e){
    if(e.tagName==='OPTION'&&!e.hasAttribute('value'))e.setAttribute('value',written(e));     // its text is its value while it has none
    for(const a of spoken)if(e.hasAttribute(a))show(e,a,e.getAttribute(a),v=>e.setAttribute(a,v),a==='aria-label'?both:a==='placeholder'&&lengths&&e.matches('input[data-mm]')?v=>length(say(v)):meant(e,say));
  }
  function text(t){
    const home=t.parentElement;
    if(!home||home.closest(quiet))return;
    if(home.tagName==='OPTION')one(home);
    show(t,'data',t.data,v=>{t.data=v;},meant(home,home.closest('svg,[data-units=keep]')?say:both));
  }
  function look(root){
    if(root.nodeType===3)return text(root);
    if(root.nodeType!==1||root.closest(quiet))return;
    const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
    for(let t;(t=walk.nextNode());)text(t);
    one(root);
    for(const e of root.querySelectorAll('[title],[aria-label],[placeholder],[data-tip],[data-name],[data-head],[alt]'))if(!e.closest(still))one(e);
  }
  function follow(){
    if(typeof MutationObserver==='undefined'||!document.body)return;
    watch?.disconnect();
    look(document.documentElement);
    if(!words&&!lengths)return;
    watch??=new MutationObserver(changes=>{
      for(const c of changes){
        if(c.type==='characterData')text(c.target);
        else if(c.type==='attributes'){if(!c.target.closest(still))one(c.target);}
        else for(const node of c.addedNodes)if(node.isConnected)look(node);
      }
    });
    watch.observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:spoken});
  }
  // What the code wrote into an element, whatever language it is shown in
  function written(e){
    if(!e.childNodes)return e.textContent;
    return [...e.childNodes].map(n=>n.nodeType===3?(k=>k&&k.shown===n.data?k.raw:n.data)(first.get(n)?.data):n.nodeType===1?written(n):'').join('');
  }
  const raw=(e,a)=>{const now=e.getAttribute(a)||'',k=first.get(e)?.[a];return k&&k.shown===now?k.raw:now;};
  async function use(next,table){
    if(next!=='en'&&!table){
      const answer=await fetch('/languages/'+next+'.json');
      if(!answer.ok)throw Error('This language could not be loaded. Reload the page and try again.');
      table=await answer.json();
    }
    now=chosen=next;learn(next==='en'?null:table);if(next==='en')words=null;
    const page=document.documentElement;
    if(!page)return;
    page.lang=now;page.toggleAttribute('data-right',right());
    follow();
  }
  // The menu of languages, on every page of Studio. all: [[code, what it calls itself]], own: the words that came with the page
  function setup(choice,all,own){
    names=all||[];
    for(const ask of ['alert','confirm','prompt']){const was=window[ask]?.bind(window);if(was)window[ask]=(t,...rest)=>was(say(String(t??'')),...rest);}
    for(const kind of ['HTMLInputElement','HTMLSelectElement','HTMLTextAreaElement']){ // what the browser says beside a field
      const kin=globalThis[kind]?.prototype,was=kin?.setCustomValidity;
      if(was)kin.setCustomValidity=function(t){was.call(this,both(String(t??'')));};
    }
    if(!choice||names.length<2)return;
    choice.replaceChildren(...names.map(([code,name])=>Object.assign(new Option(name,code),{lang:code})));
    const wrong=error=>{choice.value=now;const place=document.getElementById('hint');if(place)place.textContent=error.message;};
    const key=own?kept+'-'+own.code:kept;
    const select=code=>use(code,own?.code===code?own.words:undefined);
    choice.onchange=()=>select(choice.value).then(()=>{try{localStorage.setItem(key,now);}catch{}}).catch(wrong);
    let last=own?.code||'en';
    try{last=localStorage.getItem(key)||last;}catch{}
    if(names.some(([code])=>code===last)){
      choice.value=chosen=last;
      if(last!=='en')select(last).catch(wrong);
    }
  }
  return {say,sense,right,use,setup,look,written,raw,now:()=>now,dates:()=>chosen==='en'?undefined:chosen,lengths(texts,fields){lengths=texts;length=fields;follow();}};
})();
