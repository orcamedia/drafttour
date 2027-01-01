// A placed mesh uses local width and depth. Its YAML rectangle follows the
// cardinal face, before the extra clockwise rotation around its centre.
function modelFootprint(o,width,depth,angle,anchor){
  const turn=faces.indexOf(o.obj.face||'down');
  const [w,h]=turn%2?[depth,width]:[width,depth];
  let x=o.x+o.w/2,y=o.y+o.h/2;
  if(anchor==='back'){
    const back=posed([x,y,(o.obj.angle||0)-90*turn],[0,-(turn%2?o.w:o.h)/2]);
    [x,y]=posed([...back,angle-90*turn],[0,depth/2]);
    x=tenth(x);y=tenth(y);
  }
  return {x,y,w,h,angle,at:[x-w/2,y-h/2,x+w/2,y+h/2]};
}

// Work in the piece's unrotated frame so angled walls and concave outlines
// use the same edge tests as a drop from the library.
const modelBox=({w,h})=>[-w/2,-h/2,w/2,h/2];
const modelLocal=({x,y,angle},ring)=>ring.map(([a,b])=>posed([0,0,-angle],[a-x,b-y]));
const modelOutside=at=>!insideRing(M.outline,[at.x,at.y])||crossesFootprint(modelLocal(at,M.outline),modelBox(at));
function modelTouches(at,block){
  const ring=Array.isArray(block[0])?block:posedBox([0,0,0],block);
  return insideRing(ring,[at.x,at.y])||crossesFootprint(modelLocal(at,ring),modelBox(at));
}
// now: where the piece stands. What it already touches, such as the table over a chair, does not hold up a change.
function modelFit(at,blocks,base,height,now){
  if(modelOutside(at)&&!modelOutside(now))
    return 'This size extends outside the floor.';
  const centre=[at.x,at.y],corners=posedBox([at.x,at.y,at.angle],modelBox(at));
  const ceiling=Math.min(...[centre,...corners].map(p=>ceilingOver(p)));
  if(base<0||base+height>ceiling+.01)return 'This piece does not fit below the ceiling.';
  if(blocks.some(block=>modelTouches(at,block)&&!modelTouches(now,block)))
    return 'This footprint overlaps a wall, opening or another piece.';
  return '';
}

// Reuse one preview context across dialogs, including when the catalogue
// has never been opened. Copy the frame before WebGL clears the buffer.
let configurationRenderer;
function modelPreview(asset){
  const image=$('modelImage'),diagram=$('modelDiagram');
  const T=THREE,world=new T.Scene(),group=new T.Group();
  let ctx;
  try{
    ctx=image.getContext?.('2d');
    if(ctx&&configurationRenderer!==null){
      configurationRenderer??=new T.WebGLRenderer({alpha:true,antialias:true});
      configurationRenderer.setSize(320,240);
      const key=new T.DirectionalLight(0xfff6e9,2);
      key.position.set(3,5,4);
      world.add(group,key,new T.HemisphereLight(0xffffff,0xcad3df,2));
      for(const {geo,p} of modelParts(T,asset)){
        const material=new T.MeshStandardMaterial({color:dyed(p,all.palette).mean,side:T.DoubleSide,roughness:.8});
        group.add(new T.Mesh(geo,material));
      }
    }
  }catch{ctx=null;}
  return {
    draw(w,d,h,angle){
      if(ctx&&configurationRenderer){
        try{
          const [a,b,c]=asset.size;
          group.scale.set(w/a,h/b,d/c);
          group.rotation.y=-angle*Math.PI/180;
          const r=Math.hypot(w,d,h)/2000*1.09,mid=h/2000;
          const camera=new T.OrthographicCamera(-r*4/3,r*4/3,r,-r,.001,10*r);
          camera.position.set(2*r,mid+1.5*r,3*r);
          camera.lookAt(0,mid,0);
          drawWorld(configurationRenderer,world,camera);
          ctx.clearRect(0,0,320,240);
          ctx.drawImage(configurationRenderer.domElement,0,0);
          image.hidden=false;diagram.hidden=true;
          return;
        }catch{ctx=null;}
      }
      image.hidden=true;diagram.hidden=false;
      diagram.innerHTML='<svg viewBox="0 0 '+(w+d*.5)+' '+(h+d*.3)+'" aria-label="Size preview">'+
        '<path fill="#9ac1b8" d="M0 '+(d*.3)+'l'+(d*.5)+' '+(-d*.3)+'h'+w+'l'+(-d*.5)+' '+(d*.3)+'Z"/>'+
        '<path fill="#356d67" d="M'+w+' '+(d*.3)+'l'+(d*.5)+' '+(-d*.3)+'v'+h+'l'+(-d*.5)+' '+(d*.3)+'Z"/>'+
        '<rect y="'+(d*.3)+'" width="'+w+'" height="'+h+'" fill="#61988d"/></svg>';
    },
    dispose(){
      for(const mesh of group.children){mesh.geometry.dispose();mesh.material.dispose();}
    }
  };
}

function configureModel(o){
  const obj=o.obj,asset=library[obj.model],meta=DATA.catalog[obj.model]||{};
  const dialog=$('modelDialog'),form=$('modelForm'),preview=modelPreview(asset);
  const inputs=['Width','Depth','Height'].map(key=>$('model'+key));
  const [a,b,c]=asset.size,original=[a,c,b].map(Math.round);
  const side=['left','right'].includes(obj.face);
  const [w,d]=side?[o.h,o.w]:[o.w,o.h];
  const initial=[w,d,obj.height??(obj.at.length===2?original[2]:tenth(b*Math.sqrt(w*d/a/c)))];
  const overhead=meta.hangs||meta.rests||obj.type==='decor'||hasTrunk(obj)||obj.walk_through;
  const blocks=[...walkObstacles(overhead?'wall':true,obj),...liftsOn().map(l=>l.at)];
  const now=modelFootprint(o,w,d,obj.angle||0,'centre');
  const read=()=>inputs.map(el=>Number(el.value));
  let ratio;
  function load(values){
    inputs.forEach((el,i)=>el.value=values[i]);
    ratio=values;
  }
  function draft(){
    const [width,depth,height]=read(),angle=Number($('modelAngle').value);
    const automatic=$('modelBase').value===''&&!$('modelBase').validity?.badInput;
    let base=Number($('modelBase').value);
    if(![width,depth,height].every(v=>Number.isFinite(v)&&v>=.1&&v<1e100))
      return {error:'Enter positive dimensions of at least 0.1 mm.'};
    if($('modelAngle').value===''||!Number.isFinite(angle)||Math.abs(angle)>360)
      return {error:'Enter an angle between −360° and 360°.'};
    if(!automatic&&($('modelBase').value===''||!Number.isFinite(base)||base<0))
      return {error:'Enter a non-negative base height or leave it blank.'};
    const footprint=modelFootprint(o,width,depth,angle,$('modelAnchor').value);
    const centre=[footprint.x,footprint.y];
    const item={...obj,at:footprint.at,height,angle};
    if(width===original[0]&&depth===original[1])item.at=centre;
    if(!angle)delete item.angle;
    if(height===original[2]&&item.at.length===2||
       !obj.height&&width===w&&depth===d&&height===initial[2])delete item.height;
    if(automatic){
      delete item.above_floor;
      base=meta.rests?topAt(centre,o.i):hangAt(item,width,depth);
      if(meta.rests&&base)item.above_floor=base;
    }else item.above_floor=base;
    const tall=item.height??b*Math.sqrt(width*depth/a/c);
    const error=modelFit(footprint,blocks,base,tall,now);
    return {item,error,base,tall,angle,width,depth};
  }
  function update(){
    const result=draft(),{item,error,base,tall,angle,width,depth}=result;
    $('modelApply').disabled=!!error;
    $('modelError').textContent=error||'';
    $('modelInfo').textContent=item?'Base '+tenth(base)+' mm · Top '+tenth(base+tall)+' mm · '+(width*depth/1e6).toFixed(2)+' m²':'';
    $('modelPreview').style.opacity=error ? .5 : 1;
    if(item&&Math.max(width,depth,tall)<1e7)preview.draw(width,depth,tall,angle);
    return result;
  }
  $('modelTitle').textContent=pieceLabel(obj.model);
  $('modelOriginal').textContent='Original W × D × H · '+original.join(' × ')+' mm';
  $('modelAngle').value=(obj.angle||0)%360;
  $('modelBase').value=obj.above_floor??'';
  $('modelAnchor').value='centre';
  $('modelLinked').checked=false;
  load(initial);
  $('modelReset').onclick=()=>{load(original);update();};
  for(const [id,factor] of [['modelSmall',.9],['modelLarge',1.1]]){
    $(id).onclick=()=>{
      const sizes=read();
      if(sizes.every(v=>v>0))load(sizes.map(v=>tenth(v*factor)));
      update();
    };
  }
  form.oninput=e=>{
    const k=inputs.indexOf(e.target);
    if(e.target===$('modelLinked')&&read().every(v=>v>0))ratio=read();
    if(k>=0&&$('modelLinked').checked&&+inputs[k].value>0){
      const factor=+inputs[k].value/ratio[k];
      inputs.forEach((el,i)=>{if(i!==k)el.value=tenth(ratio[i]*factor);});
    }
    update();
  };
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=()=>{
    preview.dispose();
    form.oninput=form.onsubmit=dialog.onclose=null;
    for(const id of ['modelReset','modelSmall','modelLarge','modelCancel'])$(id).onclick=null;
  };
  $('modelCancel').onclick=()=>dialog.close();
  form.onsubmit=e=>{
    e.preventDefault();
    const {item,error}=update();
    if(error)return;
    dialog.close();
    if(JSON.stringify(item)===JSON.stringify(obj))return;
    edit(()=>{plan.items[o.i]=item;});
    $('hint').textContent=pieceLabel(obj.model)+' updated';
  };
  update();
  dialog.showModal();
}
