// A run is stored in the ordinary model/above rows. A unit of the library size is just its name. A unit with a width,
// a height or a number of fronts of its own is {unit, width, ...} (cabinets.py). Numeric spacers centre smaller fittings
// (especially mirrors). Here a bay is {base, w, n, top}: w its width, n its fronts (0: chosen by width), and one line, high, is
// the top of all wall and tall cabinets. topN: the doors of a wall cabinet, which only the YAML can set. They are kept.
const cabinetBases={base_unit:'Doors',drawer_unit:'Drawers',sink_unit:'Sink',tall_unit:'Tall cupboard',
  washing_machine:'Washer',oven_unit:'Oven & hob',dishwasher:'Dishwasher',tall_oven:'Tall oven',fridge:'Fridge',tower:'Fridge + cupboards'};
const cabinetTops={'':'None',wall_unit:'Wall cabinet',arched_mirror:'Mirror',cooker_hood:'Hood'};
const cabinetHigh=2220, cabinetWall=1500;
const cabinetModel=base=>base==='tower'?'fridge':base;
const cabinetSizes=name=>library[cabinetModel(name)].size.map(Math.round);
const cabinetTall=name=>cabinetSizes(name)[1]>1500;
// [name, width, how it is made] of one entry in a row, as cabinets.py reads it.
function cabinetUnit(u){
  if(typeof u==='number')return [null,u];
  if(typeof u==='string')return [u,Math.round(library[u].size[0])];
  const made={},n=u[DATA.cabinetRules.split[u.unit]];
  if(n)made.fronts=n;
  if(u.height)made.height=u.height;
  return [u.unit,u.width||Math.round(library[u.unit].size[0]),made];
}
const cabinetWidths=name=>{
  const {limits,split}=DATA.cabinetRules;
  return name==='tower'||!split[name]?limits.stretch.map(k=>Math.round(cabinetSizes(name)[0]*k)):limits.width;
};
const cabinetTopWidth=({top,w})=>{
  if(top==='arched_mirror')return cabinetSizes(top)[0];
  const [low,high]=cabinetWidths(top);
  return Math.min(high,Math.max(low,w));
};
function cabinetEntry(name,w,{n,height}={}){
  const u={unit:cabinetModel(name)};
  if(w!==cabinetSizes(name)[0])u.width=w;
  if(n)u[DATA.cabinetRules.split[name]]=n;
  if(height)u.height=height;
  return Object.keys(u).length>1?u:u.unit;
}
function cabinetBase({base,w,n},high=cabinetHigh){
  const height=base==='tower'?high:['tall_unit','tall_oven'].includes(base)&&high!==cabinetHigh?high:0;
  return cabinetEntry(base,w,{n,height});
}
function cabinetAbove(bays,high=cabinetHigh){
  const row=[];
  function gap(n){
    if(n<=0)return;
    if(typeof row.at(-1)==='number')row[row.length-1]+=n;
    else row.push(n);
  }
  for(const bay of bays){
    if(!bay.top){gap(bay.w);continue;}
    const wide=cabinetTopWidth(bay),margin=(bay.w-wide)/2;
    gap(margin);
    row.push(cabinetEntry(bay.top,wide,{n:bay.topN,height:bay.top==='wall_unit'&&high!==cabinetHigh?high-cabinetWall:0}));
    gap(margin);
  }
  if(typeof row.at(-1)==='number')row.pop();
  return row;
}
// Only offer editing for rows that this designer writes the same way again, so nothing moves or gets lost.
function cabinetRun(obj){
  if(!['cabinet','kitchen'].includes(obj.type)||!Array.isArray(obj.model)||obj.model.length>12)return null;
  const name=u=>u.unit||u;
  if(!obj.model.every(u=>typeof u!=='number'&&name(u)!=='tower'&&Object.hasOwn(cabinetBases,name(u))))return null;
  const heights=new Set();
  const bays=obj.model.map(cabinetUnit).map(([base,w,made])=>{
    if(made?.height)heights.add(made.height);
    else if(['tall_unit','tall_oven'].includes(base))heights.add(cabinetHigh);
    return {base:base==='fridge'&&made?.height?'tower':base,w,n:made?.fronts||0,top:''};
  });
  let x=0;
  for(const u of obj.above||[]){
    const [top,width,made]=cabinetUnit(typeof u==='number'||Object.hasOwn(library,name(u))?u:0);
    if(!top){x+=width;continue;}
    if(!Object.hasOwn(cabinetTops,top))return null;
    if(top==='wall_unit')heights.add(cabinetWall+(made?.height||cabinetHigh-cabinetWall));
    let start=0;
    const bay=bays.find(({w})=>(start+=w)>x);
    if(!bay||bay.top||cabinetTall(bay.base)||Math.abs(start-(bay.w+width)/2-x)>1)return null;
    bay.top=top;bay.topN=made?.fronts;
    if(Math.abs(cabinetTopWidth(bay)-width)>1)return null;
    x+=width;
  }
  return heights.size>1?null:{bays,high:[...heights][0]||cabinetHigh};
}
function cabinetPlan(units,w,l){
  let x=-w/2, path='';
  for(const [name,wide] of units){
    const centre=x+wide/2;
    if(x>-w/2)path+='M'+x+' '+(-l/2)+'v'+l;
    if(name==='sink_unit')path+='M'+(centre-wide*.38)+' '+(-l*.3)+'h'+wide*.76+'v'+l*.6+'h'+(-wide*.76)+'Z';
    if(name==='oven_unit')for(const a of [-1,1])for(const b of [-1,1]){
      const r=Math.min(l,wide)*.11;
      path+='M'+(centre+a*wide*.21-r)+' '+(b*l*.2)+'a'+r+' '+r+' 0 1 0 '+(2*r)+' 0a'+r+' '+r+' 0 1 0 '+(-2*r)+' 0';
    }
    if(['tall_unit','tall_oven','fridge'].includes(name))path+='M'+x+' '+(-l/2)+'l'+wide+' '+l+'m0 '+(-l)+'l'+(-wide)+' '+l;
    x+=wide;
  }
  return path;
}
// Search around the view centre, using the same obstacles as furniture placement.
function cabinetPosition(w,h){
  const blocks=walkObstacles(true);
  const left=Math.round(cx-w/2),top=Math.round(cy-h/2);
  const step=Math.max(100,Math.round(span/100));
  for(let r=0;r<=12;r++)for(let i=-r;i<=r;i++)for(let j=-r;j<=r;j++){
    if(Math.max(Math.abs(i),Math.abs(j))!==r)continue;
    const x=left+i*step,y=top+j*step,box=[x,y,x+w,y+h],centre=[x+w/2,y+h/2];
    if(!insideRing(M.outline,centre)||crossesFootprint(M.outline,box))continue;
    if(!blocks.some(q=>Array.isArray(q[0])?insideRing(q,centre)||crossesFootprint(q,box):overlaps(box,q)))return {x,y};
  }
  return {x:left,y:top,occupied:true};
}
function setupCabinetry(){
  const dialog=$('cabDialog'), list=$('cabRows'), width=$('cabWidth'),depth=$('cabDepth'),top=$('cabTop');
  const {limits,split,colours}=DATA.cabinetRules;
  dialog.onkeydown=e=>e.stopPropagation();
  let bays,target,paint={};
  const plain=key=>all.palette?.[key==='worktop'?'stone':'char']||(key==='worktop'?'#d3cabd':'#3b3a38');
  const colour=key=>paint[key]||plain(key);
  $('cabColours').innerHTML=colours.map(k=>'<label>'+({base:'Base fronts',wall:'Wall fronts',tall:'Tall fronts',worktop:'Worktop'})[k]+'<input type="color" id="cab-'+k+'"></label>').join('');
  const natural=()=>bays.reduce((sum,b)=>sum+b.w,0);
  function problem(total,wide,deep,high){
    for(const [i,{base,w,n}] of bays.entries()){
      const [low,most]=cabinetWidths(base),at='Unit '+(i+1)+': ';
      if(!(w>=low&&w<=most))return at+'enter a width from '+low+' to '+most+' mm.';
      const kind=split[base],range=limits[kind];
      if(n&&!(Number.isInteger(n)&&n>=range[0]&&n<=range[1]))return at+'enter '+range[0]+' to '+range[1]+' '+kind+', or leave it empty.';
      if(kind==='doors'&&n*100>w)return at+n+' doors need a width of '+n*100+' mm or more.';
    }
    if(!(wide>=total*.75&&wide<=total*1.25))return 'Enter a width from '+Math.ceil(total*.75)+' to '+Math.floor(total*1.25)+' mm.';
    if(!(deep>=350&&deep<=900))return 'Enter a depth from 350 to 900 mm.';
    const low=bays.some(b=>b.base==='tall_oven')?cabinetHigh:limits.tall[0];
    const lines=bays.some(b=>b.top==='wall_unit'||['tall_unit','tall_oven','tower'].includes(b.base));
    const most=Math.min(limits.tall[1],...(bays.some(b=>b.top==='wall_unit')?[cabinetWall+limits.wall[1]]:[]));
    if(lines&&!(high>=low&&high<=most))return 'Enter a top from '+low+' to '+most+' mm.';
    const reach=Math.max(...bays.flatMap(b=>[['tall_unit','tall_oven','tower'].includes(b.base)?high:cabinetSizes(b.base)[1],
      b.top==='wall_unit'?high:b.top?cabinetWall+cabinetSizes(b.top)[1]:0]));
    return reach+(target?.obj.above_floor||0)>M.ceil?'This run is taller than the ceiling.':'';
  }
  function preview(){
    const total=natural(), wide=Number(width.value),deep=Number(depth.value),high=Number(top.value);
    const error=problem(total,wide,deep,high);
    $('cabError').textContent=error;
    $('cabApply').disabled=!!error;
    $('cabSize').textContent='Units together '+total+' mm';
    for(const k of colours)$('cab-'+k).value=colour(k);
    if(!(total>0&&total<20000&&high<5000))return false;
    const roof=Math.max(2350,high+60);
    let x=0,art='';
    const panel=(left,bottom,w,h,color)=>'<rect x="'+left+'" y="'+(roof-bottom-h)+'" width="'+Math.max(0,w)+'" height="'+Math.max(0,h)+'" fill="'+escapeText(color)+'" rx="10"/>';
    const across=(w,n,low,h,color)=>{for(let j=0;j<n;j++)art+=panel(x+j*w/n+7,low,w/n-14,h,color);};
    for(const bay of bays){
      const {base,w}=bay,tall=cabinetTall(base),n=bay.n||(w>500?2:1);
      if(tall){
        const own=base==='tall_unit'?high:cabinetSizes(base)[1],color=colour('tall');
        art+=panel(x,0,w,base==='fridge'?own:high,color);
        if(base==='tall_unit'){across(w,n,105,1120,color);across(w,n,1235,high-1240,color);}
        else if(base==='tall_oven'){
          for(const y of [700,1300])art+=panel(x+10,y,w-20,y===700?590:380,'#193946');
          if(high>own)across(w,n,own,high-own-5,color);
        }else{
          art+=panel(x+8,30,w-16,660,'#aab4b8')+panel(x+8,700,w-16,own-710,'#aab4b8');
          if(base==='tower')across(w,w>500?2:1,own,high-own-5,color);
        }
      }else{
        const color=colour('base'),rows=base==='drawer_unit'?bay.n||3:1;
        art+=panel(x,0,w,870,color);
        for(let j=0;j<rows;j++)across(w,['base_unit','sink_unit'].includes(base)?n:1,105+j*760/rows,760/rows-8,color);
        if(['oven_unit','washing_machine','dishwasher'].includes(base))art+=panel(x+60,180,w-120,510,'#193946');
        art+=panel(x,865,w,35,colour('worktop'));
        if(base==='sink_unit')art+=panel(x+w/2-12,900,24,295,'#335966')+panel(x+w/2,1170,120,25,'#335966');
      }
      if(bay.top){
        const tw=cabinetTopWidth(bay),left=x+(w-tw)/2;
        if(bay.top==='wall_unit'){art+=panel(left,cabinetWall,tw,high-cabinetWall,colour('wall'));across(tw,bay.topN||(tw>500?2:1),cabinetWall+5,high-cabinetWall-10,colour('wall'));}
        else art+=panel(left,cabinetWall,tw,cabinetSizes(bay.top)[1],bay.top==='arched_mirror'?'#c6e4ea':'#8b9da5');
      }
      x+=w;
    }
    const shown=error?total:wide;
    $('cabView').innerHTML='<svg aria-hidden="true" viewBox="-50 0 '+(shown+100)+' '+roof+'" stroke="#fff" stroke-width="8"><g transform="scale('+(shown/total)+' 1)">'+art+'</g></svg>';
    return !error;
  }
  function rows(){
    const options=(names,value)=>Object.entries(names).map(([n,label])=>'<option value="'+n+'"'+(n===value?' selected':'')+'>'+label+'</option>').join('');
    const bath=$('cabKind').value==='cabinet';
    const choices=(names,key)=>Object.fromEntries(Object.entries(names).filter(([name])=>!bath||name===key||
      !['oven_unit','dishwasher','tall_oven','fridge','tower','cooker_hood'].includes(name)));
    list.innerHTML=bays.map(({base,top,w,n},i)=>'<div><select aria-label="Base '+(i+1)+'" data-base="'+i+'">'+options(choices(cabinetBases,base),base)+'</select>'+
      '<input type="number" step="any" required aria-label="Width of unit '+(i+1)+' in mm" data-wide="'+i+'" value="'+w+'">'+
      '<input type="number" step="1" min="1" placeholder="Auto" aria-label="Doors or drawers of unit '+(i+1)+'" data-fronts="'+i+'" value="'+(n||'')+'"'+(split[base]?'':' disabled')+'>'+
      '<select aria-label="Above '+(i+1)+'" data-top="'+i+'"'+(cabinetTall(base)?' disabled':'')+'>'+options(choices(cabinetTops,top),top)+'</select>'+
      '<button type="button" data-left="'+i+'" aria-label="Move unit '+(i+1)+' left"'+(!i?' disabled':'')+'>←</button>'+
      '<button type="button" data-remove="'+i+'" aria-label="Remove unit '+(i+1)+'"'+(bays.length===1?' disabled':'')+'>×</button></div>').join('');
    $('cabMore').disabled=bays.length>=12;
    preview();
  }
  function change(fn){
    const before=natural();
    fn();
    if(before!==natural())width.value=natural();
    rows();
  }
  list.onchange=({target:{dataset:d,value}})=>change(()=>{
    if(d.base!==undefined){
      const bay=bays[d.base];bay.base=value;bay.w=cabinetSizes(value)[0];bay.n=bay.topN=0;
      if(cabinetTall(value))bay.top='';
    }else if(d.top!==undefined){bays[d.top].top=value;bays[d.top].topN=0;}
    else if(d.wide!==undefined){bays[d.wide].w=Number(value);bays[d.wide].topN=0;}
    else if(d.fronts!==undefined)bays[d.fronts].n=Number(value);
  });
  list.onclick=({target:{dataset:d}})=>{
    if(d.remove!==undefined&&bays.length>1)change(()=>bays.splice(+d.remove,1));
    if(+d.left>0)change(()=>bays.splice(+d.left-1,0,...bays.splice(+d.left,1)));
  };
  const bay=(base,top='')=>({base,top,w:cabinetSizes(base)[0],n:0});
  $('cabMore').onclick=()=>{if(bays.length<12)change(()=>bays.push(bay('base_unit')));};
  function preset(){
    const kitchen=$('cabKind').value==='kitchen';
    bays=kitchen?[bay('drawer_unit','wall_unit'),bay('sink_unit'),bay('oven_unit','cooker_hood'),bay('base_unit','wall_unit')]:
      [bay('sink_unit','arched_mirror'),bay('drawer_unit')];
    paint={};top.value=cabinetHigh;
    width.value=natural();depth.value=kitchen?600:500;
    rows();
  }
  $('cabKind').onchange=preset;
  $('cabFit').onclick=()=>change(()=>{for(const b of bays){b.w=cabinetSizes(b.base)[0];b.topN=0;}width.value=natural();});
  $('cabCeil').onclick=()=>{top.value=Math.min(M.ceil-(target?.obj.above_floor||0),limits.tall[1],cabinetWall+limits.wall[1]);preview();};
  for(const k of colours)$('cab-'+k).oninput=()=>{const v=$('cab-'+k).value;if(v===plain(k))delete paint[k];else paint[k]=v;preview();};
  width.oninput=depth.oninput=top.oninput=preview;
  $('cabCancel').onclick=()=>dialog.close();
  $('cabForm').onsubmit=e=>{
    e.preventDefault();
    if(!preview())return;
    const side=['left','right'].includes(target?.obj.face),high=+top.value;
    const [w,h]=side?[+depth.value,+width.value]:[+width.value,+depth.value];
    const {x,y,occupied}=target||cabinetPosition(w,h);
    const obj={...target?.obj,type:$('cabKind').value,model:bays.map(b=>cabinetBase(b,high)),at:[x,y,x+w,y+h]};
    const above=cabinetAbove(bays,high);
    if(above.length)obj.above=above;else delete obj.above;
    if(Object.keys(paint).length)obj.fronts={...paint};else delete obj.fronts;
    dialog.close();
    if(layer!=='objects')chooseLayer('objects');
    edit(()=>{
      const items=plan.items??=[],index=target?target.i:items.length;
      items[index]=obj;selected='items-'+index;
    });
    $('hint').textContent=occupied?'No clear spot nearby · Drag the run to clear space before exporting':'Cabinetry saved · Drag into place or rotate to face the room';
  };
  function open(o){
    target=o;
    $('cabKind').value=o?o.obj.type:'kitchen';
    $('cabApply').textContent=o?'Apply changes':'Add to plan';
    if(o){
      const run=cabinetRun(o.obj);
      bays=run.bays;top.value=run.high;paint={...o.obj.fronts};
      const side=['left','right'].includes(o.obj.face);
      width.value=side?o.h:o.w;depth.value=side?o.w:o.h;
      rows();
    }else preset();
    dialog.showModal();
  }
  $('cabNew').onclick=()=>open(null);
  return open;
}
