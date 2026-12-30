// Canopies, awnings, fold-up shutters and signs in letters, on the outside of a wall. They are two of the tools of the layer Structure:
// see structure.js, which moves, copies and deletes them. The same rules as in drafttour/shopfront.py.
const SHOP=DATA.shopfront;
const canopyFull=o=>{const [,thick,drop,color]=SHOP.kinds[o.kind||'slab'];return {at:o.at,face:o.face,kind:o.kind||'slab',height:o.height,thick:o.thickness??thick,drop:o.drop??drop,color:(o.color||color).toLowerCase(),...(o.stripe&&{stripe:o.stripe.toLowerCase()})};};
const signWide=o=>[...String(o.text)].reduce((n,c)=>n+(SHOP.letters[o.weight||SHOP.sign.weight][c]?.[0]||0),0)*o.size/1000;
const signFull=o=>({text:String(o.text),at:o.at,face:o.face,weight:o.weight||SHOP.sign.weight,color:(o.color||SHOP.sign.color).toLowerCase(),w:tenth(signWide(o)),height:o.height,size:o.size,depth:o.depth??SHOP.sign.depth,
  ...(o.lit&&{lit:o.lit}),...(o.board&&{board:o.board.toLowerCase()})});
function signBox(o){                                             // the sign on the plan
  const [x,y]=o.at, half=signWide(o)/2+(o.board?o.size*.35:0), far=(o.depth??SHOP.sign.depth)+(o.lit==='behind'?40:20);
  return {down:[x-half,y,x+half,y+far],up:[x-half,y-far,x+half,y],right:[x,y-half,x+far,y+half],left:[x-far,y-half,x,y+half]}[o.face];
}
// What the 3D view and the tour draw. Only the letters in use go along
function shopData(){
  const canopies=(plan.canopies||[]).map(canopyFull), signs=(plan.signs||[]).map(signFull), used={};
  for(const s of signs) for(const c of s.text) (used[s.weight]||={})[c]=SHOP.letters[s.weight][c];
  return {canopies:canopies.length?canopies:undefined,signs:signs.length?signs:undefined,letters:signs.length?used:undefined};
}
const canopyFront=q=>q.height-q.drop-(q.kind==='awning'?q.thick:0);
function shopProblem(kind,v){                                    // why it cannot be, or nothing
  const spots=[...v.at], within=(k,n)=>Number.isFinite(n)&&n>=SHOP.limits[k][0]&&n<=SHOP.limits[k][1], range=k=>SHOP.limits[k].join(' to ')+' mm';
  if(!spots.every(n=>Number.isFinite(n)&&Math.abs(n)<=200000)) return 'Use numbers within 200000 mm';
  if(kind==='canopy'){
    const q=canopyFull(v), [a,b,c,d]=v.at, along=['up','down'].includes(v.face), long=along?c-a:d-b, reach=along?d-b:c-a;
    if(!within('long',long)) return 'It is '+range('long')+' long';
    if(!within('reach',reach)) return 'It stands out '+range('reach')+' from the wall';
    for(const [k,n,word] of [['height',q.height,'height'],['thickness',q.thick,'thickness'],['drop',q.drop,'slope']]) if(!within(k,n)) return 'Its '+word+' is from '+range(k);
    return canopyFront(q)<0?'Its front would be below the floor':'';
  }
  const q=signFull(v), lost=[...new Set(q.text)].filter(c=>!SHOP.letters[q.weight][c]);
  if(!q.text.trim()||[...q.text].length>SHOP.longest) return 'A sign has 1 to '+SHOP.longest+' letters';
  if(lost.length) return 'There is no letter for '+lost.join(' ')+'. Signs can use the letters of European languages in Latin script, and numbers';
  for(const [k,word] of [['height','height'],['size','letters'],['depth','depth']]) if(!within(k,q[k])) return (k==='size'?'Its letters are from ':'Its '+word+' is from ')+range(k);
  return '';
}
// The outside of the wall at a point: which way it looks and where its face is. Nothing when no straight outer wall is near.
function frontAt(p){
  const ring=plan.outline||M.outline;
  let best=null;
  ring.forEach((a,i)=>{
    const b=ring[(i+1)%ring.length], flatways=Math.abs(a[1]-b[1])<1;
    if(!flatways&&Math.abs(a[0]-b[0])>=1) return;
    const k=flatways?0:1, lo=Math.min(a[k],b[k]), hi=Math.max(a[k],b[k]), line=a[1-k], off=Math.hypot(Math.max(lo-p[k],0,p[k]-hi),p[1-k]-line);
    if(hi-lo<300||off>Math.max(600,snapRadius())||best&&best.off<=off) return;
    const mid=(lo+hi)/2, test=flatways?[mid,line+20]:[line+20,mid], out=insideRing(ring,test)?-1:1;
    best={off,k,lo,hi,line,out,face:flatways?(out>0?'down':'up'):(out>0?'right':'left'),along:Math.max(lo,Math.min(hi,p[k]))};
  });
  return best;
}
// The door or the window in that wall at the point: [from, to, the height of its top]
function openingAt(f){
  for(const [list,top] of [[plan.windows||[],o=>windowHeights(o)[1]],[plan.doors||[],o=>o.height??M.doorH]]) for(const o of list){
    const at=flat(o);
    if(!at||at[f.k]-60>f.along||at[f.k+2]+60<f.along||at[1-f.k]>f.line+250||at[3-f.k]<f.line-250) continue;
    return [at[f.k],at[f.k+2],top(o)];
  }
  return null;
}
function canopyFor(p){
  const f=frontAt(p);
  if(!f) return 'Tap a door, a window or a straight outer wall';
  const hole=openingAt(f), start=Math.max(f.lo,Math.min(f.along-1000,f.hi-2000)), [from,to]=hole?[hole[0]-150,hole[1]+150]:[start,Math.min(f.hi,start+2000)], far=f.line+f.out*1000, [near,end]=[Math.min(f.line,far),Math.max(f.line,far)];
  return {at:(f.k?[near,from,end,to]:[from,near,to,end]).map(tenth),face:f.face,height:Math.round((hole?hole[2]+100:M.doorH+200)/10)*10};
}
function signFor(p){
  const f=frontAt(p);
  if(!f) return 'Tap a straight outer wall';
  const hole=openingAt(f), low=(hole?hole[2]:M.doorH)+150;
  return {text:'Name',at:(f.k?[f.line,f.along]:[f.along,f.line]).map(tenth),face:f.face,height:Math.round(low/10)*10,size:200};
}

// ---------- the panel
const shopValues=(kind,v)=>{
  if(kind==='sign') return {x:v.at[0],y:v.at[1],high:v.height,letters:v.size,depth:v.depth??SHOP.sign.depth};
  const q=canopyFull(v), [a,b,c,d]=v.at;
  return {left:a,top:b,width:c-a,depth:d-b,under:q.height,thick:q.thick,drop:q.drop};
};
function shopTidy(kind,v){                                       // what is as usual is left out of the plan
  const usual=kind==='sign'?SHOP.sign:(([,thickness,drop,color])=>({kind:'slab',thickness,drop,color}))(SHOP.kinds[v.kind||'slab']);
  return Object.fromEntries(Object.entries(v).filter(([k,n])=>n!==undefined&&n!==''&&usual[k]!==n));
}
function shopFrom(kind,v,q){
  return shopTidy(kind,kind==='sign'?{...v,at:[q.x,q.y],height:q.high,size:q.letters,depth:q.depth}
    :{...v,at:[q.left,q.top,q.left+q.width,q.top+q.depth].map(tenth),height:q.under,thickness:q.thick,drop:q.drop});
}
function shopFields(kind,v){
  const choice=(id,label,list,now)=>'<label>'+label+'<select id="'+id+'">'+Object.entries(list).map(([k,t])=>'<option value="'+k+'"'+(k===now?' selected':'')+'>'+t+'</option>').join('')+'</select></label>';
  const paint=(id,label,now)=>'<label>'+label+'<input id="'+id+'" type="color" value="'+now+'"></label>', tick=(id,label,on)=>'<label class="magnet"><input id="'+id+'" type="checkbox"'+(on?' checked':'')+'> '+label+'</label>';
  if(kind==='sign') return '<label>Text<input id="st-text" maxlength="'+SHOP.longest+'" value="'+escapeText(String(v.text))+'"></label><div class="serviceGrid">'+choice('st-weight','Letters',SHOP.weights,v.weight||SHOP.sign.weight)+
    paint('st-color','Colour',v.color||SHOP.sign.color)+'</div>'+choice('st-lit','Light',{'':'No light',...SHOP.lit},v.lit||'')+choice('st-face','Looks',LEVEL_UPS,v.face)+tick('st-hasBoard','On a board',!!v.board)+(v.board?paint('st-board','Colour of the board',v.board):'');
  const q=canopyFull(v);
  return '<div class="serviceGrid">'+choice('st-kind','Kind',Object.fromEntries(Object.entries(SHOP.kinds).map(([k,[t]])=>[k,t])),q.kind)+paint('st-color','Colour',q.color)+'</div>'+(q.stripe?paint('st-stripe','Second colour',q.stripe):'')+choice('st-face','Its front looks',LEVEL_UPS,v.face)+
    (q.kind==='awning'?tick('st-hasStripe','Stripes',!!q.stripe):'');
}
function wireShop(kind,change){                                  // change(value, what was done)
  const now=()=>current().value, said=()=>structWords[kind]+' '+(current().i+1)+' updated', set=more=>change(shopTidy(kind,{...now(),...more}),said());
  for(const k of ['text','weight','face','color','stripe','board','lit']) if($('st-'+k)) $('st-'+k).onchange=()=>{
    const field=$('st-'+k), had=field.type==='text'?String(now()[k]):null;
    set({[k]:field.value});
    if(structWrong&&had!==null) field.value=had;
  };
  if($('st-kind')) $('st-kind').onchange=()=>{const {id,at,face,height}=now();change(shopTidy(kind,{at,face,height,kind:$('st-kind').value,id}),said());if(structWrong) $('st-kind').value=now().kind||'slab';}; // each kind has its own usual thickness, slope and colour
  if($('st-hasStripe')) $('st-hasStripe').onchange=()=>set({stripe:$('st-hasStripe').checked?'#f3efe4':undefined});
  if($('st-hasBoard')) $('st-hasBoard').onchange=()=>set($('st-hasBoard').checked?{board:'#20322a',color:'#f3efe4'}:{board:undefined,color:undefined});
}
const shopNote=(kind,v)=>{
  if(kind==='sign') return 'X and Y are the middle of the sign, on the face of the wall. Letters is the height of a capital letter.';
  const low=Math.min(canopyFull(v).height,canopyFront(canopyFull(v)));
  return 'Under it is the height of its underside at the wall. Lower at the front makes it slope; a minus lifts the front.'+(low<SHOP.head?' <b>Its lowest part is '+Math.round(low)+' mm above the floor, so people can hit their head on it.</b>':'');
};
function shopInk(){                                              // on every layer. A canopy is above the plan, so dashed
  return (plan.canopies||[]).map(({at:[a,b,c,d]})=>`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}" fill="none" stroke="#4f4a45" stroke-width="12" stroke-dasharray="100 60"/>`).join('')+
    (plan.signs||[]).map(o=>{const [a,b,c,d]=signBox(o);return `<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}" fill="#4f4a45"/>`;}).join('');
}
