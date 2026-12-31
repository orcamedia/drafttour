// A language model can supply a room programme, never geometry or executable edits.
const briefRooms={
  living:['Living',3000,2800,18],open:['Living + kitchen',3400,3000,26],
  kitchen:['Kitchen',2000,2100,9],dining:['Dining',2400,2400,10],
  bedroom:['Bedroom',2600,2700,12],bathroom:['Bathroom',1550,1800,5],
  study:['Study',2000,2100,8],laundry:['Laundry',1450,1600,4],
  storage:['Storage',1300,1400,3],studio:['Studio',3400,3000,24]
};
const briefInstructions='Translate the following home brief into one JSON object. Return JSON only, without commentary. '+
  'Use exactly {"width":12,"depth":9,"rooms":["open","bedroom","bedroom","bathroom"]} as the format, adapting values to the brief. '+
  'Use outside dimensions in metres. If only gross area is given, use "area" in square metres instead of width and depth. '+
  'List every room once per occurrence. Allowed names: '+Object.keys(briefRooms).join(', ')+'. '+
  'Use open for combined living and kitchen, studio for a combined sleeping and living space with kitchenette, or living and kitchen separately. '+
  'Include one living space and at least one bathroom. Default to one bathroom and open living. Do not include halls. '+
  'Only one rectangular floor with 2 to 12 rooms. If dimensions are missing or a requirement is unsupported, return {"error":"unsupported"}.';
function parseBriefReply(text){
  if(typeof text!=='string'||text.length>4096)throw Error('Paste a short JSON response.');
  try{return JSON.parse(text.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i,'$1'));}
  catch{throw Error('Paste just the JSON object from the assistant.');}
}
function offlineBrief(text){
  let s=text.toLowerCase().replace(/[×✕]/g,'x').replace(/(\d),(?=\d{3}\b)/g,'$1')
    .replace(/\b(one|two|three|four|five|six|seven|eight|nine|ten)\b/g,m=>String('zero one two three four five six seven eight nine ten'.split(' ').indexOf(m)));
  if(/-\s*\d/.test(s))throw Error('Use positive dimensions.');
  const dims=s.match(/(\d+(?:\.\d+)?)\s*(mm|metres?|meters?|m|feet|foot|ft|')?\s*(?:x|by)\s*(\d+(?:\.\d+)?)\s*(mm|metres?|meters?|m|feet|foot|ft|')?/);
  const area=s.match(/(\d+(?:\.\d+)?)\s*(sq\.?\s*(?:ft|m)|square (?:feet|metres?|meters?)|m²|m2|ft²|ft2)/);
  const unit=u=>u==='mm' ? .001 : /^(ft|feet|foot|')/.test(u) ? .3048 : 1;
  let spec;
  if(dims){
    spec={width:+dims[1]*unit(dims[2]||dims[4]),depth:+dims[3]*unit(dims[4]||dims[2])};
    s=s.replace(dims[0],' ');
  }else if(area){
    spec={area:+area[1]*(/ft|feet/.test(area[2]) ? .09290304 : 1)};
    s=s.replace(area[0],' ');
  }else throw Error('Include a footprint like 12 × 9 m or a gross area like 100 m².');
  if(/\d\.\d|\b(no|without|except|not|zero)\b/.test(s))throw Error('Use positive whole room counts and omit unwanted rooms.');
  const rooms=[];
  const studio=/\bstudio\b/.test(s),separate=/\b(?:separate|closed|enclosed)\b/.test(s);
  if(studio&&separate||separate&&/\bopen\b/.test(s))throw Error('Choose either an open or a separate kitchen.');
  rooms.push(...(studio?['studio']:separate?['living','kitchen']:['open']));
  s=s.replace(/\b(?:(\d+)[ -]*)?(bedrooms?|beds?|baths?|bathrooms?|offices?|stud(?:y|ies)|laundr(?:y|ies)|storage|dining(?: rooms?)?)\b/g,(_,n,label)=>{
    const key=label.startsWith('bed')?'bedroom':label.startsWith('bath')?'bathroom':
      label.startsWith('laund')?'laundry':label.startsWith('din')?'dining':label==='storage'?'storage':'study';
    const count=n===undefined?1:Number(n);
    if(count<1||count>10)throw Error('Use between 1 and 10 of each room.');
    for(let i=0;i<count;i++)rooms.push(key);
    return ' ';
  });
  s=s.replace(/\b(a|an|and|with|the|plus|for|my|please|make|create|generate|draw|design|me|home|house|apartment|villa|flat|studio|floor|plan|single|storey|story|open|living|room|kitchen|separate|closed|enclosed|combined|of|in|on)\b/g,' ').replace(/[\s,.+&-]/g,'');
  if(s)throw Error('Some requirements were unclear. Try the examples or use an AI assistant.');
  if(!rooms.includes('bathroom'))rooms.push('bathroom');
  return {...spec,rooms};
}
function checkBrief(spec){
  const invalid=()=>{throw Error('Use width and depth in metres or area in m², plus 2–12 supported rooms.');};
  if(!spec||typeof spec!=='object'||Array.isArray(spec))invalid();
  const {area,rooms}=spec;
  let {width,depth}=spec;
  if(Object.keys(spec).sort().join()!==(area===undefined?'depth,rooms,width':'area,rooms')||
     !Array.isArray(rooms)||rooms.length<2||rooms.length>12||
     rooms.some(r=>typeof r!=='string'||!Object.hasOwn(briefRooms,r)))invalid();
  if(rooms.filter(r=>['living','open','studio'].includes(r)).length!==1||
     rooms.filter(r=>r==='kitchen').length!==Number(rooms.includes('living'))||
     !rooms.includes('bathroom')||rooms.includes('studio')&&rooms.includes('bedroom'))
    throw Error('Include one living area with a kitchen and at least one bathroom. Use studio only without separate bedrooms.');
  if(area!==undefined){
    if(!Number.isFinite(area)||area<=0)invalid();
    width=Math.sqrt(area*1.35);depth=area/width;
  }
  if(![width,depth].every(n=>Number.isFinite(n)&&n>=5&&n<=40))
    throw Error('Choose a rectangular home between 5 and 40 m on each side.');
  return {width:Math.round(width*1000),depth:Math.round(depth*1000),rooms};
}

// In a studio, put the bathroom beside an entrance vestibule instead
// of dedicating a full-length corridor to just two doors.
function compactHome(width,depth,rooms,flip){
  const {doc,model}=newSheet('Concept home',width,depth);
  const long=Math.max(width,depth),short=Math.min(width,depth),portrait=depth>width;
  const point=(x,y)=>portrait?[y,x]:[x,y];
  const rect=(x,y,b,d)=>[...point(x,y),...point(b,d)];
  const edge=Math.min(2450,long-3650);
  if(edge<1700)throw Error('Allow at least 5.35 m on the long side for the entrance and bathroom.');
  const split=flip?short-2650:2550,mid=flip?split/2:split+100+(short-split-100)/2;
  const bath=flip?[split+100,short-150]:[150,split],hall=flip?[150,split]:[split+100,short-150];
  doc.walls=[rect(0,0,long,150),rect(0,short-150,long,short),rect(0,150,150,short-150),
    rect(long-150,150,long,short-150),rect(edge,150,edge+100,short-150),rect(150,split,edge,split+100)];
  const along={swing:portrait?'down':'right',hinge:portrait?'left':'top'};
  doc.doors=[{...along,at:rect(0,mid-475,150,mid+475),outside:true},
    {...along,at:rect(edge,mid-450,edge+100,mid+450)},
    {at:rect(edge-1100,split,edge-200,split+100),swing:portrait?(flip?'right':'left'):(flip?'down':'up'),hinge:portrait?'top':'left'}];
  const windowY=flip?short-150:0;
  doc.windows=[{at:rect(600,windowY,1300,windowY+150),sill:1500,head:2200},
    {at:rect(long-150,short/2-950,long,short/2+950),sill:900,head:2200}];
  doc.rooms=[{name:briefRooms[rooms.find(r=>r!=='bathroom')][0],rects:[rect(edge+100,150,long-150,short-150)]},
    {name:'Bathroom',rects:[rect(150,bath[0],edge,bath[1])],floor:'tile'},
    {name:'Hall',rects:[rect(150,hall[0],edge,hall[1])]}];
  model.rooms=doc.rooms.map(r=>({pin:middle(r.rects[0]),spot:middle(r.rects[0])}));
  doc.start=model.start={at:point(edge-500,mid),look:point(long-350,mid)};
  return {doc,model};
}

// Search two banks of rooms along a clear hall. Score usable area and aspect
// ratios, then reward adjacent living/kitchen and bedroom/bathroom groups.
function arrangeBrief(spec){
  const {width,depth,rooms}=checkBrief(spec);
  const along=Math.max(width,depth),across=Math.min(width,depth);
  const run=along-300,available=across-1700; // exterior 150, partitions 100, hall 1200
  if(rooms.length===2)return [false,true].map(flip=>compactHome(width,depth,rooms,flip));
  const order=['open','studio','living','kitchen','dining','study','bedroom','bathroom','laundry','storage'];
  const sorted=[...rooms].sort((a,b)=>order.indexOf(a)-order.indexOf(b));
  const candidates=[],seen=new Set();
  function bank(list,h){
    const span=run-100*(list.length-1);
    const extra=span-list.reduce((sum,r)=>sum+briefRooms[r][1],0);
    if(extra<0||list.some(r=>briefRooms[r][2]>h))return null;
    const weight=list.reduce((sum,r)=>sum+briefRooms[r][3],0);
    let end=0,used=0,score=0;
    const sizes=list.map(r=>{
      const [,min,,target]=briefRooms[r];
      end+=min+extra*target/weight;
      const w=Math.round(end)-used;used+=w;
      score+=Math.abs(Math.log(w/h))+.65*Math.abs(Math.log(w*h/1e6/target));
      return w;
    });
    if(list.includes('living')&&list.includes('kitchen'))score-=2;
    if(list.includes('bedroom')&&list.includes('bathroom'))score-=.6;
    return {list,sizes,score};
  }
  for(let mask=1;mask<(1<<rooms.length)-1;mask+=2){
    const groups=[[],[]];
    sorted.forEach((r,i)=>groups[mask>>i&1?0:1].push(r));
    const key=groups[0].join(',');
    if(seen.has(key))continue;
    seen.add(key);
    let best;
    for(let h=1400;h<=available-1400;h+=100){
      const first=bank(groups[0],h),second=bank(groups[1],available-h);
      if(!first||!second)continue;
      const score=first.score+second.score;
      if(!best||score<best.score)best={score,h,first,second};
    }
    if(best)candidates.push(best);
  }
  candidates.sort((a,b)=>a.score-b.score);
  if(!candidates.length)throw Error('The requested rooms do not fit with a 1.2 m hall. Increase the footprint or remove a room.');
  function build({first,second,h},reverse){
    const {doc,model}=newSheet('Concept home',width,depth);
    const portrait=depth>width;
    const point=(x,y)=>portrait?[y,x]:[x,y];
    const rect=(a,b,c,d)=>[...point(a,b),...point(c,d)];
    const wall=(...args)=>doc.walls.push(rect(...args));
    const top=150+h,bottom=top+1400;
    wall(0,0,along,150);wall(0,across-150,along,across);
    wall(0,150,150,across-150);wall(along-150,150,along,across-150);
    wall(150,top,along-150,top+100);wall(150,bottom-100,along-150,bottom);
    doc.rooms=[];doc.windows=[];model.rooms=[];
    doc.doors=[{at:rect(0,top+225,150,top+1175),outside:true,swing:portrait?'down':'right',hinge:portrait?'left':'top'}];
    const counts={};
    function room(name,box,tile){
      const [a,b,c,d]=box,pin=[(a+c)/2,(b+d)/2];
      doc.rooms.push({name,rects:[box],...(tile?{floor:'tile'}:{})});
      model.rooms.push({pin,spot:pin});
    }
    for(const [i,{list,sizes}] of [first,second].entries()){
      let x=150;
      const y=i?bottom:150,end=i?across-150:top;
      const order=list.map((_,k)=>k);
      if(reverse)order.reverse();
      for(const k of order){
        const key=list[k],w=sizes[k],name=briefRooms[key][0];
        if(x>150)wall(x-100,y,x,end);
        counts[key]=(counts[key]||0)+1;
        room(name+(rooms.filter(r=>r===key).length>1?' '+counts[key]:''),rect(x,y,x+w,end),['bathroom','laundry','kitchen'].includes(key));
        const mid=x+Math.round(w/2),s=i?bottom-100:top;
        doc.doors.push({at:rect(mid-450,s,mid+450,s+100),swing:portrait?(i?'right':'left'):(i?'down':'up'),hinge:portrait?'top':'left'});
        const edge=i?across-150:0,half=Math.min(key==='bathroom'?350:950,Math.floor(w*.3));
        doc.windows.push({at:rect(mid-half,edge,mid+half,edge+150),sill:key==='bathroom'?1500:900,head:2200});
        x+=w+100;
      }
    }
    room('Hall',rect(150,top+100,along-150,bottom-100),false);
    doc.start=model.start={at:point(1050,top+700),look:point(along-350,top+700)};
    return {doc,model};
  }
  const best=candidates[0];
  const alternative=candidates[1]||{first:best.second,second:best.first,h:available-best.h};
  return [build(best,false),build(alternative,true)];
}

function planChoices(spec){
  const choices=arrangeBrief(spec);
  for(const {doc,model:{X:w,Y:h}} of choices){
    doc.notes=['Concept generated from a written brief. Verify dimensions and openings on site.'];
    const dims=doc.dimensions=[{across:[0,w],line:-1500,mm:w},{down:[0,h],line:-1500,mm:h}];
    for(const {rects:[[x,y,b,d]]} of doc.rooms){
      if(y===150||d===h-150)dims.push({across:[x,b],line:y===150?-750:h+750,mm:b-x});
      if(x===150)dims.push({down:[y,d],line:-750,mm:d-y});
    }
  }
  return choices;
}

function setupPlanGenerator(){
  const dialog=$('generateDialog'),input=$('generateBrief'),source=$('generateSource');
  const reply=$('generateReply'),prompt=$('generatePrompt'),status=$('generateStatus');
  const preview=$('generatePreview'),apply=$('generateApply'),choice=$('generateChoice');
  let ticket=0,pending;
  function clear(){
    ticket++;pending=null;preview.disabled=false;apply.disabled=true;
    $('generateResult').hidden=true;
    status.textContent='';
  }
  function changed(){
    clear();
    $('generateExternal').hidden=source.value!=='external';
    reply.value='';
    prompt.value=briefInstructions+'\n\nBrief: '+input.value.trim();
  }
  $('generatePlan').onclick=()=>{
    $('generateLocal').hidden=!DATA.studio?.assistant;
    source.value='offline';
    changed();
    dialog.showModal();input.focus();
  };
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=clear;
  $('generateCancel').onclick=()=>dialog.close();
  input.oninput=source.onchange=changed;
  reply.oninput=clear;
  for(const id of ['generateFamily','generateCompact'])$(id).onclick=()=>{
    input.value=TALK.written($(id));changed();
  };
  $('generateCopy').onclick=async()=>{
    if(!input.value.trim()){status.textContent='Describe your home first.';return;}
    try{
      await navigator.clipboard.writeText(prompt.value);
      status.textContent='Prompt copied. Ask your assistant, then paste its JSON reply.';
    }catch{
      prompt.focus();prompt.select();
      status.textContent='Copy the selected prompt, then paste it into your assistant.';
    }
  };
  function display(){
    if(!pending)return;
    const {doc,model}=pending.choices[+choice.value];
    const view=designView(doc,[model],0);
    const {X:w,Y:h}=model;
    $('generateDrawing').innerHTML=designCard((w/1000)+' × '+(h/1000)+' m · '+(w*h/1e6).toFixed(1)+' m² gross',view,null,w,h,false);
    $('generateResult').hidden=false;
  }
  choice.onchange=display;
  preview.onclick=async()=>{
    clear();
    const request=input.value.trim(),version=ticket,target=all,previous=yaml();
    preview.disabled=true;
    try{
      if(alternatives.length>=7)throw Error('This project has eight options. Remove an option before generating another.');
      if(source.value!=='external'&&(!request||request.length>600))throw Error('Enter a brief of up to 600 characters.');
      let spec;
      if(source.value==='external')spec=parseBriefReply(reply.value);
      else if(source.value==='ollama'&&DATA.studio?.assistant){
        status.textContent='Waiting for the local model…';
        const response=await studioRequest('design',JSON.stringify({task:'floorplan',request}));
        spec=await response.json();
      }else spec=offlineBrief(request);
      if(version!==ticket)return;
      if(target!==all||previous!==yaml())throw Error('The draft changed. Generate again.');
      const choices=planChoices(spec);
      pending={target,previous,choices};
      choice.value='0';display();
      status.textContent='Review room sizes and openings. Your existing design will remain in Design options.';
      apply.disabled=false;
    }catch(e){if(version===ticket){clear();status.textContent=e.message;}}
    finally{if(version===ticket)preview.disabled=false;}
  };
  apply.onclick=()=>{
    if(!pending)return;
    if(dragging()||saving||pending.target!==all||pending.previous!==yaml()||alternatives.length>=7){
      clear();status.textContent='The draft changed or is busy. Generate again.';return;
    }
    const {doc,model}=pending.choices[+choice.value];
    const existing=new Set([designName,...alternatives.map(a=>a.label)].map(s=>s.toLowerCase()));
    let n=1;
    while(existing.has('concept '+n))n++;
    const previous=keepDesign();
    for(const key of ['name','language','date','brand','accent','accent_dark','palette','sun','lighting','environment','pricing','north','sales_plan','skirting','window_style','door_style','light_files']){
      if(all[key]!==undefined)doc[key]=structuredClone(all[key]);
    }
    mode(false);
    remember();
    alternatives=[previous,...alternatives];
    designName='Concept '+n;
    all=plan=doc;models=[model];sheetModel=model;floor=0;
    selected='';layer='objects';tracing=false;firstPoint=null;
    lightGesture=finishGesture=null;
    clear();dialog.close();show();$('fit').click();
    $('hint').textContent=designName+' added · Compare in Design options or undo';
  };
}
