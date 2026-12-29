// Exercise the scripts from a built packet, including replies to a reply.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function openPacket(html){
  const nodes={},get=id=>nodes[id]??=new Element(id);
  class Element{
    constructor(id){this.id=id;this.value='';this.children=[];this.classList={toggle(){}};}
    setAttribute(){}
    get firstChild(){return this.children[0];}
    add(option){if(!this.children.length)this.value=option.value;this.append(option);}
    append(...children){this.children.push(...children);}
    replaceChildren(){this.children=[];}
    scrollTo(){}
    focus(){}
    click(){this.onclick?.();}
  }
  for(const id of ['feedback','payload']){
    const tag=html.match(new RegExp('<script id="'+id+'" type="application/json">([\\s\\S]*?)</script>'));
    get(id).outerHTML=tag[0];get(id).textContent=tag[1];
  }
  const panels=['plans','areas','photos','furniture','review'].map(get);
  const nav=[...panels,get('live')].map(p=>({dataset:{page:p.id},setAttribute(){}}));
  const document={documentElement:{outerHTML:html.replace(/^<!doctype html>/i,'')},
    getElementById:get,createElement:tag=>new Element(tag),querySelector:()=>get('iframe'),
    querySelectorAll:s=>s==='nav button'?nav:panels};
  const ctx={document,window:{scrollTo(){},addEventListener(){}},setTimeout(){},
    Option:class{constructor(text,value){this.value=value;}},
    Blob:class{constructor(parts){this.content=parts.join('');}},
    URL:{createObjectURL(blob){ctx.reply=blob.content;return 'blob:local';}}};
  const [languages,app]=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
  vm.runInNewContext(languages+';SPEECH.start=()=>{};'+app,ctx);      // in English: choosing a language needs a real page
  return {get,ctx,nav};
}
const original=fs.readFileSync(process.argv[2],'utf8');
const {get,ctx,nav}=openPacket(original);
assert.ok(get('drawing').src.startsWith('data:image/png'));
assert.ok(get('pdf').href.startsWith('data:application/pdf'));
assert.ok(get('inventory').children.length);
assert.ok(get('schedule').children.length);
nav.find(b=>b.dataset.page==='review').onclick();
get('approve').click();
assert.match(get('error').textContent,/name/);
get('name').value='Test reviewer';
get('changes').click();
assert.match(get('error').textContent,/comment/);
const message='Please move this </script><img src=x> $&';
get('message').value=message;
get('subject').value='0';
get('download').click();
assert.equal(ctx.reply,undefined);
get('add').click();
get('changes').click();
get('download').click();
assert.ok(!ctx.reply.includes('</script><img src=x>'));
const reply=openPacket(ctx.reply);
assert.equal(reply.get('review').hidden,false);
assert.match(reply.get('status').textContent,/Changes requested by Test reviewer/);
assert.equal(reply.get('comments').firstChild.children[1].textContent,message);
reply.get('reopen').click();
reply.get('approve').click();
reply.get('download').click();
const approved=openPacket(reply.ctx.reply);
assert.match(approved.get('status').textContent,/Approved by Test reviewer/);
assert.equal(approved.get('payload').textContent,get('payload').textContent);
assert.equal(approved.get('composer').hidden,true);

// Loading the iframe is independent of requesting the GPU device.
(async()=>{
  const frame=get('iframe');
  let ready,entered=false;
  frame.contentWindow={tourReady:new Promise(resolve=>ready=resolve)};
  get('scene').value='0';
  const visit=get('visit').onclick();
  const loaded=frame.onload();
  await Promise.resolve();
  assert.equal(entered,false);
  Object.assign(frame.contentWindow,{__kit:{enter(){entered=true;},speak(){}},__view:{}});
  ready();
  await loaded;
  await visit;
  assert.equal(entered,true);
})().catch(error=>{console.error(error);process.exitCode=1;});
