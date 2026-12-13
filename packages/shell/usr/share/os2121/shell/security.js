'use strict';
window.MagSecurity=(()=>{
  const labels={normal:'Protected',caution:'Extra verification',paused:'AI paused',disabled:'AI disabled',
    lockdown:'AI lockdown',hold:'Remote login alert'};
  const apps={files:'Files',notes:'Notes',word:'Word',settings:'Settings',calculator:'Calculator',
    history:'History',builder:'Builder',library:'Library',store:'Store',chromium:'Chromium'};
  const sources={provider:'AI workspace',screen:'Screen capture',microphone:'Voice input',clipboard:'Copy voice text'};
  let level='unknown';
  function reflect(next){
    level=next||'unknown';
    const shield=document.getElementById('shield');
    if(shield){
      shield.dataset.level=level;
      shield.title='Security & Privacy · '+(labels[level]||'Check status');
      shield.setAttribute('aria-label',shield.title);
    }
    const warning=document.getElementById('security-alert');
    if(!warning)return;
    warning.hidden=!['paused','disabled','lockdown','hold'].includes(level);
    warning.textContent=labels[level]||'';
  }
  function bind(c,open){
    const alert=c.button('',open,'');alert.id='security-alert';alert.hidden=true;
    alert.setAttribute('aria-live','polite');
    document.body.append(alert);
    window.magnesiumSecurityChanged=async()=>{
      try{reflect((await c.call('security.summary')).level)}catch{reflect()}
    };
    window.magnesiumSecurityChanged();
  }
  function mount(body,c){
    const {el,button,group,field,pick,call,notify}=c;
    const box=el('section',null,'security-center');
    const note=text=>el('p',text,'drawer-note');
    box.setAttribute('aria-label','Security overview');
    body.append(box);
    let pending=false;
    const sections=new Set();
    async function load(){
      const state=await call('security.status');
      if(box.isConnected&&state?.mode)render(state);
    }
    function render(s){
      reflect(s.level);
      box.replaceChildren();
      async function change(action,extra={}){
        if(pending&&!['stop','lockdown','disabled','paused'].includes(action))return;
        pending=true;
        try{
          const result=await call('security.'+action,{revision:s.revision,subject:s.subject,...extra});
          if(result?.mode&&box.isConnected)render(result);else await load();
          if(action==='stop')notify('Current AI work and temporary access stopped.');
        }finally{pending=false}
      }
      function section(title){
        const block=el('details');
        block.open=sections.has(title);
        block.ontoggle=()=>{if(block.isConnected)block.open?sections.add(title):sections.delete(title)};
        block.append(el('summary',title));box.append(block);return block;
      }
      const head=el('div',null,'guard-head');
      const active=s.mode==='normal';
      const title=el('h3',labels[s.level]||'Review status');
      title.dataset.level=s.level;
      const info=[s.recording?'Microphone active':'',s.running.length?'AI request active':'',
        s.checked?(s.remote?s.remote+' remote login(s)':'No remote logins detected'):'Session check unavailable'];
      head.append(title,button('Refresh',load));
      box.append(head,note(info.filter(Boolean).join(' · ')));
      if(!active)box.append(note(s.remote?'End the remote login, then refresh and verify locally to resume.':
        'AI actions are blocked. Verify your local account to restore access.'));
      box.append(group(button('Stop all AI',()=>change('stop'),'primary'),
        active?button('Pause AI',()=>change('paused')):button('Resume AI',()=>change('resume')),
        ...(active||s.mode==='paused'?[button('Disable AI',()=>change('disabled'))]:[]),
        button('Lock down AI',()=>change('lockdown'),'guard-lock')),
        note('Ctrl + Alt + Esc stops work and temporary access. Lockdown blocks new AI requests. Independent remote sessions remain connected.'));
      if(s.subject?.startsWith('chatgpt/')){
        const studio=section('Developer Mode');
        const time=Number(s.developerSeconds)||0;
        const enabled=time>0;
        const mode=note(enabled?'Active for up to '+Math.ceil(time/60)+' min. Lock or Stop all AI to end access.':
          'Verify locally for 15 minutes. ChatGPT can inspect packaged interface source, test a working copy and save a reviewed patch to Generated. Each step needs your approval.');
        studio.append(mode,note('No terminal, live installation changes, signing or publishing. Working copies expire at the end of each request.'));
        if(active&&(enabled||!s.denied.includes('developer')))
          studio.append(button(enabled?'End Developer Mode':'Verify and enable',()=>change('developer',{enable:!enabled})));
        if(enabled)setTimeout(()=>{if(mode.isConnected)load().catch(()=>{})},Math.min(time*1000+500,60000));
      }
      const devices=section('Network and sign-in');
      devices.append(field('Network profile',s.familiar?'Familiar':s.network?'Unrecognized · sensitive changes need extra verification':'Network identity unavailable',
        group(...(s.network&&!s.familiar?[button('Remember this network',()=>change('remember'))]:[]),
          ...(s.known?[button('Forget all networks',()=>change('forget'))]:[]))),
        note('OS2121 checks local Linux sessions and stores a fingerprint of each remembered connection. A familiar network never grants access by itself.'));
      const access=section('Applications and input');
      if(s.subject){
        access.append(note('For '+c.provider()+' on this device. Removing a block keeps the usual permission checks. Blocking an app also stops whole-screen sharing and app excerpts.'));
        const entries=s.subject.startsWith('chatgpt/')?{...sources,computer:'Computer Use',pointer:'Pointer and scrolling',keyboard:'Keyboard and web form input',developer:'Developer Mode',...apps}:sources;
        for(const [target,label] of Object.entries(entries)){
          const blocked=s.denied.includes(target);
          const toggle=button(blocked?'Remove block':'Block',()=>change('rule',{target,deny:!blocked}));
          toggle.setAttribute('aria-label',toggle.textContent+' · '+label);
          access.append(field(label,blocked?'Blocked':'Follow AI permissions',toggle));
        }
      }else access.append(note('Choose a workspace and sign in to manage access.'));
      const history=section('Security history');
      const retain=pick({1:'1 day',7:'7 days',30:'30 days'},s.days,v=>change('retention',{days:Number(v)}));
      retain.setAttribute('aria-label','Keep security history');
      const search=el('input');search.type='search';search.placeholder='Filter events';search.ariaLabel=search.placeholder;
      const results=el('div');
      search.oninput=()=>{
        const rows=s.events.filter(row=>row.slice(1).join(' ').toLowerCase().includes(search.value.toLowerCase().trim()));
        results.replaceChildren(...rows.map(([stamp,event,outcome])=>field(event,new Date(stamp*1000).toLocaleString(),el('span',outcome))));
        if(!rows.length)results.append(note('No matching events.'));
      };
      search.oninput();
      history.append(field('Keep security history','Latest local events. Chat history is separate.',retain),
        group(search,button('Clear security history',()=>change('clear'))),results);
    }
    load().catch(()=>box.replaceChildren(note('Security service unavailable.'),button('Retry',load)));
  }
  return {bind,mount,update:()=>reflect(level)};
})();
