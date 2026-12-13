'use strict';
window.MagBrowser=(()=>{
  const actions={open:'Open Chromium and websites',search:'Search Google, Yahoo and YouTube',read:'Read and summarize pages',
    navigate:'Follow links, scroll, use controls and play media',tabs:'List, switch and close approved tabs',forms:'Fill empty text fields'};
  const modes={once:'Ask every time',ten:'Offer 10 minutes',always:'Allow until revoked'};
  const checks={extension:'Extension',native:'Desktop connection',tabs:'Tab creation',navigation:'Navigation',interaction:'Test page controls',permissions:'Website permissions',appearance:'Theme configuration'};
  async function offer(c){
    if(c.state.workspace!=='chatgpt'||!c.state.onboarded||c.state.accessPreset==='essential')return;
    try{
      const cfg=await c.call('access.browser',{operation:'status'});
      if(cfg?.state==='new'&&!cfg.blocked&&(!c.panelName()||c.panelName()==='chat'))c.panel('browser','Welcome');
    }catch{} // Sign-in may still be pending.
  }
  async function render(c,d,welcome){
    const {el,button,field,group,pick,call,panel}=c;
    const note=s=>el('p',s,'drawer-note');
    const box=el('section',null,'browser-options');
    d.append(box);
    let cfg;
    try{cfg=await call('access.browser',{operation:'status'})}catch{
      box.append(note('Sign in to ChatGPT to set up this browser.'),button('Open chat',()=>panel('chat')));return;
    }
    if(!box.isConnected||!cfg?.account)return;
    if(cfg.blocked){box.append(note('Check the Chromium and workspace blocks in Security & Privacy → Applications and input, then allow Chromium requests under AI access.'));return}
    const account=cfg.account;
    const end=async action=>{
      await call('access.browser',{account,operation:action});
      if(welcome)panel('chat');else c.closePanel();
    };
    function options(){
      box.replaceChildren(el('h3','Let ChatGPT work in Chromium'),note('Choose what voice and chat can do in your regular profile. Page text may be sent to ChatGPT. Private windows are excluded.'));
      const choices={};
      for(const [k,title] of Object.entries(actions)){
        const input=choices[k]=el('input');input.type='checkbox';input.checked=cfg.caps?cfg.caps.includes(k):k!=='forms';
        input.setAttribute('aria-label',title);
        box.append(field(title,'',input));
      }
      const all=el('input');all.type='checkbox';all.checked=cfg.sites?.[0]==='*';all.setAttribute('aria-label','All supported HTTPS sites');
      const sites=el('textarea');
      sites.rows=3;sites.setAttribute('aria-label','Approved websites');
      sites.value=cfg.sites&&!all.checked?cfg.sites.join('\n'):'www.youtube.com\nwww.google.com\nsearch.yahoo.com';
      all.onchange=()=>{sites.hidden=all.checked};all.onchange();
      const mode=pick(modes,cfg.mode||'ten',()=>{});
      mode.setAttribute('aria-label','Routine permissions');
      box.append(field('All supported HTTPS sites','Leave off to choose exact website names below.',all),sites,
        field('Routine actions','Website access stays connected between logins.',mode),
        note('Buttons, submissions and tab closure always ask. Text entry can be approved for up to ten minutes. Complete sign-in and payments yourself.'));
      const start=button('Continue in Chromium',async()=>{
        const caps=Object.keys(choices).filter(k=>choices[k].checked);
        const origins=all.checked?['*']:sites.value.trim().split(/[\s,]+/).filter(Boolean).map(v=>/^https:\/\//.test(v)?v:'https://'+v);
        if(!caps.length||!origins.length)throw Error('Choose actions and at least one website.');
        if(!all.checked&&origins.some(v=>!/^https:\/\/[a-z0-9.-]+\/?$/i.test(v)))throw Error('Enter only HTTPS website names, one per line.');
        await call('access.browser',{operation:'connect',account,sites:origins,caps,mode:mode.value});
        panel('browser');
      },'primary');
      box.append(group(start,button(cfg.state==='paired'?'Cancel':'Set up later',()=>cfg.state==='paired'?panel('browser'):end('later'))));
    }
    if(cfg.state==='paired'){
      box.append(el('h3',cfg.connected?'Connected to Chromium':'Paired with Chromium'),
        note(modes[cfg.mode]+' · '+(cfg.sites[0]==='*'?'All supported HTTPS websites':cfg.sites.join(', '))),
        note(cfg.caps.map(k=>actions[k]).join(' · ')));
      if(!cfg.connected)box.append(note('Open your regular profile. If it stays disconnected, restart Chromium and verify that the OS2121 extension is enabled.'));
      if(cfg.health){
        box.append(el('h3','Last compatibility check'),note('Chromium '+cfg.health.version+' · Local test page'));
        for(const [k,name] of Object.entries(checks))box.append(field(name,'',el('span',cfg.health.checks[k]?'Passed':'Check')));
      }
      box.append(group(button('Change access',options),button('Refresh',()=>panel('browser')),button('Revoke access',()=>end('disable'))),
        note('Revoking stops this account immediately. To remove the extension’s site permissions for every account, use its options in Chromium.'));
    }else if(cfg.state==='pending'){
      box.append(el('h3','Finish in Chromium'),note('Look for Browser Access in the new Chromium window. If it did not appear, click the OS2121 extension icon or open its Options within ten minutes. You can close the old blocked tab.'),
        group(button('Check connection',()=>panel('browser')),button('Start again',options),button('Cancel',()=>end('disable'))));
    }else options();
    if(c.canShare())d.append(button('Share a screen view instead',()=>panel('chat','screen')));
  }
  function bind(c){
    const b=document.getElementById('browser-stop');
    let timer,computer=false,browser=false;
    function show(){
      b.hidden=!browser&&!computer;
      b.textContent=(browser?'Chromium':'Computer')+' · Stop';
      b.setAttribute('aria-label',browser?'Stop browser task':'Stop computer task');
      document.documentElement.classList.toggle('browser-running',!b.hidden);
    }
    window.magnesiumComputerActivity=active=>{computer=!!active;show()};
    window.magnesiumBrowserActivity=active=>{
      clearTimeout(timer);
      browser=!!active;show();
      if(active)timer=setTimeout(()=>window.magnesiumBrowserActivity(false),185000);
    };
    b.onclick=c.invoke(async()=>{
      if(computer){await c.call('security.stop');MagComputer.reset()}
      else await c.call('chat.stop',{provider:'chatgpt'});
      window.magnesiumBrowserActivity(false);
    });
  }
  return {render,bind,offer};
})();
