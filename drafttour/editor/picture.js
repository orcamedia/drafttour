// The picture of the project: its lowest floor in 3D from above, as the start screen and a project file show it. It is made beside
// the views of the editor, a while after the last change was saved, so that it is never in the way.
const PICTURE={wide:800,high:600,quiet:6000,again:45000,wait:4000};
let pictured, pictureTimer=null, pictureBusy=null, pictureTools=null, pictureAt=0, lastTouch=0; // pictured: the step that the kept picture shows
const picturesKept=()=>savable()&&!copies()&&DATA.studio.picture!==false;
async function homePicture(){                              // as the address of a JPEG
  const box=document.createElement('canvas');
  box.width=PICTURE.wide;box.height=PICTURE.high;
  pictureTools??=await createRenderer(box,{studio:true,webgl:true});
  const T=THREE, {renderer:gl,environment:around}=pictureTools, saved={floor,M,plan,obstacles,nightPreview};
  let world, camera;
  try{                                                     // the lowest floor by day, whatever is on screen. Nothing here waits
    floor=0;M=models[0];plan=(all.floors||[all])[0];nightPreview=false;
    world=makeModel(false);world.environment=around.texture;
    const xs=M.outline.map(p=>p[0]/1000), ys=M.outline.map(p=>p[1]/1000), b=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
    const middle=new T.Vector3((b[0]+b[2])/2,0,(b[1]+b[3])/2), far=Math.hypot(b[2]-b[0],b[3]-b[1])+5, turn=-.35;
    camera=new T.OrthographicCamera(-1,1,1,-1,.01,far*5);
    camera.position.set(middle.x+far*Math.sin(turn),far*1.5,middle.z+far*Math.cos(turn));
    camera.lookAt(middle);camera.updateMatrixWorld();
    const seen=new T.Box3().setFromPoints([0,2,4,6].flatMap(k=>[0,M.ceil/1200].map(up=>new T.Vector3(b[k%4===0?0:2],up,b[k<4?1:3]).applyMatrix4(camera.matrixWorldInverse))));
    const size=seen.getSize(new T.Vector3()), at=seen.getCenter(new T.Vector3()), half=Math.max(size.y,size.x*PICTURE.high/PICTURE.wide)*.54, wide=half*PICTURE.wide/PICTURE.high;
    Object.assign(camera,{left:at.x-wide,right:at.x+wide,top:at.y+half,bottom:at.y-half});
    camera.updateProjectionMatrix();
  }finally{({floor,M,plan,obstacles,nightPreview}=saved);}
  try{
    const maps=new Set();
    world.traverse(o=>{for(const m of [o.material||[]].flat()) for(const map of [m.map,m.normalMap]) if(map) maps.add(map);});
    for(const end=performance.now()+PICTURE.wait;performance.now()<end&&[...maps].some(map=>!map.image);) await new Promise(done=>setTimeout(done,50));
    gl.setPixelRatio(1);gl.setSize(PICTURE.wide,PICTURE.high,false);
    gl.shadowMap.needsUpdate=true;gl.render(world,camera);
    const paper=document.createElement('canvas'),g=paper.getContext('2d');
    paper.width=PICTURE.wide;paper.height=PICTURE.high;
    g.fillStyle='#f5f3f0';g.fillRect(0,0,paper.width,paper.height);g.drawImage(gl.domElement,0,0); // at once, before the browser clears it
    return paper.toDataURL('image/jpeg',.9);
  }finally{dropScene(world);}
}
// Keep it with the project when the plan changed since the last one. It never says anything: the picture is an extra.
function keepPicture(){
  clearTimeout(pictureTimer);
  if(!picturesKept()||unsaved()||pictured===past.at(-1)&&pictureAt) return;
  return pictureBusy??=(async()=>{
    const step=past.at(-1);
    try{await studioRequest('picture',JSON.stringify({picture:await homePicture()}));pictured=step;}
    catch(error){console.warn('No picture of the project',error);}
    pictureAt=performance.now();pictureBusy=null;
  })();
}
function pictureSoon(){                                    // once nobody has touched anything for a while
  clearTimeout(pictureTimer);
  if(!picturesKept()) return;
  const now=performance.now(), wait=Math.max(PICTURE.quiet-(now-lastTouch),pictureAt?PICTURE.again-(now-pictureAt):0,PICTURE.quiet/3);
  pictureTimer=setTimeout(()=>performance.now()-lastTouch<PICTURE.quiet||dragging()||walkMovie.shot()?pictureSoon():keepPicture(),wait);
}
function setupPicture(){
  if(!savable()) return;
  for(const kind of ['pointerdown','pointermove','keydown','wheel']) window.addEventListener(kind,()=>{lastTouch=performance.now();},{capture:true,passive:true});
  $('savePicture').checked=DATA.studio.picture!==false;
  $('savePicture').onchange=async()=>{
    const wanted=$('savePicture').checked;
    try{
      if(!copies()) await studioRequest('picture',JSON.stringify({wanted}));
      DATA.studio.picture=wanted;pictureAt=0;
      if(wanted) pictureSoon();
    }catch(error){$('savePicture').checked=!wanted;$('saveText').textContent=error.message;}
  };
}
