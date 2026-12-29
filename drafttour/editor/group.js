// Several objects chosen on the plan at once: moved, lined up, copied and deleted together. picked holds their ids
// when there are two or more, and selected is one of them. Each is remembered as it was when it was chosen: once
// something else has changed one of them, the choice no longer says what the person sees, and it is dropped.
let picked=[], pickedAs=null, copied=null, repeat=null, repeatStays=false, pointerAt=null;
function group(){
  if(picked.length<2) return [];
  const list=layer==='objects'&&picked.includes(selected)?records().filter(o=>picked.includes(o.id)):[];
  pickedAs??=new Map(list.map(o=>[o.id,JSON.stringify(o.obj)]));
  if(list.length===picked.length&&list.every(o=>pickedAs.get(o.id)===JSON.stringify(o.obj))) return list;
  picked=[];pickedAs=null;
  return [];
}
// Choose these objects. main is the one the lists show, or the last of them.
function pick(ids,main){
  const list=records().filter(o=>ids.includes(o.id));
  picked=list.length>1?list.map(o=>o.id):[];
  pickedAs=null;
  selected=list.some(o=>o.id===main)?main:list.at(-1)?.id||'';
}
// What a command works on: the group, or the one object that is selected.
function chosen(){
  const g=group(), o=g.length||layer!=='objects'?null:current();
  return g.length?g:o?[o]:[];
}
const spanOf=list=>[Math.min(...list.map(o=>o.x)),Math.min(...list.map(o=>o.y)),Math.max(...list.map(o=>o.x+o.w)),Math.max(...list.map(o=>o.y+o.h))];
const countOf=n=>n+(n===1?' object':' objects');
// An object of the plan as it is, moved over. Nothing is shared with the one it came from.
function movedObject(key,was,dx,dy){
  const by=v=>v.length===2?[v[0]+dx,v[1]+dy]:slide(v,dx,dy);
  if(key==='partitions'){const [a,b,c,d]=was.line;return structuredClone(partitionWith(was,[a+dx,b+dy],[c+dx,d+dy],gapsOf(was)));}
  if(Array.isArray(was)) return keepWallId(was,by(was));
  return structuredClone(was.path?{...was,path:was.path.map(by)}:{...was,[was.at?'at':'line']:by(was.at||was.line)});
}
// Each of them moved from where it was in original, by what by(o) gives. Doors and windows in a wall or partition
// that moves go along, unless they are moved themselves. Rooms stay: Find rooms fits them afterwards.
function shiftGroup(list,by,original){
  const moves=new Map(list.map(o=>[o.id,by(o)])), along=new Map();
  for(const o of list){
    if(o.key==='walls') for(const key of ['doors','windows']) (original[key]||[]).forEach((q,n)=>{if(rides(original.walls[o.i],q,original.walls)) along.set(key+'-'+n,moves.get(o.id));});
    if(o.key==='partitions') for(const {i} of doorsIn(original.partitions[o.i],original)) along.set('doors-'+i,moves.get(o.id));
  }
  for(const [id,d] of along) if(!moves.has(id)) moves.set(id,d);
  for(const [id,[dx,dy]] of moves){
    const cut=id.lastIndexOf('-'), key=id.slice(0,cut), i=+id.slice(cut+1);
    plan[key][i]=movedObject(key,original[key][i],dx,dy);
  }
  pickedAs=null;
}
function moveEach(g,by,done,none){
  const moves=new Map(g.map(o=>[o.id,by(o)]));
  if([...moves.values()].every(([dx,dy])=>!dx&&!dy)){$('hint').textContent=none;return;}
  const before=snapshot();
  shiftGroup(g,o=>moves.get(o.id),planIn(before));
  remember(before);refresh();
  $('hint').textContent=done;
}
function lineUp(how){
  const g=group(), k=['left','centre','right'].includes(how)?0:1, part=['left','top'].includes(how)?0:['right','bottom'].includes(how)?1:.5;
  if(!g.length) return;
  const box=spanOf(g), to=box[k]+(box[k+2]-box[k])*part;
  moveEach(g,o=>{const d=Math.round(to-([o.x,o.y][k]+[o.w,o.h][k]*part));return k?[0,d]:[d,0];},'Lined up on the '+how,'Already lined up');
}
// The same gap between each and the next, with the first and the last where they are.
function spaceOut(k){
  const g=group().sort((a,b)=>[a.x,a.y][k]-[b.x,b.y][k]), size=o=>[o.w,o.h][k];
  if(g.length<3) return;
  const box=spanOf(g), gap=(box[k+2]-box[k]-g.reduce((n,o)=>n+size(o),0))/(g.length-1), moves=new Map();
  let at=box[k];
  for(const o of g){const d=Math.round(at-[o.x,o.y][k]);moves.set(o.id,k?[0,d]:[d,0]);at+=size(o)+gap;}
  moveEach(g,o=>moves.get(o.id),'Spaced evenly, '+Math.round(gap)+' mm apart','Already spaced evenly');
}
// parts: [{key, obj}]. Returns the ids of the copies.
function addCopies(parts,dx,dy){
  return parts.map(({key,obj})=>{const list=plan[key]??=[];list.push(movedObject(key,obj,dx,dy));return key+'-'+(list.length-1);});
}
// A copy beside what is chosen, which is chosen in its place. Duplicating that copy takes the same step again, also
// after it was moved: a row of desks is one duplicate, one move, and a duplicate for each of the rest.
function duplicateChosen(){
  const list=chosen();
  if(!list.length) return;
  const [x0,y0,x1,y1]=spanOf(list), first=list[0], w=Math.max(x1-x0,300), h=Math.max(y1-y0,300);
  let d=repeat&&repeat.ids.join()===list.map(o=>o.id).join()?[first.x-repeat.from[0],first.y-repeat.from[1]]:null;
  if(!d||!d[0]&&!d[1]) d=x1+w<=X?[w,0]:y1+h<=Y?[0,h]:x0-w>=0?[-w,0]:[300,300];
  edit(()=>pick(addCopies(list.map(o=>({key:o.key,obj:o.obj})),...d)));
  repeat={ids:chosen().map(o=>o.id),from:[first.x,first.y]};
  $('hint').textContent=(list.length>1?countOf(list.length)+' duplicated':'Duplicated')+' · Duplicate again to repeat the same step';
}
function copyChosen(){
  const list=chosen();
  if(!list.length) return false;
  const parts=list.map(o=>({key:o.key,obj:structuredClone(o.obj)}));
  keepCopy('objects',{parts,box:spanOf(list),models:carriedModels(parts),lights:Object.fromEntries(parts.filter(q=>lightFile(q.obj.light_file)).map(q=>[q.obj.light_file,lightFile(q.obj.light_file)]))}); // for every project, see copying.js
  $('hint').textContent=countOf(list.length)+' copied · Paste here, on another floor or in another project';
  return true;
}
// Under the pointer, or in the middle of the view. Also on another floor.
function pasteCopied(){
  if(!copied) return false;
  const from=copied, onto=plan, to=pointerAt||[cx,cy], missing=missingModels(from);
  if(!missing.length){placeCopied(from,to);return true;}
  $('hint').textContent='Loading '+(missing.length===1?pieceLabel(missing[0]):missing.length+' models')+'…';
  fetchModels(missing).then(()=>{if(plan===onto&&layer==='objects'&&!drag) placeCopied(from,to);},e=>{$('hint').textContent=e.message;});
  return true;
}
function placeCopied(from,to){
  const [x0,y0,x1,y1]=from.box, step=+$('snap').value, d=[to[0]-(x0+x1)/2,to[1]-(y0+y1)/2].map(v=>Math.round(v/step)*step), parts=copiedParts(from);
  let ids;
  edit(()=>{for(const q of parts) if(from.lights?.[q.obj.light_file]) q.obj={...q.obj,light_file:keepLight(q.obj.light_file,from.lights[q.obj.light_file])};ids=addCopies(parts,...d);pick(ids);});
  $('hint').textContent=countOf(parts.length)+' pasted'+copySource(from)+aboveCeiling(ids);
}
// An object turned a quarter about a point: counter-clockwise on the screen, as Rotate turns one object.
function turnedObject(key,was,[px,py]){
  const turn=([x,y])=>[tenth(px+y-py),tenth(py-x+px)];
  const box=([x,y,b,d])=>{const p=turn([x,y]), q=turn([b,d]);return [Math.min(p[0],q[0]),Math.min(p[1],q[1]),Math.max(p[0],q[0]),Math.max(p[1],q[1])];};
  if(key==='partitions') return structuredClone(partitionWith(was,turn(was.line.slice(0,2)),turn(was.line.slice(2)),gapsOf(was)));
  if(Array.isArray(was)) return keepWallId(was,box(was));
  const out=structuredClone(was);
  if(out.path) out.path=out.path.map(turn);
  else if(out.line) out.line=[...turn(out.line.slice(0,2)),...turn(out.line.slice(2))];
  else out.at=out.at.length===2?turn(out.at):box(out.at);
  if(key==='doors'){
    out.swing=faces[(faces.indexOf(out.swing)+1)%4];
    if(!out.double&&out.hinge) out.hinge=({left:'bottom',bottom:'right',right:'top',top:'left'})[out.hinge];
  }else if(key==='items'&&!out.path&&!out.line) out.face=faces[(faces.indexOf(out.face||'down')+1)%4];
  return out;
}
// The group turned a quarter about its middle, each object keeping its place among the others. Doors and windows in
// a wall or partition that turns go along. Turning again uses the same middle, so four turns end where they began.
let turnedAs=null;
function rotateGroup(){
  const g=group();
  if(!g.length) return;
  const before=snapshot(), original=planIn(before), ids=new Set(g.map(o=>o.id)), [x0,y0,x1,y1]=spanOf(g);
  for(const o of g){
    if(o.key==='walls') for(const key of ['doors','windows']) (original[key]||[]).forEach((q,n)=>{if(rides(original.walls[o.i],q,original.walls)) ids.add(key+'-'+n);});
    if(o.key==='partitions') for(const {i} of doorsIn(original.partitions[o.i],original)) ids.add('doors-'+i);
  }
  const pivot=turnedAs?.as===JSON.stringify(g.map(o=>o.obj))?turnedAs.pivot:[Math.round((x0+x1)/2),Math.round((y0+y1)/2)];
  for(const id of ids){
    const cut=id.lastIndexOf('-'), key=id.slice(0,cut), i=+id.slice(cut+1);
    plan[key][i]=turnedObject(key,original[key][i],pivot);
  }
  pickedAs=null;
  remember(before);refresh();
  turnedAs={pivot,as:JSON.stringify(group().map(o=>o.obj))};
  $('hint').textContent=countOf(g.length)+' turned a quarter · Rotate again to go on';
}
function deleteChosen(){
  const g=group();
  if(!g.length) return;
  edit(()=>{for(const o of g.toSorted((a,b)=>b.i-a.i)) plan[o.key].splice(o.i,1);picked=[];selected='';});
  $('hint').textContent=countOf(g.length)+' deleted';
}
function groupFields(g){
  const button=(id,text)=>'<button id="'+id+'">'+text+'</button>', row=(...list)=>'<div class="row">'+list.join('')+'</div>';
  $('selection').textContent=countOf(g.length)+' selected';
  $('fields').innerHTML=row(button('rotate','Rotate'),button('duplicate','Duplicate'),button('copyThis','Copy'))+row(mirrorButtons())+row(button('remove','Delete'))+(canSwap(g)?button('swapPiece','Swap for another…'):'')+basicFields(g)+colourFields(g)+
    '<small>Line up</small>'+row(button('line-left','Left'),button('line-centre','Centre'),button('line-right','Right'))+
    row(button('line-top','Top'),button('line-middle','Middle'),button('line-bottom','Bottom'))+
    (g.length>2?'<small>Space evenly</small>'+row(button('space-across','Across'),button('space-down','Down')):'')+openingSetFields(g);
  wireOpeningSets();
  wireMirror();
  wireColours(g);
  wireBasics(g);
  $('rotate').onclick=rotateGroup;
  if($('swapPiece')) $('swapPiece').onclick=startSwap;
  $('duplicate').onclick=duplicateChosen;
  $('copyThis').onclick=copyChosen;
  $('remove').onclick=deleteChosen;
  for(const how of ['left','centre','right','top','middle','bottom']) $('line-'+how).onclick=()=>lineUp(how);
  if(g.length>2){$('space-across').onclick=()=>spaceOut(0);$('space-down').onclick=()=>spaceOut(1);}
}
// Select several: for a touch screen, where no key can be held. While it is on, each tap works as with Shift held.
let pickingSeveral=false;
function setSeveral(on){
  pickingSeveral=on;
  $('pickSeveral').classList.toggle('active',on);
  $('pickSeveral').setAttribute('aria-pressed',String(on));
  $('pickSeveral').textContent=on?'Done selecting':'Select several';
}
function allOnFloor(){
  pick(records().filter(o=>!isHeld(o.key)).map(o=>o.id),selected);refresh();
  $('hint').textContent=picked.length?countOf(picked.length)+' selected · Drag one to move them all':layerHint();
}
// The menu of a right-click on the plan, for what is under the pointer: the commands that also have keys.
let menuAt=null;
function closePlanMenu(focus=true){
  if($('planMenu').hidden) return;
  $('planMenu').hidden=true;
  document.removeEventListener('pointerdown',menuAway,true);
  if(focus) $('stage').focus({preventScroll:true});
}
function menuAway(e){if(!$('planMenu').contains(e.target)) closePlanMenu(false);}
function planMenu(e){
  if(directTool){ // while drawing, a right-click ends the wall, as Enter does
    e.preventDefault();
    if(directTool.kind==='wall'&&directTool.points.length>1) finishWalls();
    else if(directTool.points.length){directTool.points=[];directTool.hover=null;directPaint();}
    return;
  }
  if(layer!=='objects'||drag||ruler||tracing||placing||piece||libraryOpen||floorsOpen) return;
  e.preventDefault();
  const id=e.target.closest('[data-id]')?.dataset.id||'', p=point(e), menu=$('planMenu');
  if(!id||!group().some(o=>o.id===id)){picked=[];selected=id;} // what is under the pointer, unless it is one of the group
  refresh();
  menuAt=[p.x,p.y];
  const n=chosen().length, mac=/Mac|iPhone|iPad/.test(navigator.platform), cmd=k=>(mac?'⌘':'Ctrl+')+k;
  const rows=n?[['duplicate','Duplicate',cmd('D')],['copy','Copy',cmd('C')],['cut','Cut',cmd('X')],...(copied?[['paste','Paste here',cmd('V')]]:[]),
      ...($('rotate')?[['rotate','Rotate','R']]:[]),...($('swapPiece')?[['swapPiece','Swap for another…','']]:[]),['mirrorAcross','Mirror left to right','⇧H'],['mirrorDown','Mirror top to bottom','⇧V'],['remove','Delete'+(n>1?' '+countOf(n):''),'Del']]:
    [['paste','Paste here',cmd('V'),!copied],['all','Select all',cmd('A'),!records().some(o=>!isHeld(o.key))],['floorAcross',(models.length>1?'Mirror all floors':'Mirror the floor')+' left to right',''],['floorDown',(models.length>1?'Mirror all floors':'Mirror the floor')+' top to bottom',''],['fit','Fit plan','F']];
  menu.innerHTML=rows.map(([what,text,key,off])=>'<button role="menuitem" data-do="'+what+'"'+(off?' disabled':'')+'><span>'+text+'</span><kbd>'+key+'</kbd></button>').join('');
  menu.hidden=false;
  const {width,height}=menu.getBoundingClientRect();
  menu.style.left=Math.max(4,Math.min(e.clientX,innerWidth-width-4))+'px';
  menu.style.top=Math.max(4,Math.min(e.clientY,innerHeight-height-4))+'px';
  const items=()=>[...menu.querySelectorAll('button:not(:disabled)')];
  for(const button of items()) button.onclick=()=>{
    const what=button.dataset.do;
    closePlanMenu();
    if(what==='duplicate') duplicateChosen();
    else if(what==='copy') copyChosen();
    else if(what==='cut'){if(copyChosen()) $('remove')?.click();}
    else if(what==='paste'){pointerAt=menuAt;pasteCopied();}
    else if(what==='all') allOnFloor();
    else if(what==='floorAcross'||what==='floorDown') mirrorFloor(what==='floorDown'?1:0);
    else $(what)?.click(); // rotate, remove and fit are the buttons of the page
  };
  menu.onkeydown=k=>{
    k.stopPropagation();
    const list=items(), at=list.indexOf(document.activeElement), step={ArrowDown:1,ArrowUp:-1}[k.key];
    if(k.key==='Escape'||k.key==='Tab'){k.preventDefault();closePlanMenu();}
    else if(step){k.preventDefault();list[(at+step+list.length)%list.length]?.focus();}
    else if(k.key==='Home'||k.key==='End'){k.preventDefault();list.at(k.key==='Home'?0:-1)?.focus();}
  };
  menu.oncontextmenu=k=>k.preventDefault();
  document.addEventListener('pointerdown',menuAway,true);
  items()[0]?.focus();
}
// A press with Shift, Ctrl or ⌘ held: on an object it joins or leaves the group, on open floor it starts a box.
function pickMore(e){
  const id=e.target.closest('[data-id]')?.dataset.id, now=group().map(o=>o.id), p=point(e);
  if(!now.length&&selected) now.push(selected);
  if(id){
    pick(now.includes(id)?now.filter(n=>n!==id):[...now,id],now.includes(id)?undefined:id);
    $('stage').focus({preventScroll:true});
    refresh();
    $('hint').textContent=picked.length?countOf(picked.length)+' selected · Drag one to move them all':layerHint();
    return;
  }
  drag={box:[p.x,p.y,p.x,p.y],id:e.pointerId,keep:now,hint:TALK.written($('hint')),cx,cy,size:[X,Y]};
  $('stage').focus({preventScroll:true});
  drawing.setPointerCapture(e.pointerId);
}
// The box as it was let go. Drawn to the right it takes what lies inside it, to the left also what it touches,
// as in CAD programs.
function pickBox(){
  const [a,b,c,d]=drag.box, x0=Math.min(a,c), x1=Math.max(a,c), y0=Math.min(b,d), y1=Math.max(b,d), touch=c<a;
  if(x1-x0<1&&y1-y0<1) return;
  const inside=records().filter(o=>!isHeld(o.key)&&(touch?o.x<=x1&&o.x+o.w>=x0&&o.y<=y1&&o.y+o.h>=y0:o.x>=x0&&o.x+o.w<=x1&&o.y>=y0&&o.y+o.h<=y1)).map(o=>o.id);
  pick([...new Set([...drag.keep,...inside])]);
  const n=picked.length||(selected?1:0);
  drag.hint=n?countOf(n)+' selected'+(n>1?' · Drag one to move them all':''):'Nothing in the box · Drag to the left to take what it touches';
}
function groupInk(g){
  const frame=o=>`<rect pointer-events="none" transform="rotate(${o.obj.angle||0} ${o.x+o.w/2} ${o.y+o.h/2})" x="${o.x}" y="${o.y}" width="${o.w}" height="${o.h}" fill="#b98a6c33" stroke="#8a5236" stroke-width="3" vector-effect="non-scaling-stroke"/>`;
  if(!drag?.box) return g.map(frame).join('');
  const [a,b,c,d]=drag.box;
  return g.map(frame).join('')+`<rect id="pickBox" pointer-events="none" x="${Math.min(a,c)}" y="${Math.min(b,d)}" width="${Math.abs(c-a)}" height="${Math.abs(d-b)}" fill="#8a523618" stroke="#8a5236" stroke-width="1.5" ${c<a?'stroke-dasharray="6 4" ':''}vector-effect="non-scaling-stroke"/>`;
}
// Keys for the plan. True when the key was used.
function planKey(e){
  if(e.target.tagName==='TEXTAREA'||e.target.isContentEditable||e.altKey) return false;
  const key=e.key.toLowerCase(), command=e.metaKey||e.ctrlKey, press=id=>{const b=$(id);if(!b||b.disabled||!b.getClientRects().length) return false;b.click();return true;};
  if(command){
    if(!(canvas.hidden||walking)||layer!=='objects'||e.shiftKey) return false;
    if(key==='a') allOnFloor();
    else if(key==='d') duplicateChosen();
    else if(key==='c'){if(String(getSelection())||!copyChosen()) return false;}
    else if(key==='x'){if(!copyChosen()) return false;$('remove')?.click();}
    else if(key==='v'){if(!pasteCopied()) return false;}
    else return false;
    e.preventDefault();
    return true;
  }
  if(key==='+'||key==='='){magnify(1.25);return true;}
  if(key==='-'){magnify(.8);return true;}
  if(canvas.hidden&&e.shiftKey&&(key==='h'||key==='v')) return press(key==='h'?'mirrorAcross':'mirrorDown');
  if(modelView()&&!e.shiftKey&&(key==='f'||key==='r')) return press(key==='f'?'fit':'rotate');
  if(key==='r'&&e.shiftKey&&!group().length&&current()&&canTilt(current())){setAngle((current().obj.angle||0)+15);return true;}
  if(!canvas.hidden&&!modelView()||e.shiftKey) return false;
  if(key==='f') return press('fit');
  if(key==='r') return press('rotate');
  const tool={w:'wall',p:'partition',d:'door',n:'window'}[key];
  if(tool){
    if(drag||walking) return false;
    startDirect(tool);
    return true;
  }
  if(!canvas.hidden) return false;                        // the rest works on the plan
  if(key==='m') return press('measureNow');
  if(key==='t'){
    if(drag) return false;
    chooseLayer('dimensions');startRuler('note');
    return true;
  }
  return false;
}
