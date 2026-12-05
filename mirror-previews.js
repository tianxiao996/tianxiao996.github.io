/* Mirror preview references always point to the public placeholder. Only the
   background fetch carries the session token; it is never included in an image URL. */
window.MirrorPreviews = (() => {
  'use strict';
  const placeholder = new URL('assets/preview-login-required.webp', document.baseURI);
  const endpoint = 'https://tianxiao-reviewed-mirror.2865036763.workers.dev/api/mirror/preview';
  const images = new Map();
  const downloads = new Map();
  let identity = token();
  let suspended = false, denied = null;
  function token() {
    try {
      const user = JSON.parse(sessionStorage.getItem('tx_reviewed_mirror_viewer') || 'null');
      return sessionStorage.getItem('TX_REVIEWED_ADMIN_DISABLED') || user?.sessionToken || user?.token || '';
    } catch { return sessionStorage.getItem('TX_REVIEWED_ADMIN_DISABLED') || ''; }
  }
  function ref(kind, id, index = 0) {
    return placeholder.href + '#' + new URLSearchParams({kind,id,index:String(index)});
  }
  function keyOf(img) {
    const src = img.getAttribute('src') || '';
    return src.startsWith(placeholder.href+'#') ? src.slice(placeholder.href.length + 1) : '';
  }
  function detach(img, item) {
    img.removeAttribute('srcset');
    img.alt='登录后查看预览图';
    const job = item.job;
    if (!job) return;
    item.job = null;
    job.users.delete(img);
    if (!job.users.size) {
      job.controller.abort();
      if (job.blobUrl) URL.revokeObjectURL(job.blobUrl);
      downloads.delete(item.key);
    }
  }
  function sync() {
    const next = token();
    if (identity===next) return;
    identity=next;denied=null;
    for (const [img,item] of images) detach(img,item);
    for (const [img,item] of images) if (item.visible) hydrate(img,item);
  }
  async function load(key, job, auth) {
    try {
      const r = await fetch(endpoint+'?'+key, {headers:{Authorization:'Bearer '+auth},
        signal:job.controller.signal,credentials:'omit',cache:'no-store',redirect:'error'});
      if ((r.status===401 || r.status===403) && identity===auth && token()===auth && downloads.get(key)===job) {
        denied=auth;
        for(const [img,item] of images)detach(img,item);
        return;
      }
      if (!r.ok) throw Error(String(r.status));
      // Non-site hosts remain ordinary image loads. Never forward Authorization to them.
      const type=(r.headers.get('content-type')||'').split(';')[0];
      let src;
      if (type==='application/json') {
        const u=new URL((await r.json()).imageUrl);
        if (u.protocol!=='https:' || u.username || u.password) throw Error('image URL');
        src=u.href;
      } else {
        if (!type.startsWith('image/')) throw Error('image response');
        const blob=await r.blob();
        if (downloads.get(key)!==job || auth!==token()) return;
        src=job.blobUrl=URL.createObjectURL(blob);
      }
      if (downloads.get(key)!==job || auth!==token()) return;
      job.src=src;
      for (const img of job.users) if(img.isConnected && keyOf(img)===key){img.srcset=src;img.alt=images.get(img).alt}
    } catch (error) {
      if (job.controller.signal.aborted || downloads.get(key)!==job) return;
      job.failed=true;
      for(const img of job.users) img.title='预览暂不可用，点击重试';
    }
  }
  function hydrate(img,item) {
    if (suspended || !identity || identity===denied || identity!==token() || item.job || !img.isConnected) return;
    let job=downloads.get(item.key);
    if (!job) {
      job={users:new Set(),controller:new AbortController(),src:'',blobUrl:'',failed:false};
      downloads.set(item.key,job);
    }
    item.job=job;job.users.add(img);
    if (job.src){img.srcset=job.src;img.alt=item.alt}
    else if (!job.pending) job.pending=load(item.key,job,identity);
  }
  const visibility=typeof IntersectionObserver==='function' ? new IntersectionObserver(entries=>{
    sync();
    for(const entry of entries){
      const item=images.get(entry.target);if(!item)continue;
      item.visible=entry.isIntersecting;
      if(item.visible)hydrate(entry.target,item);
    }
  },{rootMargin:'100px'}) : {observe(img){const item=images.get(img);item.visible=true;hydrate(img,item)},unobserve(){}};
  function track(img) {
    const key=img.isConnected && keyOf(img), previous=images.get(img);
    if (previous?.key===key) return;
    if (previous){detach(img,previous);visibility.unobserve(img);images.delete(img);img.removeAttribute('title')}
    if (!key) return;
    images.set(img,{key,visible:false,job:null,alt:previous?.alt||img.alt||'游戏预览图'});
    img.alt='登录后查看预览图';
    visibility.observe(img);
  }
  function visit(node) {
    if(node.nodeType!==1)return;
    if(node.tagName==='IMG') track(node);
    else node.querySelectorAll('img').forEach(track);
  }
  new MutationObserver(records=>{
    for(const r of records){
      if(r.type==='attributes')track(r.target);
      else {r.removedNodes.forEach(visit);r.addedNodes.forEach(visit)}
    }
  }).observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['src']});
  document.querySelectorAll('img').forEach(track);
  function retry(img) {
    const item=images.get(img);
    if(!item)return false;
    if(!identity || identity===denied){requestLogin();return true}
    const viewers=item.job ? [...item.job.users] : [img];
    for(const other of viewers)detach(other,images.get(other));
    for(const other of viewers){other.removeAttribute('title');hydrate(other,images.get(other))}
    return true;
  }
  function requestLogin() {
    if (typeof window.openUserModal==='function') window.openUserModal();
    else if (window.parent!==window) window.parent.postMessage({type:'tx-poll:login'}, location.origin);
    else location.assign('./');
  }
  document.addEventListener('click',e=>{
    const img=e.target.closest?.('img') || e.target.closest?.('.img-wrap,.detail-gallery-slide,.banner-slide,.carousel-slide')?.querySelector('img'),item=images.get(img);
    if(!item)return;
    if((!token() || token()===denied) && (img.closest('.detail-gallery-wrap,#imagePreviewModal,#bannerSection,.carousel-slide') || img.closest('#candidateDetail'))){
      e.preventDefault();e.stopImmediatePropagation();requestLogin();
    }else if(item.job?.failed){
      e.preventDefault();e.stopImmediatePropagation();
      retry(img);
    }
  },true);
  window.addEventListener('storage',sync);
  window.addEventListener('focus',sync);
  window.addEventListener('pagehide',()=>{
    suspended=true;
    for(const [img,item] of images)detach(img,item);
  });
  window.addEventListener('pageshow',()=>{
    suspended=false;sync();
    for(const [img,item] of images)if(item.visible)hydrate(img,item);
  });
  // Account updates also reach card galleries inside the same-origin voting frame.
  window.addEventListener('message',e=>{if(e.source===window.parent && e.origin===location.origin && e.data?.type==='mirror-preview-session')sync()});
  return {ref,token,sync,retry,requestLogin,locked:()=>!token()||denied===token(),placeholder:placeholder.href};
})();
