'use strict';
const $=id=>document.getElementById(id);
const data=JSON.parse($('payload').textContent);
const {floors,rooms,version}=data;
const empty={version,comments:[],sign:null};
const saved=JSON.parse($('feedback').textContent);
const feedback=saved?.version===version?saved:empty;
// Keep the original markup for portable replies. Never serialize a running
// iframe, form values or generated DOM into the next client's document.
const original='<!doctype html>'+document.documentElement.outerHTML;
const slot=$('feedback').outerHTML;
const tr=SPEECH.say,called=SPEECH.name;
SPEECH.start($('language'));
const element=(tag,text)=>{
  const e=document.createElement(tag);
  e.textContent=text;
  return e;
};
const line=(name,value)=>{
  const row=element('div','');
  row.className='line';
  row.append(element('span',name),element('span',value));
  return row;
};
const area=n=>SPEECH.apart(n.toFixed(2)+' m² · '+Math.round(n*10.7639)+' ft²');
const title=r=>[r.floor,r.room].filter(Boolean).map(called).join(' / ');
const gross=floors.reduce((n,f)=>n+f.gross,0);
document.title=$('project').textContent=data.name;
SPEECH.label($('summary'),'textContent','Floors: {floors} · Rooms: {rooms} · Outline: {area}',{floors:floors.length,rooms:rooms.length,area:area(gross)});
SPEECH.label($('totals'),'textContent','Room total {rooms} / Outline {area}',{rooms:area(rooms.reduce((n,r)=>n+r.area,0)),area:area(gross)});
function zoom(on){
  $('sheet').classList.toggle('zoom',on);
  SPEECH.label($('zoom'),'textContent',on?'Fit sheet':'Zoom in');
  $('sheet').scrollTo(0,0);
}
$('zoom').onclick=()=>zoom(!$('sheet').classList.contains('zoom'));
$('level').onchange=()=>{
  const i=Number($('level').value),f=floors[i];
  $('drawing').src=f.image;
  $('drawing').alt=tr('{floor} measured plan',{floor:called(f.title)});
  $('pdf').href=f.pdf;
  $('pdf').download='floor-'+(i+1)+'-A3.pdf';
  zoom(false);
};
const {firm,logo,disclaimer}=data.brand;
$('firm').textContent=firm;
$('logo').hidden=!logo;
if(logo)$('logo').src=logo;
$('brand').hidden=!firm&&!logo;
$('disclaimer').textContent=disclaimer;
$('disclaimer').hidden=!disclaimer;
function fill(){                                              // everything with words in it, again when the language changes
  if(data.pricing){
    const c=estimateCosts(data.pricing,floors.flatMap(f=>f.items.flatMap(item=>item.parts.map(([key,qty])=>({...item,key,qty,level:f.title})))));
    const card=$('estimate');
    card.hidden=false;
    card.replaceChildren();
    card.append(element('h3',tr(c.missing?'Partial project estimate':'Project estimate')),
      element('strong',SPEECH.apart(c.currency+' '+costText(c.total))));
    if(c.missing)card.append(element('p',tr('Unpriced placements left out of the estimate: {number}.',{number:c.missing})));
    for(const [label,value] of c.lines)card.append(line(tr(label),SPEECH.apart(costText(value))));
  }
  let count=0;
  for(const id of ['inventory','schedule'])$(id).replaceChildren();
  const chosen=['level','subject','scene'].map(id=>$(id).value);
  for(const id of ['level','scene'])$(id).replaceChildren();
  $('subject').replaceChildren($('subject').firstElementChild);
  floors.forEach((f,i)=>{
    $('level').add(new Option(called(f.title),i));
    const groups=new Map();
    for(const item of f.items){
      count++;
      if(!groups.has(item.room)) groups.set(item.room,new Map());
      const items=groups.get(item.room);
      const key=JSON.stringify(item);
      items.set(key,(items.get(key)||0)+1);
    }
    for(const [room,items] of groups){
      const card=element('article','');
      card.className='surface';
      card.append(element('h3',called(f.title)+' / '+(called(room)||tr('Other spaces'))));
      for(const [key,n] of items){
        const item=JSON.parse(key);
        const row=line(n+' × '+called(item.name),SPEECH.apart(item.width+' × '+item.depth));
        if(data.pricing){
          const known=item.parts.filter(([key])=>data.pricing.prices[key]!=null),missing=item.parts.length-known.length;
          const each=known.reduce((sum,[key,qty])=>sum+Math.round(Math.round(data.pricing.prices[key]*100)*qty),0);
          row.firstChild.append(element('small',!known.length?tr('Unpriced'):
            tr('{each} each · {all} total',{each:(data.pricing.currency||'USD')+' '+costText(each),all:costText(n*each)})+(missing?' · '+tr('{number} of its {all} parts unpriced',{number:missing,all:item.parts.length}):'')));
        }
        if(item.suggested) row.firstChild.append(element('small',tr('Suggested')));
        card.append(row);
      }
      $('inventory').append(card);
    }
  });
  $('quantities').textContent=tr('Furniture and accessory placements: {number} · Width × depth in mm. Grouped units count as one placement.',{number:count});
  rooms.forEach((r,i)=>{
    $('subject').add(new Option(title(r),String(i)));
    $('scene').add(new Option(title(r),String(i)));
    const card=element('article','');
    card.className='surface';
    const button=element('button',tr('View room'));
    button.onclick=()=>{$('scene').value=i;show('photos');};
    card.append(element('h3',title(r)),element('strong',area(r.area)),element('small',SPEECH.apart(r.size+' mm')),
      line(tr('Ceiling'),SPEECH.apart(r.height+' mm')),line(tr('Floor finish'),called(r.finish)),button);
    $('schedule').append(card);
  });
  ['level','subject','scene'].forEach((id,i)=>{if(chosen[i])$(id).value=chosen[i];});
}
fill();
$('level').onchange();

// One lazy, same-origin copy of the standalone tour serves both views.
const frame=document.querySelector('iframe');
let loaded,active='plans',request=0;
function loadTour(){
  if(!loaded){
    loaded=new Promise((resolve,reject)=>{
      frame.onload=async ()=>{
        const w=frame.contentWindow;
        // The frame can finish loading before the graphics device is ready.
        try{
          await w.tourReady;
          if(w.__view&&w.__kit){w.__kit.speak(SPEECH.now(),false);return resolve(w);}
        }catch{ /* keep the plan and review available */ }
        reject(Error(tr('3D is unavailable in this browser. The plans and review still work offline.')));
      };
      frame.srcdoc=data.tour;
      data.tour=null;
    });
  }
  return loaded;
}
async function view(live,index){
  const id=++request;
  const room=rooms[index];
  const embedded=room&&Object.hasOwn(data.images,index);
  if(!live){
    $('photo').hidden=true;
    $('caption').textContent=tr('Preparing room view…');
  }
  try{
    if(live||!embedded){
      $('live').classList.toggle('offscreen',!live);
      $('live').hidden=false;
      const w=await loadTour();
      if(id!==request)return;
      if(live){
        if(room) w.__kit.enter(index);
        frame.focus();
        return;
      }
      const url=await w.__view.roomPhoto(index);
      if(id!==request)return;
      $('photo').src=url;
    }else $('photo').src=data.images[index];
    $('photo').alt=title(room);
    $('photo').hidden=false;
    $('caption').textContent=title(room)+' · '+tr(embedded?'Embedded image':'View from the 3D model');
  }catch(error){
    if(id===request&&!live) $('caption').textContent=error.message;
  }finally{
    if(!live&&id===request) $('live').hidden=true;
  }
}
$('scene').onchange=()=>view(false,Number($('scene').value));
$('visit').onclick=()=>view(true,Number($('scene').value));
$('back').onclick=()=>{
  request++;
  $('live').hidden=true;
  document.querySelector('[data-page="'+active+'"]').focus();
};
function show(page){
  request++;
  $('live').hidden=true;
  if(page==='live'){view(true);return;}
  active=page;
  for(const panel of document.querySelectorAll('main section'))panel.hidden=panel.id!==page;
  for(const button of document.querySelectorAll('nav button'))button.setAttribute('aria-pressed',button.dataset.page===page);
  window.scrollTo(0,0);
  if(page==='photos')$('scene').onchange();
}
for(const button of document.querySelectorAll('nav button'))button.onclick=()=>show(button.dataset.page);
show(saved?'review':'plans');

let dirty=false;
function drawReview(){
  const {comments,sign}=feedback;
  $('comments').replaceChildren();
  for(const c of comments){
    const li=element('li','');
    li.append(element('strong',rooms[c.room]?title(rooms[c.room]):tr('Whole project')),element('p',c.text));
    if(!sign){
      const remove=element('button',tr('Remove'));
      remove.onclick=()=>{comments.splice(comments.indexOf(c),1);changed();};
      li.append(remove);
    }
    $('comments').append(li);
  }
  $('status').textContent=sign?tr(sign.decision==='approved'?'Approved by {name} · {date}':'Changes requested by {name} · {date}',{name:sign.name,date:sign.date}):tr('Awaiting review');
  $('composer').hidden=$('changes').hidden=$('approve').hidden=$('name').disabled=!!sign;
  $('reopen').hidden=!sign;
  if(sign)$('name').value=sign.name;
}
function changed(){dirty=true;$('error').textContent='';drawReview();}
function problem(message,field){$('error').textContent=tr(message);$(field).focus();}
$('add').onclick=()=>{
  const text=$('message').value.trim();
  if(!text)return problem('Write a comment first.','message');
  const selection=$('subject').value;
  feedback.comments.push({room:selection===''?null:Number(selection),text});
  $('message').value='';
  changed();
};
function decide(decision){
  if($('message').value.trim())return problem('Add or clear the unfinished comment first.','message');
  const name=$('name').value.trim();
  if(!name)return problem('Enter your name to sign off.','name');
  if(decision==='changes'&&!feedback.comments.length)return problem('Add a comment describing the change.','message');
  feedback.sign={name,decision,date:new Date().toLocaleDateString(SPEECH.now()==='en'?undefined:[SPEECH.now()+'-u-nu-latn','en'],{dateStyle:'long'})};
  changed();
}
$('approve').onclick=()=>decide('approved');
$('changes').onclick=()=>decide('changes');
$('reopen').onclick=()=>{feedback.sign=null;changed();};
$('download').onclick=()=>{
  if($('message').value.trim())return problem('Add or clear the unfinished comment before downloading.','message');
  const content=JSON.stringify(feedback).replaceAll('<','\\u003c');
  const replacement=slot.replace($('feedback').textContent,()=>content);
  const html=original.replace(slot,()=>replacement);
  const link=element('a','');
  const url=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));
  link.href=url;
  link.download='client-review-'+version+'.html';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
  dirty=false;
  $('error').textContent=tr('Send the downloaded HTML back to share this review.');
};
window.addEventListener('beforeunload',e=>{
  if(dirty||$('message').value.trim()){e.preventDefault();e.returnValue='';}
});
drawReview();
SPEECH.heard(()=>{
  fill();drawReview();
  $('drawing').alt=tr('{floor} measured plan',{floor:called(floors[Number($('level').value)].title)});
  loaded?.then(w=>w.__kit.speak(SPEECH.now(),false),()=>{});
  if(active==='photos')$('scene').onchange();
});
