// A canvas can only acquire one type of context. Keep the original available
// for WebGL even if WebGPU fails after acquiring its context.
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
  if(!webgl && globalThis.navigator?.gpu && new URLSearchParams(location.search).get('renderer')!=='webgl'){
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
      console.warn('Could not initialise WebGPU. Trying WebGL.',error);
    }
  }
  return finish(new THREE.WebGLRenderer({...options,canvas}),'webgl');
}

function textureLimit(renderer){
  return renderer?.capabilities?.maxTextureSize ?? renderer?.backend?.device?.limits.maxTextureDimension2D ?? 4096;
}
