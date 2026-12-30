// Ids that stay with an object, such as a wall, a sofa, a light, a floor or a pool, for as long as it is in the plan. See drafttour/ids.py for what they are for.
//
// The handles this editor works with, such as walls-3, say where an object stands in its list, and that changes when
// the list is reordered or shortened. Its id does not: it is a setting of the object itself, kept through every edit,
// undo and redo, and written when the plan is saved. A plan without ids gets them when it is opened, and a copy of an
// object gets an id of its own. A design option keeps the id of each object it took over, so the same door can be
// found in every option.
//
// A straight wall is a list of four numbers here, and in a plan without ids. Its id rides on the list as a property,
// which the copies made for undo keep. In the file such a wall is written {at: [left, top, right, bottom], id: ...}.
//
// Code that changes any other object spreads the old one into the new, and the id comes along. A new list of four
// numbers for a wall has no id: keepWallId gives it the old wall's. Where a script puts such a list in the place of
// the old one and says nothing, stampIds still finds that it is the same wall.
const ID_WORDS={walls:'wall',doors:'door',windows:'window',partitions:'partition',items:'item',rooms:'room',stairs:'stair',fittings:'fitting',lifts:'lift',columns:'column',hoods:'surround',canopies:'canopy',signs:'sign',cladding:'cladding',
    railings:'railing',wall_finishes:'finish',services:'service',ceiling_openings:'ceilinghole',dimensions:'dimension',labels:'note',levels:'level',level_steps:'step',niches:'niche',floors:'floor',pools:'pool',areas:'area',plants:'plant',lights:'light',posts:'post',gates:'gate',dormers:'dormer',skylights:'skylight',steps:'steps',low_walls:'lowwall'},
  ID_KINDS=Object.keys(ID_WORDS).slice(0,-11), PLAN_SCHEMA=42; // the version of the format, as in drafttour/ids.py
const levelsIn=doc=>(doc?.floors||[doc]).filter(level=>level&&typeof level==='object');
// Where the lists of the garden and the roof are: what holds them, and their name there
const GARDEN_LISTS={pools:['','pools'],areas:['','areas'],plants:['','plants'],lights:['','lights'],posts:['','posts'],gates:['fence','gates'],dormers:['roof','dormers'],skylights:['roof','windows'],steps:['','steps'],low_walls:['','low_walls']};
const gardenPart=(doc,kind)=>{const [part]=GARDEN_LISTS[kind];return part?doc?.outside?.[part]:doc?.outside;}, gardenList=(doc,kind)=>gardenPart(doc,kind)?.[GARDEN_LISTS[kind][1]];
// Every list with objects that have an id: those of each floor, the floors themselves, and those of the garden. As [what has the list, kind, list]
const idLists=doc=>[...levelsIn(doc).flatMap(level=>ID_KINDS.map(kind=>[level,kind,level[kind]])),[doc,'floors',doc?.floors],...Object.keys(GARDEN_LISTS).map(kind=>[gardenPart(doc,kind),kind,gardenList(doc,kind)])].filter(q=>Array.isArray(q[2]));
// A wall as the editor works with it: one written with at becomes the list, with its id
function wallList(w){
  if(!w||Array.isArray(w)||w.path||!Array.isArray(w.at)) return w;
  return listWith(w.at,w.id);
}
function listWith(from,id){
  const list=[...from];
  if(id!==undefined) list.id=id;
  return list;
}
// A column and a piece of cladding are lists too, written {at: ..., id: ...} and {shape: ..., id: ...}
const BARE={columns:'at',cladding:'shape'};
function readIds(doc){
  for(const level of levelsIn(doc)){
    if(Array.isArray(level.walls)) level.walls=level.walls.map(wallList);
    for(const [kind,word] of Object.entries(BARE)) if(Array.isArray(level[kind])) level[kind]=level[kind].map(o=>Array.isArray(o?.[word])?listWith(o[word],o.id):o);
  }
  return doc;
}
// A wall as the file has it, and a floor or a whole plan with its walls, columns and cladding written so
function fileLevel(level){
  let out=level;
  for(const [kind,word] of [['walls','at'],...Object.entries(BARE)])
    if(level?.[kind]?.some?.(o=>Array.isArray(o)&&o.id!==undefined)) out={...out,[kind]:level[kind].map(o=>Array.isArray(o)&&o.id!==undefined?{[word]:[...o],id:o.id}:o)};
  return out;
}
const fileDoc=doc=>doc?.floors?{...doc,floors:doc.floors.map(fileLevel)}:fileLevel(doc);
function freshId(kind,taken){
  const letters='abcdefghijklmnopqrstuvwxyz0123456789';
  for(;;){
    const dice=new Uint8Array(6);
    if(typeof crypto==='object'&&crypto?.getRandomValues) crypto.getRandomValues(dice);
    else for(let i=0;i<6;i++) dice[i]=Math.random()*256;
    const id=ID_WORDS[kind]+'-'+Array.from(dice,n=>letters[n%36]).join('');
    if(!taken.has(id)){taken.add(id);return id;}
  }
}
// What stampIds saw the last time: the id of each object, and the ids of each floor's lists in their order
const idBefore=new WeakMap(), idsBefore=new WeakMap();
// Every object of these kinds has an id, and no two share one. Run after each change, it finds what was
// added, copied or put in the place of another since. Returns the ids
function stampIds(doc=all){
  const lists=idLists(doc);
  const each=fn=>{for(const [,kind,list] of lists) list.forEach(o=>{if(o&&typeof o==='object') fn(o,kind);});};
  const here=new Set();
  each(o=>{if(typeof o.id==='string') here.add(o.id);});
  // What stands without an id where an object stood, in a list as long as before, is that object, changed
  for(const [level,kind,list] of lists){
    const was=idsBefore.get(level)?.[kind];
    if(was?.length!==list.length) continue;
    list.forEach((o,i)=>{
      if(!o||typeof o!=='object'||o.id!==undefined||!was[i]||here.has(was[i])) return;
      o.id=was[i];here.add(was[i]);
    });
  }
  // Of two with the same id, the one that had it before keeps it, else the first. The other is its copy
  const owner=new Map();
  each(o=>{if(typeof o.id==='string'&&idBefore.get(o)===o.id&&!owner.has(o.id)) owner.set(o.id,o);});
  each(o=>{if(typeof o.id==='string'&&!owner.has(o.id)) owner.set(o.id,o);});
  each((o,kind)=>{
    if(typeof o.id!=='string'||owner.get(o.id)!==o) o.id=freshId(kind,here);
    idBefore.set(o,o.id);
  });
  for(const holder of new Set(lists.map(q=>q[0]))) idsBefore.set(holder,{});
  for(const [holder,kind,list] of lists) idsBefore.get(holder)[kind]=list.map(o=>o?.id);
  if(doc&&doc===all) doc.schema=PLAN_SCHEMA; // the plan is in the format that has ids from here on
  return here;
}
// A design option saved before there were ids: what it has unchanged from the design, on the same floor, is the same
// object, and gets the id it has there. So is a room or a floor of the same name, whatever its shape is now. The rest of the option gets ids of its own from stampIds
function sameIds(option,design){
  const look=o=>JSON.stringify(Array.isArray(o)?o:{...o,id:undefined}), floors=levelsIn(design);
  const alike=(list,there)=>{
    const known=new Map();
    for(const o of there||[]) if(typeof o?.id==='string'&&!known.has(look(o))) known.set(look(o),o.id);
    for(const o of Array.isArray(list)?list:[]){
      if(!o||typeof o!=='object'||o.id!==undefined||!known.has(look(o))) continue;
      o.id=known.get(look(o));known.delete(look(o));
    }
  };
  const called=(list,there)=>{
    const taken=new Set((list||[]).map(r=>r?.id));
    for(const r of list||[]){
      const same=r&&r.id===undefined&&r.name!==undefined&&(there||[]).find(q=>q.name===r.name);
      if(same?.id&&!taken.has(same.id)){r.id=same.id;taken.add(same.id);}
    }
  };
  levelsIn(option).forEach((level,f)=>{
    for(const kind of ID_KINDS) alike(level[kind],floors[f]?.[kind]);
    called(level.rooms,floors[f]?.rooms);
  });
  called(option?.floors,design?.floors);
  for(const kind in GARDEN_LISTS) alike(gardenList(option,kind),gardenList(design,kind));
}
// A wall that was moved, stretched, straightened or bent is still the same wall: what takes its place keeps its id. So is a column or a piece of cladding
function keepWallId(was,now){
  if(now&&typeof now==='object'&&now.id===undefined&&typeof was?.id==='string') now.id=was.id;
  return now;
}
// Where the object with this id is now: its floor, its list, its place in the list, and the object. Nothing if it is gone.
// What is in the garden belongs to the lowest floor, and a pool on a floor to that floor
function withId(id,doc=all){
  for(const [holder,key,list] of idLists(doc)){
    const i=list.findIndex(o=>o?.id===id);
    if(i>=0) return {floor:key==='floors'?i:key==='pools'&&list[i].floor?list[i].floor-1:Math.max(0,(doc.floors||[]).indexOf(holder)),key,i,obj:list[i]};
  }
}
