// What the editor tells the person, and where.
//   The line under the plan (#hint) says what the tool in hand does. Nothing else is written there.
//   sayDone(text): what just happened. A notice over the plan, which goes away by itself.
//   sayWrong(text, field): what was not done. Said at the field whose value was not taken, or else as a notice that stays longer.
//   askFirst(text, {yes, no, danger}): a question before something is lost, in a dialog of our own. A promise of true or false.
// sayDone and sayWrong give the text back, so that it can be written to a second place in one line.
let noticeTimer=0,noticeLeft=0,noticeSince=0,fieldNow=null,fieldTimer=0;
const readingTime=text=>Math.min(12000,Math.max(4000,1500+60*text.length));   // long enough to read it
const onPage=()=>typeof window.matchMedia==='function';         // not the scripts alone, as the tests of the scripts run them

function hideNotice(){
  clearTimeout(noticeTimer);
  const box=$('notice');
  if(box) box.hidden=true;
}
function runNotice(){noticeSince=Date.now();clearTimeout(noticeTimer);noticeTimer=setTimeout(hideNotice,noticeLeft);}
function holdNotice(){clearTimeout(noticeTimer);noticeLeft=Math.max(1500,noticeLeft-(Date.now()-noticeSince));}   // read on: the pointer or the keyboard is on it
// Over the arrows and the map of Walk when those would be under it
function placeNotice(){
  const box=$('notice'),stage=$('stage').getBoundingClientRect();
  box.style.bottom='';
  const at=box.getBoundingClientRect();
  let lift=0;
  for(const under of document.querySelectorAll('#walkUI .pad,#walkMap,#stage>#insideDock')){
    const r=under.getBoundingClientRect();
    if(r.width&&r.right>at.left&&r.left<at.right&&r.bottom>at.top) lift=Math.max(lift,stage.bottom-r.top);
  }
  if(lift) box.style.bottom=Math.round(lift+8)+'px';
}
function showNotice(text,bad){
  const box=$('notice'),words=$('noticeText');
  if(!box||!words) return;
  if(box.dataset) box.dataset.kind=bad?'wrong':'done';
  words.textContent=text;
  box.hidden=false;
  if(!onPage()) return;
  words.setAttribute('aria-live',bad?'assertive':'polite');
  placeNotice();
  noticeLeft=(bad?2:1)*readingTime(text);
  runNotice();
}
// What the line under the plan says when no tool is in hand. After something was done it says this again, not what the finished step asked for
const toolInHand=()=>!!(directTool||ruler||serviceTool||linking||railTool||structTool||tracing||piece||swap||insideEdit||decorating||drag);
function restHint(){
  if(!wallView&&!walking&&!modelView()&&layer==='objects'){
    if(pickingSeveral) return 'Tap objects to add them or take them out · Drag over open floor for a box';
    if(picked.length) return countOf(picked.length)+' selected · Drag one to move them all';
  }
  return layerHint();
}
function sayDone(text){
  text=String(text??'');
  if(!text) return text;
  clearFieldNote();
  showNotice(text,false);
  if(onPage()&&!toolInHand()) $('hint').textContent=restHint();
  return text;
}
function sayWrong(text,field){
  text=String(text??'');
  if(!text) return text;
  const id=(field||fieldNow)?.id;
  clearFieldNote();
  // after the one who called has drawn the fields again, with the value as it was: the field of that name is then the one to mark
  if(id&&onPage()) queueMicrotask(()=>{if(markField(id,text)) hideNotice();else showNotice(text,true);});
  else showNotice(text,true);
  return text;
}

// A value that was not taken: the field is marked, and the reason is written under it
function clearFieldNote(){
  clearTimeout(fieldTimer);
  if(!onPage()) return;
  const note=document.getElementById('fieldWrong');
  if(!note) return;
  for(const field of document.querySelectorAll('[aria-describedby="fieldWrong"]')){field.removeAttribute('aria-invalid');field.removeAttribute('aria-describedby');}
  note.remove();
}
function markField(id,text){
  const field=document.getElementById(id);
  if(!field?.getClientRects?.().length||!['INPUT','SELECT','TEXTAREA'].includes(field.tagName)) return false;
  clearFieldNote();
  const note=document.createElement('div');
  note.id='fieldWrong';note.setAttribute('role','alert');note.textContent=text;
  (field.closest('dialog[open]')||document.body).append(note);
  field.setAttribute('aria-invalid','true');field.setAttribute('aria-describedby','fieldWrong');
  placeFieldNote();
  fieldTimer=setTimeout(clearFieldNote,2*readingTime(text));
  return true;
}
// Under its field, or over it where there is no room under it. It goes with the field when the panel is scrolled, and away with it
function placeFieldNote(){
  const note=document.getElementById('fieldWrong'),field=document.querySelector('[aria-describedby="fieldWrong"]');
  if(!note) return;
  const at=field?.getBoundingClientRect(),box=field?.closest('aside,dialog,#dock')?.getBoundingClientRect();
  if(!at?.width||box&&(at.bottom<box.top||at.top>box.bottom)) return clearFieldNote();
  const wide=note.offsetWidth,tall=note.offsetHeight,left=Math.max(6,Math.min(at.left,innerWidth-wide-6)),under=at.bottom+8+tall<=innerHeight;
  note.style.left=Math.round(left)+'px';
  note.style.top=Math.round(under?at.bottom+8:at.top-8-tall)+'px';
  note.classList.toggle('over',!under);
  note.style.setProperty('--point',Math.round(Math.max(10,Math.min(wide-20,at.left-left+14)))+'px');
}

// A question before something is lost. The safe answer has the keyboard first.
function askFirst(text,{yes='OK',no='Cancel',danger=false}={}){
  const dialog=$('askDialog');
  if(!onPage()||!dialog?.showModal) return Promise.resolve(typeof confirm==='function'?confirm(text):true);   // the scripts alone
  if(dialog.open) dialog.close();                             // a question still open is answered with no
  $('askText').textContent=text;
  $('askYes').textContent=yes;$('askNo').textContent=no;
  $('askYes').classList.toggle('danger',danger);
  return new Promise(done=>{
    // answered as the button is pressed, not a moment later when the dialog says that it closed: what was asked for is then done at once
    const answer=yes=>{dialog.onclose=null;$('askYes').onclick=$('askNo').onclick=null;if(dialog.open) dialog.close();done(yes);};
    $('askYes').onclick=()=>answer(true);
    $('askNo').onclick=()=>answer(false);
    dialog.onclose=()=>answer(false);                           // Escape
    dialog.showModal();
    $('askNo').focus();
  });
}

function setupNotices(){
  const box=$('notice');
  if(!onPage()) return;
  $('noticeClose').onclick=hideNotice;
  // a dialog opens with its first field or button in hand, as it did before it had a cross in its head
  const open=HTMLDialogElement.prototype.showModal;
  HTMLDialogElement.prototype.showModal=function(...how){
    open.apply(this,how);
    if(!document.activeElement?.matches?.('.dialogX')||!this.contains(document.activeElement)) return;
    [...this.querySelectorAll('input,select,textarea,button,a[href],summary')].find(e=>!e.matches('.dialogX,[type=hidden]')&&!e.disabled&&e.tabIndex>=0&&e.getClientRects().length)?.focus();
  };
  // the cross in the head of a dialog that can be cancelled does what its Cancel does
  document.addEventListener('click',e=>{const cross=e.target.closest?.('.dialogX[data-closes]');if(cross) $(cross.dataset.closes)?.click();});
  box.onpointerenter=box.onfocusin=holdNotice;
  box.onpointerleave=box.onfocusout=()=>{if(!box.hidden) runNotice();};
  // the field whose change is being dealt with: what goes wrong meanwhile is about that field
  for(const kind of ['change','input']) document.addEventListener(kind,e=>{
    if(document.getElementById('fieldWrong')) clearFieldNote();   // it is being put right
    if(!['INPUT','SELECT','TEXTAREA'].includes(e.target?.tagName)) return;
    fieldNow=e.target;
    setTimeout(()=>{if(fieldNow===e.target) fieldNow=null;});     // where the change did not come up to the window
  },true);
  // the field's own code has run by the time the change is up at the window: what goes wrong from here on is not about that field
  for(const kind of ['change','input']) window.addEventListener(kind,e=>{if(fieldNow===e.target) fieldNow=null;});
  for(const kind of ['scroll','resize']) window.addEventListener(kind,placeFieldNote,true);
  $('askDialog').onkeydown=e=>e.stopPropagation();
  // the list of keys, behind the ? under the plan and the ? key
  const keys=$('keysDialog'),showKeys=()=>{if(!keys.open) keys.showModal();};
  $('showKeys').onclick=showKeys;
  $('keysClose').onclick=()=>keys.close();
  keys.onkeydown=e=>e.stopPropagation();
  window.addEventListener('keydown',e=>{
    if(e.key!=='?'||e.ctrlKey||e.metaKey||e.altKey||['INPUT','SELECT','TEXTAREA'].includes(e.target?.tagName)||e.target?.isContentEditable||document.querySelector('dialog[open]')) return;
    e.preventDefault();showKeys();
  });
}
