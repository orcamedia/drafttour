// Export 3D: the finished model as one GLB file, which Blender, SketchUp and most 3D programs open. viewer/glb.js writes it from the
// scene of the tour. Its pictures are made ready here: glTF takes PNG and JPEG only, and the pattern of a finish is drawn in its colour.
async function glbPicture(spec){
  const canvas=document.createElement('canvas'),g=canvas.getContext('2d',{willReadFrequently:true});
  const saved=mime=>new Promise((ok,no)=>canvas.toBlob(async b=>b?ok({mime:b.type,bytes:new Uint8Array(await b.arrayBuffer())}):no(Error('A picture of the model could not be saved')),mime,.9));
  const light=v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4,seen=v=>Math.round(255*(v<=.0031308?v*12.92:1.055*v**(1/2.4)-.055));
  if(spec.src){
    const head=/^data:(image\/(?:png|jpeg));base64,/.exec(spec.src);
    if(head&&!spec.gain) return {mime:head[1],bytes:Uint8Array.from(atob(spec.src.slice(head[0].length)),c=>c.charCodeAt(0))};
    const photo=new Image();
    photo.src=spec.src;await photo.decode();
    canvas.width=photo.naturalWidth;canvas.height=photo.naturalHeight;g.drawImage(photo,0,0);
    const image=g.getImageData(0,0,canvas.width,canvas.height),pixels=image.data;
    let clear=false;
    for(let i=3;i<pixels.length&&!clear;i+=4) clear=pixels[i]<255;
    if(spec.gain){ // for a piece in a colour lighter than its own
      spec.gain.forEach((more,k)=>{
        const table=Uint8Array.from({length:256},(_,v)=>seen(Math.min(1,light(v)*more)));
        for(let i=k;i<pixels.length;i+=4) pixels[i]=table[pixels[i]];
      });
      g.putImageData(image,0,0);
    }
    return saved(clear?'image/png':'image/jpeg');
  }
  // light and shade on the colour, worked out as light as the tour does it
  canvas.width=canvas.height=512;g.drawImage(spec.ground?groundPattern(THREE,spec.pattern,1).image:finishPattern(spec.pattern),0,0,512,512);
  const image=g.getImageData(0,0,512,512);
  [1,3,5].forEach((at,k)=>{
    const c=light(parseInt(spec.color.slice(at,at+2),16)),table=Uint8Array.from({length:256},(_,v)=>seen(light(v)*c));
    for(let i=k;i<image.data.length;i+=4) image.data[i]=table[image.data[i]];
  });
  g.putImageData(image,0,0);
  return saved('image/jpeg');
}
async function modelFile(){
  const data=tourData(),used={};
  for(const f of data.floors) for(const i of f.items) for(const n of modelNames(i)) used[n]=library[n];
  const model=tourGlb(THREE,{name:data.name,floors:data.floors,models:used,photos:photosOf(data.floors),outside:data.outside,ground:DATA.ground},{build:buildScene,ownItems,buildThings,roomFloors,layCloth,panelShape,outside:{buildOutside,outerWalls}}),files=[];
  for(const picture of model.pictures) files.push(await glbPicture(picture));
  return new Blob([model.pack(files)],{type:'model/gltf-binary'});
}
function setupModelFile(){
  const button=$('exportModel');
  button.onclick=async()=>{
    button.disabled=true;
    $('hint').textContent='Making the 3D model…';
    try{
      await new Promise(resolve=>setTimeout(resolve,0));
      const blob=await modelFile(),a=document.createElement('a');
      a.href=URL.createObjectURL(blob);
      a.download=(String(all.name).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'plan')+'-model.glb';
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
      $('hint').textContent='3D model exported, '+(blob.size/1048576).toFixed(1)+' MB · Open the .glb in Blender, SketchUp or another 3D program';
    }catch(error){$('hint').textContent=error.message;}
    finally{button.disabled=false;}
  };
}
