// Drawings of chosen walls, to print and for CAD. The lines come from the 3D model, as walllines.js finds them, and Studio puts them
// on sheets with their sizes (wallsheets.py).
let wallFiles=[];                                          // the addresses of the files made last

// Whether a piece of a room's edge lies on the face of a curved wall
const onCurve=([p,q],walls=plan.walls)=>walls.filter(isCurve).find(w=>{
  const {c,r,t}=curveOf(w), away=[p,q].map(e=>gapTo(e,c)-r);
  return gapTo(p,q)<=(r+t)*CURVE_STEP*1.2&&away[0]*away[1]>0&&away.every(v=>Math.abs(Math.abs(v)-t/2)<8+r*.004)&&curveLines(curveOf(w),[...p,...q],[[p,q,[0,0]]]).length;
});
// The curved walls of a room for the drawings, each laid flat: its length is that of its face, and flat() gives for a place on the
// plan how far along the wall it is, from the left as you look at it, and how far out of it. What is not near the wall has no place.
function curvedSides(room){
  const found=new Map();
  for(const line of wfRoomLines(room)){const w=onCurve(line);if(w) (found.get(w)||found.set(w,[]).get(w)).push(line);}
  return [...found].map(([wall,lines],i,all)=>{
    const {c,r,t,out}=curveOf(wall), hollow=gapTo(lines[0][0],c)<r, R=r+(hollow?-t/2:t/2), to=Math.atan2(out[1],out[0]); // hollow: the room is on the side of the centre
    const turn=(x,y)=>{const a=Math.atan2(y-c[1],x-c[0])-to;return Math.atan2(Math.sin(a),Math.cos(a));}, way=hollow?1:-1; // left to right as seen from the room
    const ends=lines.flatMap(l=>l.slice(0,2)).map(p=>way*turn(...p)), from=Math.min(...ends), till=Math.max(...ends);
    const flat=(x,y)=>[(way*turn(x,y)-from)*R,(hollow?-1:1)*(gapTo([x,y],c)-R)], half=to+way*(from+till)/2, near=R+(hollow?-30:30);
    // For the view: a place on the plan from a place on the wall, and what something turns by when it goes du along it
    const place=(u,v)=>{const q=to+way*(from+u/R),far=R+(hollow?-v:v);return [c[0]+Math.cos(q)*far,c[1]+Math.sin(q)*far];}, bend=du=>way*du/R;
    const slide=([x,y],du)=>{const s=Math.sin(bend(du)),k=Math.cos(bend(du)),a=x-c[0],b=y-c[1];return [c[0]+a*k-b*s,c[1]+a*s+b*k];};
    return {flat,place,bend,slide,a:[0,0],b:[(till-from)*R,0],along:[1,0],into:[0,1],long:tenth((till-from)*R),wide:Math.PI*R,middle:[c[0]+Math.cos(half)*near,c[1]+Math.sin(half)*near],off:0,name:'Curved wall'+(all.length>1?' '+(i+1):'')+', laid flat'};
  }).filter(w=>w.long>=WALL_VIEW.least);
}
// The 3D model rolled out along a curved wall, for the view of it: the wall runs along x from its left end, and z comes out of it.
function rollOut(scene,w){
  const T=THREE,put=(x,z)=>w.flat(x*1000,z*1000).map(n=>n/1000),mid=[w.middle[0]/1000,w.middle[1]/1000];
  scene.updateMatrixWorld(true);
  const lights=[];
  scene.traverse(o=>{
    if(o.isLight&&!o.isAmbientLight&&!o.isHemisphereLight) lights.push(o);
    if(!o.isMesh||o.isInstancedMesh) return;
    const old=o.geometry,geo=(old.index?old.toNonIndexed():old.clone()).applyMatrix4(o.matrixWorld),p=geo.attributes.position,n=geo.attributes.normal;
    for(let i=0;i<p.count;i++){
      const x=p.getX(i),z=p.getZ(i),[u,v]=put(x,z);
      if(n){
        const a=put(x+n.getX(i)*.001,z+n.getZ(i)*.001),q=new T.Vector3((a[0]-u)*1000,n.getY(i),(a[1]-v)*1000).normalize();
        n.setXYZ(i,q.x,q.y,q.z);
      }
      p.setX(i,u);p.setZ(i,v);
    }
    for(let i=0;i+2<p.count;i+=3){                         // what lies across the back of the circle would be drawn over everything
      const u=[0,1,2].map(k=>p.getX(i+k));
      if(Math.max(...u)-Math.min(...u)>w.wide/1000) for(const k of [1,2]) p.setXYZ(i+k,p.getX(i),p.getY(i),p.getZ(i));
    }
    geo.computeBoundingBox();geo.computeBoundingSphere();
    o.geometry=geo;old.dispose();
    o.position.set(0,0,0);o.quaternion.identity();o.scale.set(1,1,1);
  });
  // A lamp goes to its place on the wall. The sun keeps its direction as seen from the middle of the wall.
  const at=put(...mid),far=put(mid[0]+.001,mid[1]),deep=put(mid[0],mid[1]+.001),turn=(x,z)=>[(far[0]-at[0])*x*1000+(deep[0]-at[0])*z*1000,(far[1]-at[1])*x*1000+(deep[1]-at[1])*z*1000];
  for(const o of lights) for(const q of new Set([o,o.target].filter(Boolean))){
    const [x,z]=o.isDirectionalLight?turn(q.position.x-mid[0],q.position.z-mid[1]).map((v,k)=>v+at[k]):put(q.position.x,q.position.z);
    q.position.x=x;q.position.z=z;q.updateMatrixWorld();
  }
  return scene;
}
const drawnSides=room=>[...wallSides(room),...curvedSides(room)];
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
    const near=w.flat?30:0; // on a curve the last short piece beside the next wall is left out
    return [{name:wallFinishKind(f)[0],kind:'finish',u0:u0<near?0:u0,u1:w.long-u1<near?w.long:u1,z0,z1,size:true}];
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
      const sides=drawnSides(room);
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
        walls.push(wallDrawing(room,drawnSides(room)[side]));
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
