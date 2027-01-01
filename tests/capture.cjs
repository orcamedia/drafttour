// Exercise capture on a device with simulated camera, document and IndexedDB.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {webcrypto}=require('node:crypto');
const sessions=new Map(),images=new Map(),nodes={},listeners={};
const db={
  transaction(){
    const tx={abort(){this.failed=true;this.onabort();},objectStore(name){
      const rows=name==='sessions'?sessions:images;
      function read(value){
        const req={result:structuredClone(value)};
        queueMicrotask(()=>req.onsuccess());
        return req;
      }
      return {getAll:()=>read([...rows.values()]),get:key=>read(rows.get(key)),
        delete:key=>rows.delete(key),put:(row,key)=>rows.set(key||row.id,structuredClone(row))};
    }};
    setImmediate(()=>{if(!tx.failed)tx.oncomplete();});
    return tx;
  }
};
const indexedDB={open(){const req={result:db};queueMicrotask(()=>req.onsuccess());return req;}};
class Element{
  constructor(){this.children=[];this.value='';this.parentElement={};}
  replaceChildren(...items){this.children=items;}
  append(...items){this.children.push(...items);}
  setAttribute(key,value){this[key]=value;}
  getAttribute(key){return this[key];}
  removeAttribute(key){delete this[key];}
  showModal(){this.open=true;}
  close(){this.open=false;this.onclose();}
  click(){return this.onclick();}
  getContext(){return {drawImage(){},getImageData(){return {data:[0,0,0,255]};}};}
  toDataURL(){return 'thumb';}
  toBlob(done){done(new Blob(['live'],{type:'image/jpeg'}));}
  play(){}
}
const $=id=>nodes[id]??=new Element();
const eventTarget={addEventListener(key,fn){listeners[key]=fn;}};
let stopped=false;
const track={stop(){stopped=true;}};
const stream={getTracks:()=>[track],getVideoTracks:()=>[track]};
const ctx=vm.createContext({$,indexedDB,Blob,URL,TextEncoder,crypto:webcrypto,location:{href:'https://test.invalid/app/'},
  navigator:{mediaDevices:{getUserMedia:async options=>{assert.equal(options.audio,false);return stream;}}},
  window:eventTarget,document:{...eventTarget,createElement:()=>new Element()},Option:Element,askFirst:async()=>true,
  createImageBitmap:async()=>({width:640,height:480,close(){}}),
  DATA:{pwa:'starter'},plan:{rooms:[{name:'Bedroom'}]},all:{name:'Starter'},M:{},floor:0,designName:'Option A',
  dragging:()=>false,orbit:null,walking:false});
vm.runInContext(fs.readFileSync(__dirname+'/../drafttour/editor/capture.js','utf8'),ctx);
async function settle(){
  for(let i=0;i<20&&$('capWork').inert;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal($('capWork').inert,false);
}
(async()=>{
  ctx.setupCapture();
  $('openCapture').click();await settle();
  $('capKind').value='room';$('capName').value='Suite à deux';$('capRoom').value='Bedroom';
  $('capFeature').value='Door';$('capLength').value='900';
  await $('capNew').click();
  assert.equal(sessions.size,1);
  await $('capStart').click();
  $('capVideo').videoWidth=640;$('capVideo').videoHeight=480;
  await $('capShutter').click();
  assert.equal(images.size,1);
  assert.match($('capMessage').textContent,/Very dark/);
  $('capOverlay').click();assert.equal($('capGhost').hidden,false);
  ctx.document.hidden=true;listeners.visibilitychange();assert.equal(stopped,true);ctx.document.hidden=false;
  $('capClose').click();$('openCapture').click();await settle();
  $('capSessions').children[0].children[1].click();
  await $('capStrip').children[0].click();
  const file=text=>new Blob([text],{type:'image/png'});
  const load=async(id,items)=>{const target=$(id);target.files=items;target.onchange({target});await settle();};
  await load('capSingle',[file('retake')]);assert.equal(images.size,1);
  $('capNext').click();await load('capFiles',[file('discard'),file('keep')]);
  await $('capStrip').children[0].click();await $('capRemove').click();
  assert.equal(images.size,2);
  const [row]=sessions.values(),store=ctx.captureStore();
  await assert.rejects(store('delete',{...row,revision:1}),/another tab/);
  await assert.rejects(ctx.captureImage(file('flat'),'panorama'),/2:1/);
  const zip=await ctx.captureArchive(row,id=>store('image',id),()=>{});
  fs.writeFileSync(process.argv[2],Buffer.from(await zip.arrayBuffer()));
  await $('capBack').click();await $('capSessions').children[0].children[2].click();
  assert.equal(images.size,0);assert.equal(sessions.size,0);
})().catch(e=>{console.error(e);process.exitCode=1;});
