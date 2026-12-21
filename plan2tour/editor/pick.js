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
// The point to use for a click at x, y (image pixels), looking up to r pixels around it.
function snapPick(img,x,y,r){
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
    const need=.4*(along[1]-along[0]+1);
    return out.filter((o,i)=>o.best>=need&&!(out[i-1]?.best>o.best)&&!(out[i+1]?.best>=o.best)).map(o=>o.a);
  };
  const nearest=(list,v)=>list.length?list.reduce((p,q)=>Math.abs(q-v)<Math.abs(p-v)?q:p):null;
  const column=nearest(lines([x0,x1],[y0,y1],(u,v)=>dark(u,v)),x), row=nearest(lines([y0,y1],[x0,x1],(v,u)=>dark(u,v)),y);
  if(column===null&&row===null) return null;
  return [column??x,row??y];
}
function picking(){
  const img=pendingFile?.image;
  return !!img&&!(pdfLines()&&allLayers())&&(!pendingFile.matches||!!cropping);
}
function pickPoint(e){
  const {x,y}=new DOMPoint(e.clientX,e.clientY).matrixTransform($('paper').getScreenCTM().inverse());
  if(e.altKey||cropping) return [x,y];
  const scale=$('paper').getScreenCTM().a; // screen pixels to an image pixel
  return snapPick(pendingFile.image,x,y,Math.max(4,10/scale))||[x,y];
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
