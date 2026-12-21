// Picking the two ends of a size on a picture. The preview is small, so a magnifier follows the pointer,
// and a click goes to where the lines of the drawing are: the corner of a size line and the line that leads to it,
// or the line itself. Hold Alt to place the point freely.
function pickGray(img){
  if(img.gray?.src===img.src) return img.gray;
  const w=img.naturalWidth, h=img.naturalHeight, canvas=document.createElement('canvas');
  canvas.width=w;canvas.height=h;
  const pen=canvas.getContext('2d',{willReadFrequently:true});
  pen.drawImage(img,0,0);
  const rgba=pen.getImageData(0,0,w,h).data, lum=new Uint8Array(w*h);
  for(let k=0;k<w*h;k++) lum[k]=(rgba[4*k]*299+rgba[4*k+1]*587+rgba[4*k+2]*114)/1000;
  return img.gray={src:img.src,w,h,lum};
}
// The straight lines that run through much of the window around x, y (image pixels): their rows and columns.
function pickLines(img,x,y,r){
  const {w,h,lum}=pickGray(img), x0=Math.max(0,Math.round(x-r)), x1=Math.min(w-1,Math.round(x+r)), y0=Math.max(0,Math.round(y-r)), y1=Math.min(h-1,Math.round(y+r));
  if(x1-x0<4||y1-y0<4) return null;
  const seen=[];
  for(let v=y0;v<=y1;v++) for(let u=x0;u<=x1;u++) seen.push(lum[v*w+u]);
  seen.sort((a,b)=>a-b);
  const paper=seen[Math.floor(seen.length*.9)], dark=(u,v)=>lum[v*w+u]<paper-40;
  if(paper<100) return null; // no paper to tell lines from
  // A line runs through much of the window; ticks and letters do not.
  const lines=(across,along,ink)=>{
    const out=[];
    for(let a=across[0];a<=across[1];a++){
      let run=0, best=0;
      for(let b=along[0];b<=along[1];b++){run=ink(a,b)?run+1:0;best=Math.max(best,run);}
      out.push({a,best});
    }
    const need=.25*(along[1]-along[0]+1); // at the end of a line, it fills only part of the window
    return out.filter((o,i)=>o.best>=need&&!(out[i-1]?.best>o.best)&&!(out[i+1]?.best>=o.best)).map(o=>o.a);
  };
  // Does the line at column c reach the row at r, or the row at r the column at c? Look just beside the crossing.
  const reaches=(c,r,upright)=>[3,4,5,6,7].some(d=>[-d,d].some(s=>{
    const [u,v]=upright?[c,r+s]:[c+s,r];
    return u>=0&&v>=0&&u<w&&v<h&&dark(u,v);
  }));
  return {columns:lines([x0,x1],[y0,y1],(u,v)=>dark(u,v)),rows:lines([y0,y1],[x0,x1],(v,u)=>dark(u,v)),reaches};
}
const nearestOf=(list,v)=>list.length?list.reduce((p,q)=>Math.abs(q-v)<Math.abs(p-v)?q:p):null;
// The point to use for a click at x, y, looking up to r pixels around it.
function snapPick(img,x,y,r){
  const found=pickLines(img,x,y,r);
  if(!found) return null;
  const row=nearestOf(found.rows,y), meet=row===null?found.columns:found.columns.filter(c=>found.reaches(c,row,true)), column=nearestOf(meet.length?meet:found.columns,x);
  return column===null&&row===null?null:[column??x,row??y];
}
// Both ends of a size, from the two clicks: on the one line that passes both, where there is one.
// Size lines often lie close together, and the end of the wrong one is easy to catch in a small preview.
function pairPick(img,clicks,r){
  const [a,b]=clicks, k=Math.abs(b[0]-a[0])>=Math.abs(b[1]-a[1])?1:0; // 1: a line across, the same y at both ends
  const found=clicks.map(([x,y])=>pickLines(img,x,y,r)||{rows:[],columns:[],reaches:()=>false}), along=k?'rows':'columns', ends=k?'columns':'rows';
  const shared=found[0][along].filter(v=>found[1][along].some(u=>Math.abs(u-v)<=2));
  if(!shared.length) return {points:clicks.map(([x,y])=>snapPick(img,x,y,r)||[x,y]),same:false};
  const v=nearestOf(shared,(a[k]+b[k])/2);
  return {same:true,points:clicks.map((c,i)=>{ // each end where a line leads to the size line
    const meet=found[i][ends].filter(e=>k?found[i].reaches(e,v,true):found[i].reaches(v,e,false)), p=[];
    p[k]=v;p[1-k]=nearestOf(meet,c[1-k])??c[1-k];
    return p;
  })};
}
function picking(){
  const img=pendingFile?.image;
  return !!img&&!(pdfLines()&&allLayers())&&(!pendingFile.matches||!!cropping);
}
const pickReach=()=>Math.max(4,10/$('paper').getScreenCTM().a); // ten screen pixels, in image pixels
function pickPoint(e){
  const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform($('paper').getScreenCTM().inverse());
  if(e.altKey||cropping) return [x,y];
  return snapPick(pendingFile.image,x,y,pickReach())||[x,y];
}
// Keeps the second click on the same size line as the first. Alt places points where they are clicked.
function addScalePoint(e){
  const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform($('paper').getScreenCTM().inverse());
  if(calibration.length===2) calibration=[];
  calibration.push(pickPoint(e));
  (calibration.clicks??=[]).push(e.altKey?null:[x,y]);
  delete calibration.same;
  if(calibration.length===2&&calibration.clicks.every(Boolean)){
    const pair=pairPick(pendingFile.image,calibration.clicks,pickReach());
    calibration.splice(0,2,...pair.points);
    calibration.same=pair.same;
  }
}
// What the two points say about themselves, for the summary.
function scaleNote(){
  if(calibration.length!==2||calibration.same===undefined) return '';
  return calibration.same?'Both points are on one size line':'The two points are not on one line: click both ends of the same size, or hold Alt to place them freely';
}
function drawLoupe(e){
  $('loupe')?.remove();
  if(!e||!picking()) return;
  const img=pendingFile.image, ctm=$('paper').getScreenCTM(), scale=ctm.a;
  const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform(ctm.inverse());
  if(x<0||y<0||x>img.naturalWidth||y>img.naturalHeight) return;
  const [px,py]=pickPoint(e), zoom=Math.min(8,Math.max(3,1.5/scale)), r=48/scale, line=1.5/scale;
  const g=document.createElementNS('http://www.w3.org/2000/svg','g');
  g.id='loupe';g.style.pointerEvents='none';
  // The magnifier sits beside the pointer, inside the preview, and shows what is under the pointer.
  const box=$('paper').getBoundingClientRect(), back=ctm.inverse();
  const [left,top]=[new DOMPoint(box.left,box.top).matrixTransform(back)].map(q=>[q.x,q.y])[0];
  const [right,bottom]=[new DOMPoint(box.right,box.bottom).matrixTransform(back)].map(q=>[q.x,q.y])[0];
  const gap=r+14/scale, keep=(v,lo,hi)=>Math.min(Math.max(v,lo+r+2/scale),hi-r-2/scale);
  const cx=keep(x+(x-left>right-x?-gap:gap),left,right), cy=keep(y,top,bottom);
  const mx=cx+(px-x)*zoom, my=cy+(py-y)*zoom;
  g.innerHTML=`<clipPath id="loupeClip"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath>`+
    `<g clip-path="url(#loupeClip)"><rect x="${cx-r}" y="${cy-r}" width="${2*r}" height="${2*r}" fill="white"/>`+
    `<image href="${img.src}" width="${img.naturalWidth}" height="${img.naturalHeight}" transform="translate(${cx} ${cy}) scale(${zoom}) translate(${-x} ${-y})"/>`+
    `<path d="M${mx-r} ${my}H${mx+r}M${mx} ${my-r}V${my+r}" stroke="#008977" stroke-width="${line}" opacity=".7"/>`+
    `<circle cx="${mx}" cy="${my}" r="${5/scale}" fill="none" stroke="#008977" stroke-width="${2*line}"/></g>`+
    `<circle cx="${cx}" cy="${cy}" r="${r}" fill="white" fill-opacity="0" stroke="#142d42" stroke-width="${2*line}"/>`+
    `<circle cx="${px}" cy="${py}" r="${3/scale}" fill="#008977"/>`;
  $('paper').append(g);
}
