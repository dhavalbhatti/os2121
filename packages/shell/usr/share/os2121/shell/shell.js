'use strict';
(() => {
  const q = s => document.querySelector(s);
  const providers = {chatgpt:'ChatGPT',claude:'Claude',gemini:'Gemini'};
  const assistantNames = {chatgpt:'ChatGPT',claude:'Claude Code',gemini:'Antigravity'};

  const finishes = {'storm-matte':'Storm Matte','magnesium-matte':'Magnesium Matte',snow:'Snow',space:'Space',storm:'Storm',magnesium:'Magnesium'};
  const local = {files:'Files',word:'Word',notes:'Notes',history:'What changed?',calculator:'Calculator',builder:'App Builder',library:'Library',store:'Extensions',settings:'Settings',...MagProviders.apps};
  let state = {}, machine = {}, open = [], visible = [], active = '', popup = '', systemSection = 'Display', toastTimer;
  let desk=null,layoutKey=null;
  let setupChoice = null;
  const setupSharing = new Set(Object.keys(providers));
  let awareness = false, grant=null, expiryTimer;
  let timed=[],screenUntil=0,accessTimer;
  const timeLeft=end=>Math.max(0,Math.ceil((end-Date.now())/1000));
  function clock(end){
    const seconds=timeLeft(end);
    return Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
  }
  function accessRows(){
    const rows=timed.filter(t=>timeLeft(t.until));
    if(timeLeft(screenUntil))rows.push({id:'screen',label:'Screen sharing',until:screenUntil});
    return rows.sort((a,b)=>a.until-b.until);
  }
  function tickAccess(){
    clearTimeout(accessTimer);
    const rows=accessRows(),badge=q('#ai-time');
    badge.hidden=!rows.length;
    for(const tag of document.querySelectorAll('[data-ai-end]')){
      const match=rows.find(item=>item.id===tag.dataset.aiEnd);
      tag.textContent=match?clock(match.until):'Ended';
      if(!match)tag.closest('.config-row')?.remove();
    }
    if(!rows.length){
      q('.ai-active')?.replaceChildren();
      if(popup==='permissions'&&q('#drawer [data-ai-end]')===null&&q('#drawer .ghost'))dismissPanel();
      return;
    }
    badge.querySelector('output').textContent=clock(rows[0].until);
    badge.title='Temporary AI access · '+rows.map(r=>r.label+' '+clock(r.until)).join(' · ');
    accessTimer=setTimeout(tickAccess,1000);
  }
  window.magnesiumPermissions=(rows,reset=false)=>{
    timed=(rows||[]).map(r=>({...r,until:Date.now()+1000*r.remaining}));
    if(reset)showGrant(null);
    const current=q('.ai-active');
    if(current){
      current.replaceChildren();
      if(accessRows().length){
        current.append(el('h4','Temporary access'));
        temporaryList(current,current.dataset.account);
      }
    }
    tickAccess();
    if(popup==='permissions')panel('permissions');
  };
  async function endAccess(){
    if(state.workspace==='chatgpt' && timed.length)await call('access.end');
    else if(grant)await stopGrant();
    window.magnesiumPermissions([],true);
    if(popup==='permissions')dismissPanel();
    if(visible.includes('settings')&&systemSection==='Privacy')paint();
    notify('Temporary access ended. Saved permissions are unchanged.');
  }
  function temporaryList(host,account){
    for(const item of accessRows()){
      const revoke=button('Revoke',async()=>{
        if(item.id==='screen')await stopGrant();
        else {
          const data=await call('access.remove',{account,id:item.id});
          window.magnesiumPermissions(data.temporary);
        }
        if(popup==='permissions')panel('permissions');
        if(visible.includes('settings')&&systemSection==='Privacy')paint();
      });
      const left=el('small',clock(item.until));left.dataset.aiEnd=item.id;
      const row=field(item.label,'',revoke);row.firstElementChild.append(left);host.append(row);
    }
    host.append(button('End access',endAccess));
  }
  function showGrant(value){
    clearTimeout(expiryTimer);
    grant=value?.remaining>0&&value?.mode ? value : null;
    screenUntil=grant?Date.now()+1000*grant.remaining:0;
    tickAccess();
    const eye=q('#eye');
    eye.dataset.sharing=grant?.mode||'';
    if(grant)expiryTimer=setTimeout(()=>{
      showGrant(null);
      if(popup==='awareness')panel('awareness');
      if(popup==='chat')panel('chat');
    },grant.remaining*1000);
    chrome();
  }
  async function getGrant(mode){
    const provider=state.workspace;
    const value=await call(mode?'screen.arm':'screen.status',{provider,mode});
    if(provider!==state.workspace)throw new Error('Workspace changed. Try again.');
    showGrant(value);
    if(mode&&(!grant||grant.mode!==mode))throw new Error('Sharing did not start. Restart Magnesium after updating.');
    return grant
  }
  async function stopGrant(){
    const provider=state.workspace;
    showGrant(null);
    await call('screen.stop',{provider});
    if(popup==='awareness')panel('awareness');
    if(popup==='chat')panel('chat');
    notify('Screen sharing stopped.');
  }

  let windows = [], sound = false;
  let appearance = false, restored = '', project = null, projectRequest = 0;
  const nativeApps = {chromium:'Chromium',terminal:'Terminal',capture:'Screenshot',recorder:'Audio recorder',updates:'Updates',feedback:'Feedback'};
  const nativeId = id => /^native-0x[0-9a-f]+$/i.test(id || '');
  const available = id => !MagProviders.has(id) || id.startsWith(state.workspace + '-');
  const storedApp = id => !nativeId(id) && (Object.hasOwn(local,id) || state.customApps?.some(item=>item.id===id)) && available(id);
  const strokes = {
    shield:'M12 2 4 5v6c0 5 3.5 9 8 11 4.5-2 8-6 8-11V5z M8 12l3 3 5-6',
    wifi:'M2 8a15 15 0 0 1 20 0M5 12a10 10 0 0 1 14 0M9 16a5 5 0 0 1 6 0M12 20h.01',
    sound:'M3 9h4l5-4v14l-5-4H3z M16 8a6 6 0 0 1 0 8 M19 5a10 10 0 0 1 0 14',
    mic:'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 11a7 7 0 0 0 14 0 M12 18v4 M9 22h6',
    down:'m6 9 6 6 6-6',close:'m6 6 12 12 M18 6 6 18',min:'M5 12h14',max:'M5 5h14v14H5z',
    restore:'M7 3h14v14 M3 7h14v14H3z',files:'M2 7h8l3 3h9v10H2z',notes:'M6 3h12v18H6z M9 8h6 M9 12h6',
    stack:'M3 7h13v12H3z M8 4h13v12',apps:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    eye:'M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    eyeOff:'m3 3 18 18 M9 5.5c1-.3 2-.5 3-.5 7 0 10 7 10 7a16 16 0 0 1-3.5 4.2 M6 6.8A17 17 0 0 0 2 12s3 7 10 7c1.6 0 3-.4 4.3-.9',
    split:'M3 4h18v16H3z M12 4v16',bell:'M5 16h14l-2-3V9a5 5 0 0 0-10 0v4z M10 19q2 2 4 0',
    focus:'M3 10v4 M7 6v12 M11 3v18 M15 7v10 M19 9v6',arrow:'M4 12h15 m-6-6 6 6-6 6',
    sliders:'M3 8h8m4 0h6M3 16h12m4 0h2 M11 5v6 M15 13v6',play:'m7 4 13 8-13 8z',
    globe:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM2 12h20M12 2a19 19 0 0 1 0 20 19 19 0 0 1 0-20Z'
  };
  function icon(name) {
    const ns = 'http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 24 24'); svg.setAttribute('aria-hidden','true'); svg.setAttribute('class','ico');
    const path=document.createElementNS(ns,'path'); path.setAttribute('d',strokes[name]||strokes.apps); svg.append(path);
    return svg;
  }
  strokes.chat='M3 4h18v13H9l-6 4z M7 9h10 M7 12h6';
  strokes.pin='m8 3 9 3-2 2-1 5 2 3-1 1-5-2-5 6-1-1 4-7-4-4 1-1 3 1 3-4z';
  strokes.terminal='M3 4h18v16H3z M6 9l3 3-3 3 M12 15h5';
  document.querySelectorAll('[data-icon]').forEach(item=>item.replaceWith(icon(item.dataset.icon)));
  function iconButton(name,caption,handler,text='') {
    const b=button('',handler,''); b.title=caption; b.setAttribute('aria-label',caption);
    b.append(icon(name)); if(text)b.append(el('span',text)); return b;
  }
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
  async function setting(key,value){
    await call('settings.set',{key,value,ackOnly:true});
    state[key]=value;
    return value;
  }
  // When switching faster than storage, save the current layout and the
  // most recent request, without replaying intermediate window states.
  const saving = new Map();
  function remember(key,value){
    const job=saving.get(key);
    if(job){job.next=value;return job.done}
    const task={next:value};
    saving.set(key,task);
    task.done=(async()=>{
      try {
        while(task.next!==undefined){
          const current=task.next;
          task.next=undefined;
          try {await setting(key,current)}
          catch(error){if(task.next===undefined)throw error}
        }
      } finally {saving.delete(key)}
    })();
    return task.done;
  }
  function label(id){
    if(nativeId(id)){const row=windows.find(w=>'native-'+w.id===id);return row?.title||row?.class||'Window'}
    return local[id]||state.customApps?.find(a=>a.id===id)?.name||'App'
  }
  async function launch(id){
    if(id==='chatgpt-assistant'){
      if(state.workspace!=='chatgpt')await choose('chatgpt',false);
      return panel('chat');
    }
    const result=await call('apps.launch',{id});
    if(result?.window?.id){
      closePanel(false);
      const win=result.window;windows=[...windows.filter(x=>x.id!==win.id),win];
      const key='native-'+win.id; if(!open.includes(key))open.push(key);
      visible=[key];active=key;restored='';appearance=false;paint();
    }else{closePanel(false);await refreshWindows()}
  }
  async function choose(id,visit=true){
    await call('workspaces.select',{id});
    if(state.workspace!==id){desk?.forget();MagVoice.reset();q('#command').value=''}
    state.workspace=id;
    visible=visible.filter(available);if(!visible.includes(active))active=visible[0]||'';
    await setting('onboarded',true);closePanel(false);await loadAwareness();paint();await refreshProject();
    if(visit && id==='chatgpt')return panel('chat');
    if(visit && machine.online!==false)await launch(id)
  }
  function applyAppearance(){document.documentElement.dataset.finish=Object.hasOwn(finishes,state.finish)?state.finish:'magnesium';document.documentElement.classList.toggle('reduce-motion',state.motion===false)}
  async function refreshProject(){
    const token=++projectRequest, rows=await window.MagnesiumProjects.list();
    const latest=rows.find(row=>!row.workspace||row.workspace===state.workspace);
    const selected=latest?await window.MagnesiumProjects.open(latest.id):null;
    if(token!==projectRequest)return;
    project=selected;
    if(!visible.length&&!appearance)home();
  }
  async function openProject(record){
    await window.MagnesiumProjects.resume(record.id,context());
    if(!visible.length)await app('files');
  }
  function onPin(id){
    if(id==='projects')return togglePanel('projects');
    if(id==='chat')return togglePanel(state.workspace?'chat':'agents');
    if(id==='tools')return togglePanel('tools');
    if(Object.hasOwn(nativeApps,id))return launch(id);
    return app(id);
  }
  function pins(){
    const host=q('#pinned');host.replaceChildren();
    for(const id of state.pins||[]){
      if(!available(id))continue;
      const name=({projects:'Projects',chat:'Chat',tools:'Desktop assistant',...nativeApps})[id]||label(id);
      if(name==='App')continue;
      const pin=button(name,()=>onPin(id),'pin');pin.title='Open '+name;host.append(pin);
    }
    host.hidden=!state.onboarded||!!visible.length||appearance||!host.childElementCount;
  }
  let pinWrite=Promise.resolve();
  function togglePin(id){
    const write=async()=>{const list=state.pins||[],already=list.includes(id);
      await setting('pins',already?list.filter(key=>key!==id):[...list,id]);pins();
      const control=Array.from(q('#drawer').querySelectorAll('[data-pin-id]')).find(b=>b.dataset.pinId===id);
      if(control)markPin(control,id);
      notify(already?'Removed desktop pin.':'Pinned to the desktop.');
    };
    pinWrite=pinWrite.catch(()=>{}).then(write);return pinWrite;
  }
  function markPin(control,id){
    const pinned=(state.pins||[]).includes(id);
    control.setAttribute('aria-pressed',String(pinned));
    control.title=(pinned?'Unpin ':'Pin ')+control.dataset.appName+(pinned?' from desktop':' to desktop');
    control.setAttribute('aria-label',control.title);
  }
  function buildSetupWall(){
    const wall=q('#setup-tiles');
    const rows=['112222333444','122223334445','223333444455','122233444455','112223333444','111222333444'];
    for(const [y,row] of rows.entries())for(const [x,tone] of Array.from(row).entries()){
      const tile=el('i');
      tile.style.backgroundColor='var(--tile-'+tone+')';
      if(x===(3*y+2)%12){tile.className='setup-light';tile.style.animationDelay=y*120+'ms'}
      wall.append(tile);
    }
  }
  function connectionOptions(host,id){
    const intro=el('div',null,'setup-intro'), actions=el('div',null,'setup-options');
    intro.append(el('div','First login','kicker'),el('h1',providers[id]),
      el('p','Choose how to sign in. You can open either workspace from the Hub later.'));
    const permission=el('input');permission.type='checkbox';permission.checked=setupSharing.has(id);
    permission.onchange=()=>permission.checked?setupSharing.add(id):setupSharing.delete(id);
    const check=el('label',null,'setup-permission');
    check.append(permission,el('span','Enable screen awareness for '+providers[id]));
    if(id==='chatgpt'){
      const hint=el('p',null,'share-hint');
      const explain=value=>{
        permission.checked=value!=='essential';
        hint.textContent={
          essential:'Ask for individual actions. Start with screen awareness off.',
          balanced:'Review a small set of routine actions. Choose folders separately.',
          advanced:'Review all routine actions and set up Browser Access after login.'
        }[value];
      };
      const preset=pick({essential:'Essential',balanced:'Balanced',advanced:'Advanced'},state.accessPreset||'balanced',explain);
      preset.setAttribute('aria-label','AI access at first login');
      actions.dataset.preset=preset.value;
      preset.addEventListener('change',()=>{actions.dataset.preset=preset.value});
      explain(preset.value);
      intro.append(preset,hint);
    }
    const enter=async web=>{
      if(id==='chatgpt')await setting('accessPreset',actions.dataset.preset);
      await call('settings.awareness',{provider:id,enabled:permission.checked});
      await choose(id,web && id!=='chatgpt');
      setupChoice=null;
      if(id==='chatgpt'){
        if(web)return launch(id);
        return MagChat.connect(context());
      }
      if(!web)await launch(id+'-assistant');
    };
    function option(name,detail,web){
      const b=button('',()=>enter(web),'setup-option');
      b.append(el('span',name),el('small',detail));return b;
    }
    if(id==='chatgpt'){
      actions.append(option('Continue with ChatGPT','Authorize your plan for the desktop bar. Sign in once in Chromium.',false),
        option('Open web workspace','Open ChatGPT in Chromium separately.',true));
    }else actions.append(option('Open web workspace','Sign in to '+providers[id]+' in Chromium.',true),
      option('Connect desktop assistant','Use '+assistantNames[id]+' with the files and windows you select.',false));
    actions.append(
      check,el('p','Awareness shares built-in app names and the active section. Screenshots require permission. Review images before sending. Connect once to chat in the voice bar.','share-hint'),
      group(button('Try microphone',()=>panel('voice'),'text-action'),button('Back',()=>{setupChoice=null;home()},'text-action')));
    host.append(intro,actions);
  }
  function home(){
    const n=q('#home'),first=!state.onboarded;
    n.replaceChildren();n.classList.toggle('setup-home',first);
    n.classList.toggle('setup-provider',first&&!!setupChoice);
    q('#setup-tiles').hidden=!first;
    q('#stage').classList.toggle('first-login',first);
    q('#stage').classList.toggle('provider-setup',first&&!!setupChoice);
    if(first){
      if(setupChoice){
        connectionOptions(n,setupChoice);
      }else{
        n.append(el('div','First login','kicker'),el('h1','Choose a workspace'));const choices=el('div',null,'choices');
        for(const [id,name] of Object.entries(providers))choices.append(button(name,()=>{setupChoice=id;home()},''));
        n.append(choices,button('Set up account later',async()=>{await setting('onboarded',true);paint()},'text-action'));
      }
      return;
    }
    if(desk?.taskHome(n))return;
    const latest=project;
    n.append(el('div','Current project','kicker'),el('h1',latest?.name||'Start a project'));
    const source=latest ? [latest.fileName||latest.filesTab, providers[latest.workspace]].filter(Boolean).join('  ／  ') :
                         [providers[state.workspace], 'Projects'].filter(Boolean).join('  ／  ');
    if(!latest)n.querySelector('h1').classList.add('empty-project');
    n.append(el('p',source,'project-source'));
    const primary=button(latest?'Open project':'Create project',()=>latest?openProject(latest):panel('projects'),'project-open');primary.append(icon('arrow'));n.append(primary);
    if(desk&&latest)n.append(button('View tasks',()=>panel('stack','Completed'),'project-tasks'));
    if(machine.online===false)n.append(el('p','Offline · Files and saved history are available.'));
    if(storedApp(state.lastApp))n.append(button('Resume '+label(state.lastApp),()=>app(state.lastApp),'text-action'));
  }
  async function openSecurity(){
    systemSection='Privacy';dismissPanel();await app('settings');paint();
  }
  window.magnesiumOfferBrowser=()=>{
    if(state.workspace==='chatgpt'&&['','chat','voice'].includes(popup))panel('browser');
  };
  window.magnesiumEmergency=()=>{
    MagComputer.reset();
    MagVoice.reset();desk?.forget();
    window.magnesiumPermissions([],true);
    window.magnesiumBrowserActivity?.(false);
    window.magnesiumSecurityChanged?.();
    if(['voice','review','browser'].includes(popup))dismissPanel();
    notify('AI stopped. Temporary access ended.');
  };
  function chrome(){
    const hasWindow=visible.length>0,pair=visible.length>1;
    q('#agent-name').textContent=providers[state.workspace]||'Workspace';
    q('#command').placeholder=state.workspace==='chatgpt'?'Ask ChatGPT or type a command…':'Ask or command…';
    if(state.workspace==='chatgpt')q('#mic').title='Voice input · Local Whisper';
    const eye=q('#eye');
    if(eye.dataset.enabled!==String(awareness)){
      eye.dataset.enabled=String(awareness);eye.replaceChildren(icon(awareness?'eye':'eyeOff'));
    }
    eye.title=grant?'Display sharing · '+(grant.mode==='session'?'each message':'screen questions')+' · Click to stop':('Screen awareness · '+(awareness?'Smart':'Off'));
    eye.setAttribute('aria-label',eye.title);
    q('#wordmark').hidden=hasWindow;q('#context').hidden=hasWindow;q('#app-title').hidden=!hasWindow;
    q('#context').textContent=appearance?'Appearance':state.onboarded?'Workspace':'First login';
    q('#app-title').textContent=pair?'Split · '+visible.map(label).join(' + '):label(active);
    q('#network').textContent=machine.online===false?'Offline':machine.online===true?'Online':'Network';
    q('#volume').textContent=machine.muted?'Muted':Number.isFinite(machine.volume)?machine.volume+'%':'Sound';
    const acts=q('#window-actions'), controlKey=JSON.stringify([active,pair,restored,label(active),hasWindow]);
    if(acts.dataset.controls!==controlKey){
      acts.dataset.controls=controlKey;acts.replaceChildren();
    if(hasWindow){
      const splitButton=iconButton('split',pair?'End split view':'Split window',()=>pair?endSplit():togglePanel('split'),pair?'End split':'Split');
      splitButton.className='split';acts.append(splitButton);
      if(!pair)acts.append(iconButton('min','Minimize '+label(active),()=>minimize(active)),
        iconButton(restored===active?'max':'restore',restored===active?'Maximize window':'Restore window',()=>{restored=restored===active?'':active;paint(true)}),
        iconButton('close','Close '+label(active),()=>closeApp(active)));
    }else{
      acts.append(iconButton('bell','Notifications',()=>togglePanel('activity')),iconButton('sliders','Quick settings',()=>togglePanel('quick')));
    }
      const shield=iconButton('shield','Security & Privacy',openSecurity);
      shield.id='shield';acts.prepend(shield);
    }
    MagSecurity.update();
    for(const [id,menu] of [['hub','hub'],['stack','stack'],['hardware','quick'],['agent','agents'],['eye','awareness'],['ai-time','permissions'],['chat-toggle','chat'],['mic','voice']])q('#'+id).setAttribute('aria-expanded',String(popup===menu));
    for(const [label,menu] of [['Notifications','activity'],['Quick settings','quick'],['Split window','split']]){
      const control=acts.querySelector('[aria-label="'+label+'"]');
      if(control)control.setAttribute('aria-expanded',String(popup===menu));
    }
    q('#count').textContent=String(open.filter(x=>!nativeId(x)).length+windows.length);
    q('#focus').setAttribute('aria-pressed',String(!!sound));
    desk?.update();
  }
  function presentNative(){
    if(!visible.some(nativeId))return;
    invoke(async()=>{
      if(hidingNative)await hidingNative;
      if(visible.some(nativeId))MagProviders.present(q('#panes'));
    })();
  }
  async function endSplit(){
    const keep=active||visible[0];for(const key of visible)if(key!==keep&&nativeId(key))await call('windows.minimize',{id:key.slice(7)});
    visible=[keep];active=keep;paint(true);
  }
  function removeShown(id){visible=visible.filter(x=>x!==id);active=visible[0]||''}
  async function minimize(id){if(nativeId(id))await call('windows.minimize',{id:id.slice(7)});removeShown(id);paint(true)}
  async function closeApp(id){if(nativeId(id))await call('windows.close',{id:id.slice(7)});open=open.filter(x=>x!==id);removeShown(id);paint(true);if(nativeId(id))await refreshWindows()}
  function desktop(){visible=[];active='';restored='';appearance=false;applyAppearance();closePanel(false);paint();return call('windows.desktop')}
  async function app(id){
    if(!nativeId(id)&&!storedApp(id))throw new Error('This app is unavailable in the selected workspace.');
    // Draw immediately. A native hide only needs to finish before acknowledging
    // the action, never before drawing a built-in view.
    const hiding=nativeId(id)?null:reveal();
    closePanel(false);appearance=false;restored='';if(!open.includes(id))open.push(id);
    visible=[id];active=id;paint();
    if(!nativeId(id)){
      await Promise.all([hiding,state.lastApp===id&&!saving.has('lastApp')?null:remember('lastApp',id)]);
    }
  }
  function split(id){
    if(id===active)return;closePanel(false);appearance=false;restored='';if(!open.includes(id))open.push(id);
    visible=[active||'files',id];if(!open.includes(visible[0]))open.push(visible[0]);active=id;paint(true);
  }
  function context(){return {state,desk,canShare:()=>awareness,getGrant,grant:()=>grant,panelName:()=>popup,showForCapture,machine,call,el,button,list,field,pick,group,title,notify,invoke,setting,app,launch,panel,closePanel,refresh:paint,chatSection:()=>active==='settings'?systemSection:active==='files'?MagWork.currentFolder():'',getLayout:()=>({workspace:state.workspace||'',layout:visible.filter(id=>!nativeId(id)),activeApp:nativeId(active)?'':active,noteId:state.lastNote||''}),restoreLayout,provider:()=>providers[state.workspace]||'',activateWorkspace:choose,refreshWindows}}
  async function restoreLayout(record){
    if(record.section)systemSection=!desk&&['Accessibility','Updates'].includes(record.section)?'System':record.section;
    if(providers[record.workspace]&&state.workspace!==record.workspace){
      await call('workspaces.select',{id:record.workspace});
      desk?.forget();MagVoice.reset();q('#command').value='';
      state.workspace=record.workspace;
      await loadAwareness();
    }
    await setting('lastNote',record.noteId||'');
    appearance=false;restored='';visible=(record.layout||[]).filter(storedApp).slice(0,2);
    open=[...new Set([...open,...visible])];
    active=visible.includes(record.activeApp)?record.activeApp:visible[0]||'';
    closePanel(false);paint();await refreshProject();
  }
  async function loadAwareness(){
    const provider=state.workspace;
    showGrant(null);
    if(provider!=='chatgpt')window.magnesiumPermissions([]);
    if(!provider){awareness=false;return}
    const enabled=await call('settings.awareness',{provider});
    if(provider===state.workspace){
      awareness=enabled;
      if(awareness)await getGrant().catch(()=>showGrant(null))
    }
  }
  function awarenessControls(host){
    const provider=state.workspace;
    if(!provider){
      host.append(caption('Choose a workspace to share an image with a chat or desktop assistant.'),list('Choose a workspace','',()=>panel('agents')));
      return;
    }
    const allowed=button(awareness?'Turn off':'Turn on',async()=>{
      allowed.disabled=true;
      try{
        const enabled=await call('settings.awareness',{provider,enabled:!awareness});
        if(provider!==state.workspace)return;
        awareness=enabled;if(!enabled)desk?.forget();showGrant(null);host.replaceChildren();awarenessControls(host);
      }finally{allowed.disabled=false}
    });
    allowed.setAttribute('aria-label',(awareness?'Turn off':'Turn on')+' screen awareness for '+providers[provider]);
    host.append(field(providers[provider],awareness?'Smart screen awareness':'Screen awareness off',allowed));
    if(awareness){
      if(host.closest('#drawer'))desk?.sharing(host);
      host.append(caption('Ask “What am I looking at?” in the bottom bar. Approve a 10-minute session for screen questions. A fresh view is captured only when you ask.'));
      if(grant)host.append(field('Sharing with '+providers[provider],
        grant.mode==='session'?'Every bottom-bar message includes the display.':'Only screen questions include the display.',
        button('Stop sharing',stopGrant,'primary')));
      const preview=button('Preview display',async()=>{
        await showForCapture();
        const size=await call('screen.preview',{provider});
        notify('Local preview · '+size+' · No image sent.');
      });
      const auto=button('Share each turn for 10 min',async()=>{
        await getGrant('session');closePanel();notify('Every bottom-bar message includes the display. Click the red eye to stop.');
      });
      host.append(group(preview,...(grant?.mode==='session'?[]:[auto])));
    }
    const capture=async method=>{
      if(state.workspace!==provider)return;
      await showForCapture();
      const ok=await call('screen.'+method,{provider});
      if(ok)notify(method==='copy'?'Screenshot copied. Paste it in your chat with Ctrl+V, then send.':'Screenshot saved.');
    };
    const copy=button('Copy screenshot',()=>capture('copy'),'primary');
    const save=button('Save screenshot…',()=>capture('save'));
    copy.disabled=save.disabled=!awareness;
    const ask=button('Ask about screen',()=>panel('chat','screen'));
    ask.disabled=!awareness;
    host.append(group(ask,copy,save),caption('Web chats are separate. Use Super + Shift + S to copy a reviewed image, then paste it into the conversation.'),
      list('Open '+assistantNames[provider],'Desktop assistant',()=>launch(provider+'-assistant')));
  }
  async function showForCapture(){
    closePanel(false,'capture');
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(resolve,180))));
  }
  let hidingNative=null;
  function reveal(){
    if(hidingNative)return hidingNative;
    if(!visible.some(nativeId)&&!windows.some(win=>win.active))return;
    hidingNative=call('windows.desktop').catch(e=>console.warn(e.message)).finally(()=>{hidingNative=null});
    return hidingNative;
  }
  function paint(keepLayout=false){
    const positions=visible.filter(id=>!nativeId(id)),key=JSON.stringify(positions);
    if(state.onboarded&&key!==layoutKey){
      layoutKey=key;
      remember('layout',positions).catch(e=>{if(layoutKey===key){layoutKey=null;notify(e.message)}});
    }
    const root=q('#panes'),pair=visible.length>1;
    const previous=new Map(Array.from(root.children,p=>[p.dataset.app,p]));
    const changed=previous.size!==visible.length||visible.some(id=>!previous.has(id));
    if(changed)MagStack.capture(root,visible);
    // Layout-only moves keep the document, focus and scroll offset intact.
    // Explicit content refreshes, project restores and account changes remount.
    for(const [id,pane] of previous)if(!keepLayout||!visible.includes(id))pane.remove();
    root.hidden=!visible.length;
    q('#home').hidden=!!visible.length||appearance;q('#appearance-surface').hidden=!appearance||!!visible.length;
    root.className=pair?'panesplit':restored&&restored===active?'restored':'';
    q('#stage > .material-field').hidden=!root.hidden&&!root.classList.contains('restored');
    for(const [index,id] of visible.entries()){
      let p=keepLayout&&previous.get(id);
      const fresh=!p;
      if(fresh){
        p=el('section',null,'pane');p.setAttribute('aria-label',label(id));p.dataset.app=id;
        const select=()=>{
          if(active===id)return;
          active=id;
          for(const pane of root.children)pane.dataset.active=String(pane===p);
          chrome();
        };
        p.addEventListener('focusin',select);p.addEventListener('pointerdown',select);
      }
      p.dataset.active=String(id===active);
      if(root.children[index]!==p)root.insertBefore(p,root.children[index]||null);
      const head=p.querySelector(':scope > .panehead');
      if(pair||restored===id){
        if(!head){
          const h=el('div',null,'panehead');
          h.append(el('span',label(id)),iconButton('close','Close '+label(id),()=>closeApp(id)));p.prepend(h);
        }
      }else head?.remove();
      if(!fresh)continue;
      const inner=el('div',null,'pane-content');p.append(inner);
      if(nativeId(id)){inner.dataset.nativeWindow=id.slice(7);inner.classList.add('native-surface')}
      else if(id==='settings')settings(inner);
      else if(id==='word')invoke(()=>MagWord.mount(inner,context()))();
      else if(MagProviders.has(id))invoke(()=>MagProviders.render(id,inner,context()))();
      else invoke(()=>window.MagWork.render(id,inner,context()))();
    }
    if(root.hidden){home();pins()}
    else q('#pinned').hidden=true;
    chrome();presentNative();
    if(changed&&visible.length===1&&!nativeId(active)&&!previous.has(active))MagScroll.enter(root.firstElementChild);
    else MagScroll.cancel();
  }
  // The desktop view remains below X11 clients. Report only the drawer's
  // actual bounds so that the host can expose it without showing the desktop.
  const drawer=q('#drawer');
  const panelBridge=window.webkit?.messageHandlers?.magnesiumPanel;
  let panelFrame=0,lastPanelBox='';
  function syncPanel(){
    if(!panelBridge||(!popup&&!desk?.expanded())||panelFrame)return;
    panelFrame=requestAnimationFrame(()=>{
      panelFrame=0;
      const layer=popup?drawer:desk?.expanded();
      if(!layer||layer.hidden||!innerWidth||!innerHeight)return;
      const rect=layer.getBoundingClientRect();
      if(!rect.width||!rect.height)return;
      const clamp=n=>Math.max(0,Math.min(1,n));
      const bounds=[rect.left/innerWidth,rect.top/innerHeight,
                    rect.right/innerWidth,rect.bottom/innerHeight].map(clamp);
      const data=JSON.stringify({bounds});
      if(data!==lastPanelBox){panelBridge.postMessage(data);lastPanelBox=data}
    });
  }
  if(panelBridge){
    const observer=new ResizeObserver(syncPanel);
    observer.observe(drawer);observer.observe(q('#commands'));
    window.addEventListener('resize',syncPanel);
  }
  function clearPanelLayer(resume){
    if(panelFrame)cancelAnimationFrame(panelFrame);
    panelFrame=0;lastPanelBox='';
    const focus=resume&&nativeId(active)?active.slice(7):'';
    panelBridge?.postMessage(JSON.stringify({bounds:null,focus}));
  }
  window.magnesiumDismissPanel=()=>closePanel(false,'outside');
  function dismissPanel(){
    closePanel(true,'dismiss');
  }
  function closePanel(resume=true,reason='clear'){
    desk?.collapse();
    if(!popup)return;
    if(popup==='chat'&&desk&&reason!=='capture')MagChat.background(context());
    if(popup==='voice')MagVoice.finish();
    if(popup==='voice')window.webkit?.messageHandlers?.magnesiumVoiceDismissed?.postMessage(reason);
    clearPanelLayer(resume);
    const wasProjects=popup==='projects';popup='';
    MagScroll.cancel();q('#drawer').hidden=true;q('#drawer').replaceChildren();chrome();
    if(wasProjects)invoke(refreshProject)();
  }
  function togglePanel(name){
    if(popup===name){dismissPanel();return}
    panel(name)
  }
  function panel(name,tab='Apps'){
    desk?.collapse();
    if(popup==='chat'&&desk&&name!=='chat')MagChat.background(context());
    if(popup==='voice'&&name!=='voice')MagVoice.finish();
    if(popup==='voice'&&name!=='voice')window.webkit?.messageHandlers?.magnesiumVoiceDismissed?.postMessage('clear');
    MagScroll.cancel();
    const d=q('#drawer');popup=name;d.hidden=false;d.dataset.panel=name;
    const locations={browser:'center-panel',review:'center-panel',output:'center-panel',permissions:'center-panel',chat:'center-panel',hub:'left-panel',quick:'quick-panel',agents:'center-panel',voice:'center-panel',awareness:'center-panel',tools:'center-panel',stack:'stack-panel',activity:'activity-panel',projects:'left-panel'};
    d.className=locations[name]||'right-panel';d.replaceChildren();chrome();syncPanel();
    const labels={browser:'Browser Access',review:'Review context',output:'Review output',permissions:'Temporary AI access',chat:'Desktop chat',hub:'Hub',agents:'Workspaces',quick:'Quick settings',stack:'Window stack',voice:'Voice input',awareness:'Screen awareness',tools:'Agent tools',split:'Split view',projects:'Projects',handoff:'Second opinion',activity:'Notifications'};
    d.setAttribute('aria-label',labels[name]||'Desktop menu');
    const head=el('div',null,'row drawer-title');const dismiss=iconButton('close','Close '+(labels[name]||'menu'),dismissPanel);dismiss.className='icon-button';
    head.append(el('h2',labels[name]||'Menu'),dismiss);d.append(head);
    if(name==='browser'){invoke(()=>MagBrowser.render(context(),d,tab==='Welcome'))();return}
    if(desk?.drawer(name,tab,d,head))return;
    if(name==='permissions'){
      if(accessRows().length){
        d.append(caption('Each permission expires separately. End access stops the current request and all temporary permissions.'));
        temporaryList(d);
      }else d.append(caption('No temporary access.'));
      d.append(group(button('Manage AI access',openSecurity),button('Pause AI',()=>call('security.paused')),button('Stop all AI',()=>call('security.stop'))));
      return;
    }
    if(name==='chat'){
      invoke(()=>head.isConnected&&MagChat.mount(d,context(),tab==='screen'))();return
    }
    if(name==='projects'||name==='handoff'){invoke(()=>window.MagnesiumProjects.mount(d,context(),name))();return}
    if(name==='hub'){
      const tabs=el('div',null,'tabs');tabs.setAttribute('aria-label','Hub sections');
      for(const t of ['Apps','Workspaces','System']){const b=button(t,()=>panel('hub',t),'');b.setAttribute('aria-selected',String(t===tab));tabs.append(b)}
      if(tab==='Apps'){
        const search=el('input');search.type='search';search.placeholder='Search apps and settings';search.setAttribute('aria-label','Search apps and settings');search.style.width='100%';
        const results=el('div',null,'hub-scroll');d.append(search,tabs,results);
        const installed=Object.entries(local).filter(([id])=>!MagProviders.has(id)).map(([id,n])=>[id,n,()=>app(id)]);
        const systemApps=nativeApps;
        const localApps=[['projects','Projects',()=>panel('projects')],...installed,...Object.entries(systemApps).map(([id,n])=>[id,n,()=>launch(id)])];
        const names=providers[state.workspace], providerApps=names?[
          ['chat','Chat',()=>launch(state.workspace)],
          ...Object.entries(MagProviders.apps).filter(([id])=>available(id)).map(([id,n])=>[id,n,()=>app(id)]),
          ['tools','Desktop assistant',()=>panel('tools')]
        ]:[];
        const custom=(state.customApps||[]).map(a=>[a.id,a.name,()=>app(a.id)]);
        const mark={projects:'files',word:'notes',chat:'globe',settings:'sliders',calculator:'apps',chromium:'globe',recorder:'mic',library:'files'};
        function filterApps(){
          results.replaceChildren();const query=search.value.trim().toLowerCase();
          for(const [caption,items] of [['On this device',localApps],[names,providerApps],['Your apps',custom]]){
            const hits=items.filter(([id,n])=>(n+' '+(caption||'')).toLowerCase().includes(query));if(!hits.length)continue;
            const section=el('section',null,'hub-group'),grid=el('div',null,'hub-grid');section.append(el('h3',caption),grid);
            for(const [id,n,handler] of hits){
              const row=el('div',null,'hub-row'), b=button('',handler,'listbtn');
              b.append(icon(mark[id]||id),el('span',n));
              const pin=iconButton('pin','Pin '+n,()=>togglePin(id));pin.dataset.pinId=id;pin.dataset.appName=n;pin.className='pin-control';
              markPin(pin,id);row.append(b,pin);grid.append(row);
            }
            results.append(section);
          }
          if(query){
            const settingsPages=[
              ['Display','resolution refresh input scaling retina vmware clipboard',()=>{systemSection='Display';return app('settings')}],
              ['Appearance','theme finish snow magnesium',openAppearance],
              ['Sound & network','microphone voice audio wi-fi bluetooth',()=>{systemSection='Sound & network';return app('settings')}],
              ['Screen awareness','privacy share screenshot window',()=>panel('awareness')],
              ['Quick settings','controls volume network',()=>panel('quick')],
              ['Notifications','activity',()=>panel('activity')]
            ];
            const hits=settingsPages.filter(([name,terms])=>(name+' '+terms).toLowerCase().includes(query));
            if(hits.length){const section=el('section',null,'hub-group');section.append(el('h3','Settings'));
              for(const [name,,go] of hits)section.append(list(name,'',go));results.append(section)}
          }
          if(!results.children.length)results.append(el('p','No matching apps or settings.','empty'));
          results.scrollTop=0;
        }
        search.addEventListener('input',filterApps);filterApps();search.focus();
      }else{
        d.append(tabs);
        if(tab==='Workspaces'){workspaceList(d);d.append(list('Agent tools','',()=>panel('tools')))}
        if(tab==='System')for(const [n,fn] of [
          ['Settings',()=>app('settings')],['Appearance',openAppearance],['Updates',()=>launch('updates')],['Terminal',()=>launch('terminal')],
          ['Feedback',()=>launch('feedback')],['Lock',()=>call('system.power',{action:'lock'})],
          ['Sign out',()=>call('system.power',{action:'logout'})],['Restart',()=>call('system.power',{action:'restart'})],['Shut down',()=>call('system.power',{action:'shutdown'})]
        ])d.append(list(n,'',fn));
      }
    } else if(name==='agents'){workspaceList(d);d.append(list('Agent tools','',()=>panel('tools')))} else if(name==='quick'){
      d.append(field('Security & Privacy','',group(button('Manage',openSecurity),button('Stop all AI',()=>call('security.stop')))));
      d.append(field('Network',machine.online?'Connected':'Network connections',button('Manage',()=>launch('network'))));
      if(Number.isFinite(machine.volume)){const slider=el('input');slider.type='range';slider.min=0;slider.max=100;slider.value=machine.volume;slider.ariaLabel='Volume';const value=el('output',machine.volume+'%');slider.oninput=()=>value.textContent=slider.value+'%';slider.onchange=invoke(async()=>{await call('system.volume',{value:Number(slider.value)});await status()});d.append(field('Volume','',group(slider,value)),list(machine.muted?'Unmute':'Mute','',async()=>{await call('system.mute');await status();panel('quick')}))}
      if(Number.isFinite(machine.brightness)){const brightness=el('input');brightness.type='range';brightness.min=1;brightness.max=100;brightness.value=machine.brightness;brightness.ariaLabel='Brightness';brightness.onchange=invoke(()=>call('system.brightness',{value:Number(brightness.value)}));d.append(field('Brightness','',brightness))}
      for(const [id,n] of [['audio','Sound devices'],['bluetooth','Bluetooth']])d.append(list(n,'',()=>launch(id)));d.append(list('Display settings','',()=>{systemSection='Display';return app('settings')}),list('Screen awareness',awareness?'On':'Off',()=>panel('awareness')))
    } else if(name==='awareness'){
      const controls=el('section');d.append(controls);awarenessControls(controls);
    } else if(name==='activity'){
      const log=el('div');d.append(log);
      invoke(async()=>{
        const events=await call('history.list');if(!log.isConnected)return;
        for(const event of events.slice(0,12)){const row=el('div',null,'event');row.append(el('div',event.action),el('p',event.detail),el('small',new Date(event.time).toLocaleString(),'muted'));log.append(row)}
        if(!events.length)log.append(el('p','No recent activity.','empty'));
        log.append(list('View all activity','',()=>app('history')));
      })();
    } else if(name==='stack'){
      MagStack.capture(q('#panes'));
      const ids=[...new Set([...open.filter(storedApp),...windows.map(w=>'native-'+w.id)])];
      for(const id of ids){
        const row=el('div',null,'stack-row'),select=button('',()=>app(id),'listbtn');select.dataset.stackKey=id;
        select.append(el('span',label(id),'stack-name'),el('small',visible.includes(id)?'Visible':'Background','muted'));
        const quit=iconButton('close','Close '+label(id),async()=>{await closeApp(id);panel('stack');});
        row.append(select,quit);d.append(row);
      }
      if(!ids.length)d.append(el('p','No open windows.','empty'));
      d.append(list('Show desktop','Super + Space',desktop));
      MagStack.decorate(d,{visible,active,open:ids,app,split,notify,tilePair});
      if(desk)desk.stack(d);
      if(desk)d.append(group(button('Save layout',()=>panel('projects')),button('Open Hub',()=>panel('hub'))));
    } else if(name==='split'){
      const choices=[...Object.keys(local).filter(available),...(state.customApps||[]).map(a=>a.id),...windows.map(w=>'native-'+w.id)];
      for(const id of choices)if(id!==active)d.append(list(label(id),nativeId(id)?'Window':'',()=>split(id)));

    } else if(name==='tools'){
      if(state.workspace){const n=providers[state.workspace];d.append(list('Second opinion','Prepare a file for another workspace',()=>panel('handoff')),list('Saved projects','Restore a workspace',()=>panel('projects')),el('p','Your assistant can work with a selected file, save a draft, adjust volume, or request a view of a window you choose. Connect the assistant in the desktop bar to use these actions.','drawer-note'),list('Open '+n+' desktop assistant','',()=>launch(state.workspace+'-assistant')),list('Open '+n,'Web workspace',()=>launch(state.workspace)))}else d.append(list('Choose an AI workspace','',()=>panel('agents')));
    } else if(name==='voice'){
      MagVoice.mount(d,context(),run);
    }
  }
  function tilePair(leftId,rightId){
    if(leftId===rightId)return;
    const allowed=id=>nativeId(id)?windows.some(w=>'native-'+w.id===id):storedApp(id);
    if(!allowed(leftId)||!allowed(rightId))return;
    closePanel(false);appearance=false;restored='';visible=[leftId,rightId];active=rightId;
    open=[...new Set([...open,...visible])];paint(true);
  }
  function workspaceList(d){for(const [id,name] of Object.entries(providers))d.append(list(name,state.workspace===id?'Selected':'',()=>choose(id)))}
  let finishWrites=Promise.resolve();
  function bindFinishes(){
    const list=q('#finishes');
    for(const [id,name] of Object.entries(finishes)){
      const choice=button(name,()=>{
        const write=async()=>{await setting('finish',id);applyAppearance();markFinishes()};
        finishWrites=finishWrites.catch(()=>{}).then(write);return finishWrites;
      },'');
      choice.dataset.finish=id;
      choice.addEventListener('pointerenter',e=>{if(e.pointerType!=='touch')document.documentElement.dataset.finish=id});
      choice.addEventListener('focus',()=>{document.documentElement.dataset.finish=id});
      list.append(choice);
    }
    list.addEventListener('pointerleave',applyAppearance);list.addEventListener('focusout',e=>{if(!list.contains(e.relatedTarget))applyAppearance()});
    list.addEventListener('keydown',e=>{
      const options=Array.from(list.children),at=options.indexOf(e.target);
      const movement={ArrowDown:(at+1)%options.length,ArrowUp:(at-1+options.length)%options.length,Home:0,End:options.length-1};
      if(at!==-1&&Object.hasOwn(movement,e.key)){e.preventDefault();options[movement[e.key]].focus()}
    });
  }
  function markFinishes(){for(const item of q('#finishes').children)item.setAttribute('aria-pressed',String(item.dataset.finish===state.finish))}
  function openAppearance(){
    reveal();closePanel(false);visible=[];active='';restored='';appearance=true;
    applyAppearance();markFinishes();paint();q('#finishes [aria-pressed="true"]')?.focus();
  }
  function caption(text){return el('p',text,'drawer-note')}
  async function playbackSettings(body){
    const box=el('div');body.append(box);
    const render=info=>{
      if(!box.isConnected)return;
      const output=info.name||'No active output reported';
      const technical=[info.rate&&info.rate+' Hz',info.headroom&&info.headroom+' frames of headroom'].filter(Boolean);
      const line=caption([output,...technical].join(' · '));
      if(info.mode==='custom'){
        box.replaceChildren(caption('Using a custom WirePlumber configuration.'),line);return
      }
      const control=pick({buffered:'Buffered',standard:'Debian default'},info.mode,async mode=>{
        control.disabled=true;
        try{render(await call('audio.playback',{mode}))}
        finally{control.disabled=false;control.value=info.mode}
      });
      control.setAttribute('aria-label','VMware playback');
      box.replaceChildren(field('VMware playback','Buffering helps prevent audio breaks under load. Changing this briefly interrupts sound.',control),line);
      if(info.name&&!info.matched)box.append(caption('Only the virtual analog stereo output uses this setting. Check the active device under Sound and microphone.'));
    };
    render(await call('audio.playback'));
  }
  function settings(n){
    const grid=el('div',null,'appgrid settings-grid'), side=el('nav',null,'appnav'), body=el('div',null,'appbody');n.append(grid);grid.append(side,body);side.append(el('h3','Settings'));
    desk?.settings(side);
    for(const page of ['Display','Appearance','Accounts','Sound & network','Privacy',...(desk?['Accessibility','Updates']:[]),'System']){const b=button(page==='Privacy'?'Security & Privacy':page,()=>{systemSection=page;paint()},'');if(!['Accounts','Privacy'].includes(page))b.dataset.computer=page.toLowerCase().replace(/[^a-z]+/g,'-');
      b.setAttribute('aria-current',String(systemSection===page));side.append(b)}
    title(body,systemSection==='Privacy'?'Security & Privacy':systemSection);
    if(systemSection==='Accessibility')desk?.accessibility(body);
    if(systemSection==='Updates')body.append(button('Open System Updates',()=>launch('updates'),'primary'));
    if(systemSection==='Appearance'){
      body.append(field('Desktop layout',state.forceClassic?'Classic recovery is active. Remove the recovery file to enable Eclipse.':'Applies at your next sign-in.',
        pick({eclipse:'Eclipse',classic:'Classic'},state.classic?'classic':'eclipse',v=>setting('classic',v==='classic'))));
      body.append(field('Finish',finishes[state.finish]||'Magnesium',button('Choose a finish',openAppearance)),
        field('Motion','Material and panel transitions',pick({on:'On',off:'Reduced'},state.motion===false?'off':'on',async v=>{await setting('motion',v==='on');applyAppearance()})));
    }
    if(systemSection==='Display')MagDisplay.mount(body,{machine,state,call,notify,status,setting,field,pick,button,el});
    if(systemSection==='Privacy'){
      MagSecurity.mount(body,context());
      if(state.workspace==='chatgpt')body.append(list('Browser Access','Connect Chromium, review websites or revoke access',()=>panel('browser')));
      const sharing=el('section');body.append(el('h3','Screen awareness'),sharing);awarenessControls(sharing);
      const permissions=el('section');body.append(el('h3','AI access'),permissions);
      if(state.workspace==='chatgpt')invoke(async()=>{
        const draw=data=>{
          const controls={windows:'Window management',context:'Screen and app context',documents:'Files, Notes and Word',
            settings:'Settings and system controls',browser:'Chromium requests and shared tabs',projects:'Projects, Library and Builder',memory:'Save activity, undo copies and task layouts'};
          permissions.replaceChildren(caption('Applies to the selected ChatGPT account. Sensitive actions still ask. Turning off saved activity clears undo copies and task layouts. Chat history is separate.'));
          for(const [scope,label] of Object.entries(controls)){
            const enabled=!data.blocked.includes(scope);
            const control=pick({on:scope==='memory'?'Save':'Allow requests',off:'Off'},enabled?'on':'off',async value=>{
              const blocked=data.blocked.filter(x=>x!==scope);
              if(value==='off')blocked.push(scope);
              try{draw(await call('access.configure',{account:data.account,blocked}));showGrant(null)}catch(e){draw(data);throw e}
            });
            control.setAttribute('aria-label',label);
            permissions.append(field(label,scope==='windows'&&data.session?'This session':'',control));
          }
          const saved=data.permanent||[],reviews=data.reviews||[];
          if(data.temporary)window.magnesiumPermissions(data.temporary);
          const activeList=el('div');activeList.className='ai-active';activeList.dataset.account=data.account;
          if(accessRows().length){
            activeList.append(el('h4','Temporary access'));
            temporaryList(activeList,data.account);
          }
          permissions.append(activeList);
          permissions.append(button('Review routine permissions',async()=>draw(await call('access.routine',{account:data.account}))));
          for(const folderOnly of [false,true]){
            const rows=saved.filter(r=>Boolean(r.target)===folderOnly);
            const details=el('details');details.append(el('summary',(folderOnly?'Authorized folders':'Always allowed')+' · '+rows.length));
            if(!rows.length)details.append(caption('No saved permissions.'));
            for(const row of rows)details.append(field(row.label,'',button('Revoke',async()=>{
              draw(await call('access.remove',{account:data.account,id:row.id}));
            })));
            if(folderOnly&&!data.blocked.includes('documents')){
              const path=el('input');path.placeholder='Projects/Business Research';
              path.setAttribute('aria-label','Folder path');path.maxLength=1024;
              const kind=pick({new_files:'New files and folders',names:'List filenames',search:'Search filenames including subfolders',show_folder:'Open this folder in Files',export:'Export new Word copies'},'new_files',()=>{});
              kind.setAttribute('aria-label','Folder permission');
              details.append(caption('Choose a folder under Projects, Generated or Downloads. Searches can include subfolder names. File contents require separate permission.'),
                path,kind,button('Review folder permission',async()=>draw(await call('access.folder',{account:data.account,kind:kind.value,folder:path.value.trim()}))));
            }
            permissions.append(details);
          }
          if(reviews.length){
            const audit=el('details');audit.append(el('summary','Permission history · '+reviews.length));
            const labels={once:'Allowed once',ten:'10 minutes',always:'Always allowed',task:'Entire task',review:'Review each action',denied:'Declined'};
            for(const row of reviews)audit.append(caption(row.kind+' · '+(labels[row.decision]||row.decision)+' · '+new Date(row.stamp).toLocaleString()));
            permissions.append(audit);
          }
          if(data.activity.length){
            const logs=el('details');logs.append(el('summary','Recent AI activity · '+data.activity.length));
            logs.append(caption('To reverse a supported step, ask ChatGPT to undo its number. Changes are checked before restoring.'));
            for(const row of data.activity)logs.append(caption('#'+row.id+' · '+row.action+' · '+row.outcome+' · Task '+row.task.slice(0,6)+(row.undo?' · Undo available':'')+' · '+new Date(row.stamp).toLocaleString()));
            permissions.append(logs);
          }
          if(reviews.length||data.activity.length)permissions.append(button('Clear activity and resume points',async()=>draw(await call('access.clear',{account:data.account}))));
        };
        try{draw(await call('access.read'))}catch{permissions.replaceChildren(caption('Sign in to ChatGPT to manage access.'))}
      })();else permissions.append(caption('Select ChatGPT to manage access.'));
      body.append(caption('Locking or changing accounts ends temporary permissions. Revoke app and tab access removes all saved and temporary grants for this account.'),
        button('Revoke app and tab access',async()=>{await call('access.revoke');window.magnesiumPermissions([],true);paint();notify('App access reset. The next request will ask again.')}),el('h3','Chromium'),
        caption('For temporary sharing without Browser Access, click Extensions → OS2121 in Chromium to share one tab for up to 10 minutes. Switch tabs, navigate, or click it again to stop. Review page text and links before sending.'));
    }
    if(systemSection==='Accounts'){body.append(el('p','Sign in inside each provider’s own window. Your browser profile is kept on this device.','drawer-note'));workspaceList(body);if(state.workspace){body.append(list('Desktop assistant',providers[state.workspace],()=>launch(state.workspace+'-assistant')));const text={chatgpt:'Library and Projects are available from the ChatGPT sidebar when enabled for your account.',claude:'Manage Skills inside Claude settings when enabled for your account.',gemini:'Canvas and image generation are available from the Gemini prompt controls when enabled for your account.'};body.append(caption(text[state.workspace]))}}
    if(systemSection==='Sound & network'&&machine.virtualization==='vmware')invoke(()=>playbackSettings(body))();
    if(systemSection==='Sound & network'){for(const [id,n] of [['network','Network connections'],['audio','Sound and microphone'],['bluetooth','Bluetooth devices']])body.append(list(n,'',()=>launch(id)));body.append(list('Voice input','',()=>panel('voice')))}
    if(systemSection==='System'){body.append(list('System updates','Debian and OS2121 packages',()=>launch('updates')),list('Feedback','Report a problem or suggest an improvement',()=>launch('feedback')),list('Activity','Local history',()=>app('history')),list('Restore desktop layout','Personal appearance and window positions',async()=>{if(await call('layout.reset'))location.reload()}),list('Sign out','',()=>call('system.power',{action:'logout'})),list('Restart','',()=>call('system.power',{action:'restart'})),list('Shut down','',()=>call('system.power',{action:'shutdown'})))}
  }
  async function refreshWindows(){
    try{
      const result=await call('windows.list');if(!Array.isArray(result))return;
      windows=result;const ids=new Set(result.map(w=>'native-'+w.id));
      open=open.filter(id=>!nativeId(id)||ids.has(id));const prev=visible.length;visible=visible.filter(id=>!nativeId(id)||ids.has(id));
      const focused=result.find(w=>w.active&&visible.includes('native-'+w.id));
      if(focused&&!popup)active='native-'+focused.id;
      if(prev!==visible.length){if(!visible.includes(active))active=visible[0]||'';paint(true)}
      else {for(const pane of q('#panes').children)pane.dataset.active=String(pane.dataset.app===active);chrome()}
    }catch(e){console.warn(e.message)}
  }
  async function status(){
    machine=await call('system.status');if(!machine||typeof machine!=='object')machine={};
    MagScroll.configure(machine.display||{});
    if(grant)await getGrant().catch(()=>showGrant(null));
    MagDisplay.update(machine);chrome();
  }
  function tick(){q('#clock').textContent=new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',hourCycle:'h23'})}
  async function focus(force){const desired=force??!sound;await MagnesiumFocus.set(desired);sound=MagnesiumFocus.active;chrome()}
  const actions={'resume my last task':()=>MagChat.lastTask(context()),'resume last task':()=>MagChat.lastTask(context()),'open files':()=>app('files'),'open notes':()=>app('notes'),'open settings':()=>app('settings'),'open calculator':()=>app('calculator'),'open browser':()=>launch('chromium'),'show desktop':desktop,'start focus':()=>focus(true),'stop focus':()=>focus(false),'show windows':()=>panel('stack'),'open updates':()=>launch('updates'),'open agent':()=>panel('tools'),'open workspace':()=>state.workspace?launch(state.workspace):panel('agents'),'tile notes and files':()=>{if(!open.includes('files'))open.push('files');active='files';split('notes')},'help':()=>panel('voice')};
  actions['open terminal']=()=>launch('terminal');
  actions['open word']=()=>app('word');
  async function run(raw,voiceAccount){
    const command=raw.trim().toLowerCase().replace(/[.!?।]+$/,'').replace(/^(please )?open (the )?/,'open ');if(!command)return;
    if(command==='open chromium')return run('open browser',voiceAccount);
    if(!Object.hasOwn(actions,command)){await MagChat.submit(context(),raw,false,false,voiceAccount);return}
    await call('security.shortcut',{command});
    closePanel(false);await actions[command]();if(command!=='help')notify('Magnesium shortcut · '+command);
  }
  function listen(){
    if(popup==='voice'){MagVoice.finish();dismissPanel();return}
    if(state.workspace==='chatgpt')return panel('voice');
    return MagVoice.toggle(context(),run)
  }
  async function init(){
    const s=await call('state.get');state=Object.assign({finish:'magnesium',customApps:[],appData:{}},s);
    if(!state.classic&&!state.forceClassic&&window.MagEclipse){
      desk=MagEclipse({context,q,icon,syncPanel,clearPanelLayer,commandInput,run,label,nativeId,
        snapshot:()=>({active,visible,open,windows,appearance,sound}),home,focus,applyAppearance,tilePair});
    }
    if(!state.onboarded)buildSetupWall();
    bindFinishes();markFinishes();applyAppearance();
    // Do not block first paint on NetworkManager, XRandR or VMware Tools.
    MagScroll.configure();
    invoke(status)();
    await loadAwareness();
    if(state.onboarded&&Array.isArray(state.layout)){open=Array.from(new Set(state.layout)).filter(storedApp).slice(0,2);visible=open.slice();active=visible[0]||''}
    layoutKey=JSON.stringify(visible);paint();invoke(refreshWindows)();invoke(refreshProject)();
    window.addEventListener('magnesium-file-open',invoke(async e=>{
      await MagWork.openSelectedFile(e.detail.location,e.detail.name,context(),e.detail.directory||'');await app('files');
    }));
    window.os2121CanOpenFile=true;
    MagSecurity.bind(context(),openSecurity);
    window.MagBrowser?.bind(context());
    window.MagBrowser?.offer(context());
    setInterval(()=>{if(!document.hidden)invoke(status)()},12000);
    let resizeTimer;
    window.addEventListener('resize',()=>{
      clearTimeout(resizeTimer);
      if(q('[data-display-settings]'))resizeTimer=setTimeout(invoke(status),600);
    });
    let polling=false;
    setInterval(async()=>{if(polling||(!visible.some(nativeId)&&popup!=='stack'))return;polling=true;
      try{await refreshWindows()}finally{polling=false}
    },2500);
  }
  window.magnesiumDisplayChanged=()=>{
    syncPanel();
    if(visible.some(nativeId))requestAnimationFrame(()=>presentNative());
  };
  window.magnesiumAgentLayout=async(provider,ids)=>{
    if(!provider||state.workspace!==provider)throw new Error('Choose the requesting AI workspace first.');
    if(ids&&!Array.isArray(ids)&&provider==='chatgpt'){
      if(ids.operation==='computer')return MagComputer.perform(context(),ids);
      if(ids.operation==='live'){
        if(!awareness)return false;
        const c=context(),initial=c.getLayout().activeApp;
        // An app may be painting its first frame or loading its local data.
        for(let i=0;i<5;i++){
          const layout=c.getLayout();
          if(!awareness||state.workspace!==provider||layout.activeApp!==initial)return false;
          const excerpt=MagChat.excerpt(layout);
          if(excerpt||!initial||i===4)
            return JSON.stringify({active:initial,visible:layout.layout,section:c.chatSection(),excerpt});
          await new Promise(done=>setTimeout(done,75));
        }
      }
      const saved=()=>ids.app==='word'?MagWord.saved():MagWork.saved(ids.app);
      if(ids.operation==='clean_status')return open.includes(ids.app)&&saved()?'saved':'review';
      if(ids.operation==='minimize'||ids.operation==='close'){
        if(ids.clean&&!saved())return false;
        if(!open.includes(ids.app))return false;
        await MagWord.flush(context());await MagWork.workspaceSelection(context());
        if(ids.clean&&!saved())return false;
        if(ids.operation==='close')await closeApp(ids.app);else await minimize(ids.app);
        return true;
      }
      if(ids.operation==='calculate'){const result=MagWork.solve(ids.value);await app('calculator');return result}
      if(ids.operation==='show_word'){
        if(!await MagWord.selectDraft(ids.value,context()))return false;
        await app('word');return true;
      }
      if(ids.operation==='show_note'||ids.operation==='show_folder'){
        const c=context(),record=await MagWork.workspaceSelection(c);
        if(ids.operation==='show_note'){
          if(!(await call('notes.index')).some(n=>n.id===ids.value))return false;
          record.noteId=ids.value;
        }
        else {
          const [folder,...parts]=ids.value.split('/'),directory=parts.join('/');
          await call('files.list',{location:folder,directory});
          Object.assign(record,{folder,directory,name:''});
        }
        await MagWork.restoreSelection(record,c);await app(ids.operation==='show_note'?'notes':'files');return true;
      }
      if(ids.operation==='project_save'){
        const c=context(),sel=await MagWork.workspaceSelection(c);
        const record=await MagnesiumProjects.save({...c.getLayout(),name:ids.value,filesTab:sel.folder,directory:sel.directory,fileName:sel.name,noteId:sel.noteId||'',newOnly:true});
        await refreshProject();return record.id;
      }
      if(ids.operation==='project_open'){
        const record=await MagnesiumProjects.open(ids.value);
        if(record.workspace!=='chatgpt')return false;
        await openProject(record);return true;
      }
      if(ids.operation==='build'){
        if((state.customApps||[]).length>=100)return false;
        const recipe=MagWork.sanitizeRecipe({kind:ids.kind,name:ids.value,items:ids.items});
        await setting('customApps',[...(state.customApps||[]),recipe]);await app(recipe.id);return true;
      }
      if(ids.operation==='extension'){
        await setting('extensions',{...state.extensions,[ids.name]:ids.value==='on'});await app('store');return true;
      }
      if(ids.operation==='scale'){await setting('scale',ids.value);await status();return true}
      const [key,value]=Object.entries(ids)[0]||[];
      if(key==='operation'&&value==='show_desktop'){await desktop();return true}
      if(key==='section'){systemSection=value;await app('settings');return true}
      if(key==='motion'||key==='finish'){
        await setting(key,key==='motion'?value==='on':value);applyAppearance();markFinishes();
        if(active==='settings'&&systemSection==='Appearance')paint();
        return true;
      }
      return false;
    }
    if(!Array.isArray(ids)||!ids.length||ids.length>2||ids.some(id=>!Object.hasOwn(local,id)||MagProviders.has(id)))throw new Error('Choose one or two local apps.');
    if(ids.length===2){
      if(ids[0]===ids[1])throw new Error('Choose two different apps.');
      const hiding=reveal();
      tilePair(ids[0],ids[1]);
      await Promise.all([hiding,remember('lastApp',ids[0])]);
    }else await app(ids[0]);
    return true;
  };
  window.magnesiumCopyScreen=invoke(async()=>{
    const provider=state.workspace;
    if(!provider||!awareness){notify('Choose a workspace and enable screen awareness first.');return}
    if(await call('screen.copy',{provider}))notify('Image copied. Paste into the open chat with Ctrl+V.');
  });
  window.magnesiumGlobalVoice=()=>{
    if(popup==='voice'){MagVoice.finish();dismissPanel();return true}panel('voice');
    requestAnimationFrame(()=>q('.voice-controls .voice-record')?.focus());return true;
  };
  q('#wordmark').onclick=q('#app-title').onclick=invoke(desktop);
  q('#finish-done').onclick=invoke(()=>{appearance=false;applyAppearance();return desktop()});
  q('#ai-time').onclick=()=>togglePanel('permissions');
  q('#chat-toggle').onclick=()=>togglePanel(state.workspace?'chat':'agents');
  q('#hardware').onclick=()=>togglePanel('quick');
  q('#hub').onclick=()=>togglePanel('hub');
  q('#focus').onclick=invoke(()=>focus());q('#agent').onclick=()=>togglePanel('agents');q('#eye').onclick=invoke(()=>grant?stopGrant():popup==='awareness'?closePanel():panel('awareness'));
  q('#stack').onclick=invoke(async()=>{
    if(popup==='stack'){dismissPanel();return}
    const stackKey=()=>JSON.stringify(windows.map(w=>[w.id,w.title]));
    const before=stackKey();
    panel('stack');
    await refreshWindows();
    if(popup==='stack'&&before!==stackKey()&&!q('#drawer .task-status')&&!q('#drawer .completed-tasks'))panel('stack');
  });
  q('#mic').onclick=invoke(listen);
  q('#mic').oncontextmenu=e=>{e.preventDefault();togglePanel('voice')};
  const commandInput=q('#command');
  let composingCommand=false;
  commandInput.addEventListener('compositionstart',()=>{composingCommand=true});
  commandInput.addEventListener('compositionend',()=>{composingCommand=false});
  commandInput.addEventListener('keydown',e=>{
    if(e.key==='Enter'&&!(desk&&e.shiftKey)&&!composingCommand&&!e.isComposing&&e.keyCode!==229){
      e.preventDefault();
      if(!e.repeat)q('#commands').requestSubmit();
    }
  });
  q('#commands').onsubmit=e=>{
    e.preventDefault();
    const input=q('#command'), text=input.value;
    if(composingCommand||!text.trim())return;
    if(state.workspace&&MagChat.busy(context())){
      notify('The current reply is still running. Your text is saved in the bar.');return;
    }
    if(state.workspace||Object.hasOwn(actions,text.trim().toLowerCase()))input.value='';
    desk?.collapse();invoke(()=>run(text))();
  };
  document.addEventListener('keydown',e=>{
    if(e.defaultPrevented||e.isComposing||e.keyCode===229||composingCommand)return;
    if(e.key==='Escape'){
      if(desk?.cancel())return;
      if(popup)dismissPanel();else if(appearance){appearance=false;applyAppearance();paint()}
      return;
    }
    if(e.target.closest('input,textarea,select,[contenteditable]'))return;
    if(e.ctrlKey&&e.key.toLowerCase()==='k'){e.preventDefault();popup==='hub'?closePanel():panel('hub');return}
    if(e.metaKey&&e.key==='Tab'){e.preventDefault();if(popup==='stack')closePanel();else{panel('stack');}return}
    if(e.code==='Space'&&!e.repeat&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!popup&&!e.target.closest('input,button,textarea,select,[contenteditable]')){
      e.preventDefault();invoke(()=>MagVoice.hold(context(),run))();return;
    }
    if(e.altKey&&e.key.toLowerCase()==='m'){e.preventDefault();invoke(listen)()}
  });
  document.addEventListener('keyup',e=>{if(e.code==='Space'&&MagVoice.release())e.preventDefault()});
  document.addEventListener('pointerdown',e=>{if(popup&&!e.target.closest('#drawer,#topbar,body > footer'))closePanel(false,'outside')});
  tick();setInterval(tick,15000);init().catch(e=>{const n=q('#home');n.replaceChildren(el('h1','Desktop unavailable'),el('p',e.message),button('Retry',()=>location.reload(),'ghost'))})
})();
