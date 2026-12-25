// Walls, openings or furniture can be locked, so that clicks and selection boxes pass over them, or hidden from the
// floor plan while you work on the rest. Neither is in the plan: this computer keeps them for each project, as each person's own.
// The 3D views, the drawing and the tour always show everything.
const HOLDS={structure:['Walls','them',['walls','partitions']],openings:['Doors and windows','them',['doors','windows']],furniture:['Furniture','it',['items']]};
let lockedKinds={}, hiddenKinds={}, keptHolds=null;                 // keptHolds: what this computer keeps, once it was read
const holdOf=key=>Object.keys(HOLDS).find(k=>HOLDS[k][2].includes(key));
const isHidden=key=>!!hiddenKinds[holdOf(key)], isLocked=key=>!!lockedKinds[holdOf(key)], isHeld=key=>isHidden(key)||isLocked(key);
// What is locked or hidden does not stay selected.
function letGoHeld(){
  if(layer!=='objects') return;
  const free=id=>!isHeld(id.split('-')[0]);
  if(picked.some(id=>!free(id))){picked=picked.filter(free);pickedAs=null;}
  if(selected&&!free(selected)) selected=picked[0]||'';
  if(picked.length<2) picked=[];
}
function setHold(kind,what){
  const now=what==='lock'?lockedKinds:hiddenKinds, [name,it]=HOLDS[kind];
  now[kind]=!now[kind];
  letGoHeld();
  refresh();
  $('hint').textContent=what==='lock'?(now[kind]?name+' locked · Clicks and selection boxes pass over '+it:name+' unlocked'):
    now[kind]?name+' hidden on the floor plan · The 3D views and the tour still show '+it:name+' shown again';
}
// Something that was just added is selected for placing it: that shows and unlocks its kind.
function settleHolds(){
  if(layer!=='objects') return;
  const kinds=[...new Set([selected,...picked].filter(Boolean).map(id=>holdOf(id.split('-')[0])))].filter(k=>k&&(lockedKinds[k]||hiddenKinds[k]));
  if(!kinds.length) return;
  $('hint').textContent=kinds.map(k=>HOLDS[k][0]+(hiddenKinds[k]?' shown again':' unlocked')).join(' · ')+' for what was added';
  for(const k of kinds) lockedKinds[k]=hiddenKinds[k]=false;
}
const holdStore=()=>'drafttour.hold.'+(DATA.studio?.folder||all.name);
const heldNow=()=>Object.entries({lock:lockedKinds,hide:hiddenKinds}).flatMap(([what,now])=>Object.keys(HOLDS).filter(k=>now[k]).map(k=>what+'-'+k)).join(' ');
function setupHolds(){
  for(const k of Object.keys(HOLDS)) for(const what of ['lock','hide']) $(what+'-'+k).onclick=()=>setHold(k,what);
  keptHolds='';
  try{keptHolds=localStorage.getItem(holdStore())||'';}catch{}
  const was=keptHolds.split(' ');
  for(const k of Object.keys(HOLDS)){lockedKinds[k]=was.includes('lock-'+k);hiddenKinds[k]=was.includes('hide-'+k);}
  const gone=Object.keys(HOLDS).filter(k=>hiddenKinds[k]);
  if(gone.length||Object.values(lockedKinds).some(Boolean)) refresh();
  if(gone.length) $('hint').textContent=gone.map(k=>HOLDS[k][0]).join(' and ')+' still hidden on the floor plan · Show them under Lock and hide';
}
function holdButtons(){
  const held=heldNow();
  if(keptHolds!==null&&held!==keptHolds){
    keptHolds=held;
    try{if(held) localStorage.setItem(holdStore(),held);else localStorage.removeItem(holdStore());}catch{}
  }
  for(const k of Object.keys(HOLDS)) for(const [what,now] of [['lock',lockedKinds],['hide',hiddenKinds]]) $(what+'-'+k).setAttribute('aria-pressed',String(!!now[k]));
}
