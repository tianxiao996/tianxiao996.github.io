(() => {
  'use strict';
  const api='https://tianxiao-reviewed-mirror.2865036763.workers.dev';
  const key='tx_reviewed_mirror_viewer';
  const hash=new URLSearchParams(location.hash.slice(1));
  if(hash.get('mirror_login')==='1'){
    const state=sessionStorage.getItem('tx_reviewed_login_state');
    sessionStorage.removeItem('tx_reviewed_login_state');
    if(state&&state===hash.get('state')&&hash.get('session')&&hash.get('id')){
      sessionStorage.setItem(key,JSON.stringify({userId:hash.get('id'),username:hash.get('username')||'镜像用户',sessionToken:hash.get('session')}));
    }
    history.replaceState(null,'',location.pathname+location.search);
  }
  function login(){
    const state=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
    sessionStorage.setItem('tx_reviewed_login_state',state);
    location.assign(api+'/login?state='+state);
  }
  function account(){
    let user=null;try{user=JSON.parse(sessionStorage.getItem(key))}catch{}
    if(!user){login();return}
    let dialog=document.getElementById('reviewedAccount');
    if(!dialog){
      dialog=document.createElement('dialog');dialog.id='reviewedAccount';
      dialog.innerHTML='<h2>镜像账号</h2><p></p><button type="button" class="profile-button">关闭</button> <button type="button" class="profile-button">退出镜像</button>';
      const [close,logout]=dialog.querySelectorAll('button');
      close.onclick=()=>dialog.close();
      logout.onclick=()=>{sessionStorage.removeItem(key);location.reload()};
      document.body.append(dialog);
    }
    dialog.querySelector('p').textContent=user.username;
    dialog.showModal();
  }
  function install(){
    window.openUserModal=login;window.openUserHome=account;
    window.onSidebarLoginClick=()=>{window.closeSidebar?.();account()};
    window.reportCardView=()=>{};window.checkUnreadMails=()=>{};
    window.injectCommentSection=()=>{};
    window.openResourceGuide=async type=>{
      const id=type==='a'?'card_1773316387135_l4ljubymo':'card_1781702944747_gmmdqugl1';
      try{
        const [card]=await ResourceCatalog.cardsById([id]);
        if(!card){showToast('这篇教程暂未在镜像发布');return}
        closeGalleryPanel();openCardDetail(card);
      }catch{showToast('教程暂时无法读取，请重试')}
    };
  }
  document.addEventListener('DOMContentLoaded',install);
  window.addEventListener('pageshow',install);
})();
