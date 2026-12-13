'use strict';
const el=id=>document.getElementById(id);
let nonce='',ready=false;
const native=msg=>chrome.runtime.sendNativeMessage('com.os2121.browser',{...msg,nonce});
const names={open:'Open Chromium and sites',search:'Search',navigate:'Navigate and use media',tabs:'Manage tabs',read:'Share page text with ChatGPT',forms:'Fill ordinary fields'};
const statusLine=s=>el('status').textContent=s;
const problem=()=>statusLine('Connection incomplete. Check the selected ChatGPT account and restart setup in Settings → Security & Privacy → Browser Access.');
el('cancel').onclick=()=>window.close();
async function setup(){
  const pending=await native({type:'pending'});
  if(!pending.ok)throw Error();
  nonce=pending.nonce||'';
  ready=true;
  if(!/^[0-9a-f]{32}$/.test(nonce)){
    statusLine('To connect or revoke desktop access, open Settings → Security & Privacy → Browser Access. Removing Chromium permissions here disconnects this browser profile for every OS2121 account.');
    el('remove').hidden=false;
    el('remove').onclick=async()=>{
      const {origins}=await chrome.permissions.getAll();
      if(origins?.length)await chrome.permissions.remove({origins});
      await chrome.storage.local.remove(['sites','profile','diagnostic']);
      await chrome.runtime.sendMessage({type:'removed'});
      statusLine('Browser permissions removed. Reconnect from Privacy when needed.');
    };
    return;
  }
  const cfg=await native({type:'setup'});
  if(!cfg?.ok)return problem();
  const {profile=crypto.randomUUID().replaceAll('-','')}=await chrome.storage.local.get('profile');
  const origins=cfg.sites.map(s=>s==='*'?'https://*/*':s+'/*');
  statusLine('Connect this regular Chromium profile to ChatGPT · '+cfg.label+'? Chromium will remember site permissions. OS2121 checks your action choices separately.');
  el('scope').hidden=false;
  el('scope').textContent=[cfg.sites[0]==='*'?'All supported HTTPS websites':cfg.sites.join('\n'),'',
    ...cfg.caps.map(k=>names[k]),'',({once:'Ask every time',ten:'Offer ten-minute permissions',always:'Remember routine access until revoked'})[cfg.mode],
    'Button clicks and submissions require individual review. Keep passwords and codes private.'].join('\n');
  el('accept').hidden=false;
  el('accept').onclick=async()=>{
    el('accept').disabled=true;
    try{
      if(!await chrome.permissions.request({origins})||!await chrome.permissions.contains({origins})){
        statusLine('Chromium declined site access. You can retry or close this tab.');return;
      }
      const res=await native({type:'pair',profile,sites:cfg.sites});
      if(!res.ok)return problem();
      await chrome.storage.local.set({profile,sites:cfg.sites});
      await chrome.storage.local.remove('diagnostic');
      await chrome.runtime.sendMessage({type:'paired'});
      el('accept').hidden=true;
      statusLine('Connected. Return to the OS2121 voice bar to type or speak a request. Change access anytime under Privacy.');
    }catch{problem()}finally{el('accept').disabled=false}
  };
}
chrome.runtime.onMessage.addListener((msg,sender)=>{
  if(sender.id===chrome.runtime.id&&msg.type==='refreshSetup'&&ready&&nonce!==msg.nonce)location.reload();
});
setup().catch(problem);
