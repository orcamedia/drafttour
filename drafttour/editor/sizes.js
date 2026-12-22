// The scale from the sizes written on a drawing. Studio reads the words: the text of a PDF page, or what a
// picture says, read on this computer. Each number is paired with the size line beside it, and each pair gives
// a scale. The scale most of them agree on is set with the longest of them, as if its ends had been clicked.
// Sizes marked as not sure, such as 3200* or ~3900, do not count for it; the line of one is kept in doubtful.
function sizeValue(text){
  const t=text.trim().replace(/(\d)[,\u2009 ](?=\d{3}(?!\d))/g,'$1');
  return /^\d{3,6}$/.test(t)?+t:null;
}
const unsureSize=text=>/^[~≈±]?\s*\d[\d,]*\s*[*~?]?$/.test(text.trim())&&/[*~≈±?]/.test(text);
// The size line beside a number: its two ends, in image pixels, or null.
function sizeLine(img,box){
  const {w,h,lum}=pickGray(img), across=box[2]-box[0]>=box[3]-box[1];
  const xy=(u,v)=>across?[u,v]:[v,u];
  const dark=(u,v)=>{const [x,y]=xy(Math.round(u),Math.round(v));return x>=0&&y>=0&&x<w&&y<h&&lum[y*w+x]<190;};
  const [u0,v0,u1,v1]=across?box:[box[1],box[0],box[3],box[2]], tall=v1-v0, wide=u1-u0, gap=Math.max(4,wide*.8);
  for(let d=-3;d<=1.6*tall;d++) for(const v of [Math.round(v1+d),Math.round(v0-d)]){ // from just inside the number, which may touch its line
    const start=[...Array(Math.ceil(wide))].map((_,i)=>Math.round(u0)+i).find(u=>dark(u,v));
    if(start===undefined) continue;
    const reach=step=>{ // along the line, over breaks no wider than the number
      let u=start, last=start, miss=0;
      while(miss<=gap&&u>-1&&u<(across?w:h)){u+=step;if(dark(u,v)){last=u;miss=0;}else miss++;}
      return last;
    };
    const lo=reach(-1), hi=reach(1);
    if(lo>u0+2||hi<u1-2||hi-lo<1.5*wide) continue;
    let thick=0;
    for(let i=1;i<20;i++){const u=lo+(hi-lo)*i/20;if(dark(u,v-4)&&dark(u,v+4)) thick++;}
    if(thick>6) continue; // a wall, not a size line
    // Each end is the nearest line that leaves the size line and stops there, as the lines to what it measures
    // do, on either side. Sizes in a chain share one line, so the run of the line alone does not tell where each
    // ends. A line that goes on across it is something else, and the number's own strokes are not a line.
    const side=(u,s,from,to)=>{for(let k=from;k<=to;k++) if(!dark(u,v+s*k)) return false;return true;};
    const near=(v0+v1)/2>v?1:-1;
    const leads=u=>[1,-1].some(s=>side(u,s,3,7)&&!side(u,-s,6,10)&&(s!==near||u<u0-2||u>u1+2));
    const end=(step,limit)=>{
      for(let u=Math.round((u0+u1)/2);step<0?u>=limit:u<=limit;u+=step){
        if(leads(u)) return u;
        if((u<u0||u>u1)&&[0,1,2,3].every(i=>dark(u+step*i,v-6)&&dark(u+step*i,v+6))) return u; // the face of a wall it runs into
      }
      return limit;
    };
    const a=end(-1,lo), b=end(1,hi);
    if(b-a<wide||Math.abs((a+b)/2-(u0+u1)/2)>Math.max(wide,(b-a)*.2)) continue; // written near the middle of its part
    return {a:xy(a,v),b:xy(b,v),px:b-a};
  }
  return null;
}
// Sizes paired with their lines, and the ones that agree on one scale.
function readScale(img,words){
  const lines=[], unsure=[], doubtful=[];
  for(const word of words){
    if(unsureSize(word.text)){
      const value=sizeValue(word.text.replace(/[*~≈±?]/g,'')), line=value&&sizeLine(img,word.box);
      unsure.push(word.text.trim());
      if(line&&line.px>=10) doubtful.push({...line,value,unsure:true});
      continue;
    }
    const value=sizeValue(word.text), line=value&&sizeLine(img,word.box);
    if(line&&line.px>=10) lines.push({...line,value,text:word.text.trim()});
  }
  const fits=(l,k)=>Math.abs(l.value/l.px-k)<=k*(1.5/l.px+.002); // about a pixel and a half at each length
  let agree=[];
  for(const l of [...lines].sort((p,q)=>q.px-p.px)){
    const group=lines.filter(o=>fits(o,l.value/l.px)), length=g=>g.reduce((n,o)=>n+o.px,0);
    if(group.length>agree.length||group.length===agree.length&&length(group)>length(agree)) agree=group;
  }
  if(agree.length<2&&lines.length>1) agree=[];
  return {lines,agree,unsure,doubtful};
}
async function readSizes(){
  const file=pendingFile;
  if(!DATA.studio||!file?.image) return;
  file.sizes={reading:true};
  previewImport();
  try{
    const body=file.pdf&&!file.level?{data:file.pdf.data,page:file.pdf.page,clip:file.pdf.clip,image:file.image.src}:{image:file.image.src};
    const {words}=await(await studioRequest('sizes',JSON.stringify(body))).json();
    if(file!==pendingFile) return;
    file.words={src:file.image.src,list:words}; // for naming the rooms
    file.sizes=readScale(file.image,words);
  }catch(e){
    if(file!==pendingFile) return;
    file.sizes={problem:e.message};
  }
  const {agree}=file.sizes;
  if(agree?.length&&!calibration.length&&!$('known').value){
    const longest=agree.reduce((p,q)=>q.px>p.px?q:p);
    calibration=[longest.a,longest.b];calibration.same=true;
    $('known').value=String(longest.value);$('pdfScale').value='';
    delete file.matches;delete file.whole;
    previewImport();
    if(!$('detect').disabled&&!pdfLines()) $('detect').click();
    return;
  }
  previewImport();
}
// What reading the sizes found, for the summary.
function sizesNote(){
  const s=pendingFile?.sizes;
  if(!s) return '';
  if(s.reading) return 'Reading the sizes written on the drawing…';
  if(s.problem) return s.problem;
  const off=s.lines.filter(l=>!s.agree.includes(l)).map(l=>l.text), plural=n=>n===1?'':'s';
  if(!s.agree.length) return s.lines.length?'The written sizes do not agree on a scale: click both ends of one':'No written sizes were found: click both ends of one';
  return 'Scale from '+s.agree.length+' written size'+plural(s.agree.length)+' that agree'+(off.length?' · '+off.length+' not matched to their lines exactly, in orange: '+off.slice(0,4).join(', ')+(off.length>4?'…':''):'')+
    (s.unsure.length?' · left out as not sure: '+s.unsure.slice(0,4).join(', '):'');
}
// The size lines that were read, on the preview: teal where they agree, orange where not.
function sizeMarks(){
  const s=pendingFile?.sizes;
  if(!s?.lines?.length) return '';
  return s.lines.map(l=>`<line x1="${l.a[0]}" y1="${l.a[1]}" x2="${l.b[0]}" y2="${l.b[1]}" stroke="${s.agree.includes(l)?'#008977':'#c2571a'}" stroke-width="2" opacity=".75" vector-effect="non-scaling-stroke"/>`).join('');
}
