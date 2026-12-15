// Lofi Gecko Service Worker: App offline verfügbar, Updates kommen bei Netz automatisch
const CACHE='lofi-gecko-1.10.0';
const FILES=['./','./index.html','./stems.js','./pi.js','./bib.js','./archiv.js','./schnitt.js','./manifest.webmanifest','./icon-192.png','./icon-512.png','./icon-maskable-512.png'];
self.addEventListener('install',e=>{ e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES))); self.skipWaiting(); });
self.addEventListener('activate',e=>{ e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k))))); self.clients.claim(); });
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET') return;
  // nur eigene Dateien und die ONNX-Laufzeit (jsDelivr) cachen; das große Modell legt stems.js selbst ab
  const u=new URL(e.request.url); if(u.origin!==location.origin&&u.hostname!=='cdn.jsdelivr.net') return;
  e.respondWith(fetch(e.request).then(r=>{ const cp=r.clone(); caches.open(CACHE).then(c=>c.put(e.request,cp)); return r; }).catch(()=>caches.match(e.request).then(r=>r||caches.match('./index.html'))));
});
