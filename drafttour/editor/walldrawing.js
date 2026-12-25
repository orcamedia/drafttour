// Drawings of chosen walls, to print and for CAD. The lines come from the 3D model, as walllines.js finds them, and Studio puts them
// on sheets with their sizes (wallsheets.py).
let wallFiles=[];                                          // the addresses of the files made last

// A wall as Studio takes it: its lines, and what stands on it with its place and size.
function wallDrawing(room,w){
  const high=wallHigh(w),things=wallThings(w),deep=wallDeep(things),title=[all.floors?.[floor]?.name,room.name,w.name].filter(Boolean).join(' · ');
  const scene=makeModel(true,new Set(things.filter(t=>t.key==='items').map(t=>t.i)),true);
  let lines;
  try{lines=wallLines(scene,w,high,deep);}finally{dropScene(scene);}
  const resting=new Set(things.flatMap(t=>wallRiders(things,t))),listed=things.map(t=>{
    const row={name:t.name.replace(new RegExp(` ${t.i+1}$`),''), // the sheet has numbers of its own
      u0:t.u0,u1:t.u1,z0:t.z0,z1:t.z1,size:!resting.has(t)&&t.u1-t.u0>=120&&t.key!=='services'};
    if(t.key==='services') return {...row,point:t.obj.type,count:t.obj.count||1,amps:t.obj.amps||null,label:t.obj.label||'',open:!!t.open};
    if(t.key==='items') return {...row,kind:'item',deep:Math.max(0,t.front-t.back)};
    if(t.key==='doors') return {...row,kind:'door',arch:!!t.o.obj.arch,hinges:wallHinges(w,t.o.obj)};
    return {...row,kind:'window'};
  });
  return {title,long:w.long,high,...lines,things:[...listed,...wallCovers(w,high)]};
}
// A door as doorGeometry gives it, but closed.
function shutDoor(door){
  const close=({fold,pair,...l},i,all)=>{
    if(l.rest) return {...l,h:l.rest};                     // a sliding door
    const from=pair?all[i-1].h:l.h;                        // the second half of a folding one goes on where the first ends
    return {...l,h:pair?from.map((n,k)=>n+l.shut[k]*l.w):from,open:l.shut,shut:pair?all[i-1].open:l.open};
  };
  return {...door,leaves:door.leaves.map(close)};
}
// Where the hinges of a door are along the wall: one for each leaf that swings.
function wallHinges(w,obj){
  if(obj.slide||obj.fold||obj.passage) return [];
  const {pose,leaves}=doorGeometry(obj);
  return leaves.map(({h})=>wallReach(w,wfRing(pose,[...h,...h]))[0]);
}
// The finishes on this wall, each as wide and as high as it goes.
function wallCovers(w,high){
  return wallFinishRuns(high).flatMap(({f,runs})=>{
    const on=runs.map(([x,y,p,q,low,top])=>({at:wallReach(w,[[x,y],[p,q]]),low,top})).filter(({at})=>Math.abs(at[2])<2&&Math.abs(at[3])<2&&at[1]>1&&at[0]<w.long-1);
    if(!on.length) return [];
    const u0=Math.max(0,Math.min(...on.map(r=>r.at[0]))),u1=Math.min(w.long,Math.max(...on.map(r=>r.at[1]))),z0=Math.min(...on.map(r=>r.low)),z1=Math.max(...on.map(r=>r.top));
    return [{name:wallFinishKind(f)[0],kind:'finish',u0,u1,z0,z1,size:true}];
  });
}
function setupWallDrawing(){
  const dialog=$('wallDialog'),status=$('wallStatus');
  $('wallPrint').hidden=!DATA.studio;
  if(!DATA.studio) return;
  let busy=false,choices=[];
  const drop=()=>{for(const url of wallFiles) URL.revokeObjectURL(url);wallFiles=[];};
  const count=()=>{
    const n=choices.filter(c=>c.box.checked).length;
    $('wallMake').disabled=busy||!n;
    $('wallMake').textContent=n>1?`Draw ${n} walls`:'Draw wall';
  };
  dialog.oncancel=e=>{if(busy) e.preventDefault();};
  dialog.onclose=drop;
  $('wallClose').onclick=()=>dialog.close();
  $('wallPrint').onclick=()=>{
    const state=wallState();
    if(dragging()||dialog.open||!state) return;
    choices=[];
    const groups=[];
    for(const room of [state.room,...plan.rooms.filter(r=>r!==state.room)]){
      const sides=wallSides(room);
      if(!sides.length) continue;
      const group=document.createElement('fieldset'),legend=document.createElement('legend');
      legend.textContent=room.name;group.append(legend);
      sides.forEach((w,i)=>{
        const label=document.createElement('label'),box=document.createElement('input');
        box.type='checkbox';box.checked=room===state.room&&i===state.sides.indexOf(state.w);box.onchange=count;
        label.append(box,w.name+' · '+lengthText(Math.round(w.long)));group.append(label);
        choices.push({room,side:i,box});
      });
      groups.push(group);
    }
    $('wallList').replaceChildren(...groups);
    $('wallReady').hidden=true;status.textContent='Each wall is drawn from the front, with sizes and a list of what is on it.';
    count();dialog.showModal();
  };
  const choose=wanted=>{for(const c of choices) c.box.checked=wanted(c);count();};
  $('wallRoomAll').onclick=()=>choose(c=>c.room===choices[0].room);
  $('wallAll').onclick=()=>choose(()=>true);
  $('wallMake').onclick=async()=>{
    const chosen=choices.filter(c=>c.box.checked),walls=[];
    busy=$('wallClose').disabled=true;count();$('wallReady').hidden=true;drop();
    try{
      for(const [n,{room,side}] of chosen.entries()){
        status.textContent=`Drawing wall ${n+1} of ${chosen.length}…`;
        await new Promise(resolve=>setTimeout(resolve,0));
        walls.push(wallDrawing(room,wallSides(room)[side]));
      }
      status.textContent='Putting the walls on sheets…';
      const answer=await (await studioRequest('walls',JSON.stringify({draft:yaml(false),scale:+$('wallScale').value||null,walls}))).json();
      const name=(String(all.name).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'plan')+'-walls.';
      for(const [kind,type,ids] of [['pdf','application/pdf',['wallOpen','wallPdf']],['dxf','application/octet-stream',['wallDxf']]]){
        const url=URL.createObjectURL(new Blob([Uint8Array.from(atob(answer[kind]),c=>c.charCodeAt(0))],{type}));
        wallFiles.push(url);
        for(const id of ids) $(id).href=url;
        $(ids.at(-1)).download=name+kind;
      }
      $('wallReady').hidden=false;
      status.textContent=`Ready · ${answer.sheets} ${answer.sheets>1?'sheets':'sheet'} at 1:${answer.scale}. Print A3 at 100%.`;
    }catch(e){status.textContent=e instanceof TypeError?'Studio is not running. Start it again, then draw the walls.':e.message;}
    finally{busy=$('wallClose').disabled=false;count();}
  };
}
