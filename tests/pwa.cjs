// Check the installed worker in a nested folder with a second app on the origin.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const folder=process.argv[2],root='https://example.test/design/flat/';
const events={},stored=new Map(),removed=[];
const cache={
  async addAll(files){
    for(const file of files){
      assert.ok(file.url.startsWith(root));
      stored.set(file.url,fs.readFileSync(folder+'/'+file.url.slice(root.length)));
    }
  },
  async match(url){return stored.get(url);}
};
const caches={
  async open(){return cache;},
  async keys(){return ['drafttour:'+root+':old','drafttour:https://example.test/other/:old','other'];},
  async delete(key){removed.push(key);}
};
const self={registration:{scope:root},clients:{claim(){}},addEventListener:(name,handler)=>events[name]=handler};
vm.runInNewContext(fs.readFileSync(folder+'/sw.js','utf8'),{self,caches,URL,Request:class{constructor(url){this.url=url;}}});
async function fire(name){
  let promise;
  events[name]({waitUntil(p){promise=p;}});
  await promise;
}
async function offline(path,method='GET'){
  let promise;
  events.fetch({request:{method,mode:'navigate',url:root+path},respondWith(p){promise=p;}});
  return promise;
}
(async()=>{
  await fire('install');await fire('activate');
  assert.deepEqual(removed,['drafttour:'+root+':old']);
  const index=await offline('');
  assert.ok(index.includes('manifest.webmanifest'));
  assert.equal(await offline('index.html?home=1'),index);
  const manifest=JSON.parse(await offline('manifest.webmanifest'));
  for(const icon of manifest.icons) assert.ok((await offline(icon.src)).length);
  assert.equal(await offline('generate','POST'),undefined);
  assert.equal(await offline('outside'),undefined);
  assert.equal(await offline('index.html','POST'),undefined);
})().catch(e=>{console.error(e);process.exitCode=1;});
