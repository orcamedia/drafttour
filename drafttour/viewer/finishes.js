// Shared by the editor, offline tours and Studio. One repeat is measured in metres.
const finishPresets={
  paint:['Paint','#ede6d9',1,.9], wood:['Oak','#cb9b68',2,.52],
  marble:['Marble','#eeeae3',1.5,.24], tile:['Tile','#9ab5b2',.6,.32],
  carpet:['Carpet','#8795a4',.45,1], concrete:['Concrete','#b8b5ae',2,.92]
};
const finishPatterns=new Map();
function finishPattern(kind){
  if(finishPatterns.has(kind)) return finishPatterns.get(kind);
  const c=document.createElement('canvas'), n=512;
  c.width=c.height=n;
  const g=c.getContext('2d');
  let seed=37;
  const random=()=> (seed=seed*16807%2147483647)/2147483647;
  g.fillStyle='#fff';g.fillRect(0,0,n,n);
  if(kind==='wood'){
    for(let y=0;y<n;y+=32){
      const offset=Math.floor(random()*256);
      g.fillStyle='rgba(96,48,12,'+random()*.22+')';g.fillRect(0,y,n,32);
      for(let i=0;i<28;i++){
        const v=y+random()*32, bend=random()*7-3.5;
        g.strokeStyle='rgba(95,52,23,'+random()*.22+')';
        g.beginPath();g.moveTo(0,v);g.bezierCurveTo(170,v+bend,342,v-bend,n,v);g.stroke();
      }
      g.fillStyle='#4a260d88';g.fillRect(0,y,n,1);
      for(const x of [offset,offset+256]) g.fillRect(x,y,1,32);
    }
  }else if(kind==='marble'){
    // Periodic veins wrap continuously across neighbouring repeats.
    const pixels=g.createImageData(n,n), tau=2*Math.PI;
    for(let y=0;y<n;y++) for(let x=0;x<n;x++){
      const u=x*tau/n,v=y*tau/n;
      const wave=u+v+.45*Math.sin(3*u-v)+.21*Math.sin(5*v+u)+.06*Math.cos(19*u+8*v)+.022*Math.sin(51*v-u);
      const vein=Math.abs(Math.sin(wave+random()*.034));
      const tone=255-82*Math.exp(-vein*36)-30*Math.exp(-vein*5)-random()*6;
      pixels.data.set([tone,tone,tone,255],4*(y*n+x));
    }
    g.putImageData(pixels,0,0);
  }else if(kind==='stripes'){
    // Wallpapers: one repeat is two stripes, a diamond of trellis, a width of woven grass or a scatter of leaves.
    g.fillStyle='#d6d6d6';g.fillRect(0,0,n/2,n);
    for(let i=0;i<12000;i++){g.fillStyle='rgba(40,35,30,'+random()*.07+')';g.fillRect(random()*n,random()*n,1,3);}
  }else if(kind==='lattice'){
    g.strokeStyle='#bcbcbc';g.lineWidth=9;g.beginPath();
    g.moveTo(0,0);g.lineTo(n,n);g.moveTo(n,0);g.lineTo(0,n);g.stroke();
    g.fillStyle='#a9a9a9';
    for(const [x,y] of [[0,0],[n,0],[0,n],[n,n],[n/2,n/2]]){g.beginPath();g.arc(x,y,15,0,7);g.fill();}
  }else if(kind==='grasscloth'){
    for(let y=0;y<n;y+=2){g.fillStyle='rgba(60,50,38,'+(.04+random()*.2)+')';g.fillRect(0,y,n,1+random());}
    for(let i=0;i<2600;i++){
      const x=random()*n,y=random()*n,w=20+random()*90;
      g.fillStyle='rgba(60,50,38,'+random()*.16+')';g.fillRect(x,y,w,1.5);g.fillRect(x-n,y,w,1.5);
    }
  }else if(kind==='leaves'){
    for(let i=0;i<34;i++){
      const x=random()*n,y=random()*n,s=26+random()*22,turn=random()*6.283,tone=random()>.5?'#c2c2c2':'#d8d8d8';
      for(const dx of [-n,0,n]) for(const dy of [-n,0,n]){
        g.save();g.translate(x+dx,y+dy);g.rotate(turn);
        g.fillStyle=tone;g.beginPath();g.moveTo(0,-s);g.quadraticCurveTo(s*.62,0,0,s);g.quadraticCurveTo(-s*.62,0,0,-s);g.fill();
        g.strokeStyle='#ffffffaa';g.lineWidth=1.5;g.beginPath();g.moveTo(0,-s*.8);g.lineTo(0,s*.9);g.stroke();
        g.restore();
      }
    }
  }else{
    const tufts=kind==='carpet';
    for(let i=0;i<(tufts?80000:42000);i++){
      g.fillStyle='rgba(40,35,30,'+random()*(tufts?.42:.18)+')';
      g.fillRect(random()*n,random()*n,tufts?2:1,tufts?4:2);
    }
    if(kind==='tile'){
      g.lineWidth=6;g.strokeStyle='#777';g.strokeRect(0,0,n,n);
    }
  }
  finishPatterns.set(kind,c);
  return c;
}
// The width sets the real-world repeat. Preserve the photograph's aspect
// ratio when the image decodes, including edits made while it was loading.
function finishRepeat(map,width){
  const image=map.image,ratio=image?.height?image.width/image.height:1;
  map.repeat.set(1/width,ratio/width);
}
function finishOptions(T,s,redraw){
  const {kind,color,scale,rotation}=s;
  const options={color,roughness:finishPresets[kind]?.[3]??.75};
  if(kind==='paint') return options;
  const map=kind==='custom'?new T.TextureLoader().load(s.image,texture=>{finishRepeat(texture,1/texture.repeat.x);redraw();}):new T.CanvasTexture(finishPattern(kind));
  map.colorSpace=T.SRGBColorSpace;
  map.wrapS=map.wrapT=T.RepeatWrapping;
  finishRepeat(map,scale);
  map.rotation=rotation*Math.PI/180;
  return {...options,map};
}

// Project world coordinates onto each face, keeping grain aligned across openings.
function finishUV(T,geo){
  const {position:p,normal:n}=geo.attributes,uv=[];
  for(let i=0;i<p.count;i++){
    const x=p.getX(i),y=p.getY(i),z=p.getZ(i);
    if(Math.abs(n.getY(i))>.5) uv.push(x,-z);
    else uv.push(x*n.getZ(i)-z*n.getX(i),y);
  }
  geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
  return geo;
}
