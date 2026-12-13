'use strict';
const magAccess=(()=>{
  const tickets=new Map(),tabs=new Map(),host='com.os2121.browser',alarm='browser-retry';
  const id=()=>crypto.randomUUID().replaceAll('-','');
  const error=s=>{throw new Error(s)};
  const changed=()=>error('The page changed or access expired. Read it again.');
  const success=content=>({ok:true,content});
  let port,starting=false,version,checks,epoch=0;
  function address(url){
    const u=new URL(url);
    if(u.protocol!=='https:'||u.username||u.password||u.port||!/^([a-z\d-]+\.)+[a-z]{2,63}$/.test(u.hostname)||
       /\.(localhost|internal|local|home|lan|onion)$/.test(u.hostname)||
       /[?&#/](access_token|token|passw(or)?d|session|auth|otp|code|signature|secret)=/i.test(u.href))
      error('This address is unavailable. Use an ordinary HTTPS page.');
    return u;
  }
  const permitted=async(origin,sites)=>(sites.includes('*')||sites.includes(origin))&&
    await chrome.permissions.contains({origins:[origin+'/*']});
  const regular=t=>t&&!t.incognito&&!t.discarded&&!t.pendingUrl&&t.url?.startsWith('https://');
  async function authorized(t,sites){
    if(!regular(t))return false;
    try{return await permitted(address(t.url).origin,sites)}catch{return false}
  }
  async function current(cmd,sites){
    const token=cmd.tab&&tabs.get(cmd.tab);
    if(cmd.tab&&!token)changed();
    let t=token?await chrome.tabs.get(token.id):(await chrome.tabs.query({active:true,lastFocusedWindow:true,windowType:'normal'}))[0];
    if(!token&&t&&!t.incognito){
      const initial=t.id;
      for(let i=0;i<24&&(t.status==='loading'||t.pendingUrl);i++){
        await pause(200);
        t=await chrome.tabs.get(initial);
        if(!t.active||t.incognito)changed();
      }
    }
    if(token&&t.url!==token.url)changed();
    if(t?.status==='loading'||t?.pendingUrl)error('The page is still loading. Wait for it to finish, then read it again.');
    if(!await authorized(t,sites))error('Choose a loaded, approved HTTPS tab in a regular window. Check site access in Privacy.');
    return t;
  }
  async function inject(t,doc,func,args){
    const target={tabId:t.id};
    if(doc)target.documentIds=[doc];
    const [out]=await chrome.scripting.executeScript({target,func,args});
    if(!out?.documentId||doc&&doc!==out.documentId)changed();
    if(!out.result?.ok)error(out.result?.error||'This page cannot be read. Check site access or refresh.');
    return out;
  }
  function risky(u){
    // Even with permanent access, review possible state changes and outbound data.
    if(/(logout|signout|unsubscribe|delete|remove|checkout|payment|purchase|confirm|submit|invite|accept|approve|authorize|redeem|send|reset|cancel|download)/i.test(decodeURIComponent(u.href)))return true;
    if(!u.search&&!u.hash)return false;
    return !(u.hostname==='www.youtube.com'&&u.pathname==='/watch'&&/^\?v=[\w-]+(?:&t=\d+s?)?$/.test(u.search)&&!u.hash);
  }
  async function windowId(){
    const windows=await chrome.windows.getAll({windowTypes:['normal']});
    const normal=windows.filter(w=>!w.incognito);
    return (normal.find(w=>w.focused)||normal[0]||error('Open a regular browser window first.')).id;
  }
  async function preview(req){
    const {command:c,sites}=req,op=c.operation;
    const ticket=id(),p={request:JSON.stringify([c,sites,req.titles]),expires:Date.now()+150000,epoch};
    const reply={ok:true,ticket,detail:op};
    if(op==='read'||op==='tabs')reply.detail=op==='read'?'Share visible text and supported controls with ChatGPT':'List authorized tabs'+(req.titles?' with titles':'');
    if(['open','search','launch'].includes(op)){
      p.windowId=await windowId();
      if(op!=='launch'){
        const dest=address(c.url);
        reply.origin=dest.origin;reply.destination=dest.href;
        p.url=dest.href;
        reply.confirm=!(await permitted(dest.origin,sites))||(op==='open'&&risky(dest));
        reply.detail=op==='search'?'Search '+c.engine+' for '+c.query:'Open a new tab';
      }
    }else if(op!=='tabs'){
      const t=await current(c,sites);
      p.id=t.id;p.url=t.url;
      reply.origin=address(t.url).origin;
      const out=await inject(t,null,magnesiumPage,[c,'preview',t.url,ticket]);
      p.doc=out.documentId;
      reply.detail=out.result.detail||reply.detail+' · '+reply.origin;
      if(op==='close')reply.detail='Close this tab and risk losing unsaved changes?\n'+t.url;
      if(op==='follow'){
        const dest=address(out.result.destination);
        reply.destination=p.dest=dest.href;
        reply.confirm=risky(dest)||!await permitted(dest.origin,sites);
      }
    }
    if(p.epoch!==epoch)changed();
    tickets.clear();tickets.set(ticket,p);
    return reply;
  }
  async function apply(req){
    const {command:c,sites,ticket,titles}=req,op=c.operation;
    const p=tickets.get(ticket);tickets.delete(ticket);
    if(!p||p.expires<Date.now()||p.epoch!==epoch||p.request!==JSON.stringify([c,sites,titles]))changed();
    if(op==='tabs'){
      const all=await chrome.tabs.query({windowType:'normal'});
      tabs.clear();
      const lines=[];
      for(const t of all.slice(0,250)){
        if(!await authorized(t,sites))continue;
        const token=id();
        tabs.set(token,{id:t.id,url:t.url});
        lines.push(token+' '+(t.active?'active ':'')+address(t.url).origin+(titles?' '+(t.title||'').slice(0,140):''));
        if(lines.length>=55)break;
      }
      return success(lines.join('\n')||'No loaded, authorized tabs.');
    }
    if(['launch','search','open'].includes(op)){
      const w=await chrome.windows.get(p.windowId);
      if(w.incognito||w.type!=='normal'||p.epoch!==epoch)changed();
      await chrome.windows.update(w.id,{focused:true});
      if(op==='launch')return success('Chromium is open.');
      if(p.epoch!==epoch)changed();
      const created=await chrome.tabs.create({windowId:w.id,url:p.url,active:true});
      if(created.incognito)changed();
      return success('Requested '+op+' in a new tab on '+address(p.url).origin+'. Wait for loading, then read to verify.');
    }
    const t=await current(c,sites);
    if(p.id!==t.id||p.url!==t.url||p.epoch!==epoch)changed();
    const out=await inject(t,p.doc,magnesiumPage,[c,'apply',p.url,ticket]);
    if(p.epoch!==epoch)changed();
    if(op==='follow'){
      if(p.dest!==address(out.result.destination).href)changed();
      await chrome.tabs.update(t.id,{url:p.dest});
      return success('Navigation requested. Read the destination after it loads.');
    }
    if(op==='switch'){
      await chrome.tabs.update(t.id,{active:true});await chrome.windows.update(t.windowId,{focused:true});
      return success('Selected the requested tab.');
    }
    if(op==='close'){
      await chrome.tabs.remove(t.id);return success('Requested closure of the reviewed tab.');
    }
    if(['back','forward','reload'].includes(op)){
      await chrome.tabs[({back:'goBack',forward:'goForward',reload:'reload'})[op]](t.id);
      return success('Navigation requested. Check the new page.');
    }
    if(['read','headings','selection','up','down','find'].includes(op)){
      const text=await inject(t,p.doc,page,[op,'',p.url,c.query||'']);
      return success([text.result.content,out.result.content].filter(Boolean).join('\n').slice(0,14500));
    }
    return out.result;
  }
  async function handle(req){
    try{
      if(req.phase==='preview')return await preview(req);
      if(req.phase==='apply')return await apply(req);
      changed();
    }catch(e){return {ok:false,error:/^(The page|This |Choose |Open |Scroll |Complete |Review |No visible|Playback |Check )/.test(e.message)?e.message.slice(0,250):'Chromium could not complete this action. Check the site, page loading and permissions.'}}
  }
  const reset=()=>{epoch++;tickets.clear();tabs.clear()};
  const patterns=sites=>sites.map(s=>s==='*'?'https://*/*':s+'/*');
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  async function probe(){
    const url=chrome.runtime.getURL('probe.html')+'#'+id(),next=url+'-end';
    const result={tabs:false,navigation:false,interaction:false};
    let tab;
    try{
      tab=await chrome.tabs.create({windowId:await windowId(),active:false,url});
      result.tabs=Boolean(tab.id);
      for(const dest of [url,next]){
        if(dest===next)await chrome.tabs.update(tab.id,{url:dest});
        for(let i=0;i<40;i++){
          await pause(75);
          const t=await chrome.tabs.get(tab.id);
          if(t.active||(![url,next,''].includes(t.url)&&t.pendingUrl!==dest))return result;
          if(t.url===dest&&t.title==='OS2121 check '+dest.split('#')[1]){
            if(dest===url)result.interaction=true;else result.navigation=true;
            break;
          }
        }
        if(!result.interaction)break;
      }
    }catch{}finally{
      if(tab)try{
        const t=await chrome.tabs.get(tab.id);
        if(!t.active&&[url,next].includes(t.url)&&!t.pendingUrl)await chrome.tabs.remove(tab.id);
      }catch{}
    }
    return result;
  }
  async function report(p){
    const {sites}=await chrome.storage.local.get('sites');
    checks.permissions=Boolean(sites?.length&&await chrome.permissions.contains({origins:patterns(sites)}));
    if(p===port)p.postMessage({type:'health',checks});
  }
  async function hello(p,msg){
    version=msg.version+'-'+chrome.runtime.getManifest().version;
    const {diagnostic}=await chrome.storage.local.get('diagnostic');
    const test=diagnostic?.version===version?diagnostic.result:await probe();
    if(test.navigation&&test.interaction)await chrome.storage.local.set({diagnostic:{version,result:test}});
    checks={...test,extension:Boolean(chrome.scripting?.executeScript),native:true,appearance:msg.appearance};
    await report(p);
  }
  async function connect(){
    if(port||starting||chrome.extension.inIncognitoContext)return;
    starting=true;
    try{
      const {profile}=await chrome.storage.local.get('profile');
      if(!profile)return;
      const p=port=chrome.runtime.connectNative(host);
      p.onDisconnect.addListener(()=>{
        void chrome.runtime.lastError;
        if(port!==p)return;
        reset();port=null;checks=null;
        chrome.alarms.create(alarm,{delayInMinutes:1});
      });
      p.onMessage.addListener(async req=>{
        try{
          if(p!==port)return;
          if(req.type==='hello'){await hello(p,req);return}
          const response=await handle(req);
          if(p===port)p.postMessage(response);
        }catch{if(p===port){port=null;p.disconnect();chrome.alarms.create(alarm,{delayInMinutes:1})}}
      });
      p.postMessage({type:'hello',profile});
    }catch{port=null;chrome.alarms.create(alarm,{delayInMinutes:1})}finally{starting=false}
  }
  // A regular window is the wake-up signal. Only a pending, unexpired
  // request from the unlocked local account can open our own options.
  let opening=null,offered='';
  function offer(manual=false){
    if(chrome.extension.inIncognitoContext)return Promise.resolve(false);
    if(opening)return opening;
    opening=(async()=>{
      try{
        const cfg=await chrome.runtime.sendNativeMessage(host,{type:'pending'});
        if(!cfg?.ok||!/^[a-f0-9]{32}$/.test(cfg.nonce||''))return false;
        if(manual||offered!==cfg.nonce){
          await chrome.runtime.openOptionsPage();
          offered=cfg.nonce;
          try{await chrome.runtime.sendMessage({type:'refreshSetup',nonce:cfg.nonce})}catch{}
        }
        return true;
      }catch{return false}
    })().finally(()=>{opening=null});
    return opening;
  }
  chrome.windows.onCreated.addListener(w=>{if(!w.incognito&&w.type==='normal')offer()});
  chrome.runtime.onStartup.addListener(()=>{offer();connect()});
  chrome.runtime.onInstalled.addListener(()=>{offer();connect()});
  chrome.alarms.onAlarm.addListener(a=>{if(a.name===alarm)connect()});
  chrome.tabs.onRemoved.addListener(tabId=>{
    for(const [token,t] of tabs)if(t.id===tabId)tabs.delete(token);
    for(const [token,t] of tickets)if(t.id===tabId)tickets.delete(token);
  });
  chrome.permissions.onRemoved.addListener(()=>{reset();if(port&&checks)report(port)});
  chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
    if(!['paired','removed'].includes(msg?.type)||sender.id!==chrome.runtime.id||sender.url?.split('#')[0]!==chrome.runtime.getURL('setup.html'))return;
    reset();port?.disconnect();port=null;checks=null;
    if(msg.type==='paired')connect();
    reply(true);
  });
  connect();
  return {handle,reset,probe,offer};
})();
