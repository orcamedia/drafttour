// What was copied, kept in this browser for every project: copy in one, open another, in this tab or in the next, and paste. A plan
// names what DraftTour, the studio's library and the collections have. A model that only the first project has goes along, and
// is kept inside the plan it is pasted in, like a model imported there. Where the browser keeps nothing, copying works inside this page.
const COPY_SHELF='drafttour-copied';
let copiedWall=null, copyNews=null; // copiedWall: a TV wall, see tvwall.js. What else was copied is copied, in group.js
const copyPage=()=>typeof location==='object'&&location?location.origin+location.pathname:'';
function copyShelf(mode,ask){
  return new Promise((done,fail)=>{
    const open=indexedDB.open(COPY_SHELF,1);
    open.onupgradeneeded=()=>open.result.createObjectStore('kept');
    open.onerror=()=>fail(open.error);
    open.onsuccess=()=>{
      const db=open.result, work=db.transaction('kept',mode), asked=ask(work.objectStore('kept'));
      work.oncomplete=()=>{db.close();done(asked.result);};
      work.onerror=work.onabort=()=>{db.close();fail(work.error);};
    };
  });
}
// key: objects or wall. Newer than anything copied before it, also in the same millisecond.
function keepCopy(key,value){
  value={...value,project:String(all.name||''),page:copyPage(),at:Math.max(Date.now(),(copied?.at||0)+1,(copiedWall?.at||0)+1)};
  if(key==='objects') copied=value; else copiedWall=value;
  showPaste();
  if(typeof indexedDB==='object') try{copyShelf('readwrite',s=>s.put(value,key)).then(()=>copyNews?.postMessage(key)).catch(()=>{});}catch{}
}
// What another page copied since
async function readCopies(){
  try{
    const [objects,wall]=await Promise.all(['objects','wall'].map(key=>copyShelf('readonly',s=>s.get(key))));
    if(objects?.at>(copied?.at||0)) copied=objects;
    if(wall?.at>(copiedWall?.at||0)) copiedWall=wall;
    showPaste();
  }catch{}
}
const fromElsewhere=c=>!!c?.page&&c.page!==copyPage();
const copySource=c=>fromElsewhere(c)&&c.project?' from '+c.project:'';
function showPaste(){
  const button=$('pasteHere');
  button.hidden=layer!=='objects'||!copied;
  if(copied) button.textContent='Paste '+countOf(copied.parts.length)+copySource(copied);
}
// The models that only this plan has: imported into it, or a file in its own folder
const ownModel=name=>typeof name==='string'&&!!library[name]&&(!DATA.catalog[name]||DATA.catalog[name].group==='Imported');
// As a plan keeps a model, see validate_custom in models.py: the page has the numbers of a file packed, and knows more of it
const MODEL_PARTS='n c mean r m pos idx nor uv map rough bump two holes'.split(' ');
function plainModel({size,triangles,prims}){
  const code=list=>modelBase64(new Uint8Array(list.buffer,list.byteOffset,list.byteLength));
  return {size,triangles,prims:prims.map(p=>{
    const out=Object.fromEntries(MODEL_PARTS.filter(k=>p[k]!==undefined).map(k=>[k,p[k]]));
    if(!p.t) return out;
    const {pos,nor,uv,idx}=shape(p);
    return {...out,pos:{...p.pos,d:code(pos)},nor:code(nor),idx:code(idx),...(uv&&{uv:{...p.uv,d:code(uv)}})};
  })};
}
function carriedModels(parts){
  const out={};
  for(const {obj} of parts) if(ownModel(obj.model)) out[obj.model]=plainModel(library[obj.model]);
  return out;
}
const sameModel=(a,b)=>a.triangles===b.triangles&&a.prims.length===b.prims.length&&JSON.stringify(plainModel(a))===JSON.stringify(plainModel(b));
// The name a model from another project has here. The same model pasted again is not kept twice.
function takeModel(name,model){
  if(library[name]&&sameModel(library[name],model)) return name;
  const had=Object.keys(library).find(n=>DATA.catalog[n]?.group==='Imported'&&sameModel(library[n],model));
  if(had) return had;
  const stem='custom_'+(name.replace(/^.*\//,'').replace(/\.glb$/i,'').replace(/^custom_/,'').toLowerCase().replace(/[^a-z0-9]+/g,'_').slice(0,48).replace(/^_+|_+$/g,'')||'model');
  let fresh=stem;
  for(let i=2;Object.hasOwn(library,fresh);i++) fresh=stem+'_'+i;
  library[fresh]=model;
  furnitureTypes[fresh]='box';
  DATA.catalog[fresh]={type:'box',group:'Imported'};
  if($('catalogList').children?.length) buildCatalog([fresh]);
  return fresh;
}
// What was copied, with the names its models have in this plan. Nothing is added to the plan yet.
function copiedParts(c){
  const names=Object.fromEntries(Object.entries(c.models||{}).map(([name,model])=>[name,takeModel(name,model)]));
  return c.parts.map(({key,obj})=>({key,obj:Object.hasOwn(names,obj.model)?{...obj,model:names[obj.model]}:obj}));
}
// The models of the studio's library and the collections that this page has not loaded yet
const missingModels=c=>[...new Set(c.parts.map(({obj})=>obj.model))].filter(name=>typeof name==='string'&&!library[name]&&!Object.hasOwn(c.models||{},name));
async function fetchModels(names){
  for(const name of names){
    const at=DATA.catalog[name]?.at, answer=at&&await fetch(at+'.json').catch(()=>null);
    if(!answer?.ok) throw Error('Not pasted · '+pieceLabel(name)+' is not on this computer');
    library[name]=await answer.json();
  }
}
// Pieces that reach above the ceiling of this floor, in words
function aboveCeiling(ids){
  const items=sceneObjects(false).items, most=Math.max(0,...ids.filter(id=>id.startsWith('items-')).map(id=>{
    const item=items[id.slice(6)], {z1,lifts}=pieceTall(item);
    return z1+(lifts?item.above_floor||0:0);
  }));
  return most>M.ceil+1?' · Reaches '+lengthText(most)+', above the ceiling at '+lengthText(M.ceil):'';
}
function setupCopying(){
  $('pasteHere').onclick=()=>{pointerAt=null;pasteCopied();}; // in the middle of the view
  showPaste();
  if(typeof indexedDB!=='object') return;
  readCopies();
  try{copyNews=new BroadcastChannel(COPY_SHELF);copyNews.onmessage=readCopies;}catch{}
  window.addEventListener('focus',readCopies);
}
