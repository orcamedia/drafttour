// Offline subset of text DXF for tracing and editable wall geometry. The
// Python importer handles blocks, room recognition, recovery and binary DXFs.
const dxfUnits={1:25.4,2:304.8,4:1,5:10,6:1000};
function parseDrawing(text){
  if(text.includes('\0')) throw Error('Binary DXF can only be imported with All layers in local Studio.');
  const lines=text.replace(/^\uFEFF/,'').split(/\r\n?|\n/);
  let section='',entity=null,unit=0,skipped=0,vertices=0;
  const paths=[];
  function finish(){
    if(!entity||entity.paper) return;
    const {kind,layer,closed,points,curve}=entity;
    if(!['LINE','LWPOLYLINE'].includes(kind)||curve||points.length<2||
       points.some(p=>!p.every(Number.isFinite)||p.length!==2)){
      skipped++;return;
    }
    paths.push({layer,closed,points});
  }
  for(let i=0;i+1<lines.length;i+=2){
    const code=Number(lines[i].trim()),value=lines[i+1].trim();
    if(code===0){
      finish();entity=null;
      if(value==='SECTION') section='?';
      else if(value==='ENDSEC') section='';
      else if(section==='ENTITIES') entity={kind:value,layer:'0',points:[],closed:false};
      continue;
    }
    if(section==='?'&&code===2) section=value;
    if(section==='HEADER'&&code===9&&value==='$INSUNITS'&&Number(lines[i+2])===70) unit=Number(lines[i+3]);
    if(!entity) continue;
    if(code===8) entity.layer=value;
    if(code===67&&Number(value)===1) entity.paper=true;
    if(code===70) entity.closed=!!(Number(value)&1);
    if(code===42&&Number(value)!==0) entity.curve=true;
    if(entity.kind==='LINE'||entity.kind==='LWPOLYLINE'){
      const points=entity.points;
      if(code===10||code===11&&entity.kind==='LINE'){
        if(++vertices>30000) throw Error('Too many vertices for the offline editor. Use All layers in local Studio.');
        points.push([Number(value)]);
      }
      if((code===20||code===21&&entity.kind==='LINE')&&points.length) points.at(-1)[1]=Number(value);
    }
  }
  finish();
  if(!paths.length) throw Error('No straight LINE or LWPOLYLINE entities found in model space. Use All layers in local Studio.');
  return {paths,unit,skipped};
}

// Fill closed orthogonal wall outlines in horizontal strips. Even-odd
// crossings preserve courtyards and holes instead of filling entire rooms.
function wallStrips(rings){
  const edges=[],levels=new Set();
  for(const points of rings) points.forEach(([x,y],i)=>{
    const [u,v]=points[(i+1)%points.length];
    if(x===u&&y!==v){edges.push([x,Math.min(y,v),Math.max(y,v)]);levels.add(y);levels.add(v);}
  });
  const ys=[...levels].sort((a,b)=>a-b), rectangles=[],previous=new Map();
  if(ys.length*edges.length>5000000) throw Error('Too many outlines. Select a simpler layer or use --dxf.');
  for(let j=1;j<ys.length;j++){
    const top=ys[j-1],bottom=ys[j];
    const xs=edges.filter(([,a,b])=>a<=top&&b>=bottom).map(e=>e[0]).sort((a,b)=>a-b);
    for(let k=1;k<xs.length;k+=2){
      const left=xs[k-1],right=xs[k],key=left+','+right;
      if(left===right) continue;
      const last=previous.get(key);
      if(last&&last[3]===top) last[3]=bottom;
      else{
        const rect=[left,top,right,bottom];
        rectangles.push(rect);previous.set(key,rect);
      }
    }
  }
  return rectangles;
}
function drawingWalls(file,layer,scale,thickness,fill){
  const paths=file.paths.filter(p=>p.layer===layer);
  const xs=paths.flatMap(p=>p.points.map(q=>q[0])),ys=paths.flatMap(p=>p.points.map(q=>q[1]));
  const left=Math.min(...xs),top=Math.max(...ys);
  const width=Math.round((Math.max(...xs)-left)*scale),height=Math.round((top-Math.min(...ys))*scale);
  if(!Number.isFinite(width+height)||width>200000||height>200000) throw Error('Check the units. This layer exceeds 200 m.');
  const walls=[],rings=[];
  for(const p of paths){
    const points=p.points.map(([x,y])=>[Math.round((x-left)*scale),Math.round((top-y)*scale)])
      .filter(([x,y],i,a)=>!i||x!==a[i-1][0]||y!==a[i-1][1]);
    if(points.length<2) continue;
    const closed=p.closed||points[0].every((v,i)=>v===points.at(-1)[i]);
    if(closed&&points.length>2&&fill&&points.every(([x,y],i)=>{
      const q=points[(i+1)%points.length];return x===q[0]||y===q[1];
    })){
      rings.push(points);continue;
    }
    if(closed&&points[0].some((v,i)=>v!==points.at(-1)[i])) points.push(points[0]);
    if(points.length===2){
      const [[a,b],[c,d]]=points,t=thickness/2;
      if(a===c){walls.push([a-t,Math.min(b,d),a+t,Math.max(b,d)]);continue;}
      if(b===d){walls.push([Math.min(a,c),b-t,Math.max(a,c),b+t]);continue;}
    }
    walls.push({path:points,thickness});
  }
  walls.push(...wallStrips(rings));
  if(!walls.length) throw Error('No usable walls at this scale. Check the layer and units.');
  if(walls.length>1500) throw Error('More than 1,500 wall objects. Choose a simpler layer.');
  return {walls,width,height};
}
