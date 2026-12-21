// Keep the ordinary model/above row format. Numeric spacers centre smaller
// fittings (especially mirrors) without introducing a second layout model.
const cabinetBases={base_unit:'Double doors',drawer_unit:'Drawers',sink_unit:'Sink',tall_unit:'Tall cupboard',
  washing_machine:'Washer',oven_unit:'Oven & hob',dishwasher:'Dishwasher',tall_oven:'Tall oven',fridge:'Fridge'};
const cabinetTops={'':'None',wall_unit:'Wall cabinet',arched_mirror:'Mirror',cooker_hood:'Hood'};
const cabinetSizes=name=>library[name].size.map(Math.round);
const cabinetTall=name=>cabinetSizes(name)[1]>1500;
function cabinetAbove(bays){
  const row=[];
  function gap(n){
    if(n<=0)return;
    if(typeof row.at(-1)==='number')row[row.length-1]+=n;
    else row.push(n);
  }
  for(const [base,top] of bays){
    const wide=cabinetSizes(base)[0];
    if(!top){gap(wide);continue;}
    const margin=(wide-cabinetSizes(top)[0])/2;
    gap(margin);row.push(top);gap(margin);
  }
  if(typeof row.at(-1)==='number')row.pop();
  return row;
}
// Only offer editing for rows we can reconstruct without moving any upper unit.
function cabinetBays(obj){
  if(!['cabinet','kitchen'].includes(obj.type)||!Array.isArray(obj.model)||
    !obj.model.every(n=>Object.hasOwn(cabinetBases,n))||obj.model.length>12)return null;
  const bays=obj.model.map(n=>[n,'']);
  let x=0;
  for(const top of obj.above||[]){
    if(typeof top==='number'){x+=top;continue;}
    if(!Object.hasOwn(cabinetTops,top))return null;
    const width=cabinetSizes(top)[0];
    let start=0;
    const bay=bays.find(([base])=>(start+=cabinetSizes(base)[0])>x);
    if(!bay||bay[1]||cabinetTall(bay[0])||Math.abs(start-(cabinetSizes(bay[0])+width)/2-x)>1)return null;
    bay[1]=top;x+=width;
  }
  return bays;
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
  const dialog=$('cabDialog'), list=$('cabRows'), width=$('cabWidth'),depth=$('cabDepth');
  dialog.onkeydown=e=>e.stopPropagation();
  let bays,target;
  const natural=()=>bays.reduce((sum,[base])=>sum+cabinetSizes(base)[0],0);
  function preview(){
    const total=natural(), wide=Number(width.value),deep=Number(depth.value);
    const high=Math.max(...bays.flatMap(([base,top])=>[cabinetSizes(base)[1],top?1500+cabinetSizes(top)[1]:0]));
    const error=!(wide>=total*.75&&wide<=total*1.25)?'Enter a width from '+Math.ceil(total*.75)+' to '+Math.floor(total*1.25)+' mm.':
      !(deep>=350&&deep<=900)?'Enter a depth from 350 to 900 mm.':
      high+(target?.obj.above_floor||0)>M.ceil?'This run is taller than the ceiling.':'';
    $('cabError').textContent=error;
    $('cabApply').disabled=!!error;
    $('cabSize').textContent='Standard width '+total+' mm · Height '+high+' mm';
    let x=0,art='';
    const panel=(left,bottom,w,h,color)=>'<rect x="'+left+'" y="'+(2300-bottom-h)+'" width="'+w+'" height="'+h+'" fill="'+color+'" rx="10"/>';
    for(const [base,top] of bays){
      const [w,h]=cabinetSizes(base),tall=cabinetTall(base);
      art+=panel(x,0,w,tall?h:900,'#335966');
      if(tall)art+=panel(x+60,900,20,300,'#fcf4de');
      else{
        art+=panel(x,865,w,35,'#f3e5cc');
        const n=base==='drawer_unit'?3:1;
        for(let j=0;j<n;j++)art+=panel(x+14,95+j*760/n,w-28,760/n-16,'#739891');
        if(['sink_unit','base_unit'].includes(base))art+=panel(x+w/2-6,95,12,750,'#335966');
        if(base==='sink_unit')art+=panel(x+w/2-12,900,24,295,'#335966')+panel(x+w/2,1170,120,25,'#335966');
        if(['oven_unit','washing_machine','dishwasher'].includes(base))art+=panel(x+60,180,w-120,510,'#193946');
      }
      if(top){
        const [tw,th]=cabinetSizes(top);
        art+=panel(x+(w-tw)/2,1500,tw,th,top==='arched_mirror'?'#c6e4ea':top==='wall_unit'?'#dfbf93':'#8b9da5');
      }
      x+=w;
    }
    const shown=error?total:wide;
    $('cabView').innerHTML='<svg aria-hidden="true" viewBox="-50 0 '+(shown+100)+' 2350" stroke="#fff" stroke-width="8"><g transform="scale('+(shown/total)+' 1)">'+art+'</g></svg>';
    return !error;
  }
  function rows(){
    const options=(names,value)=>Object.entries(names).map(([n,label])=>'<option value="'+n+'"'+(n===value?' selected':'')+'>'+label+'</option>').join('');
    const bath=$('cabKind').value==='cabinet';
    const choices=(all,key)=>Object.fromEntries(Object.entries(all).filter(([name])=>!bath||name===key||
      !['oven_unit','dishwasher','tall_oven','fridge','cooker_hood'].includes(name)));
    list.innerHTML=bays.map(([base,top],i)=>'<div><select aria-label="Base '+(i+1)+'" data-base="'+i+'">'+options(choices(cabinetBases,base),base)+'</select>'+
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
      const bay=bays[d.base];bay[0]=value;
      if(cabinetTall(value))bay[1]='';
    }else if(d.top!==undefined)bays[d.top][1]=value;
  });
  list.onclick=({target:{dataset:d}})=>{
    if(d.remove!==undefined&&bays.length>1)change(()=>bays.splice(+d.remove,1));
    if(+d.left>0)change(()=>bays.splice(+d.left-1,0,...bays.splice(+d.left,1)));
  };
  $('cabMore').onclick=()=>{if(bays.length<12)change(()=>bays.push(['base_unit','']));};
  function preset(){
    const kitchen=$('cabKind').value==='kitchen';
    bays=kitchen?[['drawer_unit','wall_unit'],['sink_unit',''],['oven_unit','cooker_hood'],['base_unit','wall_unit']]:
      [['sink_unit','arched_mirror'],['drawer_unit','']];
    width.value=natural();depth.value=kitchen?600:500;
    rows();
  }
  $('cabKind').onchange=preset;
  $('cabFit').onclick=()=>{width.value=natural();preview();};
  width.oninput=depth.oninput=preview;
  $('cabCancel').onclick=()=>dialog.close();
  $('cabForm').onsubmit=e=>{
    e.preventDefault();
    if(!preview())return;
    const side=['left','right'].includes(target?.obj.face);
    const [w,h]=side?[+depth.value,+width.value]:[+width.value,+depth.value];
    const {x,y,occupied}=target||cabinetPosition(w,h);
    const obj={...target?.obj,type:$('cabKind').value,model:bays.map(b=>b[0]),at:[x,y,x+w,y+h]};
    const above=cabinetAbove(bays);
    if(above.length)obj.above=above;else delete obj.above;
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
      bays=cabinetBays(o.obj);
      const side=['left','right'].includes(o.obj.face);
      width.value=side?o.h:o.w;depth.value=side?o.w:o.h;
      rows();
    }else preset();
    dialog.showModal();
  }
  $('cabNew').onclick=()=>open(null);
  return open;
}
