// The menu of a right-click in the 3D model, in Decorate, from outside and in Walk: the rows of the plan's menu that make sense there, and
// what belongs to the view itself, for what is under the pointer.
function seenAt(e){                                         // the first solid thing there, in mm: across, down and up
  if(!scene) return null;
  const hit=modelRay(e).intersectObjects(scene.children).find(h=>h.object.visible&&h.object.material&&!h.object.material.transparent&&!h.object.material.transmission);
  return hit&&[hit.point.x*1000,hit.point.z*1000,hit.point.y*1000];
}
function standHere([x,y]){                                  // from any of the views into Walk
  if(!walking) mode(false,true);
  positionView({x,y});
}
function finishHere(e){                                     // the samples for the wall, floor or ceiling there, beside the picture
  if(!insideEdit) insideMode(true);
  const hit=insideHit(e);
  if(hit&&!hit.o) insideSamples(hit);
}
function pieceRows(o){                                      // in Decorate there is no panel at the side: only what works in the picture
  const id=o.id, after=button=>()=>{pick([id],id);$(button)?.click();decorRoom(false);};
  return [['swapHere','Swap for another…','',!decorItems(decorating.room).some(q=>q.id===id),()=>decorSwap(id)],['turnHere','Rotate','',!$('rotate'),after('rotate')],
    ['copyHere','Duplicate','',false,()=>{pick([id],id);insideDuplicate(o);decorRoom(false);}],['removeHere','Delete','',false,after('remove')]];
}
function viewRows(e){
  const at=menuAt, spot={clientX:e.clientX,clientY:e.clientY}, inside=insideRing(M.outline,at), room=inside?plan.rooms.find(r=>inRoom(r,at)):null;
  const near=['zoomHere','Zoom in here','',zoom>=8,()=>zoomAt({...spot,target:canvas},2)], whole=['fitView','Show everything','',false,()=>$(decorating?'decorFit':'fit').click()];
  const stand=['standHere',walking?'Go here':'Walk from here','',decorating||!inside&&!canStrayFrom(),()=>standHere(at)];
  const move=[stand,...(walking?[]:[near,whole])];
  if(outsideOn()) return {rows:[...move,null,['justRooms','Show the rooms','']]};
  const o=chosen().length?current():null, finish=['finishHere','Change this finish…','',false,()=>finishHere(spot)];
  if(decorating){
    if(o) return {name:o.name,rows:[...pieceRows(o),null,near,whole]};
    const other=room&&room!==decorating.room;
    return {name:room?.name,rows:[...(other?[['roomHere','Decorate this room','',false,()=>{$('decorRoom').value=String(plan.rooms.indexOf(room));$('decorRoom').onchange();}]]:[]),...(inside?[finish]:[]),near,whole]};
  }
  const plans=['showPlan','Show on the floor plan','',false,()=>{const id=selected;mode(false);selected=id;if(!id)[cx,cy]=at;refresh();}];
  if(chosen().length){
    const {rows}=menuRows(menuKey), wall=isWall(o?.key);     // the finish of a wall is chosen in the picture here
    return {name:chosen().length===1?o.name:'',rows:[...(wall?[finish]:[]),...rows.filter(row=>row?.[0]!=='wallFinish'),null,...move,plans]};
  }
  const own=room?roomRows(at).rows.filter(row=>row[0]!=='walkHere'):[];
  return {name:room?.name||(inside?'':outsideNames()[0]),rows:[...(inside?[finish]:[]),...own,...(own.length||inside?[null]:[]),['paste','Paste here',menuKey('V'),!copied||!inside],...move,plans]};
}
const canStrayFrom=()=>!floor&&!!all.outside;              // out of the house: only from the ground floor, into a garden
const viewMenuOpens=e=>!!scene&&!(wallView||directTool||piece||libraryOpen||floorsOpen||walkMovie.shot())&&!!seenAt(e);   // is there a menu for this spot
function viewMenu(e){
  if(!scene||wallView||directTool||drag||piece||libraryOpen||floorsOpen||walkMovie.shot()) return;
  const at=seenAt(e);
  if(!at) return;
  if(insideEdit) insideMode(false,!!decorating);
  if(!outsideOn()){
    if(layer!=='objects') chooseLayer('objects');
    const o=modelAt(e)?.o, id=o&&!isHeld(o.key)&&(!decorating||o.key==='items')?o.id:'';
    if(!id||!group().some(q=>q.id===id)){picked=[];selected=id;}
    refresh();
  }
  menuAt=[at[0],at[1]];menuPress={clientX:e.clientX,clientY:e.clientY};
  openMenu(e,viewRows(e));
}
