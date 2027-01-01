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
      if(mode.includes('no webgl'))throw Error('no context');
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
      if(mode.includes('failed'))throw Error('device unavailable');
      this.backend={isWebGPUBackend:!mode.includes('internal')};
    }
    dispose(){calls.push('dispose');}
  }
  const create=vm.runInNewContext(source+'\ncreateRenderer',{
    THREE:{WebGLRenderer,WebGPURenderer},navigator:{gpu:!mode.includes('missing')},
    URLSearchParams,location:{search:mode.startsWith('?')?mode.split(' ')[0]:''},console:{warn(){}},
    reflectionStudio(_,r){if(mode.includes('environment') && r.backend)throw Error('PMREM failed');return {texture:1};}
  });
  const {renderer,environment}=await create(original,options);
  assert.equal(renderer.domElement,original.next||original);
  if(original.next)assert.equal(original.next.hidden,true);
  if(options.studio)assert.equal(environment.texture,1);
  return [renderer.domElement.dataset.renderer,...calls];
}
(async()=>{
  const ask='?renderer=webgpu';
  // WebGL 2 first, also where the browser has WebGPU
  for(const mode of ['ready','missing','?renderer=webgl'])assert.deepEqual(await start(mode,{studio:true}),['webgl','webgl']);
  // WebGPU where the address asks for it, and WebGL 2 where that fails
  assert.deepEqual(await start(ask,{studio:true}),['webgpu','webgpu']);
  assert.deepEqual(await start(ask+' internal'),['webgl','webgpu']);
  for(const mode of [' failed',' environment'])
    assert.deepEqual(await start(ask+mode,{studio:true}),['webgl','webgpu','dispose','webgl']);
  assert.deepEqual(await start(ask+' missing'),['webgl','webgl']);
  assert.deepEqual(await start(ask,{webgl:true}),['webgl','webgl']);
  // WebGPU where WebGL 2 does not start, but not where only WebGL 2 will do
  assert.deepEqual(await start('no webgl'),['webgpu','webgl','webgpu']);
  for(const [mode,options] of [['no webgl missing'],['no webgl failed'],['?renderer=webgl no webgl'],['no webgl',{webgl:true}]])
    await assert.rejects(start(mode,options),/no context/);
})().catch(error=>{console.error(error);process.exitCode=1;});
