// Settings of furniture that DraftTour draws itself, without a model: seats, chairs, heights, a headboard, pillows, what is on a desk. Shown for
// one piece, or for several of the same type, which then change together. What a piece is anyway is not written in the plan (basics.py).
const isBasic=o=>o.key==='items'&&!o.obj.model&&!o.obj.parametric;
const BASIC_CHAIRS={office:'Office chair',dining:'Wooden chair',none:'No chair'};
const BASIC_STUFF={oak:'Oak',oakD:'Dark oak',oakP:'Plain oak',white:'White',char:'Charcoal',black:'Black',stone:'Stone',steel:'Steel',brass:'Brass',fabric:'Fabric',leather:'Leather'};
const wideOf=o=>['left','right'].includes(o.obj.face)?o.h:o.w;
// The settings of a piece: {key, name, kind, value now, usual}, and more for each kind: low and high, or options
function basicSettings(o){
  const {type}=o.obj,obj=o.obj,out=[],{heights,headboard,chairs,seats}=DATA.basics;
  const pick=(key,name,options,usual)=>out.push({key,name,kind:'pick',options,usual,value:obj[key]??usual});
  const tick=(key,name,usual)=>out.push({key,name,kind:'tick',usual,value:obj[key]??usual});
  if(seats[type]) out.push({key:'seats',name:{sofa:'Seats',table:'Chairs on each side',bench:'Desks in a row',bar:'Stools'}[type],kind:'count',low:seats[type][0],high:seats[type][1],value:obj.seats,auto:usualSeats(type,wideOf(o))});
  if(type==='table') tick('ends','A chair at each end',false);
  if(chairs[type]) pick('chairs',type==='desk'?'Chair':'Chairs',chairs[type].map(k=>[k,BASIC_CHAIRS[k]]),'office');
  if(type==='desk'){
    pick('computer','Computer',[['monitor','Monitor'],['laptop','Laptop']],'monitor');
    pick('drawers','Drawers, as you sit',[['','None'],['left','On the left'],['right','On the right']],'');
    if(wideOf(o)>1100) tick('lamp','Desk lamp',true);
  }
  if(type==='bench') tick('plants','Plants',true);
  if(type==='bed'){
    out.push({key:'headboard',name:'Headboard, 0 for none',kind:'mm',low:headboard[0],high:headboard[1],usual:headboard[2],none:true,value:obj.headboard??headboard[2]});
    pick('pillows','Pillows',[['','Automatic'],[0,'None'],[1,'One'],[2,'Two']],'');
  }
  if(type==='plant'&&obj.at.length===2) out.push({key:'size',name:'Width',kind:'mm',low:80,high:2400,usual:1,per:480,value:tenth((obj.size??1)*480)});
  if(heights[type]) out.push({key:'height',name:'Height',kind:'mm',low:heights[type][0],high:heights[type][1],usual:heights[type][2],top:true,value:obj.height??heights[type][2]});
  if(type==='tub') pick('metal','Tap',[['chrome','Chrome'],['black','Black'],['brass','Brass']],'chrome');
  if(type==='box') pick('material','Made of',Object.entries({...BASIC_STUFF,...(obj.material&&!BASIC_STUFF[obj.material]?{[obj.material]:title(obj.material)}:{})}),'oak');
  return out;
}
const sameBasics=list=>list.length&&list.every(o=>isBasic(o)&&o.obj.type===list[0].obj.type)?basicSettings(list[0]):[];
const canTilt=o=>o.key==='items'&&!o.points&&!['plant','wall_light'].includes(o.obj.type);
function basicFields(list){
  const rows=sameBasics(list).map(q=>{
    const id='bs-'+q.key,name=escapeText(q.name);
    if(q.kind==='tick') return `<label class="check"><input type="checkbox" id="${id}"${q.value?' checked':''}> ${name}</label>`;
    if(q.kind==='pick') return `<label>${name}<select id="${id}">${q.options.map(([k,t])=>`<option value="${k}"${k===q.value?' selected':''}>${escapeText(t)}</option>`).join('')}</select></label>`;
    if(q.kind==='count') return `<label>${name}<input type="number" id="${id}" min="${q.low}" max="${q.high}" step="1" placeholder="${q.auto}, automatic" value="${q.value??''}"></label>`;
    return `<label>${name}<input type="number" data-mm id="${id}" min="0" step="any" value="${tenth(q.value)}"></label>`;
  });
  if(list.length===1&&canTilt(list[0])) rows.push(`<label>Angle, in degrees<input type="number" id="bs-angle" min="-360" max="360" step="15" value="${tenth(list[0].obj.angle||0)}"></label>`);
  return rows.length?'<div id="basicSettings">'+(list.length>1?'<small>Settings of all '+list.length+'</small>':'')+rows.join('')+'</div>':'';
}
function wireBasics(list){
  const ids=list.map(o=>o.id),pieces=()=>records().filter(o=>ids.includes(o.id)),refuse=text=>{refresh();$('hint').textContent=text;};
  for(const q of sameBasics(list)) $('bs-'+q.key).onchange=()=>{
    const field=$('bs-'+q.key);
    let value=q.kind==='tick'?field.checked:q.kind==='pick'?(q.options.find(([k])=>String(k)===field.value)||[''])[0]:field.valueAsNumber;
    if(q.kind==='count'){
      if(field.value==='') value='';
      else if(!Number.isInteger(value)||value<q.low||value>q.high) return refuse(q.name+': a whole number from '+q.low+' to '+q.high+', or empty for automatic.');
    }
    if(q.kind==='mm'&&!(q.none&&value===0)){
      const high=q.top?Math.min(q.high,...pieces().map(o=>ceilingOver([o.x+o.w/2,o.y+o.h/2])-(o.obj.above_floor||0))):q.high;
      if(!Number.isFinite(value)||value<q.low||value>high) return refuse(q.name.split(',')[0]+' must be from '+lengthText(q.low)+' to '+lengthText(high)+'.');
      if(q.per) value/=q.per;
    }
    edit(()=>{for(const o of pieces()){const a=plan.items[o.i];if(value===(q.usual??'')||value==='') delete a[q.key];else a[q.key]=value;}});
    $('hint').textContent=(list.length>1?countOf(list.length):title(list[0].obj.type))+' updated';
  };
  if(list.length===1&&canTilt(list[0])) $('bs-angle').onchange=()=>setAngle($('bs-angle').valueAsNumber);
}
// Turn a piece around its middle, in degrees clockwise. Its place on the plan and the way it faces stay.
function setAngle(value){
  const o=current();
  if(!o||!canTilt(o)) return;
  if(!Number.isFinite(value)||Math.abs(value)>360){refresh();$('hint').textContent='Enter an angle between −360° and 360°.';return;}
  const angle=tenth(((value+180)%360+360)%360-180);
  edit(()=>{const a=plan.items[o.i];if(angle) a.angle=angle;else delete a.angle;});
  $('hint').textContent=o.name+' at '+angle+'°';
}
