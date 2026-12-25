// Which switch works which lights: a switch lists letters and a light carries one. As switches.py.
let linking=null;                                          // {i, n}: the switch and its button whose lights are being tapped
const isLamp=type=>serviceTypes[type]?.[1]==='Lighting';
function floorLamps(){                                     // the lights of this floor with their place and the name each carries
  return [...editableLights().flatMap((obj,i)=>isLamp(obj.type)?[{list:'fittings',i,obj,box:obj.at||obj.line}]:[]),
    ...plan.items.flatMap((obj,i)=>obj.type==='wall_light'?[{list:'items',i,obj,box:obj.at}]:[])]
    .map(q=>({...q,at:q.box.length===2?q.box:middle(q.box),name:q.obj.switch,kind:q.list==='items'?'Wall light':serviceTypes[q.obj.type][0]}));
}
const buttonsOf=o=>Array.isArray(o.lights)?o.lights:[];
const switchNames=level=>new Set((level.services||[]).flatMap(buttonsOf));
function knownSwitches(){                                  // the names in use in the whole building
  const names=(all.floors||[all]).flatMap(f=>[...switchNames(f),...[...(f.fittings||[]),...(f.items||[])].map(o=>o.switch).filter(Boolean)]);
  return [...new Set(names)].sort((a,b)=>a.length-b.length||(a<b?-1:1));
}
function freeSwitch(){                                     // without i, l and o, which read as numbers
  const used=new Set(knownSwitches()),letters=[...'abcdefghjkmnpqrstuvwxyz'];
  for(const n of ['',1,2,3,4,5,6,7,8,9])for(const c of letters)if(!used.has(c+n))return c+n;
}
function lampCount(name){
  const n=floorLamps().filter(q=>q.name===name).length;
  return n+(n===1?' light':' lights');
}
function setLampSwitch(q,name){
  const list=q.list==='items'?plan.items:serviceList('fittings'),{switch:had,...rest}=list[q.i];
  list[q.i]=name?{...rest,switch:name}:rest;
}
function setButton(i,n,name){
  const list=buttonsOf(plan.services[i]).slice();
  if(name)list[Math.min(n,list.length)]=name;else list.splice(n,1);
  const {lights,...rest}=plan.services[i],now=[...new Set(list)];
  plan.services[i]=now.length?{...rest,lights:now}:rest;
}
// From the first switch to its nearest light and on to the next, and from every other switch to the light nearest to it
function switchChain(starts,ends){
  const nearest=(p,list)=>list.reduce((best,q)=>Math.hypot(p[0]-q[0],p[1]-q[1])<Math.hypot(p[0]-best[0],p[1]-best[1])?q:best);
  const left=ends.slice(),out=[];
  for(let at=starts[0];left.length;){const next=nearest(at,left);left.splice(left.indexOf(next),1);out.push([at,next]);at=next;}
  return [...out,...starts.slice(1).map(p=>[p,nearest(p,ends)])];
}
function switchRoutes(){
  const lamps=floorLamps();
  return [...switchNames(plan)].sort().flatMap(name=>{
    const ends=lamps.filter(q=>q.name===name).map(q=>q.at);
    return ends.length?[[name,switchChain(plan.services.filter(o=>buttonsOf(o).includes(name)).map(o=>o.at),ends)]]:[];
  });
}
const switchOptions=(now,skip=[])=>[['','None'],...[...new Set([...knownSwitches(),...(now?[now]:[])])].filter(n=>n===now||!skip.includes(n)).map(n=>[n,n])]
  .map(([k,text])=>'<option value="'+escapeText(k)+'"'+(k===(now||'')?' selected':'')+'>'+escapeText(text)+'</option>').join('');
// On a light: which switch works it
const lampSwitchField=o=>knownSwitches().length?'<label>Worked by switch<select id="lampSwitch">'+switchOptions(o.switch)+'</select></label>':'';
function wireLampSwitch(list,i){
  if($('lampSwitch'))$('lampSwitch').onchange=()=>{const name=$('lampSwitch').value;edit(()=>setLampSwitch({list,i},name));};
}
function switchFields(o){                                  // one choice for each button
  const names=buttonsOf(o),many=Math.max(names.length,o.count||1);
  return '<div class="switchSets"><b>Lights it works</b>'+Array.from({length:many},(_,n)=>
    '<label>'+(many>1?'Button '+(n+1):'Name')+'<select id="swSet'+n+'">'+switchOptions(names[n],names)+'</select></label>'+
    '<button id="swPick'+n+'">'+(linking?.i===+selected.split('-')[1]&&linking.n===n?'Done':names[n]?'Choose its lights ('+lampCount(names[n])+')':'Choose its lights')+'</button>').join('')+
    '<small>Two switches with the same name work the same lights.</small></div>';
}
function wireSwitch(o){
  const names=buttonsOf(o.obj),many=Math.max(names.length,o.obj.count||1);
  for(let n=0;n<many;n++){
    $('swSet'+n).onchange=()=>{const name=$('swSet'+n).value;linking=null;edit(()=>setButton(o.i,n,name));};
    $('swPick'+n).onclick=()=>{
      const same=linking?.i===o.i&&linking.n===n;
      if(wallView)mode(false);                              // lights are tapped on the plan
      linking=same?null:{i:o.i,n:Math.min(n,names.length)};serviceTool=null;refresh();$('hint').textContent=layerHint();
    };
  }
}
function linkPick(e){                                      // a tap on a light gives it to the switch, or takes it off again
  const p=point(e),reach=24/drawing.getScreenCTM().a;
  const far=q=>{
    if(q.box.length===2||q.list==='items')return Math.hypot(p.x-q.at[0],p.y-q.at[1]);
    const [x,y,b,d]=q.box;                                 // anywhere on a track or in a panel
    return Math.max(reach*.9*(isArea(q.obj.type)?1:0),Math.hypot(Math.max(x-p.x,0,p.x-b),Math.max(y-p.y,0,p.y-d)));
  };
  const best=floorLamps().map(q=>[far(q),q]).sort((a,b)=>a[0]-b[0])[0];
  if(!best||best[0]>reach){$('hint').textContent='There is no light here. Tap one of the ringed lights.';return;}
  const {i,n}=linking,name=buttonsOf(plan.services[i])[n]||freeSwitch(),lamp=best[1];
  edit(()=>{setButton(i,n,name);setLampSwitch(lamp,lamp.name===name?'':name);});
  $('hint').textContent=lamp.name===name?'Taken off switch '+name:'Switch '+name+' works '+lampCount(name);
}
const linkPrompt=()=>'Tap the lights this switch works. Tap one again to take it off.';
function switchOverlay(px,printing){
  const group=$('serviceGroup').value;
  if(!linking&&group&&!['Electrical','Lighting'].includes(group))return '';
  const chosen=!printing&&selected.startsWith('services-')?buttonsOf(plan.services?.[+selected.split('-')[1]]||{}):[];
  const now=linking&&buttonsOf(plan.services[linking.i])[linking.n];
  const lines=switchRoutes().map(([name,legs])=>{
    const strong=chosen.includes(name);
    return '<path data-switch="'+escapeText(name)+'" d="'+legs.map(([[x,y],[b,d]])=>{
      const dx=b-x,dy=d-y,k=Math.min(.24,600/(Math.hypot(dx,dy)||1));
      return `M${x} ${y}Q${(x+b)/2-dy*k} ${(y+d)/2+dx*k} ${b} ${d}`;
    }).join('')+`" fill="none" stroke="${strong?'#8a5236':'#733dac'}" stroke-width="${(strong?2.5:1.5)*px}" stroke-dasharray="${7*px} ${5*px}" pointer-events="none"/>`;
  }).join('');
  const word=([x,y],s)=>`<text x="${x+15*px}" y="${y+15*px}" fill="#733dac" font-family="sans-serif" font-size="${13*px}" font-weight="bold" font-style="italic" text-anchor="middle" dominant-baseline="central" stroke="white" stroke-width="${3*px}" paint-order="stroke" pointer-events="none">${escapeText(s)}</text>`;
  const lamps=floorLamps(),marks=lamps.map(q=>(linking?`<circle data-lamp="${q.list}-${q.i}" cx="${q.at[0]}" cy="${q.at[1]}" r="${17*px}" stroke="#8a5236" stroke-width="${2*px}" fill="#c98d5f" fill-opacity="${now&&q.name===now?.6:.08}"/>`:
    q.list==='items'&&q.name?`<circle cx="${q.at[0]}" cy="${q.at[1]}" r="${6*px}" stroke="#733dac" stroke-width="${2*px}" fill="white"/>`:'')+(q.name?word(q.at,q.name):'')).join('');
  const own=(plan.services||[]).map(o=>buttonsOf(o).length?word(o.at,o.lights.join(' ')):'').join('');
  return {lines,marks:marks+own};
}
// What each switch works, for the drawing: "Switch a   6 × Downlight, 2 × Wall light   from 2 places"
function switchLegend(){
  const lamps=floorLamps();
  return [...switchNames(plan)].sort().map(name=>{
    const kinds={};
    for(const q of lamps)if(q.name===name)kinds[q.kind]=(kinds[q.kind]||0)+1;
    const places=plan.services.filter(o=>buttonsOf(o).includes(name)).length;
    return 'Switch '+name+'   '+(Object.entries(kinds).map(([k,n])=>n+' × '+k).join(', ')||'No lights on this floor')+(places>1?'   from '+places+' places':'');
  });
}
function lampsWithout(){                                   // once one switch has its lights, the lights that still have none
  if(!switchNames(plan).size)return '';
  const known=new Set((all.floors||[all]).flatMap(f=>[...switchNames(f)])),n=floorLamps().filter(q=>!known.has(q.name)).length;
  return n?' · '+n+(n===1?' light':' lights')+' without a switch':'';
}
