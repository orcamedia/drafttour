// A scan is rarely quite level, and one degree moves the end of a 10 m wall by 175 mm.

// By how many degrees the lines of the drawing are turned clockwise. 0: level, or no clear answer.
function tiltOf(ink,w,h){
  const level=[],plumb=[]; // edge pixels of lines that run across, and down
  for(let y=1;y<h-1;y++) for(let x=1;x<w-1;x++){
    const i=y*w+x;
    if(!ink[i]) continue;
    if(!ink[i-w]) level.push(x,y);
    if(!ink[i-1]) plumb.push(x,y);
  }
  const least=Math.max(40,Math.min(w,h)*.06);
  const bins=new Uint32Array(2*(w+h)+4);
  function score(angle){ // the better the edges line up, the higher
    const c=Math.cos(angle*Math.PI/180),s=Math.sin(angle*Math.PI/180);
    let sum=0;
    for(const [points,a,b] of [[level,-s,c],[plumb,c,s]]){
      bins.fill(0);
      for(let i=0;i<points.length;i+=2) bins[Math.round(points[i]*a+points[i+1]*b)+w+h]++;
      for(const n of bins) if(n>=least) sum+=n*n;
    }
    return sum;
  }
  const best=(from,to,step)=>{
    let top=[0,0];
    for(let a=from;a<=to+1e-9;a+=step){const n=score(a);if(n>top[1]) top=[a,n];}
    return top;
  };
  const [rough,n]=best(-5,5,.1);
  if(!n) return 0;
  const [tilt,m]=best(rough-.1,rough+.1,.02);
  return Math.abs(tilt)>=.2&&m>score(0)*1.3?tilt:0;
}

// The same picture turned back, on a sheet large enough for its corners.
async function levelImage(source,tilt){
  const a=-tilt*Math.PI/180,c=Math.abs(Math.cos(a)),s=Math.abs(Math.sin(a)),W=source.naturalWidth,H=source.naturalHeight;
  const width=W*c+H*s,height=W*s+H*c,fit=Math.min(1,Math.sqrt(15.9e6/(width*height))); // the most an editor file may hold
  const canvas=document.createElement('canvas');
  canvas.width=Math.floor(width*fit);
  canvas.height=Math.floor(height*fit);
  const ctx=canvas.getContext('2d');
  // Fill the new corners with the shade of the paper: the most common one along the edge of the scan.
  const strip=document.createElement('canvas');
  strip.width=strip.height=64;
  const look=strip.getContext('2d');
  look.drawImage(source,0,0,64,64);
  const px=look.getImageData(0,0,64,64).data,count=new Map();
  for(let i=0;i<64*64;i++) if(i<64||i>=63*64||i%64===0||i%64===63){
    const key=[0,1,2].map(k=>px[i*4+k]&248).join();
    count.set(key,(count.get(key)||0)+1);
  }
  ctx.fillStyle='rgb('+[...count].sort((p,q)=>q[1]-p[1])[0][0]+')';
  ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.translate(canvas.width/2,canvas.height/2);
  ctx.rotate(a);
  ctx.scale(fit,fit);
  ctx.drawImage(source,-W/2,-H/2);
  let data=source.src.startsWith('data:image/jpeg')?canvas.toDataURL('image/jpeg',.92):canvas.toDataURL('image/png');
  if(data.length>20e6) data=canvas.toDataURL('image/jpeg',.9);
  const image=new Image();
  image.src=data;
  await image.decode();
  return {image,width:canvas.width/fit}; // the width in pixels of the scan, for the scale
}
