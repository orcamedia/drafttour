// Client comments in the editor. The review file a client sends back is loaded here, and each comment is pinned on the
// plan where the client put it. One that says what it is about, by the id of a wall, a piece of furniture or a room, stays
// with that when it is moved, and says so when it is deleted. They are ticked off while the plan is fixed. None of it is saved with the plan: it is kept
// in this browser under the name of the plan until it is cleared. A file can come from anyone, so nothing in it is trusted.
let review=null, reviewShown=-1; // {comments:[{floor,x,d,y,room,wall,text,done,id,thing,from}], sign, lost}
const reviewStore=()=>'drafttour.comments.'+all.name;
// The middle of the rectangle around an object, from its settings alone, as drafttour/ids.py works it out for the review page
function middleOf(key,o){
  if(['columns','plants','lights','posts'].includes(key)) return (Array.isArray(o)?o:o.at).slice(0,2).map(tenth);
  const at=Array.isArray(o)?o:o.line||o.at, points=key==='rooms'||['pools','areas','low_walls'].includes(key)&&!at?o.shape||o.rects.flatMap(q=>[q.slice(0,2),q.slice(2)]):o.path||[at.slice(0,2),at.slice(-2)];
  return [0,1].map(k=>tenth((Math.min(...points.map(p=>p[k]))+Math.max(...points.map(p=>p[k])))/2));
}
// Where an object stands on the plan, as rings
function thingRings(key,o){
  const strip=([p,q],t,over)=>{const l=gapTo(p,q)||1, u=[(q[0]-p[0])/l,(q[1]-p[1])/l], at=(r,s,k)=>[r[0]+u[0]*over*s-u[1]*k*t/2,r[1]+u[1]*over*s+u[0]*k*t/2];return [at(p,-1,-1),at(q,1,-1),at(q,1,1),at(p,-1,1)];};
  const box=([x,y,b,d])=>[[x,y],[b,y],[b,d],[x,d]];
  if(key==='rooms') return roomRings(o);
  if(key==='items'){ // a model at a point has its own size
    const size=typeof o.model==='string'&&planSize(o.model), [w,h]=o.at.length===4?[o.at[2]-o.at[0],o.at[3]-o.at[1]]:!size?[480,480]:['left','right'].includes(o.face)?[size[2],size[0]]:[size[0],size[2]], [x,y]=middleOf(key,o);
    return [pieceRing({x:x-w/2,y:y-h/2,w,h,obj:o})];
  }
  if(key==='pools') return [poolRing(o)];
  if(key==='columns') return [box(columnBox(o))];
  if(['areas','low_walls'].includes(key)&&o.shape) return [o.shape];
  if(key==='plants'){const [x,y]=o.at, r=(o.height??DATA.outsideRules.plants[o.type][1])*DATA.outsideRules.spread[o.type];return [box([x-r,y-r,x+r,y+r])];}
  if(key==='posts'){const [x,y]=o.at, r=(o.width??DATA.outsideRules.post.width)/2;return [box([x-r,y-r,x+r,y+r])];}
  if(key==='lights'){const [x,y]=o.at;return [box([x-150,y-150,x+150,y+150])];}
  if(key==='railings') return (o.path?o.path.slice(1).map((q,i)=>[o.path[i],q]):[[o.line.slice(0,2),o.line.slice(2)]]).map(p=>strip(p,RAIL.width[o.type||'glass'],RAIL.width[o.type||'glass']/2));
  if(key==='fittings'&&o.at?.length===2){ // as hung() in drafttour/web.py
    const [l,w]={pendant:[(o.length??1200)/2,150],aircon:[400,400]}[o.type]||[80,80], [a,b]=o.along==='down'?[w,l]:[l,w], [x,y]=o.at;
    return [box([x-a,y-b,x+a,y+b])];
  }
  if(key==='fittings'&&o.line) return [strip([o.line.slice(0,2),o.line.slice(2)],Math.max(120,o.width??exposedSizes(o.type).width??0),0)];
  if(o.path) return pieces(o).map(p=>strip(p,o.thickness||100,(o.thickness||100)/2));
  if(o.line) return [strip([o.line.slice(0,2),o.line.slice(2)],key==='partitions'?Math.max(50,o.thickness||0):150,0)];
  return [box(Array.isArray(o)?o:o.at)];
}
function nearestOn(rings,p){
  let best=null;
  for(const ring of rings) ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length], {l,along}=beside(p,a,b), t=Math.max(0,Math.min(1,along/l)), at=a.map((v,k)=>v+(b[k]-v)*t), far=gapTo(p,at);
    if(!best||far<best.far) best={at,far};
  });
  return rings.some(r=>insideRing(r,p))?{at:p,far:0}:best;
}
// Where the pin of a comment is now: {floor,x,d,gone,o}. Furniture, doors, windows, stairs, lifts, columns, lights, pools and plants carry it along; on a wall or in a
// room it stays where the client put it for as long as that is still there. o is the object, as withId gives it.
function commentSpot(c){
  const o=c.id&&withId(c.id);
  if(!o) return {floor:c.floor,x:c.x,d:c.d,gone:!!c.id};
  const now=middleOf(o.key,o.obj), moved=c.from?[c.x+now[0]-c.from[0],c.d+now[1]-c.from[1]]:[c.x,c.d], carried=['items','doors','windows','stairs','fittings','pools','columns','lifts','plants','lights','posts'].includes(o.key);
  const rings=thingRings(o.key,o.obj), tries=carried?[moved]:[[c.x,c.d],moved], reach=o.key==='items'?900:o.key==='pools'?poolEdge(o.obj)+80:80; // the chairs of a desk stand around it, and the stone around a pool
  let at=tries.find(p=>(nearestOn(rings,p)?.far??0)<=reach);
  if(!at) at=o.key==='rooms'?roomCentre(o.obj):nearestOn(rings,moved).at;
  return {floor:o.floor,x:Math.round(at[0]),d:Math.round(at[1]),gone:false,o};
}
function cleanReview(q){
  const words=(v,most)=>typeof v==='string'?v.trim().slice(0,most):'';
  if(!q||!Array.isArray(q.comments)) throw Error('This file is not a review.');
  if(q.plan!==all.name) throw Error('This review is for another plan'+(words(q.plan,80)?': '+words(q.plan,80):'')+'.');
  const tied=p=>typeof p.id==='string'&&/^[a-z0-9][a-z0-9_-]{0,39}$/.test(p.id)?{id:p.id,...(words(p.thing,60)?{thing:words(p.thing,60)}:{}),
    ...(Array.isArray(p.from)&&p.from.length===2&&p.from.every(v=>Number.isFinite(v)&&Math.abs(v)<1e7)?{from:[...p.from]}:{})}:{};
  // A pin far from everything is a mistake. A garden can be large
  const far=5e4, plot=all.outside?bounds(outsidePlot(all.outside,(all.floors||[all])[0].outline)):[0,0,0,0];
  const inside=p=>Number.isFinite(p.x)&&Number.isFinite(p.d)&&p.x>Math.min(-far,plot[0])&&p.x<Math.max(models[p.floor].X+far,plot[2])&&p.d>Math.min(-far,plot[1])&&p.d<Math.max(models[p.floor].Y+far,plot[3]);
  const good=q.comments.slice(0,500).filter(p=>p&&words(p.text,500)&&Number.isInteger(p.floor)&&models[p.floor]&&inside(p));
  const s=q.sign, signed=s&&['approved','changes'].includes(s.decision)&&words(s.name,80);
  return {lost:q.comments.length-good.length,
    comments:good.map(p=>({floor:p.floor,x:Math.round(p.x),d:Math.round(p.d),y:Number.isFinite(p.y)?Math.max(0,Math.min(10000,Math.round(p.y))):0,room:words(p.room,80),wall:p.wall===true,text:words(p.text,500),done:p.done===true,...tied(p)})),
    sign:signed?{name:words(s.name,80),decision:s.decision,at:/^\d{4}-\d\d-\d\d$/.test(s.at)?s.at:''}:null};
}
function keepReview(){
  try{
    if(review) localStorage.setItem(reviewStore(),JSON.stringify({plan:all.name,comments:review.comments,sign:review.sign}));
    else localStorage.removeItem(reviewStore());
  }catch{} // a page that may not store: the comments last until it is closed
}
const commentPlace=(c,s=commentSpot(c))=>(c.room||'Plan')+(c.thing?', '+c.thing:c.wall?', wall':'')+(models.length>1?', '+(models[s.floor]?.title||'floor '+(s.floor+1)):'')+(s.gone?' · no longer in the plan':'');
let commentsGone=''; // which comments the list says have lost their object, and the floors of the others
// The pins of the comments on the floor on screen. One that is done is grey.
function reviewPins(){
  if(!review) return '';
  const px=1/drawing.getScreenCTM().a, spots=review.comments.map(commentSpot), now=spots.map(s=>s.gone?'x':s.floor).join();
  if(now!==commentsGone) listComments();
  return review.comments.map((c,i)=>spots[i].floor!==floor?'':`<g data-comment="${i}"${spots[i].gone?' data-gone':''} style="cursor:pointer" opacity="${c.done?.55:1}"><title>${escapeText((i+1)+'. '+c.text)}</title>`+
    `<circle cx="${spots[i].x}" cy="${spots[i].d}" r="${(i===reviewShown?14:11)*px}" fill="${c.done?'#6b7f8a':'#c2410c'}" stroke="${i===reviewShown?'#ffd675':'white'}" stroke-width="${(i===reviewShown?3:2)*px}"${spots[i].gone?` stroke-dasharray="${4*px} ${3*px}"`:''}/>`+
    `<text x="${spots[i].x}" y="${spots[i].d}" text-anchor="middle" dominant-baseline="central" font-family="Menlo,monospace" font-weight="700" font-size="${11*px}" fill="white" pointer-events="none">${i+1}</text></g>`).join('');
}
function listComments(){
  const list=review?.comments||[], spots=list.map(commentSpot);
  commentsGone=spots.map(s=>s.gone?'x':s.floor).join();
  const left=list.filter(c=>!c.done).length, s=review?.sign;
  $('commentsBadge').textContent=!review?'':left?left+' to do':list.length?'All done':'None';
  menuNotes();
  $('clearComments').hidden=!review;
  $('loadComments').textContent=review?'Load another':'Load review';
  $('commentsState').textContent=!review?'Load the review file your client sent back to see the comments on the plan.':
    (s?(s.decision==='approved'?'Approved':'Changes requested')+' by '+s.name+(s.at?' on '+s.at:'')+' · ':'')+
    (list.length===1?'1 comment':list.length+' comments')+(review.lost?' · '+review.lost+' could not be read':'');
  $('commentsList').replaceChildren(...list.map((c,i)=>{
    const row=document.createElement('li'), tick=document.createElement('input'), open=document.createElement('button'), place=document.createElement('small');
    tick.type='checkbox';tick.checked=c.done;tick.setAttribute('aria-label','Comment '+(i+1)+' is done');
    tick.onchange=()=>{c.done=tick.checked;keepReview();listComments();draw();};
    open.type='button';open.textContent=(i+1)+'. '+c.text;
    open.onclick=()=>showComment(i,true);
    place.textContent=commentPlace(c,spots[i]);
    if(c.done) row.className='done';
    if(i===reviewShown) row.setAttribute('aria-current','true');
    row.append(tick,open,place);
    return row;
  }));
}
// A comment brought forward: its floor comes on screen and, from the list, the plan is centred on it.
function showComment(i,centre=false){
  const c=review?.comments[i];
  if(!c||!models[c.floor]) return;
  const at=commentSpot(c);
  reviewShown=i;
  if(centre&&!canvas.hidden&&!walking) mode(false);
  if(at.floor!==floor){floor=at.floor;selected='';tracing=false;firstPoint=null;show();}
  if(centre){cx=at.x;cy=at.d;}
  $('commentsPanel').open=true;
  if(centre&&at.o&&layer==='objects'&&types[at.o.key]&&!isHeld(at.o.key)){selected=at.o.key+'-'+at.o.i;picked=[];refresh();} // from the list, to work on it
  listComments();draw();
  $('hint').textContent='Comment '+(i+1)+' · '+commentPlace(c,at)+' · '+c.text;
}
function useReview(next,said){
  // What was ticked off stays ticked when the same review, or a later one with the same comments, is loaded again.
  const done=new Set((review?.comments||[]).filter(c=>c.done).map(c=>[c.floor,c.x,c.d,c.text].join('|')));
  for(const c of next.comments) if(done.has([c.floor,c.x,c.d,c.text].join('|'))) c.done=true;
  review=next;reviewShown=-1;
  keepReview();listComments();draw();
  if(said) $('hint').textContent=said;
}
function setupComments(){
  $('loadComments').onclick=()=>$('commentsFile').click();
  $('commentsFile').onchange=async e=>{
    const file=e.target.files[0];
    if(!file) return;
    try{
      if(file.size>2e6) throw Error('This file is too large to be a review.');
      const next=cleanReview(JSON.parse(await file.text()));
      $('commentsPanel').open=true;
      useReview(next,(next.comments.length===1?'1 comment':next.comments.length+' comments')+' pinned on the plan · Tap a pin to read it'+(next.lost?' · '+next.lost+' could not be read':''));
    }catch(error){
      $('commentsPanel').open=true;
      $('hint').textContent=$('commentsState').textContent=error instanceof SyntaxError?'This file is not a review.':error.message;
    }finally{e.target.value='';}
  };
  $('clearComments').onclick=()=>{
    if(!confirm('Take the client comments off this editor? The review file itself is not changed.')) return;
    review=null;reviewShown=-1;
    keepReview();listComments();draw();
    $('hint').textContent='Comments cleared';
  };
  try{
    const kept=localStorage.getItem(reviewStore());
    if(kept){const next=cleanReview(JSON.parse(kept));if(next.comments.length) review=next;}
  }catch{}
  listComments();
}
