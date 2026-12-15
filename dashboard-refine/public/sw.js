// Network-only service worker. Never read or write CacheStorage, IndexedDB or API data.
// No offline private content; navigation fails offline. Scope limited to /refine/.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url);
 if(event.request.method==='GET'&&url.origin===self.location.origin&&url.pathname.startsWith('/refine/')){
  event.respondWith(fetch(event.request,{cache:'no-store'}));
 }
});
