// Sample the upper, lower and central parts independently. A small accent
// should not tint the entire floor. Deterministic seeds keep retries stable.
function photoPalette(data,w,h,keys){
  const distance=(a,b)=>2*(a[0]-b[0])**2+4*(a[1]-b[1])**2+3*(a[2]-b[2])**2;
  const hex=rgb=>'#'+rgb.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('');
  const rgb=color=>color.slice(1).match(/../g).map(v=>parseInt(v,16));
  const points=[];
  for(let i=0;i<w*h;i++){
    const [r,g,b,a]=data.subarray(i*4,i*4+4);
    if(a>=128)points.push({color:[r,g,b],y:(Math.floor(i/w)+.5)/h});
  }
  if(!points.length)throw Error('The photo is empty.');
  const centres=[points[Math.floor(points.length/2)].color];
  for(let i=1;i<6;i++){
    let best,far=1600;
    for(const {color} of points){
      const d=Math.min(...centres.map(c=>distance(c,color)));
      if(d>far){best=color;far=d;}
    }
    if(!best)break;
    centres.push(best);
  }
  let bins;
  for(let pass=0;pass<8;pass++){
    bins=centres.map(()=>({sum:[0,0,0],n:0,top:0,base:0,middle:0}));
    for(const {color,y} of points){
      let j=0;
      for(let k=1;k<centres.length;k++)if(distance(color,centres[k])<distance(color,centres[j]))j=k;
      const bin=bins[j];
      color.forEach((v,k)=>bin.sum[k]+=v);
      bin.n++;
      if(y<.42)bin.top++;
      if(y>.73)bin.base++;
      if(y>.32&&y<.78)bin.middle++;
    }
    bins.forEach(({sum,n},i)=>{if(n)centres[i]=sum.map(v=>v/n);});
  }
  const choices=bins.map((b,i)=>({...b,color:centres[i]})).filter(b=>b.n);
  const best=score=>choices.reduce((a,b)=>score(b)>score(a)?b:a);
  const wall=best(b=>b.top+.04*b.n),floor=best(b=>b.base+.04*b.n);
  const fabric=best(b=>(b.middle+.04*b.n)*(b===floor||b===wall ? .35 : 1));
  const wood=best(({n,color:[r,g,b]})=>Math.sqrt(n)*(r>=g&&g>b&&r-b>18?4:1));
  const score=k=>{
    const {finishes:f,palette:p}=collectionTheme(k);
    return distance(wall.color,rgb(f.wall.color))+distance(floor.color,rgb(f.floor.color))+
      distance(fabric.color,rgb(p.fabric))+distance(wood.color,rgb(p.oak))*.5;
  };
  const key=keys.reduce((a,b)=>score(a)<=score(b)?a:b);
  return {style:collectionTitle(key),material:collectionTheme(key).finishes.floor.kind,
    wall:hex(wall.color),floor:hex(floor.color),fabric:hex(fabric.color),wood:hex(wood.color)};
}

const photoRoles=['wall','floor','wood','fabric'];
function photoTheme(key,match){
  const theme=collectionTheme(key);
  if(!match)return theme;
  return {...theme,finishes:{...theme.finishes,wall:{...theme.finishes.wall,color:match.wall},
    floor:{...presetFinish(match.material),color:match.floor}},
    palette:{...theme.palette,oak:match.wood,fabric:match.fabric}};
}

// Only change named material channels. Preserve custom finishes and anonymous
// model parts, whose purpose cannot be inferred from an image.
function photoColours(record,match){
  const obj=record.obj;
  if(!canColour(obj)||obj.parametric)return;
  const colors={...obj.colors};
  let changed=false;
  for(const [part] of pieceColours(record)){
    if(obj.finishes?.[part])continue;
    const value=['oak','oakP','oakD','door','shelf'].includes(part)?match.wood:
      ['fabric','leather','rug'].includes(part)?match.fabric:null;
    if(value&&colors[part]!==value){colors[part]=value;changed=true;}
  }
  if(changed)return ()=>{obj.colors=colors;};
}

function setupReference(keys,update){
  const dialog=$('roomStyling'),file=$('lookFile'),preview=$('lookPhoto'),panel=$('lookPanel');
  const status=$('lookStatus'),ai=$('lookAI'),remove=$('lookRemove'),replace=$('lookExisting');
  let version=0,match;
  const current=()=>match;
  const reset=()=>{
    version++;
    match=null;file.value='';replace.checked=false;
    panel.hidden=true;status.textContent='';
    preview.width=preview.height=0;
    ai.disabled=false;
  };
  reset();
  dialog.onclose=reset;
  $('lookChoose').onclick=()=>file.click();
  remove.onclick=()=>{reset();update();};
  ai.hidden=!DATA.studio?.assistant;
  $('lookPrivacy').hidden=ai.hidden;
  function accept(proposal,message){
    const key=keys.find(k=>collectionTitle(k)===proposal?.style);
    if(!key||!['wood','tile','concrete','carpet','marble'].includes(proposal.material)||
        photoRoles.some(k=>!/^#[0-9a-f]{6}$/i.test(proposal[k])))throw Error('Invalid photo proposal.');
    match=proposal;
    for(const role of photoRoles)$('look-'+role).value=match[role];
    $('lookMaterial').value=match.material;
    panel.hidden=false;
    status.textContent=message+' · '+match.style;
    update(key);
  }
  function revise(){
    if(!match)return;
    version++;ai.disabled=false;
    for(const role of photoRoles)match[role]=$('look-'+role).value;
    match.material=$('lookMaterial').value;
    status.textContent='Custom palette';
    update();
  }
  for(const role of photoRoles)$('look-'+role).onchange=revise;
  $('lookMaterial').onchange=replace.onchange=revise;
  file.onchange=async()=>{
    const photo=file.files[0];
    if(!photo)return;
    reset();update();
    const ticket=version;
    if(!['image/png','image/jpeg','image/webp'].includes(photo.type)||photo.size>16*1024*1024){
      status.textContent='Choose a JPEG, PNG or WebP photo up to 16 MB.';return;
    }
    status.textContent='Matching photo colours…';
    const url=URL.createObjectURL(photo);
    try{
      const image=new Image();
      image.src=url;await image.decode();
      if(ticket!==version||!dialog.open)return;
      const w=image.naturalWidth,h=image.naturalHeight;
      if(Math.min(w,h)<8||Math.max(w,h)>16*Math.min(w,h))throw Error('Check image size.');
      const draw=(canvas,size)=>{
        const scale=Math.min(1,size/Math.max(w,h));
        canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
        const ctx=canvas.getContext('2d');
        ctx.drawImage(image,0,0,canvas.width,canvas.height);
        return ctx;
      };
      const sample=document.createElement('canvas'),ctx=draw(sample,72);
      const colors=photoPalette(ctx.getImageData(0,0,sample.width,sample.height).data,sample.width,sample.height,keys);
      draw(preview,512);
      accept(colors,'Offline colour match');
    }catch{
      if(ticket===version)status.textContent='Could not read that photo. Try a different room image.';
    }finally{URL.revokeObjectURL(url);}
  };
  ai.onclick=async()=>{
    if(!match||ai.disabled||!DATA.studio?.assistant)return;
    const ticket=++version;
    ai.disabled=true;status.textContent='Analysing style and materials…';
    try{
      let image;
      for(const quality of [.83,.62,.4,.24]){
        image=preview.toDataURL('image/jpeg',quality).split(',')[1];
        if(image.length<=61440)break;
      }
      if(image.length>61440)throw Error('Image too large.');
      const response=await studioRequest('design',JSON.stringify({task:'makeover',image}));
      const proposal=await response.json();
      if(ticket===version&&dialog.open)accept(proposal,'Vision match');
    }catch{
      if(ticket===version)status.textContent='No vision match. Check your Ollama vision model. Your palette is unchanged.';
    }finally{if(ticket===version)ai.disabled=false;}
  };
  return current;
}
