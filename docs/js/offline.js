export function setupOffline(label) {
  let registration;
  let sequence=0;
  const watched=new WeakSet();

  function status(text,ready=false) {
    label.textContent=text;
    label.dataset.ready=String(ready);
  }

  function request(worker,kind) {
    return new Promise((resolve,reject)=>{
      const channel=new MessageChannel();
      const timer=setTimeout(()=>{
        channel.port1.close();
        reject(new Error('保存の確認がタイムアウトしました。'));
      },90000);
      channel.port1.onmessage=event=>{
        clearTimeout(timer);
        channel.port1.close();
        resolve(event.data);
      };
      worker.postMessage({kind},[channel.port2]);
    });
  }

  async function verify(repair=false) {
    const controller=navigator.serviceWorker.controller;
    if (!controller) return;
    if (controller.state!=='activated') {
      watch(controller);
      return;
    }
    const run=++sequence;
    try {
      const result=await request(controller,repair?'repair':'status');
      if (run!==sequence || navigator.serviceWorker.controller!==controller) return;
      if (result.kind==='error') throw new Error(result.message);
      if (result.done===result.total && result.total>0) {
        status(`オフライン利用準備完了（${result.done}/${result.total}）`,true);
      } else {
        status(`オフライン保存 ${result.done}/${result.total}。オンラインで再保存してください。`);
        if (!repair && navigator.onLine) await verify(true);
      }
    } catch (error) {
      if (run===sequence) status(`オフライン保存を確認できません。 ${error.message}`);
    }
  }

  function watch(worker) {
    if (!worker || watched.has(worker)) return;
    watched.add(worker);
    worker.addEventListener('statechange',()=>{
      if (worker.state==='redundant' && !navigator.serviceWorker.controller) {
        status('オフライン保存に失敗しました。オンラインで再試行してください。');
      }
      if (worker.state==='activated') verify();
    });
  }

  async function register(retry=false) {
    if (!('serviceWorker' in navigator)) {
      status('オフライン保存にはHTTPS対応ブラウザが必要です。');
      return;
    }
    try {
      if (!registration) {
        registration=await navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'});
        watch(registration.installing);
        registration.addEventListener('updatefound',()=>watch(registration.installing));
      } else if (retry) {
        try { await registration.update(); } catch { /* Active offline package remains usable. */ }
      }
      await verify(retry);
    } catch (error) {
      status(`オフライン用データを準備できません。 ${error.message}`);
    }
  }

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.addEventListener('controllerchange',()=>verify());
    navigator.serviceWorker.addEventListener('message',event=>{
      const data=event.data;
      if (data.kind==='error' && label.dataset.ready!=='true') status(`オフライン保存に失敗しました。 ${data.message}`);
      if (data.kind==='progress' && label.dataset.ready!=='true') status(`オフライン保存 ${data.done}/${data.total}`);
    });
    window.addEventListener('online',()=>verify(true));
  }
  register();
  return ()=>register(true);
}
