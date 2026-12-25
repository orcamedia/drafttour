// The settings of the sales plan: the line under its name, its units, which way is north and the key plan. The build draws
// the sheet with drafttour/salesplan.py. The key plan has measurements of its own, because only its shape counts.
const SALES_ROLES={floor:'Whole floor',unit:'This home',part:'Another part'};
const salesFeet=mm=>{const n=Math.round(mm/25.4);return Math.floor(n/12)+"'"+n%12+'"';};
function salesSample(units,room=plan.rooms.find(r=>r.size)||plan.rooms[0]){ // how the sheet writes a room, as size() and areas() in salesplan.py
  if(!room) return '';
  const box=bounds(roomRings(room).flat()), sides=[0,1].map(k=>room.size?[parseInt(String(room.size[k]).replace('~',''),10),String(room.size[k]).startsWith('~')]:[box[k+2]-box[k],true]);
  const both=sides.every(s=>s[1]), area=Math.round(areaOf(room)*100)/100, one=mm=>units==='imperial'?salesFeet(mm):(mm/1000).toFixed(2);
  return [(both?'~':'')+sides.map(([mm,about])=>(about&&!both?'~':'')+one(mm)).join(' × ')+(units==='imperial'?'':' m'),
    ...(units==='imperial'?[]:[area.toFixed(1)+' m²']),...(units==='metric'?[]:[Math.round(area*10.7639).toLocaleString('en-US')+' sq ft'])].join(' · ');
}
// The settings as the plan keeps them. What is usual is left out, and nothing at all is no setting.
function salesSettings(subtitle,units,key){
  const out={...(subtitle.trim()&&{subtitle:subtitle.trim()}),...(units!=='both'&&{units}),...(key&&{key_plan:key})};
  return Object.keys(out).length?out:undefined;
}
function keyRing(ring){ // the check of simpleRing is in millimetres, and a key plan can be in any unit
  const [a,b,c,d]=bounds(ring), k=20000/(Math.max(c-a,d-b)||1);
  return simpleRing(ring.map(p=>p.map(v=>v*k)));
}
function keyProblem(key){
  if(!key.floor) return 'Draw the whole floor of the building, or switch the key plan off';
  if(!key.unit) return 'Draw this home, or switch the key plan off';
  for(const ring of [key.floor,key.unit,...key.parts||[]]) if(!keyRing(ring)) return 'The sides of a shape cannot cross or be almost nothing';
  return '';
}
function salesSummary(){
  const s=all.sales_plan||{};
  $('salesBadge').textContent=s.subtitle||[s.units&&s.units!=='both'&&title(s.units),s.key_plan&&'Key plan',all.north!==undefined&&all.north!==null&&'North'].filter(Boolean).join(' · ')||'Set up';
}
function setupSales(){
  const dialog=$('salesDialog'), board=$('spBoard'), copy=v=>JSON.parse(JSON.stringify(v));
  let key, start, chosen, tool, points, hover, held, view, step, undone, turning=false;
  const rings=()=>[...(key.floor?[['floor',key.floor]]:[]),...(key.parts||[]).map((r,i)=>[i,r]),...(key.unit?[['unit',key.unit]]:[])];
  const ringOf=id=>typeof id==='number'?key.parts?.[id]:key[id];
  const px=()=>1/(board.getScreenCTM()?.a||1);
  const put=(id,ring)=>{if(typeof id==='number') key.parts=key.parts.map((r,i)=>i===id?ring:r);else key[id]=ring;};
  const keep=()=>undone.push(JSON.stringify(key));
  const change=()=>$('spKeyOn').checked&&JSON.stringify(key)!==start;
  function look(){                                               // room around what is drawn. It holds still while a shape is in the hand
    const list=rings().flatMap(q=>q[1]), own=(all.floors?.[0]||all).outline, [a,b,c,d]=bounds(list.length?list:own), wide=Math.max(c-a,d-b)||1;
    const pad=wide*(key.floor?.25:1.3), size=wide+2*pad;
    view=[a-pad,b-pad,c-a+2*pad,d-b+2*pad];
    step=[1,2,5,10].map(n=>n*10**Math.floor(Math.log10(size/200))).find(n=>n>=size/200)||1;
  }
  const near=v=>+(Math.round(v/step)*step).toFixed(6);
  function under(e){const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(board.getScreenCTM().inverse());return [p.x,p.y];}
  function snapped(p,but=[]){                                      // in line with a corner that is there, or on a round number
    const corners=[...rings().flatMap(([id,r])=>r.filter((_,i)=>!(but[0]===id&&(but[1]===undefined||but[1]===i)))),...points], reach=9*px();
    return p.map((v,k)=>{const best=corners.map(q=>q[k]).sort((x,y)=>Math.abs(x-v)-Math.abs(y-v))[0];return best!==undefined&&Math.abs(best-v)<=reach?best:near(v);});
  }
  function finish(ring){
    if(!keyRing(ring)){points=[];paint();$('spPrompt').textContent='Its sides cross, or it is too small. Draw it again';return;}
    keep();
    if(tool==='part'){key.parts=[...key.parts||[],ring];chosen=key.parts.length-1;}else{key[tool]=ring;chosen=tool;}
    tool=null;points=[];hover=null;look();paint();
  }
  function paint(){
    const on=$('spKeyOn').checked;
    $('spKey').hidden=!on;
    board.setAttribute('viewBox',view.join(' '));                 // first, because the lines are as thick as the view says
    const u=px(), path=r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z';
    for(const role in SALES_ROLES) $('spDraw-'+role).setAttribute('aria-pressed',String(tool===role));
    $('spUndo').disabled=!undone.length;
    $('spDelete').disabled=chosen===null||!!tool;
    if(on){
      const look={floor:'fill="#efede8" stroke="#8f8c85"',unit:`fill="${all.accent||'#6f4a37'}" stroke="${all.accent||'#6f4a37'}"`,part:'fill="#fff8" stroke="#b3b0a8"'};
      const ring=chosen!==null&&!tool&&ringOf(chosen), dot=(p,name,small)=>`<circle ${name} cx="${p[0]}" cy="${p[1]}" r="${(small?4:7)*u}" fill="${small?'#8a5236':'#fff'}" stroke="#8a5236" stroke-width="${2*u}" style="cursor:move"/>`;
      const drawing=[...points,...(hover&&tool?[hover]:[])], box=held?.box&&hover?[held.box,[hover[0],held.box[1]],hover,[held.box[0],hover[1]]]:null;
      board.innerHTML=rings().map(([id,r])=>`<path data-shape="${id}" d="${path(r)}" ${look[typeof id==='number'?'part':id]} stroke-width="${(id===chosen?3:1.5)*u}" style="cursor:${tool?'crosshair':'move'}"/>`).join('')+
        (ring?`<path pointer-events="none" d="${path(ring)}" fill="none" stroke="#8a5236" stroke-width="${2.5*u}"/>`+ring.map((p,i)=>{const q=ring[(i+1)%ring.length];return dot([(p[0]+q[0])/2,(p[1]+q[1])/2],`data-mid="${i}"`,true);}).join('')+ring.map((p,i)=>dot(p,`data-corner="${i}"`)).join(''):'')+
        (box?`<path pointer-events="none" d="${path(box)}" fill="#8a523622" stroke="#8a5236" stroke-width="${2*u}"/>`:
          drawing.length?`<g pointer-events="none"><polyline points="${drawing.join(' ')}" fill="#8a523622" stroke="#8a5236" stroke-width="${2*u}"/>${points.map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="${5*u}" fill="#fff" stroke="#8a5236" stroke-width="${2*u}"/>`).join('')}</g>`:'');
    }
    $('spPrompt').textContent=tool?(points.length>2?'Tap the next corner, or the first one to finish':points.length?'Tap the next corner':({floor:'Whole floor: drag a box, or tap its corners',unit:'This home: drag a box, or tap its corners',part:'A neighbour, the corridor or the lift: drag a box, or tap its corners'})[tool]):
      chosen!==null&&ringOf(chosen)?(SALES_ROLES[typeof chosen==='number'?'part':chosen])+': drag it or its corners. A small dot adds a corner':'Tap a shape to change it';
    check();
  }
  function check(){
    const north=$('spNorth').valueAsNumber, wrong=$('spNorthOn').checked&&!(north>=0&&north<360)?'North is from 0 to 359 degrees':change()||$('spKeyOn').checked&&!(key.floor&&key.unit)?keyProblem(key):'';
    const outside=!wrong&&$('spKeyOn').checked&&key.unit.some(p=>!insideRing(key.floor,p)&&edgeDistance(key.floor,p)>view[2]/200);
    $('spWrong').textContent=wrong||(outside?'This home reaches outside the whole floor. You can save it like this':'');
    $('spSave').disabled=!!wrong;
    $('spSample').textContent=salesSample($('spUnits').value)&&'A room reads: '+salesSample($('spUnits').value);
    $('spNorthRow').hidden=!$('spNorthOn').checked;
    $('spNeedle').setAttribute('transform',`rotate(${Number.isFinite(north)?north:0} 50 50)`);
  }
  const usual=()=>{key.unit??=copy((all.floors?.[0]||all).outline);tool=key.floor?null:'floor';chosen=null;};   // this home has the outline of the plan
  $('openSales').onclick=()=>{
    const s=all.sales_plan||{};
    key=copy(s.key_plan||{});start=JSON.stringify(key);chosen=null;tool=null;points=[];hover=held=null;undone=[];
    $('spSubtitle').value=s.subtitle||'';$('spUnits').value=s.units||'both';
    $('spNorthOn').checked=all.north!==undefined&&all.north!==null;$('spNorth').value=String(all.north??0);
    $('spKeyOn').checked=!!s.key_plan;
    look();dialog.showModal();dialog.scrollTop=0;paint();
  };
  $('spKeyOn').onchange=()=>{points=[];tool=null;if($('spKeyOn').checked) usual();look();paint();};
  for(const role in SALES_ROLES) $('spDraw-'+role).onclick=()=>{tool=tool===role?null:role;points=[];hover=null;chosen=null;look();paint();};
  $('spOwn').onclick=()=>{
    const own=(all.floors?.[0]||all).outline, [a,b]=bounds(own), at=key.unit?bounds(key.unit):[a,b];
    keep();key.unit=own.map(([x,y])=>[x-a+at[0],y-b+at[1]]);chosen='unit';tool=null;points=[];look();paint();
  };
  $('spDelete').onclick=()=>{
    if(chosen===null) return;
    keep();if(typeof chosen==='number') key.parts=key.parts.filter((_,i)=>i!==chosen);else delete key[chosen];
    if(!key.parts?.length) delete key.parts;
    chosen=null;look();paint();
  };
  $('spUndo').onclick=()=>{if(undone.length){key=JSON.parse(undone.pop());chosen=null;points=[];look();paint();}};
  board.onpointerdown=e=>{
    if(e.button!==0||held) return;
    e.preventDefault();board.focus({preventScroll:true});board.setPointerCapture(e.pointerId);
    const p=under(e), d=e.target.dataset||{};
    if(tool){held={id:e.pointerId,from:p,box:points.length?null:snapped(p),fresh:true};return;}
    if(d.corner===undefined&&d.mid===undefined) chosen=d.shape===undefined?null:/^\d+$/.test(d.shape)?+d.shape:d.shape;
    if(chosen!==null){
      let ring=copy(ringOf(chosen)), corner=d.corner===undefined?null:+d.corner;
      if(d.mid!==undefined){const i=+d.mid, q=ring[(i+1)%ring.length];ring.splice(i+1,0,[(ring[i][0]+q[0])/2,(ring[i][1]+q[1])/2]);corner=i+1;}
      held={id:e.pointerId,from:p,ring,corner,was:JSON.stringify(key)};
    }
    paint();
  };
  board.onpointermove=e=>{
    const p=under(e);
    if(tool){
      hover=snapped(p);
      if(held&&Math.hypot(p[0]-held.from[0],p[1]-held.from[1])<=6*px()&&held.fresh){const box=held.box;held.box=null;paint();held.box=box;return;}
      if(held) held.fresh=false;
      return paint();
    }
    if(held?.id!==e.pointerId) return;
    const dx=p[0]-held.from[0], dy=p[1]-held.from[1];
    if(!held.moved&&Math.hypot(dx,dy)<=4*px()) return;
    held.moved=true;
    if(held.corner!==null) put(chosen,held.ring.map((q,i)=>i===held.corner?snapped([q[0]+dx,q[1]+dy],[chosen,i]):q));
    else{                                                         // the whole shape. One of its corners falls in line with another shape
      const others=rings().filter(q=>q[0]!==chosen).flatMap(q=>q[1]), reach=9*px();
      const by=[dx,dy].map((v,k)=>{const best=held.ring.flatMap(q=>others.map(o=>o[k]-q[k])).sort((x,y)=>Math.abs(x-v)-Math.abs(y-v))[0];return best!==undefined&&Math.abs(best-v)<=reach?best:near(v);});
      put(chosen,held.ring.map(q=>q.map((v,k)=>+(v+by[k]).toFixed(6))));
    }
    paint();
  };
  board.onpointerup=e=>{
    if(held?.id!==e.pointerId) return;
    const was=held, at=tool&&snapped(under(e));held=null;
    if(tool){
      if(was.box&&!was.fresh) return finish([was.box,[at[0],was.box[1]],at,[was.box[0],at[1]]]);
      if(points.length>2&&Math.hypot(...at.map((v,k)=>v-points[0][k]))<=9*px()) return finish(points);
      if(!points.length||Math.hypot(...at.map((v,k)=>v-points.at(-1)[k]))>2*px()) points.push(at);
      return paint();
    }
    if(was.moved){
      if(keyRing(ringOf(chosen))) undone.push(was.was);
      else{key=JSON.parse(was.was);paint();$('spPrompt').textContent='Its sides cannot cross';return;}
    }
    look();paint();
  };
  board.onpointercancel=()=>{if(held?.was) key=JSON.parse(held.was);held=null;paint();};
  const dial=$('spDial'), turn=e=>{
    const r=dial.getBoundingClientRect(), by=e.shiftKey?1:5, angle=Math.atan2(e.clientX-r.left-r.width/2,r.top+r.height/2-e.clientY)*180/Math.PI;
    $('spNorth').value=String((Math.round(angle/by)*by+360)%360);check();
  };
  dial.onpointerdown=e=>{e.preventDefault();dial.setPointerCapture(e.pointerId);turning=true;turn(e);};
  dial.onpointermove=e=>{if(turning) turn(e);};
  dial.onpointerup=dial.onpointercancel=()=>{turning=false;};
  for(const id of ['spSubtitle','spUnits','spNorth','spNorthOn']) $(id).oninput=check;
  const stop=()=>{if(points.length) points.pop();else tool=null;hover=null;paint();};
  dialog.oncancel=e=>{if(tool){e.preventDefault();points=[];tool=null;hover=null;paint();}};
  dialog.onkeydown=e=>{
    e.stopPropagation();
    if(['INPUT','SELECT'].includes(e.target.tagName)) return;
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){e.preventDefault();$('spUndo').click();}
    else if(e.key==='Backspace'||e.key==='Delete'){e.preventDefault();if(tool) stop();else $('spDelete').click();}
    else if(e.target===board&&e.key.startsWith('Arrow')&&chosen!==null&&!tool){
      const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      e.preventDefault();keep();put(chosen,ringOf(chosen).map(p=>p.map((v,k)=>+(v+by[k]*step).toFixed(6))));paint();
    }
  };
  $('spCancel').onclick=()=>dialog.close();
  $('spSave').onclick=()=>{
    check();if($('spSave').disabled) return;
    const settings=salesSettings($('spSubtitle').value,$('spUnits').value,$('spKeyOn').checked?key:null), north=$('spNorthOn').checked?$('spNorth').valueAsNumber:undefined;
    const old=all.sales_plan||{}, same=JSON.stringify(salesSettings(old.subtitle||'',old.units||'both',old.key_plan))===JSON.stringify(settings);
    if(!same||north!==(all.north??undefined)) edit(()=>{
      if(!same){if(settings) all.sales_plan=settings;else delete all.sales_plan;}
      if(north===undefined) delete all.north;else all.north=north;
    });
    dialog.close();
  };
}
