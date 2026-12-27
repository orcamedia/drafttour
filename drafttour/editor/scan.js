// Calibrate one plane in a perspective photo. Solve the eight coefficients
// of the image-to-floor homography with a fixed bottom-right entry of 1.
function photoFloor(points,width,depth){
  if(points.length<7||points.length>68)throw Error('Mark four reference points and at least three floor corners.');
  if(![width,depth].every(n=>Number.isFinite(n)&&n>=100&&n<=50000))throw Error('Enter both reference dimensions in mm.');
  const ref=points.slice(0,4);
  const turns=ref.map(([x,y],i)=>{
    const [a,b]=ref[(i+1)%4],[c,d]=ref[(i+2)%4];
    return (a-x)*(d-y)-(b-y)*(c-x);
  });
  if(!turns.every(t=>Math.sign(t)===Math.sign(turns[0])&&Math.abs(t)>1))
    throw Error('Mark the four corners of a clear rectangle in order.');
  const corners=[[0,0],[width,0],[width,depth],[0,depth]];
  const rows=ref.flatMap(([a,b],i)=>{
    const x=a-ref[0][0],y=b-ref[0][1],[u,v]=corners[i];
    return [[x,y,1,0,0,0,-x*u,-y*u,u],[0,0,0,x,y,1,-x*v,-y*v,v]];
  });
  for(let i=0;i<8;i++){
    let best=i;
    for(let j=i+1;j<8;j++)if(Math.abs(rows[j][i])>Math.abs(rows[best][i]))best=j;
    [rows[i],rows[best]]=[rows[best],rows[i]];
    const pivot=rows[i][i];
    if(Math.abs(pivot)<1e-9)throw Error('Try a larger reference viewed from above.');
    rows[i]=rows[i].map(v=>v/pivot);
    for(let j=0;j<8;j++)if(j!==i){
      const k=rows[j][i];
      rows[j]=rows[j].map((v,n)=>v-k*rows[i][n]);
    }
  }
  const [a,b,c,d,e,f,g,h]=rows.map(r=>r[8]);
  return points.slice(4).map(([u,v])=>{
    const x=u-ref[0][0],y=v-ref[0][1],w=g*x+h*y+1;
    if(w<.05)throw Error('A point is near or beyond the horizon. Use a higher camera angle.');
    return [Math.round((a*x+b*y+c)/w),Math.round((d*x+e*y+f)/w)];
  });
}

// How far the lengths move when every tap is a little off, in mm.
function photoError(points,width,depth,taps){
  const lengths=ps=>{const ring=photoFloor(ps,width,depth);return ring.map((p,i)=>gapTo(p,ring[(i+1)%ring.length]));};
  const was=lengths(points),sums=was.map(()=>0);
  for(let i=0;i<points.length;i++)for(const k of [0,1]){
    const moved=points.map(p=>[...p]);
    moved[i][k]+=taps[i];
    lengths(moved).forEach((l,j)=>sums[j]+=(l-was[j])**2);
  }
  return Math.sqrt(Math.max(...sums));
}

// A scan starts at the angle the phone was held. Turn the longest wall level or
// upright, and square the walls that are only a little off, so that they can be edited as straight walls.
function levelScan(outline,openings){
  let long=[1,0],most=0;
  outline.forEach((p,i)=>{
    const q=outline[(i+1)%outline.length],l=gapTo(p,q);
    if(l>most){most=l;long=[(q[0]-p[0])/l,(q[1]-p[1])/l];}
  });
  let angle=Math.atan2(long[1],long[0]);
  angle-=Math.round(angle/(Math.PI/2))*Math.PI/2;
  const [c,s]=[Math.cos(angle),Math.sin(angle)],[u,v]=outline[0];
  const turn=([x,y])=>[u+(x-u)*c+(y-v)*s,v+(y-v)*c-(x-u)*s];
  const ring=outline.map(turn),size=ring.length;
  for(const k of [0,1]){
    const group=ring.map((_,i)=>i);
    ring.forEach((p,i)=>{
      const j=(i+1)%size,off=Math.abs(ring[j][k]-p[k]);
      if(off<=Math.min(60,gapTo(p,ring[j])*.025)){
        const [a,b]=[group[i],group[j]];
        group.forEach((g,n)=>{if(g===b)group[n]=a;});
      }
    });
    for(const g of new Set(group)){
      const at=group.flatMap((h,i)=>h===g?[i]:[]),mean=at.reduce((sum,i)=>sum+ring[i][k],0)/at.length;
      for(const i of at)ring[i][k]=mean;
    }
  }
  return {ring:ring.map(p=>p.map(Math.round)),openings:openings.map(o=>({...o,center:turn(o.center)}))};
}

// The scan gives interior floor corners. Offset their edges to get wall
// centrelines and the exterior outline without shrinking the measured room.
function scanShell(ring,thickness){
  const normals=ring.map((p,i)=>{
    const q=ring[(i+1)%ring.length],l=gapTo(p,q);
    if(l<100)throw Error('Two corners are less than 100 mm apart.');
    return [(q[1]-p[1])/l,(p[0]-q[0])/l];
  });
  const offset=t=>ring.map((p,i)=>{
    const a=normals.at(i-1),b=normals[i],k=1+dot(a,b);
    if(k<.04)throw Error('A corner is too sharp. Check the order of the scan points.');
    return p.map((v,j)=>Math.round(v+t*(a[j]+b[j])/k));
  });
  const outer=offset(thickness),walls=offset(thickness/2);
  // A negative offset builds inwards from a traced exterior.
  const [inner,shell]=thickness<0?[outer,ring]:[ring,outer];
  if(!simpleRing(outer)||!simpleRing(walls)||inner.some(p=>!insideRing(shell,p))||
     (thickness<0&&outer.some((p,i)=>{
       const q=outer[(i+1)%outer.length],n=normals[i];
       return (q[1]-p[1])*n[0]-(q[0]-p[0])*n[1]<1;
     })))
    throw Error('The wall thickness does not fit this outline.');
  return {outer,walls,normals};
}

function floorPin(shape){
  let pin=middle(bounds(shape));
  if(!insideRing(shape,pin)||edgeDistance(shape,pin)<250){
    const [left,top,right,bottom]=bounds(shape);
    let best=200;
    for(let x=left+150;x<right;x+=200)for(let y=top+150;y<bottom;y+=200){
      const p=[x,y],distance=edgeDistance(shape,p);
      if(distance>best&&insideRing(shape,p)){pin=p;best=distance;}
    }
    if(best===200)throw Error('No clear place to stand inside this outline.');
  }
  return pin;
}

function scanDraft(input,name,thickness,ceiling){
  const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=200000);
  if(input?.format!=='plan2tour-room-v1'||!Array.isArray(input.outline)||input.outline.length<3||input.outline.length>64||
     !input.outline.every(point)||!Array.isArray(input.openings)||input.openings.length>100)
    throw Error('Choose a DraftTour Scan JSON file for one room.');
  if(!Number.isInteger(thickness)||thickness<50||thickness>500||
     !Number.isInteger(ceiling)||ceiling<2100||ceiling>10000)throw Error('Check wall thickness (50–500 mm) and ceiling (2100–10000 mm).');
  for(const o of input.openings)if(!point(o?.center))throw Error('Invalid opening in scan.');
  const corners=input.outline.map(p=>p.map(Math.round));
  if(corners.length>3&&gapTo(corners[0],corners.at(-1))<1)corners.pop();
  const {ring,openings}=levelScan(corners,input.openings);
  if(!simpleRing(ring)||ringArea(ring)<1)throw Error('Mark a room of at least 1 m² without crossing edges.');
  const next=i=>(i+1)%ring.length;
  if(ring.reduce((sum,[x,y],i)=>sum+x*ring[next(i)][1]-y*ring[next(i)][0],0)<0)ring.reverse();
  const {outer,walls,normals}=scanShell(ring,thickness);
  const [left,top,right,bottom]=bounds(outer),width=right-left,depth=bottom-top;
  if(width*depth>2e9||width>200000||depth>200000)throw Error('Room too large. Check the scale and floor points.');
  const shift=([x,y])=>[x-left,y-top];
  const shape=ring.map(shift),outline=outer.map(shift);
  const {doc,model}=newSheet(name||'Scanned room',width,depth);
  const room={name:doc.name,shape};
  const pin=floorPin(shape);
  room.pin=pin;
  const notes=['Single room estimate. Verify lengths, wall thickness, door swings and heights on site.'];
  Object.assign(doc,{outline,rooms:[room],ceiling,door_height:Math.min(2100,ceiling-50),doors:[],windows:[],notes});
  Object.assign(model,{outline,ceil:ceiling,doorH:doc.door_height,rooms:[{name:doc.name,pin,spot:pin}],
    floor:[[outline]],roof:[[outline]],start:{at:pin,look:[pin[0]+100,pin[1]]}});
  const spans=walls.map(()=>[]);
  let skipped=0;
  const straight=normals.map((_,i)=>ring[i][0]===ring[next(i)][0]||ring[i][1]===ring[next(i)][1]);
  for(const opening of openings){
    if(!['door','window','opening'].includes(opening.type)||
       !Number.isInteger(opening.width)||opening.width<200||opening.width>50000)
      throw Error('Invalid opening in scan.');
    const edge=ring.map((p,i)=>({i,...beside(opening.center,p,ring[next(i)])}))
      .filter(q=>q.along>=0&&q.along<=q.l).sort((a,b)=>a.off-b.off)[0];
    if(!edge||edge.off>250){skipped++;continue;}
    const {i,along,l}=edge;
    const a=along-opening.width/2,b=along+opening.width/2;
    if(a<30||b>l-30||spans[i].some(s=>a<s.b+20&&b>s.a-20)){skipped++;continue;}
    const n=normals[i],p=ring[i];
    const pos=t=>shift([Math.round(p[0]+t*-n[1]+thickness*n[0]/2),Math.round(p[1]+t*n[0]+thickness*n[1]/2)]);
    const line=[...pos(a),...pos(b)];
    // a straight wall takes a box from its inner to its outer face
    const inner=t=>[Math.round(p[0]+t*-n[1]),Math.round(p[1]+t*n[0])],[ia,ib]=[inner(a),inner(b)];
    const place=straight[i]?{at:bounds([ia,ib,[ia[0]+Math.round(n[0])*thickness,ia[1]+Math.round(n[1])*thickness]].map(shift))}:{line,thickness};
    if(opening.type==='window'){
      const {sill,height}=opening;
      const head=Math.min(ceiling,sill+height); // measured a little higher than the ceiling
      if(!Number.isInteger(sill)||!Number.isInteger(height)||sill<0||head-sill<100){skipped++;continue;}
      doc.windows.push({...place,sill,head});
    }else if(opening.type==='door'){
      const horizontal=Math.abs(n[1])>=Math.abs(n[0]);
      const swing=horizontal?(n[1]>0?'up':'down'):(n[0]>0?'left':'right');
      const hinge=horizontal?(n[1]>0?'right':'left'):(n[0]>0?'top':'bottom');
      doc.doors.push({...place,swing,hinge,outside:true});
    }
    spans[i].push({a,b,line,type:opening.type});
  }
  for(let i=0;i<walls.length;i++){
    // Walls reach the outer corner. Upright walls stop below the level ones, as in a drawn plan.
    const [nx,ny]=normals[i],along=[-ny,nx],half=thickness/2,level=straight[i]&&Math.abs(ny)>.5;
    const reach=j=>{ // j is the wall beside this one
      if(straight[i]&&straight[j]&&Math.abs(dot(normals[i],normals[j]))<.5)return level?half:-half;
      const turn=Math.abs(dot(normals[i],normals[j])); // at a sharp corner a longer end would stick out
      return half*Math.sqrt(Math.max(0,(1-turn)/(1+turn)));
    };
    const end=(p,by)=>shift(p.map((v,k)=>Math.round(v+along[k]*by)));
    let from=end(walls[i],-reach((i+ring.length-1)%ring.length));
    const face=shift(ring[i]),far=shift(ring[i].map((v,k)=>v+Math.round(normals[i][k])*thickness));
    const segment=to=>{
      if(gapTo(from,to)<=1)return;
      if(!straight[i])return void doc.walls.push({path:[from,to],thickness});
      const k=level?0:1,[a,b]=[from[k],to[k]].sort((m,n)=>m-n),[c,d]=[face[1-k],far[1-k]].sort((m,n)=>m-n);
      doc.walls.push(level?[a,c,b,d]:[c,a,d,b]);
    };
    for(const gap of spans[i].filter(s=>s.type==='opening').sort((a,b)=>a.a-b.a)){
      segment(gap.line.slice(0,2));from=gap.line.slice(2);
    }
    segment(end(walls[next(i)],reach(next(i))));
  }
  if(skipped)notes.push(skipped+(skipped===1?' opening':' openings')+' could not be placed. Check the scan before continuing.');
  return {doc,model,skipped};
}

function applyScan({doc,model}){
  mode(false);
  remember();
  if(all.brand)doc.brand=all.brand;
  if(DATA.studio&&!DATA.studio.example)doc.name=all.name; // the project keeps its name, the room has its own
  all=plan=doc;sheetModel=model;models=[model];floor=0;
  selected='';layer='objects';tracing=false;firstPoint=null;
  show();$('fit').click();
  $('hint').textContent='Room imported · Check dimensions and door swings · Undo restores the previous draft';
}

function setupRoomScan(){
  const dialog=$('scanDialog'),image=$('scanImage'),preview=$('scanPreview');
  const message=$('scanMessage'),hint=$('scanHint'),apply=$('scanApply');
  let photo=null,scan=null,points=[],taps=[],draft=null,ticket=0,zoomed=false;
  const near=on=>{ // show the photo four times as large, around the last point
    zoomed=on;
    const view=$('scanView'),[x,y]=points.at(-1)||[photo?.width/2,photo?.height/2];
    view.classList.toggle('near',on);
    $('scanZoom').textContent=on?'Show whole photo':'Zoom in';
    $('scanZoom').setAttribute('aria-pressed',on);
    if(!on||!photo)return;
    const m=image.getScreenCTM(),box=view.getBoundingClientRect();
    view.scrollBy(m.a*x+m.e-box.left-box.width/2,m.d*y+m.f-box.top-box.height/2);
  };
  const reset=()=>{
    if(photo)URL.revokeObjectURL(photo.src);
    photo=null;scan=null;points=[];taps=[];draft=null;
    near(false);
    for(const id of ['scanPhotoTools','scanFields','scanPreview'])$(id).hidden=true;
    image.replaceChildren();$('scanPlan').replaceChildren();
    message.textContent=hint.textContent='';
    apply.disabled=true;
  };
  function draw(){
    draft=null;apply.disabled=true;preview.hidden=true;message.textContent='';
    $('scanFields').hidden=!scan&&!photo;
    $('scanPhotoTools').hidden=!photo;
    if(photo){
      const n=points.length,r=Math.max(photo.width,photo.height)/(zoomed?240:80);
      image.setAttribute('viewBox',[0,0,photo.width,photo.height].join(' '));
      image.innerHTML='<image width="'+photo.width+'" height="'+photo.height+'" href="'+photo.src+'"/>'+
        [points.slice(0,4),points.slice(4)].map((ps,k)=>{
          const color=k?'#5ff3bf':'#ffd364';
          const tag=ps.length>=(k?3:4)?'polygon':'polyline';
          return '<'+tag+' points="'+ps.join(' ')+'" stroke="'+color+'" stroke-width="'+r/4+'" fill="none"/>'+
            ps.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+color+'"/>'+
            '<text x="'+x+'" y="'+y+'" text-anchor="middle" dominant-baseline="central" font-size="'+r*1.4+'">'+(i+1)+'</text>').join('');
        }).join('');
      hint.textContent=n<4?'Reference '+(n+1)+' of 4 · Tap the rectangle corners in order, starting along its width.':
        'Floor · '+(n-4)+' corners marked. Tap every floor corner in order. The last edge closes automatically.';
      $('undoPoint').disabled=!n;
      if(n<7)return;
    }
    try{
      const input=scan||{format:'plan2tour-room-v1',openings:[],
        outline:photoFloor(points,+$('refWidth').value,+$('refDepth').value)};
      draft=scanDraft(input,$('scanName').value.trim(),+$('scanThickness').value,+$('scanHeight').value);
      const {doc,model}=draft,ring=doc.rooms[0].shape;
      const scale=Math.max(model.X,model.Y)/24;
      $('scanPlan').setAttribute('viewBox',[-scale*2,-scale*2,model.X+4*scale,model.Y+4*scale].join(' '));
      $('scanPlan').innerHTML='<polygon fill="white" points="'+ring.join(' ')+'"/>'+
        doc.walls.map(w=>w.path?'<polyline points="'+w.path.join(' ')+'" stroke="#1d1b19" fill="none" stroke-width="'+w.thickness+'"/>':
          '<rect x="'+w[0]+'" y="'+w[1]+'" width="'+(w[2]-w[0])+'" height="'+(w[3]-w[1])+'" fill="#1d1b19"/>').join('')+
        [...doc.windows,...doc.doors].map(({line,at,swing})=>{
          const wide=at&&at[2]-at[0]>at[3]-at[1],[x,y,b,d]=line||(wide?[at[0],(at[1]+at[3])/2,at[2],(at[1]+at[3])/2]:[(at[0]+at[2])/2,at[1],(at[0]+at[2])/2,at[3]]);
          return '<path d="M'+x+' '+y+'L'+b+' '+d+'" stroke="'+(swing?'#d77221':'#198dd6')+'" stroke-width="'+scale+'"/>';
        }).join('')+
        ring.map((p,i)=>{
          const q=ring[(i+1)%ring.length],[x,y]=middle([...p,...q]);
          return '<text text-anchor="middle" x="'+x+'" y="'+y+'" font-size="'+scale+'" stroke="white" stroke-width="'+scale*.24+'" paint-order="stroke">'+showLength(Math.round(gapTo(p,q)))+'</text>';
        }).join('');
      preview.hidden=false;
      const some=(n,what)=>n+' '+what+(n===1?'':'s');
      const off=photo&&Math.ceil(photoError(points,+$('refWidth').value,+$('refDepth').value,taps)/10)*10;
      message.textContent=ringArea(ring).toFixed(2)+' m² · '+ring.length+' sides · '+some(doc.doors.length,'door')+' (orange) · '+
        some(doc.windows.length,'window')+' (blue). '+(photo?'Lengths can be off by about '+off+' mm from tapping alone. '+(off<=100?'':zoomed?'Use a larger reference or take the photo from higher up. ':'Zoom in to mark the corners, use a larger reference or take the photo from higher up. '):'')+doc.notes.join(' ');
      apply.disabled=false;
    }catch(e){message.textContent=e.message;}
  }
  async function read(input){
    const file=input.files[0];input.value='';
    if(!file)return;
    reset();
    const id=++ticket;
    try{
      if(input.id==='scanJSON'){
        if(file.size>256*1024)throw Error('Choose a scan smaller than 256 KB.');
        const parsed=JSON.parse(await file.text());
        if(id!==ticket)return;
        if(parsed?.format!=='plan2tour-room-v1')throw Error('Choose a JSON export from DraftTour Scan.');
        scan=parsed;
        $('scanHeight').value=Number.isInteger(scan.ceiling)?scan.ceiling:2700;
      }else{
        if(!/^image\/(jpeg|png|webp|heic|heif)$/i.test(file.type)||file.size>24*1024*1024)
          throw Error('Choose a supported photo up to 24 MB.');
        const img=new Image();img.src=URL.createObjectURL(file);
        try{await img.decode();}catch{URL.revokeObjectURL(img.src);throw Error('Cannot read this photo. Try a JPEG.');}
        if(id!==ticket){URL.revokeObjectURL(img.src);return;}
        photo=img;
        $('scanHeight').value=2700;
      }
      draw();
    }catch(e){if(id===ticket)message.textContent=e instanceof SyntaxError?'Invalid scan JSON.':e.message;}
  }
  for(const id of ['scanJSON','scanPhoto','scanCamera'])$(id).onchange=e=>read(e.target);
  $('scanStart').onclick=()=>{$('importDialog').close();dialog.showModal();};
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=()=>{ticket++;reset();};
  $('scanCancel').onclick=()=>dialog.close();
  $('undoPoint').onclick=()=>{points.pop();taps.pop();draw();};
  $('scanZoom').onclick=()=>{near(!zoomed);draw();};
  image.onclick=e=>{
    if(!photo||points.length>=68)return;
    const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(image.getScreenCTM().inverse());
    if(p.x<0||p.y<0||p.x>photo.width||p.y>photo.height)return;
    points.push([p.x,p.y]);taps.push(2/(image.getScreenCTM().a||1));draw(); // a finger or mouse is about 2 screen pixels off
  };
  for(const id of ['scanName','scanThickness','scanHeight','refWidth','refDepth'])$(id).oninput=draw;
  apply.onclick=()=>{if(draft){applyScan(draft);dialog.close();}};
}
