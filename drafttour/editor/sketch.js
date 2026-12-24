// Keep all sketch points local until the user accepts the drawing.
function wholeFloorRoom(){
  if(plan.rooms.length!==1)return false;
  const room=plan.rooms[0];
  return !room.ceiling&&roomRings(room).length===1&&
    JSON.stringify(roomRings(room)[0])===JSON.stringify(plan.outline);
}
function tracedFloor(points,fit,thickness){
  const outline=points.slice();
  if(!simpleRing(outline))throw Error('Keep the outline free of crossings and repeated corners.');
  if(ringArea(outline)<1)throw Error('Draw at least 1 m².');
  const [x,y,b,d]=bounds(outline);
  if((b-x)*(d-y)>2e9||b-x>200000||d-y>200000)throw Error('Use a smaller footprint.');
  if(outline.reduce((s,[a,b],i)=>{const [c,d]=outline[(i+1)%outline.length];return s+a*d-b*c;},0)<0)outline.reverse();
  const next={...plan,outline};
  let shape=structuredClone(outline);
  if(thickness){
    if(plan.walls.length||!fit)throw Error('Perimeter walls need a blank floor.');
    const shell=scanShell(outline,-thickness);
    shape=shell.outer;
    next.walls=shell.walls.map((p,i,list)=>({path:[p,list[(i+1)%list.length]],thickness}));
  }
  if(fit){
    if(!wholeFloorRoom())throw Error('Existing rooms need to be adjusted under Rooms.');
    const {rects,size,...room}=plan.rooms[0];
    const pin=floorPin(shape);
    next.rooms=[{...room,shape,pin,...(room.stand&&!insideRing(shape,room.stand)?{stand:pin}:{})}];
  }
  const displaced=outsideOf(next);
  if(displaced.length)throw Error('Resize '+displaced.join(', ')+' under Rooms first, or draw a larger footprint.');
  return next;
}
// Check every interval between outline crossings, including concave cutouts.
function segmentOnFloor(p,q,ring){
  const [x,y]=p,dx=q[0]-x,dy=q[1]-y;
  const cuts=[0,1];
  ring.forEach(([a,b],i)=>{
    const [c,d]=ring[(i+1)%ring.length],u=c-a,v=d-b,den=dx*v-dy*u;
    if(!den)return;
    const t=((a-x)*v-(b-y)*u)/den,s=((a-x)*dy-(b-y)*dx)/den;
    if(t>0&&t<1&&s>=0&&s<=1)cuts.push(t);
  });
  cuts.sort((a,b)=>a-b);
  return cuts.slice(1).every((end,i)=>{
    const t=(end+cuts[i])/2,r=[x+dx*t,y+dy*t];
    return insideRing(ring,r)||edgeDistance(ring,r)<.01;
  });
}
function drawnPartition(p,q,thickness,gap){
  const length=gapTo(p,q);
  if(length<200)throw Error('Draw a partition at least 200 mm long.');
  if(!segmentOnFloor(p,q,plan.outline))throw Error('Keep the entire partition inside the footprint.');
  if(!Number.isInteger(gap)||gap<0||gap>length-100)throw Error('Leave 50 mm on each side of the gap.');
  return partitionWith(thickness?{thickness}:{},p,q,gap?[[(length-gap)/2,(length+gap)/2]]:[]);
}
function setupSketch(){
  const dialog=$('sketchDialog'),svg=$('sketchMap'),ink=$('sketchInk'),accept=$('sketchApply'),note=$('sketchNote');
  let kind,points,active,hold,target;
  function proposal(){
    if(kind==='walls')return draftWalls(points,+$('draftWidth').value,+$('draftHeight').value);
    if(kind==='outline')return tracedFloor(points,$('fitSingleRoom').checked,+$('shellWidth').value);
    if(kind==='partition')return drawnPartition(...points,+$('screenWidth').value,+$('screenGap').value);
    const [x,y,b,d]=bounds(points);
    if(b-x<600||d-y<600)throw Error('Draw at least 600 mm in both directions.');
    return [x,y,b-x,d-y];
  }
  function render(hover){
    const n=points.length,ring=kind==='outline',walls=kind==='walls',ready=ring?n>=3:walls?n>=2:n===2;
    if(walls){
      $('draftNext').disabled=!n||n>=128;
      $('draftClose').disabled=n<3||n>=128||!gapTo(points[0],points.at(-1));
    }
    const px=1/svg.getScreenCTM().a;
    $('sketchBack').disabled=!n;
    $('pointFields').hidden=!n;
    if(n){$('pointX').value=points[active][0];$('pointY').value=points[active][1];}
    accept.disabled=!ready;
    let path='',message=walls?'Tap a start point, then tap corners or enter length and angle.':ring?'Tap corners in order. The closing edge is automatic.':
      kind==='partition'?'Tap the two ends of the partition.':'Tap opposite corners of the stair area.';
    if(n>=2){
      path='<'+(ring&&ready?'polygon':'polyline')+' points="'+points.join(' ')+'" fill="'+(ring?'#12ad9320':'none')+'"/>';
      message=Math.round(gapTo(...points))+' mm';
      if(walls){
        const [p,q]=points.slice(-2);
        message=(n-1)+' walls · Last segment '+tenth(gapTo(p,q))+' mm · '+tenth(heading(p,q))+'°';
      }else if(kind==='stairs'){
        const [x,y,b,d]=bounds(points);
        path='<rect x="'+x+'" y="'+y+'" width="'+(b-x)+'" height="'+(d-y)+'" fill="#12ad9325"/>';
        message=(b-x)+' × '+(d-y)+' mm · Review shape and direction next.';
      }else if(ring){
        message=n+' corners · '+(ready?ringArea(points).toFixed(2)+' m²':'Add another corner');
      }
    }
    if(ready)try{
      const next=proposal();
      if(walls)path=next.map(w=>'<polyline points="'+w.path.join(' ')+'" stroke-width="'+w.thickness+'" stroke-linecap="square" fill="none"/>').join('');
      if(kind==='partition')path=symbol({key:'partitions',obj:next,points:[next.line.slice(0,2),next.line.slice(2)]});
      if(ring&&+$('shellWidth').value)path+=next.walls.map(w=>'<polyline points="'+w.path.join(' ')+'" fill="none" stroke-width="'+w.thickness+'"/>').join('');
    }catch(e){accept.disabled=true;message=e.message;}
    if(walls&&hover&&n){
      const [x,y]=hover,p=points.at(-1);
      path+='<path stroke-dasharray="'+6*px+' '+4*px+'" stroke-width="'+px+'" d="M0 '+y+'H'+X+' M'+x+' 0V'+Y+'"/>'+
        '<line x1="'+p[0]+'" y1="'+p[1]+'" x2="'+x+'" y2="'+y+'"/>';
      if(!ready||!accept.disabled)message=tenth(gapTo(p,hover))+' mm · '+tenth(heading(p,hover))+'°';
    }
    if((ring||walls)&&n>=2){
      for(let i=0;i<(ring&&ready?n:n-1);i++){
        const p=points[i],q=points[(i+1)%n],length=gapTo(p,q);
        if(length<55*px)continue;
        const [x,y]=middle([...p,...q]);
        path+='<text x="'+x+'" y="'+y+'" text-anchor="middle" dominant-baseline="central" font-size="'+13*px+'" fill="#173d49" stroke="white" stroke-width="'+4*px+'" paint-order="stroke">'+showLength(Math.round(length))+'</text>';
      }
    }
    ink.innerHTML='<g stroke="'+(ready&&accept.disabled?'#b63327':'#007969')+'" stroke-width="'+3*px+'">'+path+
      points.map(([x,y],i)=>'<circle data-vertex="'+i+'" cx="'+x+'" cy="'+y+'" r="'+8*px+'" fill="'+(i===active?'#ffd675':'white')+'"/>').join('')+'</g>';
    note.textContent=message;
  }
  function begin(tool){
    kind=tool;points=[];active=-1;hold=null;target=plan;
    const ring=tool==='outline',fit=ring&&wholeFloorRoom();
    $('sketchWalls').hidden=tool!=='walls';
    $('draftHeight').value=M.ceil;
    $('sketchTitle').textContent={walls:'Draw walls',partition:'Draw partition',outline:'Trace outer footprint',stairs:'Draw stair area'}[tool];
    $('sketchPartition').hidden=tool!=='partition';
    $('sketchOutline').hidden=!ring;
    $('fitRoomLabel').hidden=!fit;
    $('fitSingleRoom').checked=fit;
    $('shellLabel').hidden=!fit||!!plan.walls.length;
    $('shellWidth').value='0';$('shellWidth').disabled=false;
    $('sketchStep').value=$('snap').value||'50';
    accept.textContent={walls:'Add walls',partition:'Add partition',outline:'Apply footprint',stairs:'Review stairs'}[tool];
    dialog.showModal();dialog.scrollTop=0;
    const pad=span*.06;
    svg.setAttribute('viewBox',[-pad,-pad,X+pad*2,Y+pad*2].join(' '));
    $('sketchBase').innerHTML='<polygon points="'+plan.outline.join(' ')+'" fill="white" stroke="#788c9a" stroke-width="18"/>'+
      referenceLayer()+structureSymbols()+records().map(symbol).join('')+liftSymbols();
    render();
  }
  function position(e,index){
    const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    const step=+$('sketchStep').value||1;
    let at=[p.x,p.y].map(v=>Math.round(v/step)*step);
    if(kind!=='walls')return at;
    const last=points[index-1],lock=last&&($('draftOrtho').checked||e.shiftKey);
    const k=last&&Math.abs(at[0]-last[0])>Math.abs(at[1]-last[1])?1:0;
    if(lock)at[k]=last[k];
    if($('magnet').checked&&!e.altKey){
      const radius=Math.min(200,10/svg.getScreenCTM().a);
      const target=points.find((v,i)=>i!==index&&i!==index-1&&gapTo(at,v)<=radius)||jointNear(at,plan.walls,-1,radius)?.at;
      if(target&&(!lock||target[k]===last[k]))at=target.slice();
    }
    return at;
  }
  svg.onpointerdown=e=>{
    if(e.button!==0||hold)return;
    const index=e.target.dataset?.vertex,p=position(e,index===undefined?points.length:+index);
    if(index===undefined&&((kind!=='outline'&&kind!=='walls'&&points.length===2)||points.length>=128))return;
    hold={id:e.pointerId,original:points.slice(),active};
    if(index===undefined){active=points.length;points.push(p);}
    else active=+index;
    svg.setPointerCapture(e.pointerId);render();
  };
  svg.onpointermove=e=>{
    if(!hold&&kind==='walls')return render(position(e,points.length));
    if(hold?.id!==e.pointerId)return;
    points[active]=position(e,active);render();
  };
  svg.onpointerup=e=>{if(hold?.id===e.pointerId)hold=null;};
  svg.onpointercancel=e=>{
    if(hold?.id!==e.pointerId)return;
    ({original:points,active}=hold);hold=null;render();
  };
  for(const id of ['pointX','pointY'])$(id).onchange=()=>{
    const v=Number($(id).value);
    if(Number.isInteger(v)&&Math.abs(v)<=200000&&$(id).value!=='')points[active][id==='pointX'?0:1]=v;
    render();
  };
  function append(p){
    if(!points.length||points.length>=128||hold)return;
    active=points.length;points.push(p);render();
  }
  $('draftClose').onclick=()=>append(points[0].slice());
  $('draftNext').onclick=()=>{
    const length=+$('draftLength').value,angle=+$('draftAngle').value;
    if(!(length>=100&&length<=200000)||!Number.isFinite(angle)||$('draftAngle').value===''){
      note.textContent='Enter a length from 100 to 200000 mm and an angle.';return;
    }
    append(polarEnd(points.at(-1),length,angle));
  };
  for(const id of ['draftHeight','draftWidth','screenGap','screenWidth','shellWidth'])$(id).oninput=()=>render();
  $('fitSingleRoom').onchange=()=>{
    $('shellWidth').disabled=!$('fitSingleRoom').checked;
    if($('shellWidth').disabled)$('shellWidth').value='0';
    render();
  };
  $('sketchBack').onclick=()=>{points.pop();active=points.length-1;render();};
  $('sketchCancel').onclick=()=>dialog.close();
  dialog.onkeydown=e=>e.stopPropagation();
  accept.onclick=()=>{
    if(accept.disabled||hold||target!==plan)return;
    try{
      const next=proposal();
      if(kind==='stairs'){
        stairFields.forEach((id,i)=>$(id).value=next[i]);
        stairPreview();dialog.close();return;
      }
      const before=snapshot();
      if(kind==='outline'){
        if(!useOutline(()=>next))throw Error(outlineError);
        // A new image draft starts at the image centre, which may now be outside.
        if($('fitSingleRoom').checked&&sheetModel&&!all.floors){
          const [x,y]=plan.rooms[0].pin;
          sheetModel={...M,start:{at:[x,y],look:[x+100,y]}};
          models=[sheetModel];
        }
      }
      dialog.close();
      remember(before);
      selected='';tracing=false;firstPoint=null;
      if(kind==='walls'){
        plan.walls.push(...next);layer='objects';selected='walls-'+(plan.walls.length-1);
        refresh();$('hint').textContent='Walls added · Select a wall to edit or split it';
      }else if(kind==='partition'){
        const list=plan.partitions??=[];
        selected='partitions-'+list.length;list.push(next);layer='objects';
        refresh();$('hint').textContent='Partition added · Drag its ends or edit gaps in the sidebar';
      }else{
        layer='outline';
        settleOutline('');$('fit').click();
      }
    }catch(e){note.textContent=e.message;}
  };
  $('drawWalls').onclick=()=>{if(!walking)mode(false);begin('walls');};
  $('drawBoundary').onclick=()=>{mode(false);begin('outline');};
  $('drawPartition').onclick=()=>{mode(false);begin('partition');};
  $('addAndDraw').onclick=()=>{
    try{
      const lower=floor;
      addLevel(false);
      floor=lower;show();
      chooseStair(plan.stairs?.length||0);
      $('floorNote').textContent='Blank floor added. Cancelling the drawing keeps the new floor. Undo removes it.';
      begin('stairs');
    }catch(e){$('floorNote').textContent=e.message;}
  };
  $('drawStairArea').onclick=()=>begin('stairs');
  $('drawStairs').onclick=()=>{
    showLevels(true);
    if(floor===models.length-1)return;
    chooseStair(plan.stairs?.length||0);
    begin('stairs');
  };
}
