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
const ID_WORDS={walls:'wall',doors:'door',windows:'window',partitions:'partition',items:'item',rooms:'room',stairs:'stair',fittings:'fitting',floors:'floor',pools:'pool'},
  ID_KINDS=Object.keys(ID_WORDS).slice(0,-2), PLAN_SCHEMA=7; // the version of the format, as in drafttour/ids.py
const levelsIn=doc=>(doc?.floors||[doc]).filter(level=>level&&typeof level==='object');
// Every list with objects that have an id: those of each floor, the floors themselves, and the pools. As [what has the list, kind, list]
const idLists=doc=>[...levelsIn(doc).flatMap(level=>ID_KINDS.map(kind=>[level,kind,level[kind]])),[doc,'floors',doc?.floors],[doc?.outside,'pools',doc?.outside?.pools]].filter(q=>Array.isArray(q[2]));
// A wall as the editor works with it: one written with at becomes the list, with its id
function wallList(w){
  if(!w||Array.isArray(w)||w.path||!Array.isArray(w.at)) return w;
  const list=[...w.at];
  if(w.id!==undefined) list.id=w.id;
  return list;
}
function readIds(doc){
  for(const level of levelsIn(doc)) if(Array.isArray(level.walls)) level.walls=level.walls.map(wallList);
  return doc;
}
// A wall as the file has it, and a floor or a whole plan with its walls written so
const fileWall=w=>Array.isArray(w)&&w.id!==undefined?{at:[...w],id:w.id}:w;
const fileLevel=level=>level?.walls?.some?.(w=>Array.isArray(w)&&w.id!==undefined)?{...level,walls:level.walls.map(fileWall)}:level;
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
  alike(option?.outside?.pools,design?.outside?.pools);
}
// A wall that was moved, stretched, straightened or bent is still the same wall: what takes its place keeps its id
function keepWallId(was,now){
  if(now&&typeof now==='object'&&now.id===undefined&&typeof was?.id==='string') now.id=was.id;
  return now;
}
// Where the object with this id is now: its floor, its list, its place in the list, and the object. Nothing if it is gone.
// A pool belongs to the lowest floor
function withId(id,doc=all){
  for(const [floorAt,level] of (doc?.floors||[doc]).entries()) for(const key of ID_KINDS){
    const i=(level?.[key]||[]).findIndex(o=>o?.id===id);
    if(i>=0) return {floor:floorAt,key,i,obj:level[key][i]};
  }
  for(const [key,list] of [['floors',doc?.floors],['pools',doc?.outside?.pools]]){
    const i=(list||[]).findIndex(o=>o?.id===id);
    if(i>=0) return {floor:key==='floors'?i:0,key,i,obj:list[i]};
  }
}
