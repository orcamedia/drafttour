// What a window or a door can be beyond its own panel in openings.js, and what the plan says for all of them. A window
// can be glass from floor to ceiling, and a door a pair of leaves. The doors of a floor share a usual height, and the
// plan says whether they start open in the tour: both are set with a door chosen. Several windows, or several doors,
// take a height or a tick together, and what they do not share is left empty.
const doorHeightOf=i=>planAt(i).door_height??all.door_height??Math.min(2100,models[i].ceil);
const sharedBy=values=>values.every(v=>v===values[0])?values[0]:null;
function openingsChosen(list=chosen()){
  const key=list[0]?.key;
  return ['windows','doors'].includes(key)&&list.every(o=>o.key===key)?list:[];
}
// The floors follow the plan, so that taking back a door height takes it back in 3D and in the tour too.
function settleDoors(){
  models.forEach((m,i)=>{
    m.doorH=doorHeightOf(i);
    if(all.doors_open) m.doorsOpen=true; else delete m.doorsOpen;
  });
}
function openingSetFields(given){
  const list=openingsChosen(given), several=list.length>1;
  if(!list.length) return '';
  const number=(id,text,value)=>`<label>${text}<input type="number" data-mm id="${id}" min="0" step="10" value="${value??''}"${value===null?' placeholder="differs"':''}></label>`;
  const tick=(id,text,states)=>`<label class="check setLine"><input type="checkbox" id="${id}"${states.every(Boolean)?' checked':''}${sharedBy(states)===null?' data-mixed="1"':''}> ${text}</label>`;
  if(list[0].key==='windows'){
    const high=list.map(o=>windowHeights(o.obj));
    return (several?'<div class="row">'+number('o-sill','Sill height',sharedBy(high.map(h=>h[0])))+number('o-head','Top height',sharedBy(high.map(h=>h[1])))+'</div>':'')+
      (several?manyWindowStyles(list):'')+tick('o-glazed','Glass from floor to ceiling',list.map(o=>!!o.obj.glazed));
  }
  return (list.some(o=>o.obj.passage)?'':tick('o-double','Two leaves',list.map(o=>!!o.obj.double)))+        // an opening without a door has no leaves
    (several?number('o-high','Height',sharedBy(list.map(o=>o.obj.height??M.doorH))):'')+
    (several&&!list.some(o=>o.obj.passage)?'<label>Made of<select id="o-made">'+doorChoices(sharedBy(list.map(o=>doorMade(styledDoor(o.obj)))),!list.some(o=>o.obj.slide==='panel'))+'</select></label>'+
      (list.some(o=>glassDoor(o.obj))?'':'<label>Colour, with their frames<input type="color" id="o-tint" value="'+escapeText(doorColour(styledDoor(list[0].obj)))+'"></label>')+manyDoorParts(list):'');
}
// With one door chosen, at the end of its panel: what holds for the doors of the floor, and of the plan.
function floorDoorFields(o){
  if(o.key==='windows') return '<small class="setLine">All windows</small><label>Style of the whole plan<select id="o-allWindows">'+styleOptions(planWindows()?.style||'grid',[])+'</select></label><button id="o-allLook">Doors and windows…</button>';
  if(o.key!=='doors') return '';
  return '<small class="setLine">All doors</small><label>Usual height'+(all.floors?' on this floor':'')+'<input type="number" data-mm id="o-doorHeight" min="0" step="10" value="'+M.doorH+'"></label>'+
    '<label class="check setLine"><input type="checkbox" id="o-doorsOpen"'+(all.doors_open?' checked':'')+'> Start open in the tour'+(all.floors?', on every floor':'')+'</label><button id="o-allLook">Doors and windows…</button>';
}
function wireOpeningSets(){
  const chose=openingsChosen();
  if(!chose.length) return;
  const windows=chose[0].key==='windows', several=chose.length>1, pair=!windows&&!chose.some(o=>o.obj.passage);
  for(const id of [...(windows?['o-glazed']:pair?['o-double']:[])]) if($(id).dataset?.mixed) $(id).indeterminate=true; // half set: they differ
  const said=list=>list.length>1?list.length+(windows?' windows':' doors'):list[0].name;
  const change=(fn,text)=>{const list=openingsChosen();edit(()=>{for(const o of list)fn(o.obj);pickedAs=null;});$('hint').textContent=text(list);}; // they stay chosen as they now are
  const refuse=text=>{fields();$('hint').textContent=text;};
  if($('o-allLook')) $('o-allLook').onclick=showOpeningStyles;
  if($('o-allWindows')) $('o-allWindows').onchange=()=>{$('osWindows').value=$('o-allWindows').value;$('osWindows').onchange({target:$('osWindows')});};
  if($('o-style')) $('o-style').onchange=()=>{const key=$('o-style').value;change(a=>dressWindow(a,key),list=>said(list)+' · '+(OPENING_STYLES.styles[key]?.name||'as the whole plan'));};
  if(windows){
    if(several) for(const [id,key] of [['o-sill','sill'],['o-head','head']]) $(id).onchange=()=>{
      const value=$(id).valueAsNumber, list=openingsChosen();
      if(!Number.isFinite(value)) return refuse('Use a number');
      for(const o of list){
        const wrong=heightProblem({...o.obj,[key]:value},key);
        if(wrong) return refuse(o.name+': '+wrong);
      }
      if(list.every(o=>windowHeights(o.obj)[key==='sill'?0:1]===value)) return;
      change(a=>{a[key]=value;},list=>said(list)+' · '+(key==='sill'?'sill':'top')+' at '+value+' mm');
    };
    $('o-glazed').onchange=()=>{
      const on=$('o-glazed').checked;
      change(a=>{if(on)a.glazed=true;else delete a.glazed;delete a.sill;delete a.head;},list=>said(list)+' · '+(on?'glass':'a window')+' from '+windowHeights(list[0].obj).join(' to ')+' mm above the floor');
    };
    return;
  }
  if(pair) $('o-double').onchange=()=>{
    const on=$('o-double').checked;
    let fewer=false;
    change(a=>{
      const glass=glassDoor(a);                            // what it is made of stays as it was
      fewer||='panels' in a||'tracks' in a;
      delete a.panels;delete a.tracks;                     // counted for one side or for both: back to the usual
      if(on){a.double=true;delete a.hinge;}
      else{delete a.double;a.hinge??=['left','right'].includes(a.swing)?'top':'left';}
      if(typeof a.glass!=='string'){delete a.glass;if(glassDoor(a)!==glass)a.glass=glass;}
    },list=>said(list)+' · '+(on?'two leaves':'one leaf')+(fewer?' · with the usual number of panels':''));
  };
  if(several) $('o-high').onchange=()=>{
    const value=$('o-high').valueAsNumber, list=openingsChosen(), fixed=list.find(o=>onGlass(o.obj));
    if(!Number.isFinite(value)) return refuse('Use a number');
    if(fixed) return refuse(fixed.name+' is in a glass wall and as high as the doors of its floor · Take it out of the selection');
    if(value<1800||value>M.ceil) return refuse('The height must be from 1800 mm to the ceiling at '+M.ceil+' mm');
    if(list.every(o=>(o.obj.height??M.doorH)===value)) return;
    change(a=>{if(value===M.doorH)delete a.height;else a.height=value;},list=>said(list)+' · '+value+' mm high');
  };
  if(several&&pair){
    wireManyDoorParts(change,said);
    $('o-made').onchange=()=>{
      const kind=$('o-made').value;
      change(a=>makeDoor(a,kind),list=>said(list)+' · '+(DATA.photos[kind]?.name||(kind==='wood'?'wood or paint':GLAZING[kind]+' glass')).toLowerCase());
    };
    if($('o-tint')) $('o-tint').onchange=()=>{const colour=$('o-tint').value;change(a=>{a.color=colour;},list=>said(list)+' in a colour of their own');};
  }
  if(several) return;
  $('o-doorHeight').onchange=()=>{
    const value=$('o-doorHeight').valueAsNumber, follow=(plan.windows||[]).filter(a=>!a.glazed&&a.head===undefined), own=(plan.doors||[]).filter(a=>a.height!==undefined).length;
    if(!Number.isFinite(value)) return refuse('Use a number');
    if(value<1800||value>M.ceil) return refuse('The usual door height must be from 1800 mm to the ceiling at '+M.ceil+' mm');
    const low=follow.find(a=>(a.sill??900)>=value);
    if(low) return refuse('Window '+(plan.windows.indexOf(low)+1)+' has its sill at '+(low.sill??900)+' mm and no top height. Give it one first');
    if(value===M.doorH) return;
    edit(()=>{plan.door_height=value;});
    $('hint').textContent='The doors'+(all.floors?' on this floor':'')+' are now '+value+' mm high'+(own?', but for '+own+' with a height of '+(own>1?'their':'its')+' own':'')+
      (follow.length?' · '+(follow.length>1?follow.length+' windows reach':'1 window reaches')+' as high':'');
  };
  $('o-doorsOpen').onchange=()=>{
    const on=$('o-doorsOpen').checked;
    edit(()=>{if(on)all.doors_open=true;else delete all.doors_open;});
    $('hint').textContent=on?'In the tour the doors start open':'In the tour the doors start closed';
  };
}
