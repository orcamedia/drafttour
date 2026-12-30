// Cache only this app's generated files. Never intercept Studio or other projects.
const root=self.registration.scope;
const assets=ASSET_FILES.map(file=>new URL(file,root).href);
const prefix='drafttour:'+root+':';
const current=prefix+'/*VERSION*/';
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache=await caches.open(current);
  await cache.addAll(assets.map(url=>new Request(url,{cache:'reload'})));
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const name of await caches.keys()){
    if(name.startsWith(prefix)&&name!==current) await caches.delete(name);
  }
  await self.clients.claim();
})()));
self.addEventListener('fetch',event=>{
  if(event.request.method!=='GET')return;
  const url=new URL(event.request.url);
  if(event.request.mode==='navigate')url.search='';
  const key=url.href===root?assets[0]:url.href;
  if(!assets.includes(key))return;
  event.respondWith((async()=>{
    const cache=await caches.open(current);
    return await cache.match(key)||fetch(event.request);
  })());
});
