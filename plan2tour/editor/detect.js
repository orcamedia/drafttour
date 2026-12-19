// Work in pixels until the final conversion. Both scans use u along a wall,
// v across it. Downsample large scans to bound the work in the offline editor.
function detectImage(image,scale,threshold){
  const ratio=Math.min(1,2048/Math.max(image.naturalWidth,image.naturalHeight));
  const canvas=document.createElement('canvas');
  const w=canvas.width=Math.max(1,Math.round(image.naturalWidth*ratio));
  const h=canvas.height=Math.max(1,Math.round(image.naturalHeight*ratio));
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='white';
  ctx.fillRect(0,0,w,h);
  ctx.drawImage(image,0,0,w,h);
  const ink=findInk(ctx.getImageData(0,0,w,h).data,threshold);
  return detectPlan(ink,w,h,image.naturalWidth*scale/w,image.naturalHeight*scale/h);
}

// Ink is darker than the paper. On a dark background, as in a CAD program, it is
// what stands out from the most common shade, in any colour.
function findInk(rgba,threshold){
  const n=rgba.length/4, ink=new Uint8Array(n), shades=new Uint32Array(32);
  const grey=j=>rgba[j]*.299+rgba[j+1]*.587+rgba[j+2]*.114;
  const bright=j=>Math.max(rgba[j],rgba[j+1],rgba[j+2]);
  for(let j=0;j<rgba.length;j+=4) shades[grey(j)>>3]++;
  const dark=shades.indexOf(Math.max(...shades))<12;
  let paper=0;
  if(dark){
    shades.fill(0);
    for(let j=0;j<rgba.length;j+=4) shades[bright(j)>>3]++;
    paper=shades.indexOf(Math.max(...shades))*8+4;
  }
  const contrast=(255-threshold)*(255-paper)/255;
  for(let i=0;i<n;i++) ink[i]=dark?bright(i*4)-paper>contrast:grey(i*4)<threshold;
  return ink;
}

function detectPlan(ink,w,h,sx,sy=sx){
  const walls=[];
  for(const vertical of [false,true]){
    const [length,depth,mm,across]=vertical?[h,w,sy,sx]:[w,h,sx,sy];
    const pixel=(u,v)=>u>=0&&u<length&&v>=0&&v<depth&&ink[vertical?u*w+v:v*w+u];
    const box=(a,b,c,d)=>(vertical?[b*across,a*mm,d*across,c*mm]:[a*mm,b*across,c*mm,d*across]).map(Math.round);
    const minRun=Math.max(10,Math.ceil(450/mm)), minBand=Math.max(3,Math.ceil(65/across));
    const jitter=Math.max(1,Math.round(30/mm));
    // Group long runs with matching ends. Thin glazing lines may bridge a gap
    // for a few rows, so allow a break within an otherwise solid wall band.
    let active=[];
    const bands=[],strokes=[];
    function finish(r){
      const thick=r.d-r.b;
      if(thick<minBand){
        if(strokes.length<2500) strokes.push(r);
        return;
      }
      if(thick*across>550||r.n<thick*.6||(r.c-r.a)*mm<thick*across*2.5) return;
      bands.push(r);
      if(bands.length>600) throw Error('Too many marks. Crop the drawing or lower the ink threshold.');
    }
    for(let v=0;v<depth;v++){
      active=active.filter(r=>{
        if(v-r.d<=Math.max(2,Math.round(40/across))) return true;
        finish(r);
        return false;
      });
      for(let u=0;u<length;){
        if(!pixel(u,v)){u++;continue;}
        const a=u;
        while(u<length&&pixel(u,v)) u++;
        if(u-a<minRun) continue;
        const match=active.find(r=>Math.abs(r.a-a)<=jitter&&Math.abs(r.c-u)<=jitter);
        if(match){match.d=v+1;match.n++;}
        else active.push({a,b:v,c:u,d:v+1,n:1});
      }
    }
    active.forEach(finish);

    // An outlined wall has two long edges. At corners the inner edge
    // can be shorter by a wall thickness. Ignore lines crossing solid bands
    // (typically window frames) and short dimension ticks.
    strokes.sort((a,b)=>a.b-b.b);
    const solidCount=bands.length;
    for(let i=0;i<strokes.length;i++){
      const p=strokes[i];
      if(p.used||(p.c-p.a)*mm<800) continue;
      for(let j=i+1;j<strokes.length;j++){
        const q=strokes[j],thick=q.d-p.b;
        if((q.b-p.b)*across>400) break;
        if(q.used||thick<minBand||thick*across>400||q.b<=p.d) continue;
        const tolerance=thick*across/mm+jitter;
        if(Math.abs(p.a-q.a)>tolerance||Math.abs(p.c-q.c)>tolerance) continue;
        const a=Math.min(p.a,q.a),c=Math.max(p.c,q.c);
        if((c-a)*mm<thick*across*4) continue;
        if(bands.some((r,k)=>k<solidCount&&r.d>=p.b&&r.b<=q.d&&r.a<c&&r.c>a)) continue;
        bands.push({a,b:p.b,c,d:q.d});
        q.used=true;
        break;
      }
    }

    function opening(a,c,b,d){
      const gap=c-a;
      if(gap*mm<350||gap*mm>3600||gap<6) return;
      const at=box(a,b,c,d);
      // Two distinct strokes crossing the gap indicate glazing.
      let lines=0,previous=false;
      for(let v=b-1;v<=d;v++){
        let hits=0;
        for(let u=a;u<c;u++) hits+=Number(pixel(u,v));
        const line=hits>=gap*.7;
        if(line&&!previous) lines++;
        previous=line;
      }
      if(lines>=2) return {kind:'windows',at};
      if(gap*mm<550||gap*mm>1450) return;
      // Look on both sides of each jamb for a leaf and/or a quarter-circle.
      const radius=gap*mm/across;
      const tolerance=Math.max(1,Math.round(55/mm));
      let best=0,door;
      for(const first of [true,false]) for(const sign of [-1,1]){
        const pivot=first?a:c-1, edge=sign<0?b:d-1;
        let leaf=0,arc=0;
        for(let i=1;i<=12;i++){
          const f=i/14,angle=f*Math.PI/2;
          const y=Math.round(edge+sign*radius*f);
          const x=Math.round(pivot+(first?1:-1)*gap*Math.cos(angle));
          const z=Math.round(edge+sign*radius*Math.sin(angle));
          let straight=false,curved=false;
          for(let k=-tolerance;k<=tolerance;k++){
            if(pixel(pivot+k,y)) straight=true;
            if(pixel(x+k,z)||pixel(x,z+k)) curved=true;
          }
          if(straight) leaf++;
          if(curved) arc++;
        }
        const score=leaf+arc;
        if((arc>=8||leaf>=10)&&score>best){
          best=score;
          const swing=vertical?(sign<0?'left':'right'):(sign<0?'up':'down');
          const hinge=vertical?(first?'top':'bottom'):(first?'left':'right');
          door={kind:'doors',at,swing,hinge};
        }
      }
      return door;
    }
    // A plan stores each wall continuously. Only bridge gaps with an
    // identified opening. Keeping the relationship makes review reversible.
    bands.sort((p,q)=>p.a-q.a);
    const aligned=Math.max(1,Math.round(35/across));
    for(const r of bands){
      if(r.used) continue;
      const openings=[];
      let end=r.c;
      while(true){
        const next=bands.find(q=>!q.used&&q.a>=end&&Math.abs(q.b-r.b)<=aligned&&Math.abs(q.d-r.d)<=aligned);
        if(!next) break;
        const found=opening(end,next.a,r.b,r.d);
        if(!found) break;
        openings.push(found);
        end=next.c;
        next.used=true;
      }
      walls.push({at:box(r.a,r.b,end,r.d),openings});
    }
  }
  return walls;
}

function selectedGeometry(matches){
  const geometry={walls:[],doors:[],windows:[]};
  for(const wall of matches){
    if(wall.excluded) continue;
    geometry.walls.push(wall.at);
    for(const {kind,excluded,...opening} of wall.openings){
      if(!excluded) geometry[kind].push(opening);
    }
  }
  return geometry;
}

function reviewDetection(){
  const matches=pendingFile?.matches;
  $('reviewDetection').hidden=!matches;
  $('detect').textContent=matches?'Scan again':'Detect walls, doors & windows';
  if(!matches) return;
  const {walls,doors,windows}=selectedGeometry(matches);
  const count=(rows,label)=>rows.length+' '+label+(rows.length===1?'':'s');
  $('matchCount').textContent=matches.length?
    [count(walls,'wall'),count(doors,'door'),count(windows,'window')].join(' · '):
    'No matches. Check the scale, change the ink threshold or trace manually.';
  const overlay=[];
  function mark(object,index,kind,hidden){
    const [x,y,b,d]=object.at;
    const color={walls:'#008679',doors:'#ec6500',windows:'#245bff'}[kind];
    const title=kind==='doors'?'Door · swings '+object.swing+' · hinge '+object.hinge:kind==='walls'?'Wall':'Window';
    overlay.push(`<rect data-match="${index}" x="${x}" y="${y}" width="${b-x}" height="${d-y}"
      fill="${color}" fill-opacity="${hidden ? .06 : .72}" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"
      ${hidden?'stroke-dasharray="3 3"':''}><title>${title}</title></rect>`);
  }
  matches.forEach((wall,i)=>mark(wall,i,'walls',wall.excluded));
  matches.forEach((wall,i)=>{
    if(!wall.excluded) wall.openings.forEach((o,j)=>mark(o,i+':'+j,o.kind,o.excluded));
  });
  $('paper').insertAdjacentHTML('beforeend','<g transform="scale('+(1/pendingFile.scale)+')">'+overlay.join('')+'</g>');
}

function setupDetection(){
  $('detect').onclick=()=>{
    try{
      const spec=importSpec();
      const scale=spec.reference.mm_per_px;
      pendingFile.matches=detectImage(pendingFile.image,scale,+$('ink').value);
      pendingFile.scale=scale;
      previewImport();
    }catch(e){$('importError').textContent=e.message;}
  };
  $('manualTrace').onclick=()=>{delete pendingFile.matches;previewImport();};
}
