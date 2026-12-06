/* global PACKAGE */
importScripts('./sw-assets.js');
const scope=self.registration.scope;
const prefix=`geography-study:${scope}:`;
const cacheName=prefix+PACKAGE.version;
const entries=PACKAGE.files.map(({path,sha256})=>[new URL(path,scope).href,sha256]);
const inventory=new Map(entries);
const home=new URL('./index.html',scope).href;

async function broadcast(message) {
  const clients=await self.clients.matchAll({type:'window',includeUncontrolled:true});
  for (const client of clients) client.postMessage(message);
}

async function checkedResponse(url) {
  const response=await fetch(url,{cache:'reload',credentials:'same-origin'});
  if (!response.ok || response.redirected) throw new Error(`HTTP ${response.status}: ${new URL(url).pathname}`);
  const buffer=await response.clone().arrayBuffer();
  const digest=await crypto.subtle.digest('SHA-256',buffer);
  const actual=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
  if (actual!==inventory.get(url)) throw new Error(`ファイル検証失敗: ${new URL(url).pathname}`);
  return response;
}

let storing=null;
function store() {
  if (storing) return storing;
  storing=(async()=>{
    const cache=await caches.open(cacheName);
    let done=0;
    for (const [url] of entries) {
      if (!await cache.match(url)) await cache.put(url,await checkedResponse(url));
      done++;
      await broadcast({kind:'progress',version:PACKAGE.version,done,total:entries.length});
    }
  })().finally(()=>{storing=null;});
  return storing;
}

self.addEventListener('install',event=>{
  event.waitUntil(store().then(()=>self.skipWaiting()).catch(async error=>{
    await caches.delete(cacheName);
    await broadcast({kind:'error',message:error.message});
    throw error;
  }));
});

self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    const names=await caches.keys();
    await Promise.all(names.filter(name=>name.startsWith(prefix) && name!==cacheName).map(name=>caches.delete(name)));
    await self.clients.claim();
  })());
});

self.addEventListener('message',event=>{
  if (event.data?.kind!=='status' && event.data?.kind!=='repair') return;
  event.waitUntil((async()=>{
    try {
      if (event.data.kind==='repair') await store();
      const cache=await caches.open(cacheName);
      const present=await Promise.all(entries.map(([url])=>cache.match(url)));
      const done=present.filter(Boolean).length;
      event.ports[0]?.postMessage({kind:'status',done,total:entries.length,version:PACKAGE.version});
    } catch (error) {
      event.ports[0]?.postMessage({kind:'error',message:error.message});
    }
  })());
});

self.addEventListener('fetch',event=>{
  if (event.request.method!=='GET') return;
  const request=new URL(event.request.url);
  request.search='';
  request.hash='';
  const url=request.href===scope && event.request.mode==='navigate' ? home : request.href;
  if (!inventory.has(url)) return;
  event.respondWith((async()=>{
    const cache=await caches.open(cacheName);
    const stored=await cache.match(url);
    if (stored) return stored;
    try {
      const response=await checkedResponse(url);
      await cache.put(url,response.clone());
      return response;
    } catch {
      return new Response('保存ファイルがありません。オンラインで再保存してください。',{status:503});
    }
  })());
});
