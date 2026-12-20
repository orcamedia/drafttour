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
  if(!simpleRing(outer)||!simpleRing(walls)||ring.some(p=>!insideRing(outer,p)))
    throw Error('The wall thickness does not fit this outline.');
  return {outer,walls,normals};
}

function scanDraft(input,name,thickness,ceiling){
  const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=200000);
  if(input?.format!=='plan2tour-room-v1'||!Array.isArray(input.outline)||input.outline.length<3||input.outline.length>64||
     !input.outline.every(point)||!Array.isArray(input.openings)||input.openings.length>100)
    throw Error('Choose a Plan2Tour Scan JSON file for one room.');
  if(!Number.isInteger(thickness)||thickness<50||thickness>500||
     !Number.isInteger(ceiling)||ceiling<2100||ceiling>10000)throw Error('Check wall thickness (50–500 mm) and ceiling (2100–10000 mm).');
  const ring=input.outline.map(p=>p.map(Math.round));
  if(ring.length>3&&gapTo(ring[0],ring.at(-1))<1)ring.pop();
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
  let pin=middle(bounds(shape));
  if(!insideRing(shape,pin)||edgeDistance(shape,pin)<250){
    let best=200;
    for(let x=150;x<width;x+=200)for(let y=150;y<depth;y+=200){
      const p=[x,y],distance=edgeDistance(shape,p);
      if(distance>best&&insideRing(shape,p)){pin=p;best=distance;}
    }
    if(best===200)throw Error('No clear place to stand inside this outline.');
  }
  room.pin=pin;
  const notes=['Single room estimate. Verify lengths, wall thickness, door swings and heights on site.'];
  Object.assign(doc,{outline,rooms:[room],ceiling,door_height:Math.min(2100,ceiling-50),doors:[],windows:[],notes});
  Object.assign(model,{outline,ceil:ceiling,doorH:doc.door_height,rooms:[{name:doc.name,pin,spot:pin}],
    floor:[[outline]],roof:[[outline]],start:{at:pin,look:[pin[0]+100,pin[1]]}});
  const spans=walls.map(()=>[]);
  let skipped=0;
  for(const opening of input.openings){
    if(!point(opening?.center)||!['door','window','opening'].includes(opening.type)||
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
    if(opening.type==='window'){
      const {sill,height}=opening;
      if(!Number.isInteger(sill)||!Number.isInteger(height)||sill<0||height<100||sill+height>ceiling){skipped++;continue;}
      doc.windows.push({line,thickness,sill,head:sill+height});
    }else if(opening.type==='door'){
      const horizontal=Math.abs(n[1])>=Math.abs(n[0]);
      const swing=horizontal?(n[1]>0?'up':'down'):(n[0]>0?'left':'right');
      const hinge=horizontal?(n[1]>0?'right':'left'):(n[0]>0?'top':'bottom');
      doc.doors.push({line,thickness,swing,hinge,outside:true});
    }
    spans[i].push({a,b,line,type:opening.type});
  }
  for(let i=0;i<walls.length;i++){
    let from=shift(walls[i]);
    const segment=to=>{if(gapTo(from,to)>1)doc.walls.push({path:[from,to],thickness});};
    for(const gap of spans[i].filter(s=>s.type==='opening').sort((a,b)=>a.a-b.a)){
      segment(gap.line.slice(0,2));from=gap.line.slice(2);
    }
    segment(shift(walls[next(i)]));
  }
  if(skipped)notes.push(skipped+' openings could not be placed. Check the scan before continuing.');
  return {doc,model,skipped};
}

function applyScan({doc,model}){
  mode(false);
  remember();
  if(all.brand)doc.brand=all.brand;
  all=plan=doc;sheetModel=model;models=[model];floor=0;
  selected='';layer='objects';tracing=false;firstPoint=null;
  show();$('fit').click();
  $('hint').textContent='Room imported · Check dimensions and door swings · Undo restores the previous draft';
}

function setupRoomScan(){
  const dialog=$('scanDialog'),image=$('scanImage'),preview=$('scanPreview');
  const message=$('scanMessage'),hint=$('scanHint'),apply=$('scanApply');
  let photo=null,scan=null,points=[],draft=null,ticket=0;
  const reset=()=>{
    if(photo)URL.revokeObjectURL(photo.src);
    photo=null;scan=null;points=[];draft=null;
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
      const n=points.length,r=Math.max(photo.width,photo.height)/80;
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
        doc.walls.map(w=>'<polyline points="'+w.path.join(' ')+'" stroke="#183a4d" fill="none" stroke-width="'+w.thickness+'"/>').join('')+
        [...doc.windows,...doc.doors].map(({line:[x,y,b,d],swing})=>
          '<path d="M'+x+' '+y+'L'+b+' '+d+'" stroke="'+(swing?'#d77221':'#198dd6')+'" stroke-width="'+scale+'"/>').join('')+
        ring.map((p,i)=>{
          const q=ring[(i+1)%ring.length],[x,y]=middle([...p,...q]);
          return '<text text-anchor="middle" x="'+x+'" y="'+y+'" font-size="'+scale+'" stroke="white" stroke-width="'+scale*.24+'" paint-order="stroke">'+Math.round(gapTo(p,q))+'</text>';
        }).join('');
      preview.hidden=false;
      message.textContent=ringArea(ring).toFixed(2)+' m² · '+ring.length+' sides · '+doc.doors.length+' doors (orange) · '+
        doc.windows.length+' windows (blue). '+doc.notes.join(' ');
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
        if(parsed?.format!=='plan2tour-room-v1')throw Error('Choose a JSON export from Plan2Tour Scan.');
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
  $('undoPoint').onclick=()=>{points.pop();draw();};
  image.onclick=e=>{
    if(!photo||points.length>=68)return;
    const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(image.getScreenCTM().inverse());
    if(p.x<0||p.y<0||p.x>photo.width||p.y>photo.height)return;
    points.push([p.x,p.y]);draw();
  };
  for(const id of ['scanName','scanThickness','scanHeight','refWidth','refDepth'])$(id).oninput=draw;
  apply.onclick=()=>{if(draft){applyScan(draft);dialog.close();}};
}
