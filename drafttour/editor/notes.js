// Text notes on the plan, each with an optional arrow to what it is about. A note is saved under labels and drawn on
// the CAD sheet. Notes are added and edited on the Dimensions layer. Sizes are in mm; height is that of a capital letter.
const NOTE_HEIGHT=220, NOTE_SIZES=[50,2000];
const noteTools=['note','arrow'];
const noteName=(note,i)=>'Note '+(i+1)+' · '+(String(note.text).length>24?String(note.text).slice(0,23)+'…':note.text);
const noteEntries=()=>(plan.labels||[]).map((note,i)=>({id:'note-'+i,i,note,name:noteName(note,i)}));
// The scale of the CAD sheet, chosen as the build chooses it. Text keeps its size on paper, so on a sheet at 1:100 it
// covers more of the plan than at 1:50: a note is shown here as large as the sheet will draw it.
const SHEET_SCALES=[10,20,25,50,75,100,125,150,200,250,300,400,500], SHEET_AREA=[302,277];
function sheetScale(){
  if(Number(all.scale)>0) return Number(all.scale);
  const need=Math.max(...(all.floors||[all]).map((level,i)=>{
    const across=[0,models[i].X], down=[0,models[i].Y];
    for(const note of level.labels||[]) for(const [x,y] of [note.at,...(note.to?[note.to]:[])]){across.push(x);down.push(y);}
    for(const dim of level.dimensions||[]){
      if(dim.between) for(const [x,y] of between(dim).drawn){across.push(x);down.push(y);}
      else (dim.down?across:down).push(dim.line);
    }
    return Math.max(...[across,down].map((v,k)=>(Math.max(...v)-Math.min(...v)+500)/SHEET_AREA[k]));
  }));
  return SHEET_SCALES.find(s=>s>=need)||Math.ceil(need);
}
const noteTall=note=>(note.height||NOTE_HEIGHT)*sheetScale()/75;
// The box that the text takes, near enough: for selecting it, and for where its arrow starts.
function noteBox(note,text=note.text){
  const tall=noteTall(note), wide=Math.max(tall,String(text).length*tall*.8), [x,y]=note.at;
  return [x-wide/2,y-tall*.8,x+wide/2,y+tall*.8];
}
// The arrow runs from the edge of the text to the point. There is none while the point lies under the text.
function noteLeader(note,text=note.text){
  if(!note.to) return null;
  const [x,y]=note.at, [u,v]=note.to, box=noteBox(note,text), gap=noteTall(note)*.3;
  const dx=u-x, dy=v-y, wide=(box[2]-box[0])/2+gap, tall=(box[3]-box[1])/2+gap;
  if(Math.abs(dx)<=wide&&Math.abs(dy)<=tall) return null;
  const t=Math.min(dx?wide/Math.abs(dx):Infinity,dy?tall/Math.abs(dy):Infinity);
  return [[x+dx*t,y+dy*t],[u,v]];
}
function noteInk(note,color='#1d1b19',text=note.text){
  const tall=noteTall(note), [x,y]=note.at, line=noteLeader(note,text);
  let svg='';
  if(line){
    const [[a,b],[u,v]]=line, l=Math.hypot(u-a,v-b)||1, along=[(u-a)/l,(v-b)/l], head=Math.min(tall*.8,l);
    const back=[u-along[0]*head,v-along[1]*head], side=[-along[1]*head*.33,along[0]*head*.33];
    svg=`<path d="M${a} ${b}L${back}" stroke="${color}" stroke-width="${tall*.08}" fill="none"/>`+
      `<polygon points="${u},${v} ${back[0]+side[0]},${back[1]+side[1]} ${back[0]-side[0]},${back[1]-side[1]}" fill="${color}"/>`;
  }
  return `<g pointer-events="none">${svg}<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-family="Arial,Helvetica,sans-serif" font-size="${tall*1.4}" fill="${color}" stroke="white" stroke-width="${tall*.3}" paint-order="stroke">${escapeText(text)}</text></g>`;
}
const notesInk=()=>(plan.labels||[]).map(note=>noteInk(note)).join('');
// On the Dimensions layer: the text as it is being typed, a box to take hold of, and a handle at the point of the arrow.
function noteOverlay(o,active,px,handle){
  const typed=active&&$('noteText')?.value, text=typed||o.note.text, color=active?'#8a5236':'#6b635a', [x,y,b,d]=noteBox(o.note,text);
  return `<rect x="${x}" y="${y}" width="${b-x}" height="${d-y}" fill="${active?'#b98a6c33':'transparent'}" stroke="${active?color:'none'}" stroke-width="${px*1.5}" style="cursor:move"><title>${escapeText(o.name)}</title></rect>`+
    noteInk(o.note,color,text)+(active&&o.note.to?handle(...o.note.to,'tip','move'):'');
}
function shiftNote(o,handle,dx,dy){ // the text moves and its arrow keeps pointing at the same place
  const moved=p=>[tenth(p[0]+dx),tenth(p[1]+dy)];
  plan.labels[o.i]=handle==='tip'?{...o.note,to:moved(o.note.to)}:{...o.note,at:moved(o.note.at)};
  return true;
}
function noteValues(o){
  const {at:[x,y],to,height=NOTE_HEIGHT}=o.note;
  return {x,y,height,...(to?{arrow_x:to[0],arrow_y:to[1]}:{})};
}
function setNoteValues(o,{x,y,height,arrow_x,arrow_y}){
  if(!(height>=NOTE_SIZES[0]&&height<=NOTE_SIZES[1])) return false;
  const {height:was,...note}=o.note;
  plan.labels[o.i]={...note,at:[x,y],...(o.note.to?{to:[arrow_x,arrow_y]}:{}),...(height===NOTE_HEIGHT&&was===undefined?{}:{height})};
  return true;
}
const noteError='Use a letter height from '+NOTE_SIZES.join(' to ')+' mm';
const noteFields=o=>'<label>Text<input id="noteText" maxlength="120" value="'+escapeText(o.note.text)+'"></label>';
const noteButtons=o=>'<div class="row"><button id="noteArrow">'+(o.note.to?'Remove arrow':'Add arrow')+'</button><button id="remove">Delete note</button></div>';
function wireNote(){
  const field=$('noteText');
  field.oninput=()=>draw();
  field.onchange=()=>{
    const q=current(), text=field.value.trim();
    if(!q?.note) return;
    if(!text){field.value=q.note.text;$('hint').textContent='Write the note, or delete it';draw();return;}
    if(text===String(q.note.text)){field.value=text;draw();return;}
    edit(()=>{plan.labels[q.i]={...q.note,text};});
    $('hint').textContent='Note changed';
  };
  field.onkeydown=e=>{if(e.key==='Enter') $('stage').focus({preventScroll:true});}; // the note is done: keys go to the plan again
  $('noteArrow').onclick=()=>edit(()=>{
    const q=current(), {to,...note}=q.note;
    if(to){plan.labels[q.i]=note;$('hint').textContent='Arrow removed';return;}
    const box=noteBox(note), reach=Math.max(600,noteTall(note)*3), ten=v=>Math.round(v/10)*10;
    plan.labels[q.i]={...note,to:[ten(box[2]+reach),ten(note.at[1]+reach)]};
    $('hint').textContent='Drag the round handle to what the note is about';
  });
  $('remove').onclick=()=>edit(()=>{
    plan.labels.splice(current().i,1);
    if(!plan.labels.length) delete plan.labels;
    selected='';
  });
}
// A second tap on a note soon after the first goes to its words. The plan is drawn again at each tap, so the browser
// itself never reports a double click here.
let noteTap=null;
function tappedNote(){
  const o=layer==='dimensions'?current():null, now=performance.now();
  if(!o?.note){noteTap=null;return;}
  if(noteTap?.id===o.id&&now-noteTap.at<450){noteTap=null;typeNote();return;}
  noteTap={id:o.id,at:now};
}
function typeNote(){
  const field=$('noteText');
  if(!field) return;
  field.focus();field.select();
}
// Placing a note: one tap for the text, or first a tap on what the arrow points at.
function notePaint(){
  const {points,kind,hover}=ruler, px=1/drawing.getScreenCTM().a, pointing=kind==='arrow'&&!points.length;
  let ink='', hint=pointing?'Pick what the arrow points at':'Pick where the text goes';
  if(points[0]) ink+='<circle cx="'+points[0][0]+'" cy="'+points[0][1]+'" r="'+5*px+'" fill="white"/>';
  if(hover){
    const [x,y]=hover.at;
    if(points[0]) ink+='<path d="M'+hover.at+'L'+points[0]+'" stroke-dasharray="'+4*px+' '+3*px+'"/>';
    ink+='<path stroke="#ae4800" d="M'+(x-10*px)+' '+y+'h'+20*px+'M'+x+' '+(y-10*px)+'v'+20*px+'"/>';
    if(hover.hit) hint=hover.hit+' · '+hint;
  }
  $('rulerInk').innerHTML='<g stroke="#8a5236" fill="none" stroke-width="'+2*px+'">'+ink+'</g>';
  $('rulerPrompt').textContent='';
  $('rulerReadout').textContent=$('hint').textContent=hint;
}
function notePick(at){
  const {kind,points}=ruler;
  if(kind==='arrow'&&!points.length){points.push(at);rulerUI();rulerPaint();return;}
  const to=points[0];
  if(to&&gapTo(at,to)<1){$('rulerReadout').textContent=$('hint').textContent='Pick a place away from the point of the arrow';return;}
  stopRuler();
  edit(()=>{
    const list=plan.labels??=[];
    selected='note-'+list.length;
    list.push({text:'Note',at,...(to?{to}:{})});
  });
  $('hint').textContent='Type the note · Drag it to move it';
  setTimeout(typeNote); // after this tap has given the plan the keyboard
}
