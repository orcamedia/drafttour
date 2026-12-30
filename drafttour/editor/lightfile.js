// Light files: how the light of a lamp spreads, as its maker measured it. An IES (LM-63) or EULUMDAT (.ldt) file is read here
// with the same sums as drafttour/lightfiles.py, which says how a plan keeps it.
const LIGHT_RULES=DATA.lightRules, LIGHT_V=LIGHT_RULES.v;     // v: the angles up from straight down, around: how many directions
function lightNumbers(text){
  const out=text.trim().split(/[\s,]+/).filter(Boolean).map(Number);
  if(!out.every(Number.isFinite)) throw Error('it has text where numbers belong');
  return out;
}
function lightBetween(xs,ys,x){                              // on straight lines between the points, and nothing outside them
  if(x<xs[0]-1e-6||x>xs.at(-1)+1e-6) return 0;
  for(let i=1;i<xs.length;i++) if(x<=xs[i]){const a=xs[i-1],b=xs[i];return b<=a?ys[i]:Math.max(0,ys[i-1]+(ys[i]-ys[i-1])*Math.max(0,x-a)/(b-a));}
  return ys.at(-1);
}
function lightWhole(v,h,rows){
  if([v,h].some(q=>q.some((b,i)=>i&&b<=q[i-1]))||v[0]<0||v.at(-1)>180||h[0]<0||h.at(-1)>360) throw Error('its angles are not in order');
  let last=h.at(-1);
  if(!(h.length===1||h[0]===0&&(last===90||last===180||last>270)||h[0]===90&&last===270)) throw Error('its angles do not go around the lamp');
  if(h.length>1&&h[0]===0&&last>270&&last<360){h=[...h,360];rows=[...rows,rows[0]];last=360;}
  if(rows.some(r=>r.some(x=>x<0))) throw Error('it has a brightness below zero');
  const at=a=>{
    if(h.length===1) return 0;
    if(h[0]===90) return a>=90&&a<=270?a:(540-a)%360;
    if(last<=180&&a>180) a=360-a;
    return last===90&&a>90?180-a:a;
  };
  const even=rows.map(r=>LIGHT_V.map(a=>lightBetween(v,r,a)));
  let around=h.length===1?[0]:Array.from({length:LIGHT_RULES.around},(_,i)=>i*360/LIGHT_RULES.around);
  let cd=around.map(a=>h.length===1?even[0]:LIGHT_V.map((_,k)=>lightBetween(h,even.map(r=>r[k]),at(a))));
  const top=Math.max(...cd.flat());
  if(!(top>0)) throw Error('it gives no light');
  if(LIGHT_V.every((_,k)=>{const q=cd.map(r=>r[k]);return Math.max(...q)-Math.min(...q)<=top*.02;})){cd=[LIGHT_V.map((_,k)=>cd.reduce((n,r)=>n+r[k],0)/cd.length)];around=[0];}
  cd=cd.map(r=>r.map(x=>x>=100?Math.floor(x+.5):Math.floor(x*10+.5)/10));
  const out={v:LIGHT_V,h:around,cd}, [down,up]=lightHalves(out), lumens=down+up;
  if(!(lumens>=1&&lumens<=LIGHT_RULES.most)) throw Error('it gives '+Math.round(lumens)+' lumens. A lamp gives 1 to '+LIGHT_RULES.most);
  return {lumens:Math.floor(lumens+.5),...out};
}
function lightIes(text){
  const found=/^[ \t]*TILT[ \t]*=[ \t]*(\S+)[^\n]*\n/im.exec(text);
  if(!found) throw Error('it is not a light file: it has no TILT line');
  let n=lightNumbers(text.slice(found.index+found[0].length));
  if(found[1].toUpperCase()==='INCLUDE'){if(n.length<2) throw Error('it stops too early');n=n.slice(2+2*Math.trunc(n[1]));}
  else if(found[1].toUpperCase()!=='NONE') throw Error('its TILT is in another file, which is not here');
  if(n.length<13) throw Error('it stops too early');
  const nv=Math.trunc(n[3]), nh=Math.trunc(n[4]), scale=n[2]*n[10];
  if(Math.trunc(n[5])!==1) throw Error('it is measured as a floodlight (type A or B). Ask the maker for a type C file');
  if(!(nv>=2&&nv<=2000&&nh>=1&&nh<=1000)) throw Error('its angles are missing');
  n=n.slice(13);
  if(n.length<nv+nh+nv*nh) throw Error('it stops too early');
  const cd=n.slice(nv+nh);
  return lightWhole(n.slice(0,nv),n.slice(nv,nv+nh),Array.from({length:nh},(_,i)=>cd.slice(i*nv,(i+1)*nv).map(x=>x*scale)));
}
function lightLdt(text){
  const lines=text.split('\n').map(q=>q.trim().replaceAll(',','.')), num=i=>{
    if(!lines[i]||!Number.isFinite(Number(lines[i]))) throw Error('it stops too early, or has text where numbers belong');
    return Number(lines[i]);
  };
  const [same,mc,ng,sets]=[2,3,5,25].map(i=>Math.trunc(num(i)));
  if(!(same>=0&&same<=4&&mc>=1&&mc<=1000&&ng>=2&&ng<=2000&&sets>=1&&sets<=20)) throw Error('it is not a light file');
  const first=26+6*sets+10, planes=[mc,1,Math.floor(mc/2)+1,Math.floor(mc/2)+1,Math.floor(mc/4)+1][same], flux=num(28);
  const list=(from,count)=>Array.from({length:count},(_,i)=>num(from+i)), c=list(first,mc), g=list(first+mc,ng), at=first+mc+ng;
  if(lines.length<at+planes*ng) throw Error('it stops too early');
  const rows=Array.from({length:planes},(_,i)=>list(at+i*ng,ng).map(x=>x*num(23))), part=(from,wide)=>rows.map((_,i)=>from+i*wide/(planes-1));
  if(same===3) rows.reverse();                               // written from C270 through C0 to C90, the mirror image of C270 through C180 to C90
  const h=same===1?[0]:same===3?part(90,180):same===2?part(0,180):same===4?part(0,90):c, times=k=>lightWhole(g,h,rows.map(r=>r.map(x=>x*k)));
  if(num(26)>=0) return times(flux/1000);                    // candela for each 1000 lumens of the lamp in it
  if(flux<=0) return times(1);
  const top=Math.max(...rows.flat()), [down,up]=lightHalves(times(top>0?1000/top:1)), adds=(down+up)*top/1000; // less than no lamps: the lumens are those of the whole
  return times(Math.abs(Math.log(adds/flux))<Math.abs(Math.log(adds/1000))?1:flux/1000);                       // fitting. Some programs write plain candela then
}
function parseLight(text){
  if(text.length>LIGHT_RULES.most) throw Error('it is too large for a light file');
  text=text.replace(/^\ufeff/,'').replace(/\r\n?/g,'\n');
  return /^[ \t]*TILT[ \t]*=/im.test(text)||text.startsWith('IES')?lightIes(text):lightLdt(text);
}
function lightHalves({v,cd}){                                // lumens downwards and upwards
  const out=[0,0], cos=a=>Math.cos(a*Math.PI/180);
  for(let i=1;i<v.length;i++) out[v[i]>90?1:0]+=2*Math.PI*(cos(v[i-1])-cos(v[i]))*cd.reduce((n,r)=>n+(r[i-1]+r[i])/2,0)/cd.length;
  return out;
}
function lightCone({cd}){                                    // how wide it is below the lamp where it is half as strong, for the walking view
  const even=Array.from({length:91},(_,i)=>cd.reduce((n,r)=>n+r[i],0)/cd.length), top=Math.max(...even);
  return Math.min(120,Math.max(8,2*even.findLastIndex(x=>x>=top/2)));
}
// The light files of the plan, and the patterns that come with DraftTour. One that is a file beside the plan was read when Studio opened it.
const lightPatterns=()=>DATA.lightPatterns||{};
const lightFile=name=>{const q=all.light_files&&Object.hasOwn(all.light_files,name)?all.light_files[name]:lightPatterns()[name];return typeof q==='string'?DATA.lightFiles?.[name]:q;};
const lightRound=x=>Math.round(x*10)/10;
function lightFileData(level=plan){                          // what the 3D view and a tour made here draw, as data() in lightfiles.py
  const used=[...new Set([...(level.fittings||[]),...(level.items||[]).filter(o=>o.type==='wall_light')].map(o=>o.light_file).filter(name=>name&&lightFile(name)))].sort();
  return used.length?Object.fromEntries(used.map(name=>{const q=lightFile(name),[down,up]=lightHalves(q);return [name,{...q,down:lightRound(down),up:lightRound(up),cone:lightCone(q)}];})):undefined;
}

// ---------- the fields of a lamp that can have one. now: the lamp
function lightFileField(now){
  const own=Object.keys(all.light_files||{}), ready=Object.keys(lightPatterns()).filter(n=>!own.includes(n)&&(n!=='up and down'||n===now.light_file||['pendant','wall_light'].includes(now.type))), q=now.light_file&&lightFile(now.light_file);
  const list=(names,label)=>names.length?'<optgroup label="'+label+'">'+names.map(n=>'<option'+(n===now.light_file?' selected':'')+' value="'+escapeText(n)+'">'+escapeText(own.includes(n)?n:title(n))+'</option>').join('')+'</optgroup>':'';
  return '<label data-sense="light">Light pattern<select id="lightFile"><option value="">None</option>'+list(ready,'Ready to use')+list(own,'Files of this plan')+'<option value="+">Load a file from the maker…</option></select></label>'+
    '<input type="file" id="lightFilePick" accept=".ies,.ldt" hidden>'+
    (q?(q.h.length>1?'<label>Turned (degrees)<input id="lightTurn" type="number" min="0" max="359" step="1" value="'+(now.light_turn||0)+'"></label>':'')+
      '<small id="lightFileNote">'+q.lumens+' lumens'+(q.h.length>1?', more to one side than to another':'')+'. Pictures and calculated light have its exact pattern, the 3D view a cone like it.</small>':'');
}
// get: the lamp as it is now, put: change it
function wireLightFile(get,put){
  if(!$('lightFile')) return;
  const choose=name=>edit(()=>{const {light_file,light_turn,beam,...rest}=get();put(name?{...rest,light_file:name}:rest);});
  $('lightFile').onchange=()=>{
    const v=$('lightFile').value;
    if(v!=='+') return choose(v);
    $('lightFile').value=get().light_file||'';
    $('lightFilePick').click();
  };
  $('lightFilePick').onchange=async e=>{
    const file=e.target.files[0], here=selected;e.target.value='';
    if(!file) return;
    try{
      const q=parseLight(await file.text());
      if(selected!==here) return;
      edit(()=>{const name=keepLight(file.name.replace(/\.(ies|ldt)$/i,''),q), {light_file,light_turn,beam,...rest}=get();put({...rest,light_file:name});});
      $('hint').textContent=file.name+' · '+q.lumens+' lumens';
    }catch(error){$('hint').textContent='Not loaded · '+file.name+': '+error.message;}
  };
  if($('lightTurn')) $('lightTurn').onchange=()=>{
    const v=$('lightTurn').valueAsNumber, {light_turn,...rest}=get();
    if(!(v>=0&&v<360)){$('lightTurn').value=light_turn||0;$('hint').textContent='Use 0 to 359 degrees.';return;}
    edit(()=>put(v?{...rest,light_turn:v}:rest));
  };
}
// Put a light in the plan and give its name there. The same one is not kept twice.
function keepLight(name,q){
  const names=Object.keys({...all.light_files,...lightPatterns()}), same=[name,...names].find(n=>JSON.stringify(lightFile(n)?.cd)===JSON.stringify(q.cd));
  if(same) return same;
  const stem=name.replace(/[\/\\\n]+/g,' ').trim().slice(0,50)||'Light';
  let fresh=stem;
  for(let i=2;names.includes(fresh);i++) fresh=stem+' '+i;
  all.light_files={...all.light_files,[fresh]:q};
  return fresh;
}
// A lamp seen in a mirror: what its light leans to is on the other side. down: the mirror turns top and bottom around
function mirroredLight(o,down){
  if(!o.light_file||(lightFile(o.light_file)?.h.length??1)<2) return o;
  const {light_turn=0,...rest}=o, across=o.type==='pendant'&&o.along!=='down', turn=(o.type==='wall_light'?360-light_turn:(across?!down:down)?360-light_turn:540-light_turn)%360;
  return turn?{...rest,light_turn:turn}:rest;
}
