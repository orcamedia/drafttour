// Exercise startup and context ownership without requiring a GPU.
const assert = require('node:assert/strict');
const vm = require('node:vm'), fs = require('node:fs');
const three = require('../drafttour/vendor/three.min.js');
const source = fs.readFileSync(require.resolve('../drafttour/viewer/renderer.js'), 'utf8');
assert.equal(three.REVISION, '180');
for(const name of ['WebGLRenderer','WebGPURenderer','ClippingGroup','PMREMGenerator','WebGPUPMREMGenerator']){
  assert.equal(typeof three[name],'function',name);
}
function canvas(){
  return {dataset:{}, cloneNode:canvas, hasAttribute:()=>false, replaceWith(next){this.next=next;}};
}
async function start(mode,options={}){
  const original=canvas(),calls=[];
  class WebGLRenderer{
    constructor({canvas}){
      assert.equal(canvas,original);
      calls.push('webgl');
      this.domElement=canvas;
      this.shadowMap={};
    }
  }
  class WebGPURenderer{
    constructor({canvas}){
      assert.notEqual(canvas,original);
      calls.push('webgpu');
      this.domElement=canvas;
      this.shadowMap={};
    }
    async init(){
      original.hidden=true;
      if(mode==='failed')throw Error('device unavailable');
      this.backend={isWebGPUBackend:mode!=='internal'};
    }
    dispose(){calls.push('dispose');}
  }
  const create=vm.runInNewContext(source+'\ncreateRenderer',{
    THREE:{WebGLRenderer,WebGPURenderer},navigator:{gpu:mode!=='missing'},
    URLSearchParams,location:{search:mode==='forced'?'?renderer=webgl':''},console:{warn(){}},
    reflectionStudio(_,r){if(mode==='environment' && r.backend)throw Error('PMREM failed');return {texture:1};}
  });
  const {renderer,environment}=await create(original,options);
  assert.equal(renderer.domElement,original.next||original);
  if(original.next)assert.equal(original.next.hidden,true);
  if(options.studio)assert.equal(environment.texture,1);
  return [renderer.domElement.dataset.renderer,...calls];
}
(async()=>{
  assert.deepEqual(await start('ready',{studio:true}),['webgpu','webgpu']);
  assert.deepEqual(await start('internal'),['webgl','webgpu']);
  for(const mode of ['failed','environment'])
    assert.deepEqual(await start(mode,{studio:true}),['webgl','webgpu','dispose','webgl']);
  for(const mode of ['missing','forced'])assert.deepEqual(await start(mode),['webgl','webgl']);
  assert.deepEqual(await start('ready',{webgl:true}),['webgl','webgl']);
})().catch(error=>{console.error(error);process.exitCode=1;});
