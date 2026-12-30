// Power and pipe routes are schematic. What hangs from the ceiling uses the tour's fittings and is shown in 3D:
// the lights, the air conditioner, and the ducts, pipes, cable trays and beams of a ceiling without tiles.
const ceilingTypes={
  downlight:['Downlight','Lighting','at','DL'],pendant:['Pendant','Lighting','at','P'],
  track:['Track','Lighting','line','TR'],cove:['Cove','Lighting','line','CV'],
  panel:['Light panel','Lighting','at','LP'],aircon:['Air conditioner','Mechanical','at','AC'],
  led_ceiling:[DATA.led.name,'Lighting','at',DATA.led.code],
  ...Object.fromEntries(Object.entries(DATA.exposed).map(([k,[name,system,code]])=>[k,[name,system,'line',code]]))};
const serviceTypes={...DATA.serviceTypes,...ceilingTypes};
const serviceColors={Electrical:'#99460c',Plumbing:'#1267a1',Lighting:'#733dac',Mechanical:'#2c6e49',Structure:'#5d5a55'};
const runsStraight=type=>type in DATA.exposed||['track','cove'].includes(type);
// The width and drop a duct, pipe or tray has until the plan gives its own.
const exposedSizes=(type,form)=>type==='floating'?{width:DATA.exposed[type][3],depth:100,drop:DATA.exposed[type][4]}:type in DATA.exposed?{width:DATA.exposed[type][3],drop:DATA.exposed[type][4]}:
  type==='led_ceiling'?{...(form!=='panel'&&{width:DATA.led.width}),drop:DATA.led.drop,form:form||'border'}:{};
const isArea=type=>type==='panel'||type==='led_ceiling'; // drawn from corner to corner
const lightWords={border:'Lowered border',panel:'Lowered panel',up:'Up',down:'Down',both:'Up and down',warm:'Warm',neutral:'Neutral',cool:'Cool'};
const beamWords={even:'Even, to all sides',narrow:'Narrow cone, 24°',medium:'Medium cone, 40°',wide:'Wide cone, 60°'};
// What a point on a wall can have besides its place. With a height it is on the drawing of the kitchen wall behind it.
const pointWords={height:'Height above floor',count:'Side by side',amps:'Amps'};
let serviceTool=null;
function editableLights(){
  return plan.fittings??automaticLights().map(({v,...f})=>v?{...f,along:'down'}:f);
}
function serviceEntries(){
  const group=$('serviceGroup').value;
  const collect=(list,key)=>list.map((obj,i)=>{
    const [name,system,field,code]=serviceTypes[obj.type];
    return {id:key+'-'+i,key,i,obj,field,system,code,coords:obj[field],
      name:name+' '+(i+1)+(obj.label?' · '+obj.label:'')};
  });
  return [...collect(plan.services||[],'services'),...collect(editableLights(),'fittings')]
    .filter(o=>!group||group===o.system);
}
function serviceList(key){
  if(key==='services')return plan.services??=[];
  return plan.fittings??=editableLights();
}
function serviceStatus(){
  const entries=serviceEntries(),counts={};
  let length=0;
  for(const {obj,field,coords:[x,y,b,d]} of entries){
    const name=serviceTypes[obj.type][0];
    counts[name]=(counts[name]||0)+1;
    if(field==='line')length+=Math.hypot(b-x,d-y);
  }
  $('serviceExport').disabled=!entries.length;
  $('serviceCount').textContent=Object.entries(counts).map(([k,v])=>k+' × '+v).join(' · ')+(length?' · '+(length/1000).toFixed(2)+' m of lines':'')||'No services on this layer';
  $('serviceCount').textContent=TALK.written($('serviceCount'))+lampsWithout();
  $('serviceStop').hidden=!serviceTool&&!linking;
  $('serviceStop').textContent=linking?'Done':'Cancel placement';
  $('servicePrompt').textContent=linking?linkPrompt():serviceTool?(serviceTool.start?'Tap the second point':'Tap the '+(wallView?'wall':'plan')+' to place')+' · '+serviceTypes[serviceTool.type][0]:
    'Select a tool or drag an existing symbol. Lines use two taps.';
}
function serviceTools(){
  const group=$('serviceGroup').value;
  $('serviceButtons').innerHTML=Object.entries(serviceTypes).filter(([k,v])=>!group||v[1]===group).map(([k,[name,system,,code]])=>
    '<button data-tool="'+k+'" aria-pressed="'+(serviceTool?.type===k)+'"><b style="color:'+serviceColors[system]+'">'+code+'</b> '+name+'</button>').join('');
  serviceStatus();
}
function servicePick(e){
  const {type,start}=serviceTool, [,system,field]=serviceTypes[type];
  const p=point(e),step=+$('snap').value||1;
  const end=[p.x,p.y].map(v=>Math.round(v/step)*step);
  let coords=end;
  if(field==='line'||isArea(type)){
    if(!start){serviceTool.start=end;serviceStatus();draw();return;}
    const [x,y]=start;
    if(type in ceilingTypes){
      if(!isArea(type)){
        if(Math.abs(x-end[0])>=Math.abs(y-end[1]))end[1]=y;
        else end[0]=x;
      }
      coords=[Math.min(x,end[0]),Math.min(y,end[1]),Math.max(x,end[0]),Math.max(y,end[1])];
    }else coords=[...start,...end];
    if(!validService(type,coords)){$('servicePrompt').textContent='Choose another endpoint with more space.';return;}
  }
  const key=type in ceilingTypes?'fittings':'services';
  serviceTool=null;
  const sizes=exposedSizes(type);
  if(type==='led_ceiling')sizes.width=Math.max(200,Math.min(sizes.width,Math.round(Math.min(coords[2]-coords[0],coords[3]-coords[1])/40)*10)); // a small room gets a narrow border
  edit(()=>{
    const list=serviceList(key);
    selected=key+'-'+list.length;
    list.push({type,[field]:coords,...sizes});
  });
}
function validService(type,c,obj={}){
  if(!c.every(Number.isFinite))return false;
  if(c.length===2)return true;
  const dx=c[2]-c[0],dy=c[3]-c[1];
  if(type==='panel')return dx>200&&dy>100;
  if(type==='led_ceiling')return Math.min(dx,dy)>=(obj.form==='panel'?DATA.led.least:2*(obj.width??200)+DATA.led.middle);
  if(runsStraight(type))return (dx===0||dy===0)&&dx+dy>100;
  return dx!==0||dy!==0;
}
function setService(o,coords){
  if(!validService(o.obj.type,coords,o.obj))return false;
  serviceList(o.key)[o.i]={...o.obj,[o.field]:coords};
  return true;
}
function shiftService(o,handle,dx,dy){
  const c=o.coords.map((v,i)=>handle==null||Number(handle)===Math.floor(i/2)?v+(i%2?dy:dx):v);
  if(handle!=null&&runsStraight(o.obj.type)){
    const fixed=o.coords[0]===o.coords[2]?0:1;
    c[2*Number(handle)+fixed]=o.coords[fixed];
  }
  return setService(o,c);
}
function syncService(o){
  $('selection').textContent=serviceTypes[o.obj.type][0]+' · mm';
  o.coords.forEach((n,i)=>$('svc'+i).value=n);
}
// How wide the light of a lamp spreads. none: what the first choice says when the lamp may leave it open
function beamField(id,now,none){
  return '<label data-sense="light">Beam<select id="'+id+'">'+(none?'<option value="">'+none+'</option>':'')+DATA.beams.map(k=>'<option value="'+k+'"'+(k===(now||(none?'':'even'))?' selected':'')+'>'+beamWords[k]+'</option>').join('')+'</select></label>';
}
function serviceFields(o){
  const pendant=o.obj.type==='pendant', sized=o.obj.type in DATA.exposed, led=o.obj.type==='led_ceiling', floats=o.obj.type==='floating', air=o.obj.type==='aircon', hangs=air||o.obj.type==='track', can=o.obj.type==='downlight';
  const own=Object.keys(DATA.wallPoints).filter(k=>DATA.wallPoints[k][2].includes(o.obj.type));
  const number=(name,id,v,plain)=>'<label>'+name+'<input id="'+id+'" type="number"'+(plain?'':' data-mm')+' step="any" value="'+v+'"></label>';
  const pick=(id,name,words,now)=>'<label>'+name+'<select id="'+id+'">'+words.map(k=>'<option value="'+k+'"'+(k===(now||words[0])?' selected':'')+'>'+lightWords[k]+'</option>').join('')+'</select></label>';
  $('fields').innerHTML='<div class="serviceGrid">'+o.coords.map((n,i)=>number(['X','Y','End X','End Y'][i],'svc'+i,n)).join('')+'</div>'+
    (o.key==='services'?'<label>Circuit or note<input id="svcLabel" maxlength="48"></label>':'')+
    (own.length?'<div class="serviceGrid">'+own.map(k=>number(pointWords[k],'svc'+title(k),o.obj[k]??'',k!=='height')).join('')+'</div>':'')+
    (pendant?'<div class="serviceGrid">'+number('Length','svcLength',o.obj.length??1200)+number('Height','svcHeight',o.obj.height??1950)+'</div><button id="svcTurn">Rotate pendant</button>':'')+
    (sized||hangs?'<div class="serviceGrid">'+(sized?number(o.obj.type==='pipe'?'Diameter':'Width','svcWidth',o.obj.width??exposedSizes(o.obj.type).width):'')+
      (o.obj.type==='duct'||o.obj.type==='beam'||floats?number(floats?'Thickness':o.obj.type==='beam'?'Depth (empty: as wide)':'Depth (empty: round)','svcDepth',o.obj.depth??''):'')+
      number(air?'Drop (empty: in the ceiling)':hangs?'Drop on wires (empty: on the ceiling)':'Drop below the ceiling','svcDrop',o.obj.drop??(hangs?'':exposedSizes(o.obj.type).drop))+'</div>':'')+
    (led?pick('svcForm','Shape',DATA.led.forms,o.obj.form)+'<div class="serviceGrid">'+(o.obj.form==='panel'?'':number('Border width','svcWidth',o.obj.width??DATA.led.width))+number('Drop below the ceiling','svcDrop',o.obj.drop??DATA.led.drop)+'</div>':'')+
    (floats?pick('svcShine','Light shines',DATA.led.shines,o.obj.shine):'')+(led||floats?pick('svcTone','Light color',DATA.led.tones,o.obj.tone):'')+
    (DATA.aimed.includes(o.obj.type)&&!o.obj.light_file?beamField('svcBeam',o.obj.beam,'As the whole plan'):'')+(o.key==='fittings'&&LIGHT_RULES.takes.includes(o.obj.type)?lightFileField(o.obj):'')+
    (o.obj.type==='switch'?switchFields(o.obj):o.key==='fittings'&&isLamp(o.obj.type)?lampSwitchField(o.obj):'')+
    (o.obj.type==='track'?'<label class="magnet"><input type="checkbox" id="svcFlipped"'+(o.obj.flipped?' checked':'')+'>Spots on the other side of their lights</label>':'')+
    (can?number('Height of its can (empty: set into the ceiling)','svcSurface',o.obj.surface??''):'')+
    '<button id="remove">Delete '+serviceTypes[o.obj.type][0].toLowerCase()+'</button>';
  syncService(o);
  const update=changes=>edit(()=>{serviceList(o.key)[o.i]={...o.obj,...changes};});
  o.coords.forEach((n,i)=>$('svc'+i).onchange=()=>{
    const c=o.coords.slice();c[i]=$('svc'+i).valueAsNumber;
    if(!validService(o.obj.type,c,o.obj)){syncService(o);$('hint').textContent=measureError(o);return;}
    update({[o.field]:c});
  });
  if(o.key==='services'){
    $('svcLabel').value=o.obj.label||'';
    $('svcLabel').onchange=()=>update({label:$('svcLabel').value.trim()});
  }
  wireLightFile(()=>o.obj,q=>{serviceList(o.key)[o.i]=q;});
  if($('svcBeam'))$('svcBeam').onchange=()=>{const {beam,...rest}=o.obj,v=$('svcBeam').value;edit(()=>{serviceList(o.key)[o.i]=v?{...rest,beam:v}:rest;});};
  if(o.obj.type==='switch')wireSwitch(o);
  if(o.key==='fittings'&&isLamp(o.obj.type))wireLampSwitch('fittings',o.i);
  if(o.obj.type==='track') $('svcFlipped').onchange=e=>{const {flipped,...rest}=o.obj;edit(()=>{serviceList(o.key)[o.i]=e.target.checked?{...rest,flipped:true}:rest;});};
  for(const k of own){
    const input=$('svc'+title(k)),[low,most]=DATA.wallPoints[k];
    input.onchange=()=>{
      const v=input.valueAsNumber,{[k]:gone,...rest}=o.obj;
      const fewer=()=>{const q=serviceList(o.key)[o.i];if(k==='count'&&q.lights)q.lights=q.lights.slice(0,q.count||1);}; // a button that is gone works nothing
      if(input.value===''){edit(()=>{serviceList(o.key)[o.i]=rest;fewer();});return;}
      if(!(v>=low&&v<=most)||k==='count'&&v%1){fields();$('hint').textContent='Use '+(k==='count'?'a whole number':'a number')+' from '+low+' to '+most+(k==='height'?' mm.':'.');return;}
      edit(()=>{serviceList(o.key)[o.i]={...o.obj,[k]:v};fewer();});
    };
  }
  if(pendant){
    $('svcTurn').onclick=()=>update({along:o.obj.along==='down'?'across':'down'});
    for(const k of ['height','length']){
      const input=$('svc'+title(k));
      input.onchange=()=>{
        const v=input.valueAsNumber;
        if(!(v>10&&Number.isFinite(v))||(k==='height'&&v>ceilingOver(o.coords)-150)){
          fields();$('hint').textContent='Use positive dimensions and leave 150 mm below the ceiling.';return;
        }
        update({[k]:v});
      };
    }
  }
  if(led||floats)for(const k of ['form','shine','tone'])if($('svc'+title(k)))$('svc'+title(k)).onchange=()=>{
    const {width,...rest}=o.obj,v=$('svc'+title(k)).value,small=Math.min(o.coords[2]-o.coords[0],o.coords[3]-o.coords[1]);
    if(k==='form'&&v==='border'&&small<400+DATA.led.middle){fields();$('hint').textContent='A border needs at least '+(400+DATA.led.middle)+' mm each way.';return;}
    edit(()=>{serviceList(o.key)[o.i]=k!=='form'?{...o.obj,[k]:v}:v==='panel'?{...rest,form:v}:{...rest,form:v,width:Math.max(200,Math.min(DATA.led.width,Math.floor((small-DATA.led.middle)/2)))};});
  };
  const small=led?Math.min(o.coords[2]-o.coords[0],o.coords[3]-o.coords[1]):0;
  for(const [k,low,most] of led?[['width',200,Math.floor((small-DATA.led.middle)/2)],['drop',80,1000]]:floats?[['width',60,3000],['depth',30,2000],['drop',50,3000]]:[['width',10,3000],['depth',10,2000],['drop',0,3000],['surface',20,300]]){
    const input=$('svc'+title(k));
    if(!input||!(sized||hangs||can||led))continue;
    input.onchange=()=>{
      const v=input.valueAsNumber;
      if(input.value===''&&(k==='depth'&&!floats||hangs||can)){       // a round duct, or what sits in or on the ceiling again
        const {[k]:gone,...rest}=o.obj;
        edit(()=>{serviceList(o.key)[o.i]=rest;});return;
      }
      if(!(v>=low&&v<=most)){fields();$('hint').textContent='Use a size from '+low+' to '+most+' mm.';return;}
      update({[k]:v});
    };
  }
  $('remove').onclick=()=>{linking=null;edit(()=>{serviceList(o.key).splice(o.i,1);selected='';});};
}
function serviceOverlay(px,printing=false){
  const text=(x,y,s,color)=>`<text x="${x}" y="${y}" fill="${color}" font-family="sans-serif" font-size="${11*px}" font-weight="bold" text-anchor="middle" dominant-baseline="central" stroke="white" stroke-width="${2*px}" paint-order="stroke">${escapeText(s)}</text>`;
  const entries=serviceEntries().sort((a,b)=>b.coords.length-a.coords.length);
  const art=entries.map(({id,obj,coords,system,code})=>{
    const [x,y,b,d]=coords,active=!printing&&id===selected;
    const color=active?'#96532c':obj.type==='hot'?'#bd3638':serviceColors[system];
    const [u,v]=coords.length===2?coords:middle(coords);
    const radius=(active?14:11)*px;
    let shape='';
    if(isArea(obj.type))shape=`<rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="${color}" fill-opacity="${obj.type==='panel'?.12:.04}"/>`+(obj.type==='led_ceiling'&&obj.form!=='panel'?`<rect x="${x+(obj.width??500)}" y="${y+(obj.width??500)}" width="${Math.max(0,b-x-2*(obj.width??500))}" height="${Math.max(0,d-y-2*(obj.width??500))}" stroke-dasharray="${8*px} ${4*px}"/>`:'');
    else if(coords.length===4)shape=(obj.type in DATA.exposed?`<path d="M${x} ${y}L${b} ${d}" stroke-width="${obj.width??exposedSizes(obj.type).width}" stroke-opacity=".22"/>`:'')+`<path d="M${x} ${y}L${b} ${d}" stroke="transparent" stroke-width="${18*px}"/><path d="M${x} ${y}L${b} ${d}" ${obj.type==='wire'?'stroke-dasharray="'+8*px+' '+4*px+'"':''}/>`;
    if(obj.type==='pendant'){
      const half=(obj.length??1200)/2;
      shape+=obj.along==='down'?`<path d="M${x} ${y-half}v${2*half}"/>`:`<path d="M${x-half} ${y}h${2*half}"/>`;
    }
    shape+=`<circle cx="${u}" cy="${v}" r="${radius}" fill="white"/>`+text(u,v,code,color);
    if(obj.label)shape+=text(u,v-radius-8*px,obj.label,color);
    if(active&&coords.length===4)for(const [n,[a,t]] of [[x,y],[b,d]].entries())shape+=`<circle cx="${a}" cy="${t}" r="${8*px}" fill="white" data-handle="${n}"/>`;
    return `<g data-id="${id}" stroke="${color}" stroke-width="${(active?3:2)*px}" fill="none">${shape}</g>`;
  }).join('');
  const start=serviceTool?.start,{lines='',marks=''}=switchOverlay(px,printing);
  return lines+art+marks+(!printing&&start?`<circle cx="${start[0]}" cy="${start[1]}" r="${6*px}" fill="#96532c"/>`:'');
}
function setupServices(){
  $('serviceExport').onclick=()=>{
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([serviceSheet()],{type:'image/svg+xml'}));
    link.download='floor-'+(floor+1)+'-'+($('serviceGroup').value||'services').toLowerCase()+'.svg';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  };
  $('serviceButtons').onclick=e=>{
    const type=e.target.closest('button')?.dataset.tool;
    if(!type)return;
    serviceTool=serviceTool?.type===type?null:{type};linking=null;
    if(serviceTool&&wallView&&!DATA.wallPoints.height[2].includes(type)) mode(false); // drawn on the plan, not on a wall
    selected='';refresh();
  };
  $('serviceGroup').onchange=()=>{serviceTool=null;linking=null;selected='';refresh();};
  $('serviceStop').onclick=()=>{serviceTool=null;linking=null;refresh();$('hint').textContent=layerHint();};
}

// Rebuild the full floor at a fixed scale, independent of pan and zoom.
// Leave out reference images, selection handles, and any unfinished route.
function serviceSheet(){
  const entries=serviceEntries(), points=[...M.outline];
  const totals=new Map();
  for(const {obj,coords,field} of entries){
    points.push(coords.slice(0,2));
    if(coords.length===4)points.push(coords.slice(2));
    const row=totals.get(obj.type)||{count:0,length:0};
    row.count++;
    if(field==='line')row.length+=Math.hypot(coords[2]-coords[0],coords[3]-coords[1]);
    totals.set(obj.type,row);
  }
  const [x,y,b,d]=bounds(points),px=Math.max(b-x,d-y)/960;
  const w=Math.max(720,(b-x)/px+140),h=(d-y)/px+184;
  const title=[$('serviceGroup').value||'Building services',M.title||'Floor '+(floor+1),all.name].join(' · ');
  const legend=[...totals].map(([type,row],i)=>{
    const [name,system,,code]=serviceTypes[type];
    const caption=code+'   '+name+' × '+row.count+(row.length?'   '+(row.length/1000).toFixed(2)+' m':'');
    return `<text x="${36+i%2*w/2}" y="${h+26*Math.floor(i/2)}" fill="${type==='hot'?'#bd3638':serviceColors[system]}">${caption}</text>`;
  }).join('');
  const works=['','Electrical','Lighting'].includes($('serviceGroup').value||'')?switchLegend():[],below=h+26*Math.ceil(totals.size/2);
  const height=below+26*works.length+40;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${height}" font-family="sans-serif" font-size="14">
    <rect width="100%" height="100%" fill="white"/>
    <text x="36" y="38" font-size="20" font-weight="bold" fill="#173949">${escapeText(title)}</text>
    <g transform="translate(${w/2} 108) scale(${1/px}) translate(${-(x+b)/2} ${-y})">
      <g opacity=".48"><polygon points="${M.outline.join(' ')}" stroke="#728998" stroke-width="${px}" fill="white"/>
      ${structureSymbols()}${records().map(symbol).join('')}</g>
      ${serviceOverlay(px,true)}
    </g>
    ${legend}${works.map((s,i)=>`<text x="36" y="${below+26*i}" fill="#733dac">${escapeText(s)}</text>`).join('')}
    <text x="36" y="${height-20}" fill="#526675">Schematic layout · Line lengths are measured in plan only</text>
  </svg>`;
}
