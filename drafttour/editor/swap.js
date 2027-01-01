// Swap a piece: another model in the place of one that is there. The library opens on models like it, and a tap shows one in the
// plan at once, so they can be compared where they will stand. Whatever is tried is one step for undo.
//
// The new piece looks the way the old one did, keeps its back or side to the wall it stood against, and what stood on the old
// one stands on the new one.
let swap=null; // {ids, before, name, like, find, wanted, seen}
const swapKind=a=>typeof a.model==='string'?'model:'+a.model:a.parametric?'':'type:'+a.type;
const SWAP_GROUPS={table:'Tables',desk:'Office'}; // built-in shapes that the library has under another kind
const swapTypes=()=>new Set(Object.values(furnitureTypes));
function canSwap(list){
  const types=swapTypes();
  return !!list.length&&list.every(o=>o.key==='items'&&!isHeld(o.key)&&!Array.isArray(o.obj.model)&&!cabinetRun(o.obj)&&(types.has(o.obj.type)||Object.hasOwn(SWAP_GROUPS,o.obj.type))&&o.obj.type===list[0].obj.type);
}
// How far a model is from the old piece: another kind counts most, then another size. The nearest come first in the list.
function swapDistance(name,like){
  const meta=DATA.catalog[name],[w,h,d]=library[name]?planSize(name):meta.size;
  const off=(a,b)=>a&&b?Math.abs(Math.log(a/b)):0;
  return (furnitureTypes[name]!==like.type?4:0)+((meta.hangs||0)!==like.hangs?4:0)+(like.word&&pieceLabel(name).toLowerCase().split(' ').includes(like.word)?0:1)+
    off(w,like.w)+off(d,like.d)+off(h,like.high);
}
// The sides of a piece that something stands against, in its own frame: 2 for a wall or the edge of the floor, 1 for another piece
function swapSides(o,w,d,angle){
  const turn=faces.indexOf(o.obj.face||'down'),pose=[o.x+o.w/2,o.y+o.h/2,angle-90*turn];
  const walls=walkObstacles('wall',o.obj),others=walkObstacles(true,o.obj);
  const inside=(blocks,p)=>blocks.some(q=>Array.isArray(q[0])?insideRing(q,p):p[0]>q[0]&&p[0]<q[2]&&p[1]>q[1]&&p[1]<q[3]);
  const side=(sx,sy)=>{
    let most=0;
    for(const out of [10,60,110]) for(const along of [-.25,0,.25]){
      const p=posed(pose,[sx?sx*(w/2+out):along*w,sy?sy*(d/2+out):along*d]);
      if(!insideRing(M.outline,p)||inside(walls,p)) return 2;
      if(inside(others,p)) most=1;
    }
    return most;
  };
  return {left:side(-1,0),right:side(1,0),back:side(0,-1),front:side(0,1)};
}
// The new piece for this one: {item, error, note}
function swapped(o,name,sameSize){
  const obj=o.obj,meta=DATA.catalog[name],was=DATA.catalog[obj.model]||{},turn=faces.indexOf(obj.face||'down'),angle=obj.angle||0;
  const [w,d]=turn%2?[o.h,o.w]:[o.w,o.h],[a,b,c]=planSize(name);
  const [W,D]=sameSize?[w,d]:[tenth(a),tenth(c)];
  const near=swapSides(o,w,d,angle),shift=(low,high,by)=>low===high?0:(low>high?by:-by)/2;
  const [x,y]=posed([o.x+o.w/2,o.y+o.h/2,angle-90*turn],[shift(near.left,near.right,W-w),shift(near.back,near.front,D-d)]).map(tenth);
  const [r,s]=turn%2?[D,W]:[W,D];
  const item={type:furnitureTypes[name],model:name,at:sameSize?[x-r/2,y-s/2,x+r/2,y+s/2].map(tenth):[x,y],face:obj.face||'down',...keptColours(obj.colors,name),...keptColours(obj.finishes,name,'finishes')};
  if(angle) item.angle=angle;
  if(obj.added) item.added=obj.added;
  if(obj.id!==undefined) item.id=obj.id; // it stands in for the old one, also for what refers to that
  if(sameSize){
    const size=typeof obj.model==='string'&&library[obj.model]?planSize(obj.model):null;
    const high=obj.height??(size?tenth(obj.at.length===2?size[1]:size[1]*Math.sqrt(w*d/size[0]/size[2])):undefined);
    if(high) item.height=high;
  }
  const tall=item.height??b*Math.sqrt(W*D/a/c);
  if(!was.rests&&obj.walk_through!==undefined) item.walk_through=obj.walk_through;
  // A height that was chosen stays for a piece that is held up in the same way, unless the new one would go through the ceiling
  if(meta.rests) Object.assign(item,standing(name,topAt([x,y],o.i)));
  else if(!was.rests&&obj.above_floor!==undefined&&(was.hangs||0)===(meta.hangs||0)&&obj.above_floor+tall<=ceilingOver([x,y])) item.above_floor=obj.above_floor;
  const base=item.above_floor??hangAt(item,W,D),at={x,y,w:r,h:s,angle},now=modelFootprint(o,w,d,angle,'centre');
  const problem=modelFit(at,walkObstacles('wall',obj),base,tall,now);
  if(problem) return {error:base+tall>ceilingOver([x,y])+.01?'it is too high for this ceiling':'there is a wall, a door or a window in the way'};
  const over=!(meta.hangs||meta.rests||item.type==='rug'||item.type==='decor'||hasTrunk(item)||item.walk_through)&&modelFit(at,walkObstacles(true,obj),base,tall,now);
  return {item,note:over?'It touches another piece. Drag one of them away.':''};
}
// What stands on a piece, and what stands on that: [index, height above the top it stands on]
function standsOn(o){
  const all=records().filter(q=>q.key==='items'&&q.i!==o.i&&q.obj.above_floor>0&&!DATA.catalog[q.obj.model]?.hangs&&q.obj.type!=='wall_light');
  const found=[],from=[o];
  while(from.length){
    const under=from.shift();
    for(const q of all){
      if(found.some(f=>f.i===q.i)) continue;
      const p=[q.x+q.w/2,q.y+q.h/2],local=posed([0,0,-(under.obj.angle||0)],[p[0]-under.x-under.w/2,p[1]-under.y-under.h/2]);
      if(Math.abs(local[0])>under.w/2||Math.abs(local[1])>under.h/2) continue;
      if(Math.abs(q.obj.above_floor-topAt(p,-1,under.i))<=30){found.push(q);from.push(q);}
    }
  }
  return found;
}
function swapTo(name,card){
  if(!swap) return;
  swap.wanted=name;
  if(!library[name]) return loadPiece(name,card);
  const sameSize=$('swapSize').checked,ids=[...swap.ids,...($('swapAll').checked?swap.others:[])];
  swapUndo();
  const items=plan.items,refused=[],notes=new Set();
  let done=0;
  for(const id of ids){
    const o=records().find(q=>q.id===id);
    if(!o) continue;
    const result=swapped(o,name,sameSize);
    if(result.error){refused.push(result.error);continue;}
    const on=standsOn(o),before=on.map(q=>topAt([q.x+q.w/2,q.y+q.h/2],-1,o.i));
    items[o.i]=result.item;
    const next=records().find(q=>q.id===id),angle=o.obj.angle||0;
    on.forEach((q,k)=>{ // nearer to the middle on a smaller piece, and at its new height
      const local=posed([0,0,-angle],[q.x+q.w/2-o.x-o.w/2,q.y+q.h/2-o.y-o.h/2]);
      const p=posed([next.x+next.w/2,next.y+next.h/2,angle],[local[0]*Math.min(1,next.w/o.w),local[1]*Math.min(1,next.h/o.h)]);
      const top=topAt(p,-1,o.i),obj=structuredClone(q.obj),by=[p[0]-q.x-q.w/2,p[1]-q.y-q.h/2];
      obj.at=obj.at.map((v,j)=>tenth(v+by[j%2]));
      if(!top) notes.add(pieceLabel(q.obj.model||q.obj.type)+' no longer has anything to stand on.');
      else obj.above_floor=Math.max(0,tenth(q.obj.above_floor+(before[k]?top-before[k]:0)));
      items[q.i]=obj;
    });
    if(result.note) notes.add(result.note);
    if(!o.obj.model&&!o.obj.parametric&&Object.hasOwn(SWAP_GROUPS,o.obj.type)&&o.obj.seats!==0) notes.add(o.obj.type==='desk'?(o.obj.chairs==='none'?'The computer':'The chair and the computer')+' went with the old desk.':'Chairs that came with the old table went with it.');
    done++;
  }
  if(done){
    remember(swap.before);
    swap.step=swap.before;swap.name=name;
  }
  swapRefresh();
  const label=pieceLabel(name),why=refused[0];
  swapSay(!done?label+' does not fit here: '+why+'.'+(sameSize?'':' Try it with Keep the old size.'):
    [ids.length>1?label+' in '+done+' of '+ids.length+' places.':label+' is in its place.',refused.length?'In the other places '+why+'.':'',...notes].filter(Boolean).join(' '));
}
// Back to how it was before anything was tried. The library stays open.
function swapUndo(){
  if(!swap?.step) return;
  if(past.at(-1)===swap.step) past.pop();
  swap.step=null;swap.name='';
  const list=planIn(swap.before).items;
  plan.items=structuredClone(list);
  swap.before=snapshot();
}
function swapRefresh(){
  if(swap.ids.length>1) pick(swap.ids,swap.ids.at(-1));
  swap.seen=JSON.stringify(plan.items);
  refresh();
  swapCards();
}
function swapSay(text){$('swapNote').textContent=$('hint').textContent=text;}
function swapCards(){
  $('swapBack').disabled=!swap.name;
  for(const tile of $('catalogList').children) tile.children[0].setAttribute('aria-pressed',String(tile.children[0].dataset.model===(swap.name||swap.was)));
}
// Something else changed the pieces while the library was open, such as a button beside the plan: what was tried stays.
function swapStays(){if(swap&&swap.seen!==JSON.stringify(plan.items)) showFurniture(false);}
function startSwap(){
  const list=chosen();
  if(!canSwap(list)) return;
  const o=list[0],a=o.obj,side=['left','right'].includes(a.face),kind=swapKind(a);
  const label=typeof a.model==='string'?pieceLabel(a.model):title(a.type),meta=DATA.catalog[a.model]||{};
  const like={type:a.type,w:side?o.h:o.w,d:side?o.w:o.h,high:a.height||(library[a.model]?planSize(a.model)[1]:0),hangs:meta.hangs||0,word:label.toLowerCase().split(' ').at(-1)};
  const groups={};
  for(const [name,type] of Object.entries(furnitureTypes)) if(type===a.type) groups[furnitureGroup(name)]=(groups[furnitureGroup(name)]||0)+1;
  const category=SWAP_GROUPS[a.type]||typeof a.model==='string'&&!['Imported','Studio','Collection'].includes(meta.group)&&meta.group||Object.entries(groups).sort((p,q)=>q[1]-p[1])[0]?.[0]||'All';
  const ids=list.map(q=>q.id),others=kind&&list.every(q=>swapKind(q.obj)===kind)?records().filter(q=>q.key==='items'&&!ids.includes(q.id)&&!cabinetRun(q.obj)&&swapKind(q.obj)===kind).map(q=>q.id):[];
  if(!$('catalogList').children.length) buildCatalog();
  const find=[shelf,furnitureCategory,$('catalogSearch').value,$('catalogStyle').value];
  swap={ids,others,like,find,name:'',was:typeof a.model==='string'?a.model:'',step:null,before:snapshot(),seen:JSON.stringify(plan.items),
    rank:Object.fromEntries(Object.keys(furnitureTypes).map(name=>[name,swapDistance(name,like)]).sort((p,q)=>p[1]-q[1]).map(([name],i)=>[name,i]))};
  resetCatalog([...$('catalogFilters').children].some(q=>q.value===category)?category:'All');
  $('swapWhat').textContent=list.length>1?countOf(list.length):label+' · '+showUnits(Math.round(like.w)+' × '+Math.round(like.d)+' mm');
  $('swapSize').checked=$('swapAll').checked=false;
  $('swapAllRow').hidden=!others.length;
  $('swapAllText').textContent=others.length===1?'Also the other one like it on this floor':'Also the '+others.length+' others like it on this floor';
  $('swapNote').textContent='Tap a model to see it here. The most alike come first.';
  swapPanel(true);
  if(!decorating)showFurniture(true);
  swapCards();
}
function swapPanel(on){
  $('swapBar').hidden=$('swapFoot').hidden=!on;$('catalogHelp').hidden=on;
  $('catalogTitle').textContent=on?'Swap for':'3D furniture';
}
// The library closed. What is in the plan stays.
function endSwap(){
  if(!swap) return;
  const {name,find}=swap;
  swap=null;
  swapPanel(false);
  [shelf,furnitureCategory,$('catalogSearch').value,$('catalogStyle').value]=find;
  $('catalogFilters').value=furnitureCategory;
  for(const tile of $('catalogList').children) tile.children[0].setAttribute('aria-pressed','false');
  if(!name) return;
  recentPieces=[name,...recentPieces.filter(n=>n!==name)].slice(0,20);
  saveShelf('recent',recentPieces);
}
function cancelSwap(){
  swapUndo();
  swapRefresh();
  showFurniture(false);
  $('hint').textContent='Nothing was swapped';
}
function setupSwap(){
  $('swapBack').onclick=()=>{swapUndo();swapRefresh();swapSay('The old piece is back.');};
  for(const id of ['swapSize','swapAll']) $(id).onchange=()=>{if(swap?.wanted) swapTo(swap.wanted);};
}
