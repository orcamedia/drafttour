// WebGL 2 first, WebGPU where that does not start or the address asks for it.
// A canvas can only acquire one type of context, so WebGPU gets a copy and the
// original stays free for WebGL.
async function createRenderer(canvas, {alpha=true, webgl=false, studio=false}={}){
  const options={alpha,antialias:true};
  const finish=(renderer,api)=>{
    let environment;
    if(studio){
      renderer.toneMapping=THREE.ACESFilmicToneMapping;
      Object.assign(renderer.shadowMap,{enabled:true,type:THREE.PCFShadowMap,autoUpdate:false});
      environment=reflectionStudio(THREE,renderer);
    }
    renderer.domElement.dataset.renderer=api;
    return {renderer,environment};
  };
  const asked=new URLSearchParams(location.search).get('renderer');
  const gpu=async ()=>{
    if(webgl || asked==='webgl' || !globalThis.navigator?.gpu)return null;
    let candidate;
    try{
      const next=canvas.cloneNode(false);
      candidate=new THREE.WebGPURenderer({...options,canvas:next});
      await candidate.init();
      // Three can select its WebGL2 backend internally on adapter failure.
      const result=finish(candidate,candidate.backend.isWebGPUBackend?'webgpu':'webgl');
      // Visibility and accessibility may have changed while init was pending.
      next.hidden=canvas.hidden;
      for(const name of ['aria-label','class','tabindex']){
        if(canvas.hasAttribute(name))next.setAttribute(name,canvas.getAttribute(name));
      }
      canvas.replaceWith(next);
      return result;
    }catch(error){
      try{candidate?.dispose();}catch{} // partially initialised backend
      console.warn('Could not initialise WebGPU.',error);
      return null;
    }
  };
  const first=asked==='webgpu' && await gpu();
  if(first)return first;
  let plain;
  try{plain=new THREE.WebGLRenderer({...options,canvas});}
  catch(error){
    const other=asked!=='webgpu' && await gpu();
    if(other)return other;
    throw error;
  }
  return finish(plain,'webgl');
}

function textureLimit(renderer){
  return renderer?.capabilities?.maxTextureSize ?? renderer?.backend?.device?.limits.maxTextureDimension2D ?? 4096;
}
