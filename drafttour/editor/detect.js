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
  const grey=new Uint8Array(w*h);
  for(let k=0;k<w*h;k++) grey[k]=rgba[4*k]*.299+rgba[4*k+1]*.587+rgba[4*k+2]*.114;
  return {ink:findInk(rgba,threshold),faint:threshold<210?findInk(rgba,210):null,dark:findInk(rgba,140),grey,w,h}; // steps and windows are often light grey
}
function detectImage(image,scale,threshold,{ink,faint,dark,grey,w,h}=readInk(image,threshold)){
  const sx=image.naturalWidth*scale/w, sy=image.naturalHeight*scale/h, walls=detectPlan(ink,w,h,sx,sy,faint,dark);
  if(grey) faceWalls(walls,grey,w,h,sx,sy);
  return walls;
}
// Wall faces where the drawing puts them. Ink read by a threshold also takes the soft pixels beside a wall and
// counts whole pixels, which made each wall a pixel or two larger than the sizes drawn for it. A wall drawn with
// a darker outline has its face in the middle of that line, as the ends of a size line are in the middle of
// theirs. A solid wall has its face at the edge of its ink, with the share of the soft pixel beside it.
// Faces where ink goes on, as where walls meet, stay as they are. Openings in the wall keep to its faces.
function faceWalls(walls,grey,w,h,sx,sy){
  const moves=[], kept=[]; // faces that moved, and faces that stayed because ink goes on beyond them
  for(const wall of walls){
    if(!wall.at) continue;
    const old=wall.at, px=[old[0]/sx,old[1]/sy,old[2]/sx,old[3]/sy], next=old.slice();
    for(const side of [0,1,2,3]){
      const upright=side%2===0, edge=Math.round(px[side]), [lo,hi]=upright?[px[1],px[3]]:[px[0],px[2]];
      if(hi-lo<4) continue;
      const pixel=(k,along)=>{ // the k-th pixel inwards from this face; -1 is the one outside
        const p=side<2?edge+k:edge-1-k, [u,v]=upright?[p,along]:[along,p];
        return u>=0&&v>=0&&u<w&&v<h?grey[v*w+u]:255;
      };
      const steps=[];
      for(let t=lo+(hi-lo)*.15;t<hi-(hi-lo)*.15;t+=Math.max(1,(hi-lo)/40)){
        const along=Math.floor(t), outside=Math.max(pixel(-1,along),pixel(-2,along)), inside=Math.min(pixel(0,along),pixel(1,along),pixel(2,along));
        if(outside-inside<80) continue; // no paper beside it, or none of the wall here
        const half=(outside+inside)/2;
        let k=0;
        while(k<3&&pixel(k,along)>half) k++;
        if(k>=3) continue;
        const line=pixel(k,along), fill=Math.min(pixel(k+2,along),pixel(k+3,along)) ;
        if(line<Math.max(pixel(k+2,along),pixel(k+3,along))-25&&line<=fill) steps.push(k+.5); // an outline: its middle
        else{
          const soft=pixel(k-1,along), share=Math.min(1,Math.max(0,(outside-soft)/Math.max(1,outside-line)));
          steps.push(k-share); // solid: its edge, and as much of the soft pixel as it covers
        }
      }
      if(steps.length<3){kept.push({wall,side});continue;}
      steps.sort((a,b)=>a-b);
      const k=steps[steps.length>>1];
      next[side]=Math.round((side<2?edge+k:edge-k)*(upright?sx:sy));
    }
    if(next[2]-next[0]<1||next[3]-next[1]<1) continue;
    for(const side of [0,1,2,3]) if(next[side]!==old[side]) moves.push({wall,side,old:old[side],now:next[side]});
    for(const o of wall.openings||[]) if(o.at) o.at=o.at.map((v,k)=>v===old[k]?next[k]:v);
    wall.was=old;wall.at=next;
  }
  // A wall that runs into another keeps meeting it: its end follows the face it ends on.
  for(const {wall,side} of kept){
    if(!wall.was) wall.was=wall.at.slice();
    const k=side%2, reach=1.5*(k?sy:sx), [lo,hi]=k?[wall.was[0],wall.was[2]]:[wall.was[1],wall.was[3]];
    const near=moves.filter(m=>m.wall!==wall&&m.side%2===k&&Math.abs(m.old-wall.was[side])<=reach&&
      (k?m.wall.was[0]<=hi&&lo<=m.wall.was[2]:m.wall.was[1]<=hi&&lo<=m.wall.was[3]));
    const face=near.find(m=>m.side!==side)||near.find(m=>m.side===side); // the face it ends on, or one it runs on from
    if(face) wall.at[side]=face.now;
  }
  for(const wall of walls) delete wall.was;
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

function detectPlan(ink,w,h,sx,sy=sx,faint=null,dark=null){
  const steps=scanStairs(ink,w,h,sx,sy,faint), walls=detectWalls(steps.ink,w,h,sx,sy,steps.faint), stairs=steps.finish(walls);
  if(dark||faint) walls.push(...glazedSides(steps.faint||steps.ink,w,h,sx,sy,walls));
  leaveOut(walls);
  if(dark) walls.push(...findGlass(dark,steps.ink,steps.faint||steps.ink,w,h,sx,sy,walls));
  return Object.assign(walls,{stairs,wallPixels:usualWall(ink,w,h),pixel:(sx+sy)/2});
}
// Letters and furniture can look like a short wall. They start out excluded, one click brings them back.
function leaveOut(walls){
  const main=building(walls);
  if(main.length<4) return;
  const [a,b]=[0,1].map(k=>Math.min(...main.map(q=>q[k]))), [c,d]=[2,3].map(k=>Math.max(...main.map(q=>q[k])));
  for(const wall of walls){
    if(!wall.at||main.includes(wall.at)) continue;
    const [x,y,r,f]=wall.at;
    if(Math.max(r-x,f-y)<2500&&(wall.hollow&&!wall.openings.length||r<a||x>c||f<b||y>d)) wall.excluded=true;
  }
}
function detectWalls(ink,w,h,sx,sy,faint){
  const walls=scanWalls(ink,w,h,sx,sy,{faint}), slants=findSlants(ink,w,h,(sx+sy)/2,walls);
  if(!slants.length) return walls;
  // Beside an angled wall a straight one ends at an angle as well. Read them again with that in mind.
  const again=scanWalls(ink,w,h,sx,sy,{bevelled:true,faint}).filter(({at:[a,b,c,d]})=>{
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
function scanWalls(ink,w,h,sx,sy,{slanted=false,bevelled=slanted,faint=null}={}){
  const walls=[];
  for(const vertical of slanted?[false]:[false,true]){
    const [length,depth,mm,across]=vertical?[h,w,sy,sx]:[w,h,sx,sy];
    const pixel=(u,v)=>u>=0&&u<length&&v>=0&&v<depth&&ink[vertical?u*w+v:v*w+u];
    const soft=faint?(u,v)=>u>=0&&u<length&&v>=0&&v<depth&&faint[vertical?u*w+v:v*w+u]:pixel;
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
        bands.push({a,b:p.b,c,d:q.d,hollow:true});
        q.used=true;
        break;
      }
    }

    function opening(a,c,b,d,strict=false){
      const gap=c-a;
      if(gap*mm<350||gap*mm>7000||gap<6) return;
      const at=box(a,b,c,d);
      // Two distinct strokes crossing the gap indicate glazing.
      // In a turned picture the outer ones can lie just beside the wall that was read.
      let lines=0,first=b,last=d;
      const margin=slanted?Math.max(1,Math.round(45/across)):1;
      for(const inked of soft===pixel?[pixel]:[pixel,soft]){
        if(lines>=2) break;
        let previous=false;
        lines=0;
        for(let v=b-margin;v<d+margin;v++){
          let hits=0;
          for(let u=a;u<c;u++) hits+=Number(inked(u,v));
          const line=hits>=gap*(gap*mm>3600?.85:.7);
          if(line&&!previous) lines++;
          if(line){first=Math.min(first,v+1);last=Math.max(last,v);}
          previous=line;
        }
      }
      if(lines===2&&!slanted&&gap*mm>=1100){ // the threshold of a wide door can look like a window
        const slides=slidingDoor(soft,a,c,b,d,mm,across,vertical), wide=doubleDoor(soft,a,c,b,d,mm,across,vertical)||slides?.double&&slides;
        if(wide) return {kind:'doors',at,...wide};
      }
      if(lines>=2) return {kind:'windows',at,first,last};
      const door=swingDoor(pixel,a,c,b,d,mm,across,vertical,strict)||doubleDoor(soft,a,c,b,d,mm,across,vertical)||(slanted?null:slidingDoor(soft,a,c,b,d,mm,across,vertical));
      return door&&gap*mm>=550?{kind:'doors',at,...door}:undefined;
    }
    // A short piece of solid wall between openings, or the side of a wall that crosses here.
    const solid=(u,b,d)=>{let n=0;for(let v=b;v<d;v++) n+=Number(!!pixel(u,v));return n>=(d-b)*.75;};
    function post(r,from,step){
      const most=7000/mm, least=Math.max(3,60/mm);
      for(let n=0;n<most;n++){
        const u=from+step*n;
        if(u<0||u>=length) return null;
        if(!solid(u,r.b,r.d)) continue;
        let m=1;
        while(solid(u+step*m,r.b,r.d)) m++;
        if(m>=least) return {near:u,far:m*mm>600?u:u+step*m};
        n+=m;
      }
      return null;
    }
    // A plan stores each wall continuously. Only bridge gaps with an
    // identified opening. Keeping the relationship makes review reversible.
    bands.sort((p,q)=>p.a-q.a);
    const aligned=Math.max(1,Math.round(35/across));
    for(const r of bands){
      if(r.used) continue;
      const openings=[];
      let end=r.c;
      const found=(a,c,strict)=>{
        const o=opening(a,c,r.b,r.d,strict);
        if(!o) return null;
        const [x,y]=[(o.at[0]+o.at[2])/2,(o.at[1]+o.at[3])/2];
        return walls.some(q=>q.openings.some(({at})=>Math.hypot((at[0]+at[2])/2-x,(at[1]+at[3])/2-y)<300))?null:o;
      };
      const plain=({first,last,...o})=>o;
      while(true){
        const short=slanted?null:post(r,end,1);
        const next=bands.find(q=>!q.used&&q.a>=end&&Math.abs(q.b-r.b)<=aligned&&Math.abs(q.d-r.d)<=aligned);
        if(short&&(!next||short.near<next.a-2)){
          const o=found(end,short.near,true);
          if(o){openings.push(plain(o));end=Math.max(short.far,short.near);continue;}
        }
        if(!next) break;
        const it=found(end,next.a);
        if(!it) break;
        const {first,last,...o}=it;
        if(slanted&&first<last){r.b=first;r.d=last;}
        openings.push(o);
        end=next.c;
        next.used=true;
      }
      for(let short;!slanted&&(short=post(r,r.a-1,-1));){ // and the other way
        const o=found(short.near+1,r.a,true);
        if(!o) break;
        openings.unshift(plain(o));
        r.a=Math.min(short.far,short.near)+1;
      }
      walls.push({at:box(r.a,r.b,end,r.d),openings,...(r.hollow?{hollow:true}:{})});
    }
  }
  return walls;
}

// How thick most of the solid walls are, in pixels: across a long dark band. 0 when there are none. Needs no scale.
function usualWall(ink,w,h){
  const count=new Map();
  for(const vertical of [false,true]){
    const [length,depth]=vertical?[h,w]:[w,h], pixel=(u,v)=>ink[vertical?u*w+v:v*w+u];
    for(let u=2;u<length;u+=3) for(let v=0;v<depth;){
      if(!pixel(u,v)){v++;continue;}
      const from=v;
      while(v<depth&&pixel(u,v)) v++;
      const thick=v-from, mid=(from+v)>>1;
      if(thick<3||thick>depth/12) continue;
      let a=u,c=u;
      while(a>0&&pixel(a-1,mid)&&u-a<8*thick) a--;
      while(c<length-1&&pixel(c+1,mid)&&c-u<8*thick) c++;
      if(c-a>=8*thick) count.set(thick,(count.get(thick)||0)+1);
    }
  }
  const all=[...count].sort((a,b)=>a[0]-b[0]), total=all.reduce((n,[,k])=>n+k,0);
  if(total*3<(w+h)/8) return 0;
  let sum=0;
  for(const [thick,n] of all) if((sum+=n)>=total/2) return thick;
  return 0;
}

function selectedGeometry(matches){
  const geometry={walls:[],doors:[],windows:[],partitions:[],stairs:(matches.stairs||[]).filter(s=>!s.excluded)};
  for(const wall of matches){
    if(wall.excluded) continue;
    if(wall.line) geometry.partitions.push({line:wall.line});
    else geometry.walls.push(wall.at||{path:wall.path,thickness:wall.thickness});
    for(const {kind,excluded,...opening} of wall.openings){
      if(!excluded) geometry[kind].push(opening);
    }
  }
  return geometry;
}

// How thick most walls are at the scale that was set, in mm. 0 when it is not known.
const usual=matches=>(matches.wallPixels||0)*(matches.pixel||0);
function reviewDetection(){
  const matches=pendingFile?.matches;
  $('reviewDetection').hidden=!matches;
  $('detect').textContent=matches?'Scan again':'Detect walls, doors, windows & stairs';
  if(!matches) return;
  const {walls,doors,windows,partitions,stairs}=selectedGeometry(matches);
  const count=(rows,label)=>rows.length+' '+label+(rows.length===1?'':'s');
  $('matchCount').textContent=matches.length?
    [count(walls,'wall'),count(doors,'door'),count(windows,'window'),...(partitions.length?[count(partitions,'glass wall')]:[]),...(matches.stairs?.length?[count(stairs,'staircase')]:[])].join(' · '):
    'No matches. Check the scale, change the ink threshold or trace manually.';
  const thick=usual(matches);
  $('scaleCheck').hidden=!thick||thick>=70&&thick<=450;
  $('scaleCheck').textContent='At this scale the walls are '+Math.round(thick)+' mm thick. That looks wrong, so check the scale: choose Clear scan & calibrate, click both ends of a written size and enter it.';
  const overlay=[];
  function mark(object,index,kind,hidden){
    const color={walls:'#008679',partitions:'#c2188f',doors:'#ec6500',windows:'#245bff'}[kind];
    const title=kind==='doors'?'Door · swings '+object.swing+' · hinge '+object.hinge:{walls:'Wall',partitions:'Glass wall',windows:'Window'}[kind];
    const {at,path,line,thickness:t=60}=object, [p,q]=path||[line?.slice(0,2),line?.slice(2)];
    const shape=at?`rect x="${at[0]}" y="${at[1]}" width="${at[2]-at[0]}" height="${at[3]-at[1]}"`:
      `polygon points="${posedBox([...p,heading(p,q)],[0,-t/2,Math.hypot(q[0]-p[0],q[1]-p[1]),t/2]).join(' ')}"`;
    overlay.push(`<${shape} data-match="${index}"
      fill="${color}" fill-opacity="${hidden ? .06 : .72}" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"
      ${hidden?'stroke-dasharray="3 3"':''}><title>${title}</title></${at?'rect':'polygon'}>`);
  }
  matches.forEach((wall,i)=>mark(wall,i,wall.line?'partitions':'walls',wall.excluded));
  matches.forEach((wall,i)=>{
    if(!wall.excluded) wall.openings.forEach((o,j)=>mark(o,i+':'+j,o.kind,o.excluded));
  });
  matches.stairs?.forEach((s,i)=>{ // the walking line, with an arrow pointing up
    const [x,y,b,d]=s.at;
    let way='',ring=[[x,y],[b,y],[b,d],[x,d]];
    if(!s.unknown) try{const made=staircase(s,3000);ring=made.hole;way=made.symbol.slice(s.shape==='straight'?-3:s.shape==='u'?-7:s.shape==='three'?-9:-6).map(([x,y,b,d])=>'M'+x+' '+y+'L'+b+' '+d).join('');}catch{}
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
