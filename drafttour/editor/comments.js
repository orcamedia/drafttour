// Client comments in the editor. The review file a client sends back is loaded here, and each comment is pinned on the
// plan where the client put it, to be ticked off while the plan is fixed. None of it is saved with the plan: it is kept
// in this browser under the name of the plan until it is cleared. A file can come from anyone, so nothing in it is trusted.
let review=null, reviewShown=-1; // {comments:[{floor,x,d,y,room,wall,text,done}], sign, lost}
const reviewStore=()=>'drafttour.comments.'+all.name;
function cleanReview(q){
  const words=(v,most)=>typeof v==='string'?v.trim().slice(0,most):'';
  if(!q||!Array.isArray(q.comments)) throw Error('This file is not a review.');
  if(q.plan!==all.name) throw Error('This review is for another plan'+(words(q.plan,80)?': '+words(q.plan,80):'')+'.');
  const far=5000, inside=p=>Number.isFinite(p.x)&&Number.isFinite(p.d)&&p.x>-far&&p.x<models[p.floor].X+far&&p.d>-far&&p.d<models[p.floor].Y+far;
  const good=q.comments.slice(0,500).filter(p=>p&&words(p.text,500)&&Number.isInteger(p.floor)&&models[p.floor]&&inside(p));
  const s=q.sign, signed=s&&['approved','changes'].includes(s.decision)&&words(s.name,80);
  return {lost:q.comments.length-good.length,
    comments:good.map(p=>({floor:p.floor,x:Math.round(p.x),d:Math.round(p.d),y:Number.isFinite(p.y)?Math.max(0,Math.min(10000,Math.round(p.y))):0,room:words(p.room,80),wall:p.wall===true,text:words(p.text,500),done:p.done===true})),
    sign:signed?{name:words(s.name,80),decision:s.decision,at:/^\d{4}-\d\d-\d\d$/.test(s.at)?s.at:''}:null};
}
function keepReview(){
  try{
    if(review) localStorage.setItem(reviewStore(),JSON.stringify({plan:all.name,comments:review.comments,sign:review.sign}));
    else localStorage.removeItem(reviewStore());
  }catch{} // a page that may not store: the comments last until it is closed
}
const commentPlace=c=>(c.room||'Plan')+(c.wall?', wall':'')+(models.length>1?', '+(models[c.floor]?.title||'floor '+(c.floor+1)):'');
// The pins of the comments on the floor on screen. One that is done is grey.
function reviewPins(){
  if(!review) return '';
  const px=1/drawing.getScreenCTM().a;
  return review.comments.map((c,i)=>c.floor!==floor?'':`<g data-comment="${i}" style="cursor:pointer" opacity="${c.done?.55:1}"><title>${escapeText((i+1)+'. '+c.text)}</title>`+
    `<circle cx="${c.x}" cy="${c.d}" r="${(i===reviewShown?14:11)*px}" fill="${c.done?'#6b7f8a':'#c2410c'}" stroke="${i===reviewShown?'#ffd675':'white'}" stroke-width="${(i===reviewShown?3:2)*px}"/>`+
    `<text x="${c.x}" y="${c.d}" text-anchor="middle" dominant-baseline="central" font-family="Menlo,monospace" font-weight="700" font-size="${11*px}" fill="white" pointer-events="none">${i+1}</text></g>`).join('');
}
function listComments(){
  const list=review?.comments||[], left=list.filter(c=>!c.done).length, s=review?.sign;
  $('commentsBadge').textContent=!review?'':left?left+' to do':list.length?'All done':'None';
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
    place.textContent=commentPlace(c);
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
  reviewShown=i;
  if(centre&&!canvas.hidden&&!walking) mode(false);
  if(c.floor!==floor){floor=c.floor;selected='';tracing=false;firstPoint=null;show();}
  if(centre){cx=c.x;cy=c.d;}
  $('commentsPanel').open=true;
  listComments();draw();
  $('hint').textContent='Comment '+(i+1)+' · '+commentPlace(c)+' · '+c.text;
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
