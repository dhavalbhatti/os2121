'use strict';
(() => {
  const q = s => document.querySelector(s);
  const providers = {chatgpt:'ChatGPT',claude:'Claude',gemini:'Gemini'};
  const features = {chatgpt:{chat:'Chat',images:'Images'},claude:{chat:'Chat',artifacts:'Artifacts',projects:'Projects'},gemini:{chat:'Chat',gems:'Gems'}};
  const finishes = {'storm-matte':'Storm Matte','magnesium-matte':'Magnesium Matte',snow:'Snow',space:'Space',storm:'Storm',magnesium:'Magnesium'};
  const local = {files:'Files',notes:'Notes',history:'What changed?',calculator:'Calculator',builder:'App Builder',settings:'Settings'};
  let state = {}, machine = {}, open = [], visible = [], active = '', popup = '', systemSection = 'Appearance', toastTimer;
  let layoutWrite=Promise.resolve(), layoutKey=null;
  let setupChoice = null;
  let awareness = false, stackHover, stackPinned = false;
  let windows = [], busyVoice = false, sound = null, counter = 0;
  function el(tag, text, name) {
    const n = document.createElement(tag); if (text !== undefined && text !== null) n.textContent = String(text);
    if (name) n.className = name; return n;
  }
  const notify = message => {const n=q('#toast'); n.textContent=String(message); n.hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>{n.hidden=true},4500)};
  async function call(action, params={}) {
    if (!window.os2121 || typeof window.os2121.call!=='function') throw new Error('Magnesium could not start its desktop service. Sign out and reopen the Magnesium session.');
    return window.os2121.call(action,params);
  }
  function invoke(fn) {return (...args)=>Promise.resolve().then(()=>fn(...args)).catch(e=>notify(e.message||String(e)))}
  function button(label,fn,cls='ghost') {const b=el('button',label,cls); b.type='button'; b.addEventListener('click',invoke(fn)); return b}
  function list(label,meta,fn) {const b=button('',fn,'listbtn');b.append(el('span',label));if(meta)b.append(el('small',meta));return b}
  function field(title,detail,widget){const row=el('div',null,'config-row'), copy=el('div');copy.append(el('strong',title));if(detail)copy.append(el('small',detail));row.append(copy,widget);return row}
  function pick(map, val, fn) {const s=el('select');for(const [k,v] of Object.entries(map)){const o=el('option',v);o.value=k;s.append(o)}s.value=String(val);s.onchange=invoke(()=>fn(s.value));return s}
  function group(...nodes){const n=el('div',null,'toolbar');n.append(...nodes);return n}
  function title(parent,name,kicker){if(kicker)parent.append(el('div',kicker,'kicker'));parent.append(el('h2',name))}
  async function setting(key,value){const after=await call('settings.set',{key,value}); state[key]=value;return value}
  function label(id){return local[id]||state.customApps?.find(a=>a.id===id)?.name||'App'}
  async function launch(id){await call('apps.launch',{id});closePanel();await refreshWindows()}
  async function choose(id,visit=true){await call('workspaces.select',{id});state.workspace=id;await setting('onboarded',true);closePanel();await loadAwareness();home();chrome();if(visit && machine.online!==false)await launch(id)}
  function applyAppearance(){document.documentElement.dataset.finish=Object.hasOwn(finishes,state.finish)?state.finish:'magnesium';document.documentElement.classList.toggle('reduce-motion',state.motion===false)}
  function home(){const n=q('#home');n.replaceChildren();const first=!state.onboarded;const name=providers[state.workspace];n.classList.toggle('setup-home',first);n.append(el('div',first?'First login':'Workspace','kicker'));
    if(first&&setupChoice){
      n.append(el('h1',providers[setupChoice]));const opts=el('div',null,'choices');
      opts.append(button('Open web workspace',()=>{const id=setupChoice;setupChoice=null;return choose(id,true)},''),
        button('Connect desktop assistant',async()=>{const id=setupChoice;setupChoice=null;await choose(id,false);await launch(id+'-assistant')},''),
        button('Back',()=>{setupChoice=null;home()},''));
      n.append(opts);return;
    }
    n.append(el('h1',first?'Choose a workspace':name||'Magnesium'));
    if(first){const choices=el('div',null,'choices');for(const [id,name] of Object.entries(providers))choices.append(button(name,()=>{setupChoice=id;home()},''));
      n.append(choices,button('Set up account later',async()=>{await setting('onboarded',true);home();chrome()},'ghost'));return}
    if(machine.online===false)n.append(el('p','Offline · Your files, notes and saved history are available.'));
    n.append(button(name?'Open '+name:'Choose a workspace',()=>name?launch(state.workspace):panel('agents'),'ghost'));
    if(state.lastApp&&local[state.lastApp])n.append(button('Resume '+label(state.lastApp),()=>app(state.lastApp),'ghost'));
  }
  function chrome(){
    q('#agent').textContent=providers[state.workspace]||'Workspace';q('#agent').ariaLabel='Choose AI workspace';
    const eye=q('#eye');eye.disabled=!state.workspace;eye.setAttribute('aria-pressed',String(awareness));eye.title=awareness?'Window sharing enabled for '+providers[state.workspace]+' · each request needs approval':'Window sharing off · click to allow requests';
    q('#context').textContent=visible.length?visible.map(label).join(' / '):'Magnesium';
    q('#network').textContent=machine.online===false?'Offline':machine.online===true?'Online':'Network';
    q('#volume').textContent=machine.muted?'Muted':Number.isFinite(machine.volume)?machine.volume+'%':'Sound';
    const acts=q('#window-actions');acts.replaceChildren();
    if(visible.length){if(visible.length===1)acts.append(button('Split',()=>panel('split'),'split'));else acts.append(button('End split',()=>{visible=[active||visible[0]];paint()},''));
      const min=button('—',()=>{minimize(active)},''), quit=button('×',()=>closeApp(active),'');min.ariaLabel='Minimize '+label(active);quit.ariaLabel='Close '+label(active);acts.append(min,quit)}
    else acts.append(button('Activity',()=>app('history'),''),button('Settings',()=>panel('quick'),''));
    q('#count').textContent=String(open.length+windows.length);q('#focus').setAttribute('aria-pressed',String(!!sound));
  }
  function removeShown(id){visible=visible.filter(x=>x!==id);active=visible[0]||''}
  function minimize(id){removeShown(id);paint()}
  function closeApp(id){open=open.filter(x=>x!==id);removeShown(id);paint()}
  function desktop(){visible=[];active='';closePanel();paint();return call('windows.desktop')}
  async function app(id){
    if(!(id in local)&&!state.customApps?.some(a=>a.id===id))throw new Error('This app is unavailable.');
    reveal();closePanel();if(!open.includes(id))open.push(id);visible=[id];active=id;paint();await setting('lastApp',id)
  }
  function split(id){if(id===active)return;closePanel();if(!open.includes(id))open.push(id);visible=[active||'files',id];if(!open.includes(visible[0]))open.push(visible[0]);active=id;paint()}
  function context(){return {state,machine,call,el,button,list,field,pick,group,title,notify,invoke,setting,app,launch,panel,closePanel,refresh:paint,getLayout:()=>({workspace:state.workspace||'',layout:visible.slice(),activeApp:active,noteId:state.lastNote||''}),restoreLayout,provider:()=>providers[state.workspace]||'',activateWorkspace:choose,refreshWindows}}
  async function restoreLayout(record){
    if(providers[record.workspace]){
      await call('workspaces.select',{id:record.workspace});
      state.workspace=record.workspace;
      await loadAwareness();
    }
    await setting('lastNote',record.noteId||'');
    visible=(record.layout||[]).filter(id=>id in local||state.customApps?.some(a=>a.id===id)).slice(0,2);
    open=[...new Set([...open,...visible])];
    active=visible.includes(record.activeApp)?record.activeApp:visible[0]||'';
    closePanel(); paint();
  }
  async function loadAwareness(){
    const provider=state.workspace;
    if(!provider){awareness=false;return}
    const enabled=await call('settings.awareness',{provider});
    if(provider===state.workspace)awareness=enabled;
  }
  async function toggleAwareness(){
    const provider=state.workspace;if(!provider)return;
    const enabled=await call('settings.awareness',{provider,enabled:!awareness});
    if(provider===state.workspace){awareness=enabled;chrome()}
    notify(enabled?providers[provider]+' can request a window. You choose what to share.':'Window sharing is off for '+providers[provider]+'.');
  }
  function reveal(){call('windows.desktop').catch(e=>console.warn(e.message))}
  function paint(){
    const positions=visible.slice(), key=JSON.stringify(positions);
    if(state.onboarded && key!==layoutKey){layoutKey=key;layoutWrite=layoutWrite.catch(()=>{}).then(()=>setting('layout',positions)).catch(e=>{layoutKey=null;notify(e.message)})}
    const root=q('#panes');root.replaceChildren();root.hidden=!visible.length;q('#home').hidden=!!visible.length;root.className=visible.length>1?'panesplit':'';
    for(const id of visible){const p=el('section',null,'pane');p.setAttribute('aria-label',label(id));p.addEventListener('focusin',()=>{if(active!==id){active=id;chrome()}});p.addEventListener('pointerdown',()=>{if(active!==id){active=id;chrome()}});root.append(p);
      if(visible.length>1){const h=el('div',null,'panehead');h.append(el('span',label(id)),button('×',()=>closeApp(id),''));p.append(h)}
      const inner=el('div');p.append(inner);if(id==='settings')settings(inner);else invoke(()=>window.MagWork.render(id,inner,context()))();
    }home();chrome();
  }
  function closePanel(){stackPinned=false;clearTimeout(stackHover);popup='';q('#drawer').hidden=true;q('#drawer').replaceChildren()}
  function panel(name,tab='Apps'){
    reveal();
    const d=q('#drawer');popup=name;d.hidden=false;d.className=['hub','agents'].includes(name)?'left-panel':name==='stack'?'stack-panel':['voice','tools','split'].includes(name)?'center-panel':'right-panel';d.replaceChildren();
    const labels={hub:'OS2121 Hub',agents:'Workspaces',quick:'Quick settings',stack:'Window stack',voice:'Desktop commands',tools:'Agent tools',split:'Split view',projects:'Projects',handoff:'Second opinion'};
    const head=el('div',null,'row drawer-title');head.append(el('h2',labels[name]||'Menu'),button('×',closePanel,'icon-button'));d.append(head);
    if(name==='projects'||name==='handoff'){invoke(()=>window.MagnesiumProjects.mount(d,context(),name))();return}
    if(name==='hub'){
      const tabs=el('div',null,'tabs');for(const t of ['Apps','Workspaces','System']){const b=button(t,()=>panel('hub',t),'');b.setAttribute('aria-selected',String(t===tab));tabs.append(b)}d.append(tabs);
      if(tab==='Workspaces')workspaceList(d);
      if(tab==='System'){for(const [n,fn] of [['Settings',()=>app('settings')],['Updates',()=>launch('updates')],['Feedback',()=>launch('feedback')],['Lock',()=>call('system.power',{action:'lock'})],['Restart',()=>call('system.power',{action:'restart'})],['Shut down',()=>call('system.power',{action:'shutdown'})]])d.append(list(n,'',fn))}
      if(tab==='Apps'){const s=el('input');s.type='search';s.placeholder='Find an app';s.ariaLabel='Find an app';s.style.width='100%';const results=el('div');
        function search(){results.replaceChildren();const entries=[['Projects','Saved workspaces',()=>panel('projects')],...Object.entries(local).map(([id,n])=>[n,'',()=>app(id)]),...(state.customApps||[]).map(a=>[a.name,'Your app',()=>app(a.id)]),...Object.entries({chromium:'Chromium',capture:'Screenshot',recorder:'Audio recorder',updates:'Updates',feedback:'Feedback'}).map(([id,n])=>[n,'',()=>launch(id)])];
          if(state.workspace&&features[state.workspace])for(const [id,n] of Object.entries(features[state.workspace]))entries.push([n,providers[state.workspace],()=>launch(state.workspace+'-'+id)]);
          if(state.workspace)entries.push(['Desktop assistant',providers[state.workspace],()=>launch(state.workspace+'-assistant')]);
          const hits=entries.filter(x=>(x[0]+' '+x[1]).toLowerCase().includes(s.value.toLowerCase()));for(const [n,meta,fn] of hits)results.append(list(n,meta,fn));if(!hits.length)results.append(el('p','No matches.','empty'))}
        s.oninput=search;d.append(s,results);search();s.focus()}
    } else if(name==='agents'){workspaceList(d)} else if(name==='quick'){
      d.append(field('Network',machine.online?'Connected':'Network connections',button('Manage',()=>launch('network'))));
      if(Number.isFinite(machine.volume)){const slider=el('input');slider.type='range';slider.min=0;slider.max=100;slider.value=machine.volume;slider.ariaLabel='Volume';const value=el('output',machine.volume+'%');slider.oninput=()=>value.textContent=slider.value+'%';slider.onchange=invoke(async()=>{await call('system.volume',{value:Number(slider.value)});await status()});d.append(field('Volume','',group(slider,value)),list(machine.muted?'Unmute':'Mute','',async()=>{await call('system.mute');await status();panel('quick')}))}
      if(Number.isFinite(machine.brightness)){const brightness=el('input');brightness.type='range';brightness.min=1;brightness.max=100;brightness.value=machine.brightness;brightness.ariaLabel='Brightness';brightness.onchange=invoke(()=>call('system.brightness',{value:Number(brightness.value)}));d.append(field('Brightness','',brightness))}
      for(const [id,n] of [['audio','Sound devices'],['bluetooth','Bluetooth']])d.append(list(n,'',()=>launch(id)));d.append(list('Display settings','',()=>{systemSection='Display';return app('settings')}))
    } else if(name==='stack'){
      for(const id of open)d.append(list(label(id),visible.includes(id)?'Visible':'Minimized',()=>app(id)));for(const win of windows){d.append(list(win.title||win.class,'Window',async()=>{await call('windows.focus',{id:win.id});closePanel()}));const opts=group();for(const [verb,method,extra] of [['Tile left','tile',{side:'left'}],['Tile right','tile',{side:'right'}],['Maximize','restore',{}],['Close','close',{}]])opts.append(button(verb,async()=>{if(method==='tile'||method==='restore')await call('windows.focus',{id:win.id});await call('windows.'+method,{id:win.id,...extra});closePanel()}));d.append(opts)}
      if(!open.length&&!windows.length)d.append(el('p','No open windows.','empty'));d.append(list('Show desktop','Super + Space',desktop));
    } else if(name==='split'){for(const [id,n] of Object.entries(local))if(id!==active)d.append(list(n,'',()=>split(id)));
    } else if(name==='tools'){
      if(state.workspace){const n=providers[state.workspace];d.append(list('Second opinion','Prepare a file for another workspace',()=>panel('handoff')),list('Saved projects','Restore a workspace',()=>panel('projects')),el('p','Your assistant can work with a selected file, save a draft, adjust volume, or request a view of a window you choose. Sign in to the official client to use these actions.','drawer-note'),list('Open '+n+' desktop assistant','',()=>launch(state.workspace+'-assistant')),list('Open '+n,'Web workspace',()=>launch(state.workspace)))}else d.append(list('Choose an AI workspace','',()=>panel('agents')));
    } else if(name==='voice'){
      d.append(el('p','Speak a short English shortcut after pressing Listen. For free-form conversation, open voice in your AI workspace.','drawer-note'));d.append(button('Listen for a shortcut',listen,'primary'));
      for(const c of ['Open files','Open notes','Open settings','Open browser','Start focus','Stop focus','Show desktop'])d.append(list(c,'',()=>run(c)))
    }
  }
  function workspaceList(d){for(const [id,name] of Object.entries(providers))d.append(list(name,state.workspace===id?'Selected':'',()=>choose(id)))}
  function caption(text){return el('p',text,'drawer-note')}
  function settings(n){
    const grid=el('div',null,'appgrid'), side=el('nav',null,'appnav'), body=el('div',null,'appbody');n.append(grid);grid.append(side,body);side.append(el('h3','Settings'));
    for(const page of ['Appearance','Display','Accounts','Sound & network','System']){const b=button(page,()=>{systemSection=page;paint()},'');b.setAttribute('aria-current',String(systemSection===page));side.append(b)}
    title(body,systemSection,'Settings');
    if(systemSection==='Appearance'){body.append(field('Finish','Applied across Magnesium.',pick(finishes,state.finish||'magnesium',async v=>{await setting('finish',v);applyAppearance()})),field('Motion','Use short material transitions.',pick({on:'On',off:'Reduced'},state.motion===false?'off':'on',async v=>{await setting('motion',v==='on');applyAppearance()})))}
    if(systemSection==='Display'){const disp=machine.display||{};body.append(field('Display scale',disp.width&&disp.height?disp.width+' × '+disp.height:'Guest display',pick({auto:'Automatic','1':'100%','1.25':'125%','1.5':'150%','1.75':'175%','2':'200%'},state.scale||'auto',async v=>{await setting('scale',v);await status();notify('Display scale updated.')})));
      if(machine.virtualization==='vmware'){body.append(field('VMware guest tools',disp.vmwareTools?'Running':'Check guest integration',button('Fit guest display',async()=>{await call('display.fit');await status();paint()})))}
      body.append(caption('Input and display resolution are supplied by the current monitor or VMware guest.'))}
    if(systemSection==='Accounts'){body.append(el('p','Sign in inside each provider’s own window. Your browser profile is kept on this device.','drawer-note'));workspaceList(body);if(state.workspace){body.append(list('Desktop assistant',providers[state.workspace],()=>launch(state.workspace+'-assistant')));const text={chatgpt:'Library and Projects are available from the ChatGPT sidebar when enabled for your account.',claude:'Manage Skills inside Claude settings when enabled for your account.',gemini:'Canvas and image generation are available from the Gemini prompt controls when enabled for your account.'};body.append(caption(text[state.workspace]))}}
    if(systemSection==='Sound & network'){for(const [id,n] of [['network','Network connections'],['audio','Sound and microphone'],['bluetooth','Bluetooth devices']])body.append(list(n,'',()=>launch(id)));body.append(list('Voice shortcuts','',()=>panel('voice')))}
    if(systemSection==='System'){body.append(list('System updates','Debian and OS2121 packages',()=>launch('updates')),list('Feedback','Report a problem or suggest an improvement',()=>launch('feedback')),list('Activity','Local history',()=>app('history')),list('Restore desktop layout','Personal appearance and window positions',async()=>{if(await call('layout.reset'))location.reload()}),list('Restart','',()=>call('system.power',{action:'restart'})),list('Shut down','',()=>call('system.power',{action:'shutdown'})))}
  }
  async function refreshWindows(){try{windows=await call('windows.list');if(!Array.isArray(windows))windows=[];chrome()}catch(e){console.warn(e.message)}}
  async function status(){machine=await call('system.status');if(!machine||typeof machine!=='object')machine={};chrome();if(!visible.length)home()}
  function tick(){q('#clock').textContent=new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}
  async function focus(force){const desired=force??!sound;if(desired===!!sound)return;
    if(!desired){const ctx=sound;sound=null;await ctx.close();chrome();return}
    const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)throw new Error('Audio playback is unavailable.');
    const ctx=new Audio();try{const gain=ctx.createGain(),hour=new Date().getHours(),base=hour<6?98:hour<12?146.83:hour<18?130.81:110;gain.gain.value=.018;gain.connect(ctx.destination);for(const f of [base,base*1.5,base*1.875]){const o=ctx.createOscillator();o.frequency.value=f;o.connect(gain);o.start()}await ctx.resume();sound=ctx;chrome()}catch(e){await ctx.close();throw e}}
  const actions={'open files':()=>app('files'),'open notes':()=>app('notes'),'open settings':()=>app('settings'),'open calculator':()=>app('calculator'),'open browser':()=>launch('chromium'),'show desktop':desktop,'start focus':()=>focus(true),'stop focus':()=>focus(false),'show windows':()=>panel('stack'),'open updates':()=>launch('updates'),'open agent':()=>panel('tools'),'open workspace':()=>state.workspace?launch(state.workspace):panel('agents'),'tile notes and files':()=>{if(!open.includes('files'))open.push('files');active='files';split('notes')},'help':()=>panel('voice')};
  async function run(raw){const command=raw.trim().toLowerCase().replace(/[.!?]+$/,'');if(!command)return;const fn=actions[command];if(!fn){notify('Unknown desktop shortcut. Type “help” for available commands.');return}closePanel();await fn()}
  async function listen(){if(busyVoice)return;busyVoice=true;const b=q('#mic');b.setAttribute('aria-pressed','true');b.disabled=true;b.title='Listening…';notify('Listening for a desktop shortcut…');
    try{const r=await call('voice.listen');if(!r?.command){notify('No shortcut recognized.');return}q('#command').value=r.command;await run(r.command);notify(r.command)}
    finally{busyVoice=false;b.disabled=false;b.title='Listen for a desktop shortcut';b.removeAttribute('aria-pressed')}}
  async function init(){const s=await call('state.get');state=Object.assign({finish:'magnesium',customApps:[],appData:{}},s);applyAppearance();await loadAwareness();await status();if(state.onboarded && Array.isArray(state.layout)){open=Array.from(new Set(state.layout)).filter(id=>id in local||state.customApps?.some(a=>a.id===id)).slice(0,2);visible=open.slice();active=visible[0]||''}layoutKey=JSON.stringify(visible);paint();refreshWindows();setInterval(()=>{if(!document.hidden)status().catch(()=>{})},12000)}
  q('#wordmark').onclick=invoke(desktop);q('#hardware').onclick=()=>panel('quick');q('#hub').onclick=()=>popup==='hub'?closePanel():panel('hub');q('#focus').onclick=invoke(()=>focus());q('#agent').onclick=()=>panel('agents');q('#tools').onclick=()=>panel('tools');q('#eye').onclick=invoke(toggleAwareness);
  q('#stack').onclick=invoke(async()=>{if(popup==='stack'&&stackPinned){closePanel();return}await refreshWindows();panel('stack');stackPinned=true});
  q('#stack').addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'&&!popup)stackHover=setTimeout(()=>{if(!popup)panel('stack')},190)});
  q('#stack').addEventListener('pointerleave',()=>clearTimeout(stackHover));
  q('#drawer').addEventListener('pointerleave',e=>{if(popup==='stack'&&!stackPinned&&!e.relatedTarget?.closest?.('#stack'))closePanel()});q('#mic').onclick=invoke(listen);q('#mic').oncontextmenu=e=>{e.preventDefault();panel('voice')};
  q('#commands').onsubmit=invoke(async e=>{const v=q('#command').value;await run(v);q('#command').value=''});q('#commands').addEventListener('submit',e=>e.preventDefault());
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){closePanel();return}if(e.code==='Space'&&!e.repeat&&!popup&&!e.target.closest('input,button,textarea,select,[contenteditable]')){e.preventDefault();invoke(listen)();return}if(e.altKey&&e.key.toLowerCase()==='m'){e.preventDefault();invoke(listen)()}});
  document.addEventListener('pointerdown',e=>{if(popup&&!e.target.closest('#drawer,header,footer'))closePanel()});
  tick();setInterval(tick,15000);init().catch(e=>{const n=q('#home');n.replaceChildren(el('h1','Desktop unavailable'),el('p',e.message),button('Retry',()=>location.reload(),'ghost'))})
})();
