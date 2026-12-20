// Work in pixels until the final conversion. Both scans use u along a wall,
// v across it. Downsample large scans to bound the work in the offline editor.
function readInk(image,threshold){
  const ratio=Math.min(1,2048/Math.max(image.naturalWidth,image.naturalHeight));
  const canvas=document.createElement('canvas');
  const w=canvas.width=Math.max(1,Math.round(image.naturalWidth*ratio));
  const h=canvas.height=Math.max(1,Math.round(image.naturalHeight*ratio));
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='white';
  ctx.fillRect(0,0,w,h);
  ctx.drawImage(image,0,0,w,h);
  const rgba=ctx.getImageData(0,0,w,h).data;
  return {ink:findInk(rgba,threshold),faint:threshold<210?findInk(rgba,210):null,w,h}; // steps are often light grey
}
function detectImage(image,scale,threshold,{ink,faint,w,h}=readInk(image,threshold)){
  return detectPlan(ink,w,h,image.naturalWidth*scale/w,image.naturalHeight*scale/h,faint);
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

function detectPlan(ink,w,h,sx,sy=sx,faint=null){
  const steps=scanStairs(ink,w,h,sx,sy,faint), walls=detectWalls(steps.ink,w,h,sx,sy);
  return Object.assign(walls,{stairs:steps.finish(walls)});
}
function detectWalls(ink,w,h,sx,sy){
  const walls=scanWalls(ink,w,h,sx,sy), slants=findSlants(ink,w,h,(sx+sy)/2,walls);
  if(!slants.length) return walls;
  // Beside an angled wall a straight one ends at an angle as well. Read them again with that in mind.
  const again=scanWalls(ink,w,h,sx,sy,{bevelled:true}).filter(({at:[a,b,c,d]})=>{
    const t=Math.min(c-a,d-b), inside=[.1,.3,.5,.7,.9].filter(f=>{ // a piece of an angled wall
      const p=c-a>d-b?[a+(c-a)*f,(b+d)/2]:[(a+c)/2,b+(d-b)*f];
      return slants.some(s=>{
        const {along,l,off}=beside(p,...s.path);
        return along>-t&&along<l+t&&off<(s.thickness+t)/2;
      });
    });
    return inside.length<4;
  });
  return [...again,...findSlants(ink,w,h,(sx+sy)/2,again)];
}

// slanted: the picture was turned, read only what runs across. bevelled: the ends of a wall may be cut at an angle.
function scanWalls(ink,w,h,sx,sy,{slanted=false,bevelled=slanted}={}){
  const walls=[];
  for(const vertical of slanted?[false]:[false,true]){
    const [length,depth,mm,across]=vertical?[h,w,sy,sx]:[w,h,sx,sy];
    const pixel=(u,v)=>u>=0&&u<length&&v>=0&&v<depth&&ink[vertical?u*w+v:v*w+u];
    const box=(a,b,c,d)=>(vertical?[b*across,a*mm,d*across,c*mm]:[a*mm,b*across,c*mm,d*across]).map(Math.round);
    const minRun=Math.max(10,Math.ceil((slanted?300:450)/mm)), minBand=Math.max(3,Math.ceil(65/across));
    const jitter=Math.max(1,Math.round(30/mm));
    // Group long runs with matching ends. Thin glazing lines may bridge a gap
    // for a few rows, so allow a break within an otherwise solid wall band.
    let active=[];
    const bands=[],strokes=[];
    // A window line that runs on leaves no empty rows in the wall. Between two outlines they are empty.
    const inked=(r,v)=>{
      for(let y=r.d;y<v;y++) if([.2,.4,.6,.8].filter(f=>pixel(Math.round(r.a2+(r.c2-r.a2)*f),y)).length<3) return false;
      return true;
    };
    function finish(r){
      if(bevelled){r.a=Math.round((r.a+r.a2)/2);r.c=Math.round((r.c+r.c2)/2);}
      if(slanted&&r.d-r.b>2){r.b++;r.d--;}
      const thick=r.d-r.b;
      if(slanted&&r.n<thick*.6&&r.lines.length>1&&strokes.length<2500){ // two edges with nothing between them
        for(const [b,d] of r.lines) strokes.push({a:r.a,b,c:r.c,d,n:d-b});
        return;
      }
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
        if(v-r.d<=Math.max(2,Math.round((slanted?90:40)/across))) return true;
        finish(r);
        return false;
      });
      for(let u=0;u<length;){
        if(!pixel(u,v)){u++;continue;}
        const a=u;
        while(u<length&&pixel(u,v)) u++;
        if(u-a<minRun) continue;
        const match=active.find(r=>Math.abs(r.a-a)<=jitter&&Math.abs(r.c-u)<=jitter)||
          bevelled&&active.find(r=>{
            const step=jitter+(v-r.d+1)*6;
            return inked(r,v)&&Math.abs(r.a2-a)<=step&&Math.abs(r.c2-u)<=step;
          });
        if(match){
          if(v>match.d) match.lines.push([v,v+1]);
          else match.lines.at(-1)[1]=v+1;
          match.d=v+1;match.n++;match.a2=a;match.c2=u;}
        else active.push({a,b:v,c:u,d:v+1,n:1,a2:a,c2:u,lines:[[v,v+1]]});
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
      if(p.used||(p.c-p.a)*mm<(slanted?400:800)) continue;
      for(let j=i+1;j<strokes.length;j++){
        const q=strokes[j],thick=q.d-p.b;
        if((q.b-p.b)*across>400) break;
        if(q.used||thick<minBand||thick*across>400||q.b<=p.d) continue;
        const tolerance=thick*across/mm+jitter;
        if(Math.abs(p.a-q.a)>tolerance||Math.abs(p.c-q.c)>tolerance) continue;
        const a=Math.min(p.a,q.a),c=Math.max(p.c,q.c);
        if((c-a)*mm<thick*across*(slanted?2.5:4)) continue;
        if(slanted&&strokes.filter(r=>r!==p&&r!==q&&(r.d<p.b||r.b>q.d)&&r.b>p.b-2*thick&&r.d<q.d+2*thick&&
          Math.min(r.c,c)-Math.max(r.a,a)>.6*(c-a)).length>1) continue; // a pattern or steps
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
      // In a turned picture the outer ones can lie just beside the wall that was read.
      let lines=0,previous=false,first=b,last=d;
      const margin=slanted?Math.max(1,Math.round(45/across)):1;
      for(let v=b-margin;v<d+margin;v++){
        let hits=0;
        for(let u=a;u<c;u++) hits+=Number(pixel(u,v));
        const line=hits>=gap*.7;
        if(line&&!previous) lines++;
        if(line){first=Math.min(first,v+1);last=Math.max(last,v);}
        previous=line;
      }
      if(lines>=2) return {kind:'windows',at,first,last};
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
        const {first,last,...o}=found;
        if(slanted&&first<last){r.b=first;r.d=last;}
        openings.push(o);
        end=next.c;
        next.used=true;
      }
      walls.push({at:box(r.a,r.b,end,r.d),openings});
    }
  }
  return walls;
}

function selectedGeometry(matches){
  const geometry={walls:[],doors:[],windows:[],stairs:(matches.stairs||[]).filter(s=>!s.excluded)};
  for(const wall of matches){
    if(wall.excluded) continue;
    geometry.walls.push(wall.at||{path:wall.path,thickness:wall.thickness});
    for(const {kind,excluded,...opening} of wall.openings){
      if(!excluded) geometry[kind].push(opening);
    }
  }
  return geometry;
}

function reviewDetection(){
  const matches=pendingFile?.matches;
  $('reviewDetection').hidden=!matches;
  $('detect').textContent=matches?'Scan again':'Detect walls, doors, windows & stairs';
  if(!matches) return;
  const {walls,doors,windows,stairs}=selectedGeometry(matches);
  const count=(rows,label)=>rows.length+' '+label+(rows.length===1?'':'s');
  $('matchCount').textContent=matches.length?
    [count(walls,'wall'),count(doors,'door'),count(windows,'window'),...(matches.stairs?.length?[count(stairs,'staircase')]:[])].join(' · '):
    'No matches. Check the scale, change the ink threshold or trace manually.';
  const overlay=[];
  function mark(object,index,kind,hidden){
    const color={walls:'#008679',doors:'#ec6500',windows:'#245bff'}[kind];
    const title=kind==='doors'?'Door · swings '+object.swing+' · hinge '+object.hinge:kind==='walls'?'Wall':'Window';
    const {at,path,line,thickness:t}=object, [p,q]=path||[line?.slice(0,2),line?.slice(2)];
    const shape=at?`rect x="${at[0]}" y="${at[1]}" width="${at[2]-at[0]}" height="${at[3]-at[1]}"`:
      `polygon points="${posedBox([...p,heading(p,q)],[0,-t/2,Math.hypot(q[0]-p[0],q[1]-p[1]),t/2]).join(' ')}"`;
    overlay.push(`<${shape} data-match="${index}"
      fill="${color}" fill-opacity="${hidden ? .06 : .72}" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"
      ${hidden?'stroke-dasharray="3 3"':''}><title>${title}</title></${at?'rect':'polygon'}>`);
  }
  matches.forEach((wall,i)=>mark(wall,i,'walls',wall.excluded));
  matches.forEach((wall,i)=>{
    if(!wall.excluded) wall.openings.forEach((o,j)=>mark(o,i+':'+j,o.kind,o.excluded));
  });
  matches.stairs?.forEach((s,i)=>{ // the walking line, with an arrow pointing up
    const [x,y,b,d]=s.at;
    let way='',ring=[[x,y],[b,y],[b,d],[x,d]];
    if(!s.unknown) try{const made=staircase(s,3000);ring=made.hole;way=made.symbol.slice(s.shape==='straight'?-3:s.shape==='u'?-7:-6).map(([x,y,b,d])=>'M'+x+' '+y+'L'+b+' '+d).join('');}catch{}
    overlay.push(`<polygon data-match="s:${i}" points="${ring.join(' ')}" fill="#8b3fc6" fill-opacity="${s.excluded?.06:.3}" stroke="#8b3fc6" stroke-width="2" vector-effect="non-scaling-stroke" ${s.excluded?'stroke-dasharray="3 3"':''}><title>Stairs · ${s.unknown?s.note:(s.sure?'up':'check which way is up:')+' '+s.up}</title></polygon>`+
      (s.excluded?'':`<path d="${way}" fill="none" stroke="#5d1c90" stroke-width="3" vector-effect="non-scaling-stroke" pointer-events="none"/>`));
  });
  $('paper').insertAdjacentHTML('beforeend','<g transform="scale('+(1/pendingFile.scale)+')">'+overlay.join('')+'</g>');
}

function setupDetection(){
  const find=read=>{
    const scale=importSpec().reference.mm_per_px;
    pendingFile.matches=detectImage(pendingFile.image,scale,+$('ink').value,read);
    pendingFile.scale=scale;
    previewImport();
  };
  $('detect').onclick=async()=>{
    const file=pendingFile;
    try{
      importSpec(); // the scale has to be set
      const read=readInk(file.image,+$('ink').value), tilt=file.level?0:tiltOf(read.ink,read.w,read.h);
      if(!tilt) return find(read);
      $('detect').disabled=true;
      const level=await levelImage(file.image,tilt);
      if(pendingFile!==file) return; // another file was chosen meanwhile
      const {mm_per_px}=importSpec().reference;
      Object.assign(file,{image:level.image,level:true,tilt});
      calibration=[];
      $('known').value=Number((mm_per_px*level.width).toFixed(2));
      find();
    }catch(e){if(pendingFile===file){$('detect').disabled=false;$('importError').textContent=e.message;}}
  };
  $('manualTrace').onclick=()=>{delete pendingFile.matches;previewImport();};
}
