'use strict';
(() => {
  const q = s => document.querySelector(s);
  const providers = {chatgpt:'ChatGPT',claude:'Claude',gemini:'Gemini'};
  const assistantNames = {chatgpt:'ChatGPT',claude:'Claude Code',gemini:'Antigravity'};

  const finishes = {'storm-matte':'Storm Matte','magnesium-matte':'Magnesium Matte',snow:'Snow',space:'Space',storm:'Storm',magnesium:'Magnesium'};
  const local = {files:'Files',word:'Word',notes:'Notes',history:'What changed?',calculator:'Calculator',builder:'App Builder',library:'Library',store:'Extensions',settings:'Settings',...MagProviders.apps};
  let state = {}, machine = {}, open = [], visible = [], active = '', popup = '', systemSection = 'Display', toastTimer;
  let keyboard,position='',desktopReturn=[],workspaceIndex=0;
  const spaceLayouts=new Map();
  const lastSide=new Map();
  function layoutCandidates(){
    const ids=[...new Set([...open,...windows.map(w=>'native-'+w.id)])];
    return ids.filter(id=>nativeId(id)?windows.some(w=>'native-'+w.id===id):storedApp(id));
  }
  function splitCurrent(){
    if(visible.length===2)return endSplit();
    const ids=layoutCandidates();
    if(ids.length!==2||!ids.includes(active))return togglePanel('split');
    // Respect the last occupied sides, falling back to opening order for
    // windows that previously covered the same workspace.
    const side=id=>lastSide.get(id)??0;
    const center=id=>windows.find(w=>'native-'+w.id===id)?.center;
    ids.sort((a,b)=>(center(a)-center(b))||side(a)-side(b));
    tilePair(...ids,active);
  }
  async function arrange(dest,subject=active){
    if(!subject||!visible.includes(subject))return;
    active=subject;
    closePanel(false);
    if(dest==='split')return splitCurrent();
    if(dest==='left'||dest==='right'){
      const ids=visible.length===2?visible:layoutCandidates();
      const other=ids.find(id=>id!==subject);
      if(ids.length===2&&other){
        return dest==='left'?tilePair(subject,other,subject):tilePair(other,subject,subject);
      }
    }
    if(visible.length===2)await endSplit();
    if(active===subject)await geometry(dest);
  }
  let layoutTimer;
  function maximizeControl(){
    const max=iconButton(restored===active?'max':'restore',restored===active?'Maximize window':'Restore window',()=>arrange('restore'));
    max.id='maximize-control';
    return layoutTrigger(max);
  }
  function layoutTrigger(max,subject){
    max.setAttribute('aria-haspopup','dialog');
    function show(){
      if(subject&&visible.includes(subject))active=subject;
      panel('layouts');
    }
    max.onpointerenter=e=>{
      clearTimeout(layoutTimer);
      if(!popup&&e.pointerType!=='touch'&&!e.buttons)layoutTimer=setTimeout(()=>{
        if(max.isConnected&&!popup&&max.matches(':hover'))show();
      },350);
    };
    max.onpointerleave=leaveLayouts;
    max.onkeydown=e=>{if(e.key==='ArrowDown'){e.preventDefault();show();q('.layout-options button')?.focus()}};
    return max;
  }
  function leaveLayouts(){
    clearTimeout(layoutTimer);
    if(popup==='layouts')layoutTimer=setTimeout(()=>{
      if(popup==='layouts'&&!drawer.matches(':hover,:focus-within')&&!q('#maximize-control:hover,.panehead [aria-haspopup]:hover'))closePanel(false);
    },360);
  }
  function layoutOptions(d){
    const grid=el('div',null,'layout-options');
    for(const [dest,name] of [['split','Split'],['max','Maximize'],['float','Restore'],['left','Left half'],['right','Right half'],['top-left','Top left'],['top-right','Top right'],['bottom-left','Bottom left'],['bottom-right','Bottom right']]){
      const b=button('',()=>arrange(dest));
      const preview=el('i');preview.dataset.zone=dest;preview.setAttribute('aria-hidden','true');
      b.append(preview,el('span',name));grid.append(b);
    }
    d.append(grid);
    if(visible.some(nativeId))d.append(MagCanvas.fitButton(context()));
  }
  async function geometry(action){
    if(action==='desktop'){
      if(!visible.length&&desktopReturn.length){
        visible=desktopReturn.filter(id=>open.includes(id));active=visible[0]||'';desktopReturn=[];paint(true);
        if(active)await call('input.restore');
      }else{desktopReturn=visible.slice();await desktop()}
      return;
    }
    if(action.startsWith('space')){
      const to=Number(action.slice(5));if(to===workspaceIndex)return;
      spaceLayouts.set(workspaceIndex,visible.filter(storedApp));
      workspaceIndex=to;closePanel(false);
      visible=(spaceLayouts.get(to)||[]).filter(id=>open.includes(id));
      active=visible[0]||'';restored=position='';paint(true);await refreshWindows();return
    }
    if(!active||visible.length!==1)return;
    if(action==='min')return minimize(active);
    if(action==='restore')action=restored===active?'max':'float';
    position=action==='max'||action==='float'?'':action;
    if(position)lastSide.set(active,position.endsWith('left')?-1:1);
    MagCanvas.reset(active,action);restored=action==='max'?'':active;paint(true);
    if(action==='max'||action==='float')MagScroll.windowChange(action);
  }
  function settingsPage(name){systemSection=name==='Security & Privacy'?'Privacy':name;return app('settings')}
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
    if(mode)window.MagSurface?.signal('permission');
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
    enter:'M20 5v7a2 2 0 0 1-2 2H4m5-5-5 5 5 5',
    history:'M4 11a8 8 0 1 1 1.5 6M4 5v6h5M12 7v5l3 2',
    download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    full:'M4 9V5a1 1 0 0 1 1-1h4m6 0h4a1 1 0 0 1 1 1v4m0 6v4a1 1 0 0 1-1 1h-4m-6 0H5a1 1 0 0 1-1-1v-4',
    exitFull:'M3 9h6V3m6 0v6h6M3 15h6v6m6 0v-6h6',
    palette:'M4 4h16v16H4zM4 12h16M12 4v16',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2',
    restart:'M3 11a9 9 0 1 1 2 7M3 5v6h6',
    power:'M12 2v10 M6 5a9 9 0 1 0 12 0',
    switcher:'M3 7h13v12H3z M8 4h13v12',
    home:'M3 10 12 3l9 7v11H3z',
    mute:'M3 9h4l5-4v14l-5-4H3z M16 9l6 6M22 9l-6 6',
    offline:'M2 2l20 20M2 8a16 16 0 0 1 4-2M10 5a17 17 0 0 1 12 3M5 12a10 10 0 0 1 5-2M16 10l3 2M9 16a5 5 0 0 1 6 0M12 20h.01',
    halo:'M12 3a9 9 0 1 0 9 9M17 6h5m-2.5-2.5v5',
    next:'m10 6 6 6-6 6',
    back:'m14 6-6 6 6 6',
    help:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9 9a3 3 0 1 1 4 3q-1 .3-1 2M12 17h.01',
    check:'m4 12 5 5L20 6',
    moon:'M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z',
    spark:'M10 4q0 8-8 8 8 0 8 8 0-8 8-8-8 0-8-8Z M19 2v6m-3-3h6',
    calculator:'M5 2h14v20H5zM8 6h8M9 11h.1M15 11h.1M9 16h.1M15 16h.1',
    store:'M4 9v12h16V9M2 9l2-6h16l2 6q-2 5-5 0-2 5-5 0-2 5-5 0-3 5-5 0',
    builder:'M8 6 2 12l6 6m8-12 6 6-6 6M14 3l-4 18',
    capture:'M4 8V4h4m8 0h4v4m0 8v4h-4M8 20H4v-4M8 12h8M12 8v8',
    updates:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',

    keyboard:'M2 5h20v14H2zM6 9h.1M10 9h.1M14 9h.1M18 9h.1M7 14h10',
    shield:'M12 2 4 5v6c0 5 3.5 9 8 11 4.5-2 8-6 8-11V5z M8 12l3 3 5-6',
    fit:'M3 7V3h4m10 0h4v4M3 17v4h4m10 0h4v-4M7 8h10v8H7z',
    bluetooth:'M5 6l14 12-7 5V1l7 5L5 18',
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
    if(id==='updates')return settingsPage('Updates');
    if(['network','bluetooth','audio'].includes(id))return panel('quick',id);
    if(id==='chatgpt-assistant'){
      if(state.workspace!=='chatgpt')await choose('chatgpt',false);
      return panel('chat');
    }
    const result=await call('apps.launch',{id});keyboard?.remember(id);
    if(result?.window?.id){
      closePanel(false);
      const win=result.window;windows=[...windows.filter(x=>x.id!==win.id),win];
      const key='native-'+win.id; if(!open.includes(key))open.push(key);
      visible=[key];active=key;restored='';appearance=false;paint();
    }else{closePanel(false);await refreshWindows()}
  }
  async function choose(id,visit=true){
    await call('workspaces.select',{id});
    if(state.workspace!==id){++projectRequest;project=null;EclipseBoard.forget();desk?.forget();MagVoice.reset();q('#command').value=''}
    state.workspace=id;
    visible=visible.filter(available);if(!visible.includes(active))active=visible[0]||'';
    await setting('onboarded',true);closePanel(false);await loadAwareness();paint();await refreshProject();
    if(visit && id==='chatgpt')return panel('chat');
    if(visit && machine.online!==false)await launch(id)
  }
  function applyAppearance(){
    if(desk){
      document.documentElement.style.setProperty('--glow',String((state.eclipseLight??38)/100));
    }
    const finish=Object.hasOwn(finishes,state.finish)?state.finish:'magnesium';
    if(document.documentElement.dataset.finish!==finish)document.documentElement.dataset.finish=finish;
    document.documentElement.classList.toggle('reduce-motion',state.motion===false);
    document.documentElement.classList.toggle('motion-off',state.motion===false&&!!state.motionOff);
    if(state.motion===false)MagScroll.cancel();
  }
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
        permission.checked=value!=='restricted17';
        hint.textContent=EclipseAccess.descriptions[value.slice(0,-2)]+' Screen images require permission. You can change this in Security & Privacy.';
      };
      const preset=pick({restricted17:'Private',smart17:'Smart',advanced17:'Trusted · Advanced'},
        ['restricted17','smart17','advanced17'].includes(state.accessPreset)?state.accessPreset:'smart17',explain);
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
  let switching21=false;
  async function switchWorkspace21(id){
    if(switching21||id===state.workspace)return;
    if(QuickVoice.active()||MagVoice.active()||q('#command').value.trim()){
      notify('Finish your message before switching workspace.');return;
    }
    switching21=true;
    try{await choose(id,false)}finally{switching21=false}
  }
  function home(){
    const n=q('#home'),first=!state.onboarded;
    n.replaceChildren();n.classList.remove('project21','task21');n.classList.toggle('setup-home',first);
    n.classList.toggle('setup-provider',first&&!!setupChoice);
    q('#setup-tiles').hidden=!first;
    q('#stage').classList.toggle('first-login',first);
    q('#stage').classList.toggle('provider-setup',first&&!!setupChoice);
    if(first){
      if(setupChoice){
        connectionOptions(n,setupChoice);
      }else{
        n.append(el('div','First login','kicker'),el('h1',desk?'Choose your AI.':'Choose a workspace'));const choices=el('div',null,'choices');
        for(const [id,name] of Object.entries(providers))choices.append(button(name,()=>{setupChoice=id;home()},''));
        const later=button(desk?'Continue locally':'Set up account later',async()=>{await setting('onboarded',true);paint()},desk?'':'text-action');
        if(desk){choices.append(later);n.append(choices)}else n.append(choices,later);
      }
      keyboard?.setup();return;
    }
    if(desk?.taskHome(n)){finishHome21(n);return}
    const latest=project;
    const name=providers[state.workspace], title=latest?.name||'Start a project';
    n.append(el('div',(name||'Local')+' workspace','kicker'),el('h1',title));
    const heading=n.querySelector('h1');
    heading.title=title;
    heading.classList.toggle('wide21',title.length>18||title.split(/\s+/).some(w=>w.length>9));
    heading.classList.toggle('long21',title.length>36);
    const source=latest ? [latest.fileName,latest.filesTab||(!latest.fileName?'Projects':'')].filter(Boolean).join('  ／  ') :
                         [providers[state.workspace], 'Projects'].filter(Boolean).join('  ／  ');
    if(!latest)n.querySelector('h1').classList.add('empty-project');
    n.append(el('p',source,'project-source'));
    const primary=button(latest?'Open project':'Create project',()=>latest?openProject(latest):panel('projects'),'project-open');primary.append(icon('arrow'));n.append(primary);
    if(desk){
      n.classList.add('project21');
      const actions=el('div',null,'actions21');
      const ask=button(name?'Ask '+name:'Choose AI',()=>panel(name?'chat':'agents'),'ask21');
      ask.prepend(icon('spark'));actions.append(primary,ask);
      if(latest){
        const tasks=iconButton('stack','View tasks',()=>panel('stack','Completed'));
        tasks.className='tasks21';actions.append(tasks);
      }
      n.append(actions);
    }
    if(machine.online===false)n.append(el('p','Offline · Files and saved history are available.'));
    if(storedApp(state.lastApp))n.append(button('Resume '+label(state.lastApp),()=>app(state.lastApp),'text-action'));
    if(desk)finishHome21(n);
  }
  function finishHome21(n){
      const copy=el('div',null,'copy21'), nav=el('nav',null,'spaces21');
      copy.append(...Array.from(n.children));
      nav.ariaLabel='Switch workspace';
      const ids=Object.keys(providers),at=ids.indexOf(state.workspace);
      const move=step=>()=>switchWorkspace21(ids[(Math.max(at,step<0?0:-1)+step+ids.length)%ids.length]);
      const prev=button('←',move(-1),''),next=button('→',move(1),'');
      prev.title=prev.ariaLabel='Previous workspace';next.title=next.ariaLabel='Next workspace';
      nav.append(prev);
      ids.forEach(id=>{
        const dot=button('',()=>switchWorkspace21(id),'dot21');
        dot.title=dot.ariaLabel=providers[id]+' workspace';
        dot.setAttribute('aria-current',String(id===state.workspace));nav.append(dot);
      });
      nav.append(next);n.append(copy,nav);
  }
  async function openSecurity(){
    systemSection='Privacy';dismissPanel();await app('settings');paint();
  }
  window.magnesiumOpenUpdates=invoke(()=>settingsPage('Updates'));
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
    // Chat fills the stage. Never send its window commands through to
    // the app underneath, including during a native window-list refresh.
    const chat=!!desk&&popup==='chat';
    const hasWindow=chat||visible.length>0,pair=visible.length>1;
    q('#agent-name').textContent=providers[state.workspace]||'Workspace';
    q('#command').placeholder='Type a command';
    if(!MagVoice.active())q('#mic').title='Dictate in English · Right-click for voice settings';
    const eye=q('#eye');
    if(eye.dataset.enabled!==String(awareness)){
      eye.dataset.enabled=String(awareness);eye.replaceChildren(icon(awareness?'eye':'eyeOff'));
    }
    eye.title=grant?'Display sharing · '+(grant.mode==='session'?'each message':'screen questions')+' · Click to stop':('Screen awareness · '+(awareness?'Available · Open context controls':'Off'));
    eye.setAttribute('aria-label',eye.title);
    q('#wordmark').hidden=hasWindow;q('#context').hidden=hasWindow;q('#app-title').hidden=!hasWindow;
    q('#context').textContent=appearance?'Appearance':state.onboarded?'Workspaces':'First login';
    q('#app-title').textContent=chat?providers[state.workspace]:pair?'Split · '+visible.map(label).join(' + '):label(active);
    q('#network').textContent=machine.online===false?'Offline':machine.online===true?'Online':'Network';
    q('#volume').textContent=machine.muted?'Muted':Number.isFinite(machine.volume)?machine.volume+'%':'Sound';
    const acts=q('#window-actions'), controlKey=JSON.stringify(chat?['chat',state.workspace]:[active,pair,restored,label(active),hasWindow,visible.some(nativeId)]);
    if(acts.dataset.controls!==controlKey){
      acts.dataset.controls=controlKey;acts.replaceChildren();
    if(chat){
      acts.append(iconButton('close','Close '+(providers[state.workspace]||'chat'),dismissPanel));
    }else if(hasWindow){
      const splitButton=iconButton('split',pair?'End split view':'Split window',splitCurrent,pair?'End split':'Split');
      splitButton.className='split';acts.append(splitButton);
      if(desk&&visible.some(nativeId))acts.append(MagCanvas.fitButton(context(),true));
      if(!pair){
        const min=iconButton('min','Minimize '+label(active),()=>minimize(active));
        const close=iconButton('close','Close '+label(active),()=>closeApp(active));
        min.dataset.windowDepart='min';close.dataset.windowDepart='close';
        acts.append(min,maximizeControl(),close);
      }
    }else{
      acts.append(iconButton('bell','Notifications',()=>togglePanel('activity')),iconButton('sliders','Quick settings',()=>togglePanel('quick')));
    }
      const shield=iconButton('shield','Security & Privacy',()=>togglePanel('protection'));
      shield.id='shield';acts.prepend(shield);
    }
    MagSecurity.update();
    q('#maximize-control')?.setAttribute('aria-expanded',String(popup==='layouts'));
    for(const [id,menu] of [['wordmark','system'],['context','workspace'],['focus','focus'],['hub','hub'],['stack','stack'],['sound-control','quick'],['wifi-control','quick'],['clock-control','clock'],['shield','protection'],['agent','agents'],['eye','awareness'],['ai-time','permissions'],['chat-toggle','chat'],['mic','voice']])q('#'+id).setAttribute('aria-expanded',String(popup===menu));
    for(const [label,menu] of [['Notifications','activity'],['Quick settings','quick'],['Split window','split']]){
      const control=acts.querySelector('[aria-label="'+label+'"]');
      if(control)control.setAttribute('aria-expanded',String(popup===menu));
    }
    q('#count').textContent=String(open.filter(x=>!nativeId(x)).length+windows.length);
    q('#focus').setAttribute('aria-pressed',String(!!sound));
    desk?.update();
    if(desk)syncPanel();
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
    visible=[keep];active=keep;restored=position='';paint(true);
  }
  function removeShown(id){
    visible=visible.filter(x=>x!==id);
    if(!visible.includes(active))active=visible[0]||'';
    if(restored===id)restored=position='';
  }
  async function minimize(id){
    if(nativeId(id))await call('windows.minimize',{id:id.slice(7)});
    removeShown(id);paint(true,'min',id);
    MagScroll.windowChange('min');
  }
  const closing=new Set();
  async function closeApp(id){
    if(!id||closing.has(id))return;
    closing.add(id);
    try{
      if(nativeId(id))await call('windows.close',{id:id.slice(7)});
      MagCanvas.reset(id,'close');lastSide.delete(id);open=open.filter(x=>x!==id);
      desktopReturn=desktopReturn.filter(x=>x!==id);
      for(const [space,layout] of spaceLayouts)spaceLayouts.set(space,layout.filter(x=>x!==id));
      removeShown(id);paint(true,'close',id);
      if(nativeId(id))await refreshWindows();
    }finally{closing.delete(id)}
  }
  function desktop(){visible=[];active='';restored='';appearance=false;applyAppearance();closePanel(false);paint();return call('windows.desktop')}
  async function app(id){
    if(!nativeId(id)&&!storedApp(id))throw new Error('This app is unavailable in the selected workspace.');
    // Draw immediately. A native hide only needs to finish before acknowledging
    // the action, never before drawing a built-in view.
    keyboard?.remember(id);position='';desktopReturn=[];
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
  async function inspectPane(id,inner){
    // The caller owns a temporary, inert surface. No mutation or launch calls.
    const readOnly=new Set(['files.list','files.preview','files.transcript','chat.list','word.list','word.get',
      'notes.list','notes.index','notes.trash','history.list','files.index']);
    const c={...context(),inspection:true,refresh:()=>{},notify:()=>{},call:(method,args)=>{
      if(!readOnly.has(method))throw Error('Not available for inspection');
      return call(method,args)
    }};
    if(id==='settings')return settings(inner,true);
    if(id==='word')return MagWord.mount(inner,c);
    return MagWork.render(id,inner,c)
  }
  function context(){return {state,desk,nativeFocused:()=>!!nativeId(active)&&windows.some(w=>w.active&&'native-'+w.id===active),icon,accessRows,temporaryList,currentTitle:()=>active?label(active):'',
    voiceArea:()=>nativeId(active)?(/^chromium$/i.test(windows.find(w=>'native-'+w.id===active)?.class||'')?'chromium':''):active,inspectPane,canShare:()=>awareness,getGrant,grant:()=>grant,panelName:()=>popup,showForCapture,machine,call,el,button,list,field,pick,group,title,notify,invoke,setting,app,launch,panel,closePanel,refresh:paint,chatSection:()=>active==='settings'?systemSection:active==='files'?MagWork.currentFolder():'',getLayout:()=>({workspace:state.workspace||'',layout:visible.filter(id=>!nativeId(id)),activeApp:nativeId(active)?'':active,noteId:state.lastNote||''}),restoreLayout,provider:()=>providers[state.workspace]||'',activateWorkspace:choose,refreshWindows}}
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
    host.append(field(providers[provider],awareness?'Context available · Images require your permission':'Screen awareness off',allowed));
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
  function paint(keepLayout=false,action='',subject=''){
    const positions=visible.filter(id=>!nativeId(id)),key=JSON.stringify(positions);
    if(state.onboarded&&key!==layoutKey){
      layoutKey=key;
      remember('layout',positions).catch(e=>{if(layoutKey===key){layoutKey=null;notify(e.message)}});
    }
    const root=q('#panes'),pair=visible.length>1;
    if(pair){lastSide.set(visible[0],-1);lastSide.set(visible[1],1)}
    if(desk)MagSurface.capture();
    const previous=new Map(Array.from(root.children,p=>[p.dataset.app,p]));
    const changed=previous.size!==visible.length||visible.some(id=>!previous.has(id));
    const move=window.MagMotion?.before(visible,action,subject,open);
    if(changed)MagStack.capture(root,visible);
    // Layout-only moves keep the document, focus and scroll offset intact.
    // Explicit content refreshes, project restores and account changes remount.
    for(const [id,pane] of previous)if(!keepLayout||!visible.includes(id))pane.remove();
    root.hidden=!visible.length;
    q('#home').hidden=!!visible.length||appearance;q('#appearance-surface').hidden=!appearance||!!visible.length;
    root.dataset.placement=restored===active&&!pair?position:'';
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
      if((pair||restored===id)&&desk){
        if(!head){
          const h=el('div',null,'panehead');
          h.append(el('span',label(id)),
            iconButton('split','Split '+label(id),()=>arrange('split',id)),
            iconButton('min','Minimize '+label(id),()=>minimize(id)),
            layoutTrigger(iconButton('max','Maximize '+label(id),()=>arrange('max',id)),id),
            iconButton('close','Close '+label(id),()=>closeApp(id)));
          p.prepend(h);
        }
      }else if(pair||restored===id){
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
      if(desk)MagSurface.restore(p);
    }
    if(root.hidden){home();pins()}
    else q('#pinned').hidden=true;
    if(desk)MagCanvas.layout(root,restored===active&&!pair?active:'',position);
    chrome();presentNative();
    MagScroll.dropEffect();
    window.MagMotion?.after(move);
  }
  // The desktop view remains below X11 clients. Report only the drawer's
  // actual bounds so that the host can expose it without showing the desktop.
  const drawer=q('#drawer');
  drawer.addEventListener('pointerleave',leaveLayouts);
  const panelBridge=window.webkit?.messageHandlers?.magnesiumPanel;
  let panelFrame=0,lastPanelBox='',returnFocus=false;
  function syncPanel(){
    if(!panelBridge||panelFrame)return;
    panelFrame=requestAnimationFrame(()=>{
      panelFrame=0;
      const layer=popup?drawer:desk?.expanded();
      if(!innerWidth||!innerHeight)return;
      const bounds=layer&&!layer.hidden?MagCanvas.bounds(layer):null;
      const controls=desk?MagCanvas.regions():[];
      const resume=returnFocus&&popup==='chat'&&!!bounds;
      if(resume||popup!=='chat')returnFocus=false;
      const data=JSON.stringify({bounds,...(resume?{resume:true}:{}),...(controls.length?{controls}:{})});
      if(data!==lastPanelBox){panelBridge.postMessage(data);lastPanelBox=data}
    });
  }
  if(panelBridge){
    const observer=new ResizeObserver(syncPanel);
    for(const item of [drawer,q('#commands'),q('#panes'),q('#hardware'),q('.identity'),q('#window-actions'),q('#commandbar'),q('footer .left'),q('footer .right')])observer.observe(item);
    window.addEventListener('resize',syncPanel);
    window.addEventListener('mag-geometry',syncPanel);
  }
  function clearPanelLayer(resume){
    if(panelFrame)cancelAnimationFrame(panelFrame);
    panelFrame=0;lastPanelBox='';
    const focus=resume?(keyboard?.external()||(nativeId(active)?active.slice(7):'')):'';
    const controls=desk?MagCanvas.regions():[];
    panelBridge?.postMessage(JSON.stringify({bounds:null,focus,...(controls.length?{controls}:{})}));
    syncPanel();
  }
  window.magnesiumDismissPanel=()=>closePanel(false,'outside');
  function dismissPanel(){
    closePanel(true,'dismiss');
  }
  function closePanel(resume=true,reason='clear'){
    desk?.collapse();
    if(!popup)return;
    if(popup==='chat'&&desk&&reason!=='capture')MagChat.background(context(),reason);
    if(popup==='voice')MagVoice.finish();
    if(popup==='voice')window.webkit?.messageHandlers?.magnesiumVoiceDismissed?.postMessage(reason);
    clearPanelLayer(resume);
    const closed=popup,wasProjects=closed==='projects';popup='';
    MagScroll.dropEffect();window.MagMotion?.dismiss?.(drawer,closed,reason);
    drawer.hidden=true;drawer.replaceChildren();chrome();
    keyboard?.dismissed(resume);if(wasProjects)invoke(refreshProject)();
  }
  function togglePanel(name){
    if(popup===name){dismissPanel();return}
    panel(name)
  }
  function systemMenu(d,head){
    head.remove();
    const menu=el('nav',null,'system-menu');
    menu.setAttribute('aria-label','OS2121');menu.setAttribute('role','menu');
    const item=(title,mark,action,hint='')=>{
      const node=iconButton(mark,title,action,title);
      if(hint)node.append(el('small',hint));
      node.setAttribute('role','menuitem');menu.append(node);
    };
    const line=()=>menu.append(el('hr'));
    item('Desktop','home',desktop);
    if(!q('#context').getClientRects().length)item('Workspace','files',()=>panel('workspace'));
    item('Apps','apps',()=>panel('hub'),'Ctrl K');
    item('Window stack','stack',()=>panel('stack'),q('#count').textContent);
    line();
    item('Settings','sliders',()=>settingsPage('Display'));
    item('Appearance','palette',openAppearance);
    item('Updates','download',()=>launch('updates'));
    item('Activity','history',()=>app('history'));
    item('Security & Privacy','shield',openSecurity);
    line();
    item('Keyboard & Gestures','keyboard',()=>settingsPage('Keyboard & Gestures'));
    item('Feedback','chat',()=>launch('feedback'));
    line();
    item('Lock screen','lock',()=>call('system.power',{action:'lock'}));
    for(const [label,key,mark] of [['Sign out','logout','exitFull'],['Restart','restart','restart'],['Shut down','shutdown','power']]){
      item(label,mark,()=>{
        const cancel=button('Cancel',()=>panel('system'));
        d.replaceChildren(el('h3',label+'?'),caption('Save your work before continuing.'),
          group(cancel,button(label,()=>call('system.power',{action:key}),'primary')));
        cancel.focus();
      });
    }
    menu.onkeydown=e=>{
      const items=[...menu.querySelectorAll('button')],i=items.indexOf(document.activeElement);
      const index={Home:0,End:items.length-1,ArrowUp:(i+items.length-1)%items.length,ArrowDown:(i+1)%items.length}[e.key];
      if(index!==undefined){e.preventDefault();items[index].focus()}
    };
    d.append(menu);menu.firstChild.focus({preventScroll:true});
  }
  function workspaceMenu(d){
    if(project)d.append(list(project.name,'Resume workspace',()=>openProject(project)));
    if(storedApp(state.lastApp))d.append(list('Resume '+label(state.lastApp),'',()=>app(state.lastApp)));
    d.append(list('Projects','Save current layout or reopen a project',()=>panel('projects')),
      list('Appearance','Choose from six finishes',openAppearance),
      list('Clear desktop','Keep windows open',desktop));
  }
  function panel(name,tab='Apps'){
    desk?.collapse();
    if(popup==='chat'&&desk&&name!=='chat')MagChat.background(context());
    if(popup==='voice'&&name!=='voice')MagVoice.finish();
    if(popup==='voice'&&name!=='voice')window.webkit?.messageHandlers?.magnesiumVoiceDismissed?.postMessage('clear');
    MagScroll.dropEffect();
    returnFocus=name==='chat'&&tab==='resume';
    const d=q('#drawer'),opening=popup!==name;popup=name;d.hidden=false;d.dataset.panel=name;
    const locations={'ai-activity':'center-panel',clock:'quick-panel',system:'system-panel',workspace:'workspace-panel',focus:'focus-panel',eclipse:'center-panel',cycle:'center-panel',browser:'center-panel',review:'center-panel',output:'center-panel',permissions:'center-panel',chat:'center-panel',hub:'left-panel',quick:'quick-panel',agents:'center-panel',voice:'center-panel',awareness:'center-panel',tools:'center-panel',stack:'stack-panel',activity:'activity-panel',projects:'left-panel'};
    d.className=locations[name]||'right-panel';d.replaceChildren();d.scrollTop=0;chrome();syncPanel();
    if(opening)window.MagMotion?.panel(d,name);
    const labels={'ai-activity':'AI activity',layouts:'Window layouts',clock:'Clock',protection:'Privacy controls',system:'OS2121',workspace:'Workspace',focus:'Focus',eclipse:'Eclipse',cycle:'Switch windows',browser:'Browser Access',review:'Review context',output:'Review output',permissions:'Temporary AI access',chat:'Desktop chat',hub:'Hub',agents:'Workspaces',quick:'Quick settings',stack:'Window stack',voice:'Voice input',awareness:'Screen awareness',tools:'Agent tools',split:'Split view',projects:'Projects',handoff:'Second opinion',activity:'Notifications'};
    d.setAttribute('aria-label',labels[name]||'Desktop menu');
    const head=el('div',null,'row drawer-title');const dismiss=iconButton('close','Close '+(labels[name]||'menu'),dismissPanel);dismiss.className='icon-button';
    head.append(el('h2',labels[name]||'Menu'),dismiss);d.append(head);
    if(name==='ai-activity')return EclipseActivity.panel(context(),d,openSecurity);
    if(name==='layouts')return layoutOptions(d);
    if(name==='clock')return clockPanel(d,tab);
    if(name==='protection')return protectionPanel(d);
    if(name==='system')return systemMenu(d,head);
    if(name==='workspace')return workspaceMenu(d);
    if(name==='focus'){
      d.append(field('Focus music',sound?'Playing':'Off',button(sound?'Stop':'Play',async()=>{
        await focus();if(popup==='focus')panel('focus');
      })),list('Sound settings','',()=>settingsPage('Sound & network')));
      return;
    }
    if(name==='eclipse')return keyboard.drawer(d);
    if(name==='cycle')return;
    if(name==='browser'){invoke(()=>MagBrowser.render(context(),d))();return}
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
        const mark={feedback:'chat',projects:'files',word:'notes',chat:'globe',settings:'sliders',calculator:'calculator',chromium:'globe',recorder:'mic',library:'files'};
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
              ['Display','resolution refresh input scaling retina vmware clipboard graphics acceleration desktop recovery',()=>{systemSection='Display';return app('settings')}],
              ['Appearance','theme finish snow magnesium',openAppearance],
              ['Sound & network','microphone voice audio wi-fi bluetooth focus music tracks collections download',()=>{systemSection='Sound & network';return app('settings')}],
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
      const safety=field('Security & Privacy','',group(button('Manage',openSecurity),button('Stop all AI',()=>call('security.stop'))));
      MagControls.devices(d,tab,context());
      if(Number.isFinite(machine.volume)){const slider=el('input');slider.type='range';slider.min=0;slider.max=100;slider.value=machine.volume;slider.ariaLabel='Volume';const value=el('output',machine.volume+'%');slider.oninput=()=>value.textContent=slider.value+'%';slider.onchange=invoke(async()=>{await call('system.volume',{value:Number(slider.value)});await status()});
        d.append(field('Volume','',group(slider,value)))}
      if(Number.isFinite(machine.brightness)){const brightness=el('input');brightness.type='range';brightness.min=1;brightness.max=100;brightness.value=machine.brightness;brightness.ariaLabel='Brightness';const percent=el('output',brightness.value+'%');
        brightness.oninput=()=>percent.textContent=brightness.value+'%';
        brightness.onchange=invoke(()=>call('system.brightness',{value:Number(brightness.value)}));d.append(field('Brightness','',group(brightness,percent)))}
      if(desk){
        const controls=[...d.querySelectorAll(':scope > .config-row')];
        for(const [label,mark] of [['Volume','sound'],['Brightness','halo'],['Focus music','moon'],['Eclipse light','halo'],['Desktop motion','apps']]){
          const row=controls.find(r=>r.querySelector('strong').textContent===label);
          if(!row)continue;
          row.prepend(icon(mark));row.classList.add('quick-row');d.append(row);
        }

      }
      d.append(safety);
      const shortcuts=desk?el('div',null,'quick-shortcuts'):d;
      if(desk)d.append(shortcuts);
      if(Number.isFinite(machine.volume))shortcuts.append(list(machine.muted?'Unmute':'Mute','',async()=>{await call('system.mute');await status();if(popup==='quick')panel('quick')}));
      shortcuts.append(list('Settings','',()=>settingsPage('Sound & network')));
      shortcuts.append(list('Display settings','',()=>{systemSection='Display';return app('settings')}),list('Screen awareness',awareness?'On':'Off',()=>panel('awareness')))
    } else if(name==='awareness'){
      const controls=el('section');d.append(controls);awarenessControls(controls);
    } else if(name==='activity'){
      const log=el('div',null,'notification-list');d.append(log);
      invoke(async()=>{
        const events=await call('history.list');if(!log.isConnected)return;
        for(const event of events.slice(0,12)){
          const row=el('article',null,'event');
          row.append(el('strong',event.action));
          if(event.detail)row.append(el('p',event.detail));
          row.append(el('time',MagControls.stamp(event.time,state),'muted'));log.append(row)
        }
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
      d.append(list('Show desktop',desk?'': 'Super + Space',desktop));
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
  function tilePair(leftId,rightId,focusId=rightId){
    if(leftId===rightId)return;
    const allowed=id=>nativeId(id)?windows.some(w=>'native-'+w.id===id):storedApp(id);
    if(!allowed(leftId)||!allowed(rightId))return;
    closePanel(false);appearance=false;restored='';visible=[leftId,rightId];active=focusId;
    open=[...new Set([...open,...visible])];paint(true);
  }
  function workspaceList(d){for(const [id,name] of Object.entries(providers))d.append(list(name,state.workspace===id?'Selected':'',()=>choose(id)))}
  let finishWrites=Promise.resolve();
  function bindFinishes(){
    const list=q('#finishes');
    for(const [id,name] of Object.entries(finishes)){
      const choice=button(name,()=>{
        const write=async()=>{if(state.finish!==id)await setting('finish',id);applyAppearance();markFinishes()};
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
  async function focusLibrary(body){
    const box=el('section');box.setAttribute('aria-label','Focus music');
    const toggle=button('Play',async()=>{
      toggle.disabled=true;
      try{await focus()}finally{toggle.disabled=false}
    });
    const row=field('Focus music','Loading collections…',toggle);
    const tracks=el('div');
    box.append(row,tracks,caption('Music follows the time of day and gets quieter during voice input. Download once to listen offline.'));
    body.append(box);
    let library;
    function refresh(){
      toggle.textContent=MagnesiumFocus.active?'Stop':'Play';
      if(library)row.querySelector('small').textContent=library.tracks.find(t=>t.key===library.selected).title+' · '+MagnesiumFocus.period();
    }
    box.refreshFocus=refresh;
    async function draw(params){
      library=await (['preview','select'].includes(params.op)?MagnesiumFocus.request(params):call('focus.audio',params));
      tracks.replaceChildren();
      refresh();
      if(Number.isInteger(library.volume)){
        const gain=el('input');gain.type='range';gain.min=0;gain.max=100;gain.value=library.volume;gain.ariaLabel='Focus volume';
        const level=field('Focus volume',gain.value+'%',gain);
        gain.oninput=()=>level.querySelector('small').textContent=gain.value+'%';
        gain.onchange=invoke(()=>call('focus.audio',{op:'volume',value:Number(gain.value)}));
        tracks.append(level);
      }
      for(const t of library.tracks){
        const current=t.key===library.selected;
        const label=current?'Selected':t.installed?'Use collection':'Download';
        const choose=button(label,async()=>{
          choose.disabled=true;
          choose.textContent=t.installed?'Selecting…':'Downloading…';
          try{
            await draw({op:t.installed?'select':'download',collection:t.key});
            if(!t.installed)notify(t.title+' is available offline.');
          }finally{choose.disabled=false;choose.textContent=label}
        });
        choose.disabled=current;
        choose.setAttribute('aria-label',label+' · '+t.title);
        const controls=el('div',null,'focus-options');
        const act=(op,caption)=>button(caption,()=>draw({op,collection:t.key}));
        controls.append(choose);
        if(library.favorites){
          const star=act('favorite',library.favorites.includes(t.key)?'★':'☆');
          star.ariaLabel='Favorite '+t.title;star.setAttribute('aria-pressed',String(library.favorites.includes(t.key)));
          controls.append(star);
          if(t.preview||t.installed)controls.append(act('preview','Preview'));
          if(t.installed&&t.size&&!current)controls.append(act('remove','Remove'));
        }
        const detail=t.installed?(t.size?'Downloaded':'Included'):(t.size/1e6).toFixed(1)+' MB';
        tracks.append(field(t.title,detail+' · 4 tracks'+(t.channels===2?' · Stereo · '+Math.floor(t.seconds/60)+'m '+(t.seconds%60)+'s each':''),controls));
      }
    }
    await draw({op:'library'});
  }
  async function playbackSettings(body){
    const box=el('div');body.append(box);
    const render=info=>{
      if(!box.isConnected)return;
      const output=info.name||'No active output reported';
      const technical=[info.rate&&info.rate+' Hz',info.headroom&&info.headroom+' frames of headroom',info.irq&&'IRQ scheduling'].filter(Boolean);
      const line=caption([output,...technical].join(' · '));
      if(info.mode==='custom'||info.available===false){
        box.replaceChildren(caption(info.mode==='custom'?'Using a custom WirePlumber configuration.':'VMware HD Audio is unavailable. Current audio settings are unchanged.'),line);return
      }
      const descriptions={
        recommended:'IRQ audio with Debian buffering. Prefer VP9 over AV1 on YouTube when equivalent streams are available.',
        compatibility:'IRQ audio with Debian buffering. Prefer H.264 on YouTube when equivalent streams are available.',
        standard:'Use Debian audio defaults and automatic Chromium video selection.',
        buffered:'Use the previous 48 kHz buffered output and automatic Chromium video selection.'
      };
      const presets={recommended:'Recommended · VP9',compatibility:'Compatibility · H.264',standard:'System default',buffered:'Buffered'};
      const control=pick(info.available?presets:{buffered:'Buffered',standard:'Debian default'},info.mode,async mode=>{
        control.disabled=true;
        try{render(await call('audio.playback',{mode}))}
        finally{control.disabled=false;control.value=info.mode}
      });
      control.setAttribute('aria-label','VMware playback');
      box.replaceChildren(field('VMware playback',descriptions[info.mode],control),line);
      box.append(caption('Changing audio mode can briefly interrupt playback. After switching, wait five seconds and reload YouTube.'));
      if(info.external)box.append(caption('A separate VMware scheduling rule is present. System default keeps third-party rules.'));
      if(info.name&&!info.matched)box.append(caption('Only VMware HD Audio analog stereo uses this setting. Check the active device under Sound and microphone.'));
    };
    render(await call('audio.playback'));
  }
  function settings(n,preview=false){
    const grid=el('div',null,'appgrid settings-grid'), side=el('nav',null,'appnav'), body=el('div',null,'appbody');n.append(grid);grid.append(side,body);side.append(el('h3','Settings'));
    desk?.settings(side);
    for(const page of ['Display','Appearance','Accounts','Sound & network','Privacy',...(desk?['Keyboard & Gestures','Accessibility']:[]),'Updates','System']){const b=button(page==='Privacy'?'Security & Privacy':page,()=>{systemSection=page;paint()},'');if(!['Accounts','Privacy'].includes(page))b.dataset.computer=page.toLowerCase().replace(/[^a-z]+/g,'-');
      b.setAttribute('aria-current',String(systemSection===page));side.append(b)}
    title(body,systemSection==='Privacy'?'Security & Privacy':systemSection);
    if(preview&&['Privacy','Accounts','Keyboard & Gestures'].includes(systemSection))return;
    if(systemSection==='Keyboard & Gestures')keyboard?.preferences(body);
    if(systemSection==='Accessibility')desk?.accessibility(body);
    if(systemSection==='Updates'&&!preview)MagUpdates.mount(body,context());
    if(systemSection==='Appearance'){
      MagSurface.appearance(body,context(),()=>{applyAppearance();tick()},openAppearance,finishes);
    }
    if(systemSection==='Display')MagDisplay.mount(body,{machine,state,call,notify,status,setting,field,pick,button,el});
    if(systemSection==='Privacy'){
      MagSecurity.mount(body,context());
      if(state.workspace==='chatgpt')body.append(list('Browser Access','Review Chromium permissions, websites and active access',()=>panel('browser')));
      const sharing=el('section');body.append(el('h3','Screen awareness'),sharing);awarenessControls(sharing);
      const permissions=el('section');body.append(el('h3','AI access'),permissions);
      if(state.workspace==='chatgpt')invoke(async()=>{
        const draw=data=>{
          const controls={windows:'Window management',context:'Screen and app context',documents:'Files, Notes and Word',
            settings:'Settings and system controls',browser:'Chromium requests and shared tabs',projects:'Projects, Library and Builder',memory:'Save activity, undo copies and task layouts'};
          permissions.replaceChildren(caption('Applies to the selected ChatGPT account. Sensitive actions still ask. Turning off saved activity clears undo copies and task layouts. Chat history is separate.'));
          EclipseAccess.settings(context(),permissions,data,draw);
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
              const kind=pick({folder_read:'Read text in this folder',new_files:'New files and folders',names:'List filenames',search:'Search filenames including subfolders',show_folder:'Open this folder in Files',export:'Export new Word copies'},'new_files',()=>{});
              kind.setAttribute('aria-label','Folder permission');
              details.append(caption('Choose a folder under Projects, Generated or Downloads. Searches can include subfolder names. Only the read permission can share text directly in the selected folder.'),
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
          EclipseAccess.history(context(),permissions,data,draw);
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
    if(systemSection==='Sound & network'){
      for(const [id,n] of [['network','Wi-Fi & Ethernet'],['audio','Sound & microphone'],['bluetooth','Bluetooth']])
        body.append(list(n,'Quick settings',()=>panel('quick',id)));
      body.append(list('Voice input','',()=>panel('voice')));
      invoke(()=>focusLibrary(body))();
    }
    if(systemSection==='System'&&!preview){
      const protect=el('input');protect.type='checkbox';protect.disabled=true;protect.ariaLabel='Keep working while idle';
      const info=field('Keep working while idle','Only for active AI requests and Focus downloads. The display may lock.',protect);
      body.append(info);
      const update=async params=>{
        const p=await call('power.tasks',params);
        if(!p)return;
        protect.checked=p.enabled;protect.disabled=false;
        info.querySelector('small').textContent=p.low?'Paused for low battery.':p.protecting?'Delaying idle sleep. Screen locking stays on.':'Delays idle sleep for active AI work and downloads, up to 15 minutes. Locks stay on.';
      };
      protect.onchange=invoke(()=>update({enabled:protect.checked}));invoke(()=>update({}))();
    }
    if(systemSection==='System'){body.append(list('System updates','Debian and OS2121 packages',()=>launch('updates')),list('Feedback','Report a problem or suggest an improvement',()=>launch('feedback')),list('Activity','Local history',()=>app('history')),list('Reset appearance and windows','Restore default appearance and window positions',async()=>{if(await call('layout.reset'))location.reload()}),list('Sign out','',()=>call('system.power',{action:'logout'})),list('Restart','',()=>call('system.power',{action:'restart'})),list('Shut down','',()=>call('system.power',{action:'shutdown'})))}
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
  let ringing=0,chimeTimer=0;
  function tick(){
    const now=new Date();
    MagControls.update(now,state,el);
    if(state.alarmAt>0&&now>=state.alarmAt&&state.alarmAt!==ringing){
      ringing=state.alarmAt;
      let count=0;
      const play=()=>{
        if(!ringing||count++>=12){clearInterval(chimeTimer);return}
        call('clock.chime').catch(()=>{clearInterval(chimeTimer);notify('Alarm · Audio unavailable')});
      };
      clearInterval(chimeTimer);
      if(now-ringing<60000){play();chimeTimer=setInterval(play,5000)}
      // Do not replace a pending permission prompt or an unsent draft.
      if(!popup||popup==='clock')panel('clock');
      else notify('Alarm · '+MagControls.time(ringing,state)+' · Select the clock to dismiss');
    }
    q('#clock-control').classList.toggle('ringing',!!ringing);
    q('#clock-control').classList.toggle('alarm-set',!!state.alarmAt);
  }
  async function setAlarm(ms){
    await setting('alarmAt',ms);
    ringing=0;clearInterval(chimeTimer);tick();
    if(popup==='clock')panel('clock');
  }
  function clockPanel(d,tab){
    MagControls.clock(d,tab,context(),ringing,setAlarm);
  }
  function protectionPanel(d){
    const box=el('section',null,'guard-quick');d.append(box);
    const rows=accessRows();
    d.append(list('Temporary permissions',rows.length?rows.length+' active · Review or end':'None active',()=>panel('permissions')),
      list('Security & Privacy','All settings and history',openSecurity));
    box.append(caption('Checking access…'));
    invoke(async()=>{
      const s=await call('security.status');
      if(!box.isConnected)return;
      if(!s?.mode){box.replaceChildren(caption('Security status unavailable'));return}
      const enabled=s.mode==='normal';
      const change=async action=>{
        await call('security.'+action,{revision:s.revision,subject:s.subject});
        await window.magnesiumSecurityChanged?.();
        if(box.isConnected)panel('protection');
      };
      const controls=group(button('Stop all AI',()=>change('stop')));
      if(enabled||s.mode==='paused')controls.prepend(button(enabled?'Pause AI':'Resume AI',()=>change(enabled?'paused':'resume')));
      box.replaceChildren(el('h3',MagSecurity.label(s.level)),
        caption([s.recording?'Microphone active':'Microphone idle',s.running?.length?'AI working':'AI idle'].join(' · ')),controls);
      const recent=(s.events||[]).slice(0,3);
      if(recent.length)box.append(el('h3','Recent activity'));
      for(const [stamp,event,outcome] of recent)box.append(field(event,MagControls.stamp(stamp*1000,state),el('span',outcome)));
    })();
  }
  async function focus(force){const desired=force??!sound;await MagnesiumFocus.set(desired);sound=MagnesiumFocus.active;chrome()}
  const actions={'resume my last task':()=>MagChat.lastTask(context()),'resume last task':()=>MagChat.lastTask(context()),'open files':()=>app('files'),'open notes':()=>app('notes'),'open settings':()=>app('settings'),'open calculator':()=>app('calculator'),'open browser':()=>launch('chromium'),'show desktop':desktop,'start focus':()=>focus(true),'stop focus':()=>focus(false),'show windows':()=>panel('stack'),'open updates':()=>launch('updates'),'open agent':()=>panel('tools'),'open workspace':()=>state.workspace?launch(state.workspace):panel('agents'),'tile notes and files':()=>{if(!open.includes('files'))open.push('files');active='files';split('notes')},'help':()=>panel('voice')};
  actions['open terminal']=()=>launch('terminal');
  actions['open word']=()=>app('word');
  async function run(raw,voiceAccount){
    const command=raw.trim().toLowerCase().replace(/[.!?।]+$/,'').replace(/^(please )?open (the )?/,'open ');if(!command)return;
    if(command==='open chromium'||command==='open browser'){
      if(state.workspace==='chatgpt'&&(await call('agents.status')).chatgpt?.connected)
        return MagChat.submit(context(),raw,false,false,voiceAccount);
      if(command==='open chromium')return run('open browser',voiceAccount);
    }
    if(!Object.hasOwn(actions,command)){await MagChat.submit(context(),raw,false,false,voiceAccount);return}
    await call('security.shortcut',{command});
    closePanel(false);await actions[command]();if(command!=='help')notify('Magnesium shortcut · '+command);
  }
  function listen(){
    if(MagVoice.active())return MagVoice.stop();
    if(popup==='voice')return MagVoice.live(context(),run);
    if(popup && popup!=='chat')closePanel(false);
    return MagVoice.live(context(),run)
  }
  async function init(){
    const s=await call('state.get');state=Object.assign({finish:'magnesium',customApps:[],appData:{}},s);
    if(window.MagEclipse){
      desk=MagEclipse({context,q,icon,syncPanel,clearPanelLayer,commandInput,run,label,nativeId,
        snapshot:()=>({active,visible,open,windows,appearance,sound}),home,focus,applyAppearance,tilePair});
    }
    if(desk&&window.MagKeyboard)keyboard=MagKeyboard({context,q,local,nativeApps,available,section:settingsPage,
      snapshot:()=>({active,open,windows,visible}),openProject,label,run,desktop,minimize,closeApp,nativeId,geometry,arrange});
    if(!state.onboarded)buildSetupWall();
    bindFinishes();markFinishes();applyAppearance();
    // Do not block first paint on NetworkManager, XRandR or VMware Tools.
    MagScroll.configure();
    invoke(status)();
    await loadAwareness();
    if(state.onboarded&&Array.isArray(state.layout)){open=Array.from(new Set(state.layout)).filter(storedApp).slice(0,2);visible=open.slice();active=visible[0]||''}
    layoutKey=JSON.stringify(visible);paint();
    if(desk)window.Mg21.ready();
    document.documentElement.classList.remove('starting');
    requestAnimationFrame(()=>requestAnimationFrame(()=>call('display.shellReady').catch(()=>{})));
    window.addEventListener('magnesium-focus',e=>{
      sound=e.detail;
      q('section[aria-label="Focus music"]')?.refreshFocus?.();
      chrome();
    });
    MagnesiumFocus.duck(false);
    setInterval(()=>q('section[aria-label="Focus music"]')?.refreshFocus?.(),30000);
    invoke(refreshWindows)();invoke(refreshProject)();
    window.addEventListener('magnesium-file-open',invoke(async e=>{
      await MagWork.openSelectedFile(e.detail.location,e.detail.name,context(),e.detail.directory||'');await app('files');
    }));
    window.os2121CanOpenFile=true;
    MagSecurity.bind(context(),openSecurity);
    window.MagBrowser?.bind(context());
    setInterval(()=>{if(!document.hidden)invoke(status)()},12000);
    let resizeTimer;
    window.addEventListener('resize',()=>{
      clearTimeout(resizeTimer);
      if(q('[data-display-settings]'))resizeTimer=setTimeout(invoke(status),600);
    });
    tick();
    let polling=false;
    setInterval(async()=>{if(polling||(!visible.some(nativeId)&&popup!=='stack'))return;polling=true;
      try{await refreshWindows()}finally{polling=false}
    },2500);
  }
  window.magnesiumDisplayChanged=()=>{
    syncPanel();
    if(visible.some(nativeId))requestAnimationFrame(()=>presentNative());
  };
  const applyAgentLayout=async(provider,ids)=>{
    if(!provider||state.workspace!==provider)throw new Error('Choose the requesting AI workspace first.');
    if(ids&&!Array.isArray(ids)&&provider==='chatgpt'){
      if(ids.operation==='quick_panel'&&['network','audio','bluetooth'].includes(ids.value)){
        panel('quick',ids.value);return true;
      }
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
      if(key==='section'){
        systemSection=value;await app('settings');
        return true
      }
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
  window.magnesiumAgentLayout=async(provider,ids)=>{
    const result=await applyAgentLayout(provider,ids);
    if(provider==='chatgpt'&&state.workspace===provider&&ids?.operation==='computer'&&
       ['audit','survey','inspect'].includes(ids.action)&&typeof result==='string')MagChat.inspected(context());
    if(result===false||provider!=='chatgpt'||state.workspace!==provider||ids.operation==='computer')return result;
    const op=ids.operation,apps={calculate:'calculator',show_folder:'files',show_note:'notes',show_word:'word',extension:'store'};
    const name=Array.isArray(ids)?ids[0]:ids.section?'settings':apps[op]||
      (['live','project_open','build'].includes(op)?active:null);
    const pane=op==='quick_panel'?q('#drawer:not([hidden])'):name&&Array.from(q('#panes').children).find(n=>n.dataset.app===name);
    const title=Array.isArray(ids)&&ids.length===2?'Arranging '+label(ids[0])+' and '+label(ids[1]):
      op==='calculate'?'Calculating':op==='live'?'Inspecting the active window':op==='quick_panel'?'Opening quick settings':
      name?'Opening '+label(name):({close:'Closing window',minimize:'Minimizing window',project_save:'Saving workspace',show_desktop:'Showing desktop',clean_status:'Checking saved changes'})[op]||'Updating settings';
    const target=pane&&(op==='calculate'&&pane.querySelector('[data-computer="arithmetic"]')||
      pane.querySelector('.panehead:not([hidden]),h1,h2')||pane);
    EclipseActivity.point(target?.getClientRects().length?target:pane,title+'…');
    return result;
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
  q('#wordmark').onclick=invoke(()=>desk?togglePanel('system'):desktop());
  q('#back-home').onclick=q('#app-title').onclick=invoke(desktop);
  q('#finish-done').onclick=invoke(()=>{appearance=false;applyAppearance();return desktop()});
  q('#ai-time').onclick=()=>togglePanel('permissions');
  q('#chat-toggle').onclick=()=>togglePanel(state.workspace?'chat':'agents');
  function quickSection(tab){
    if(popup==='quick'&&drawer.dataset.device===tab)return dismissPanel();
    panel('quick',tab);
  }
  q('#wifi-control').onclick=()=>quickSection('network');
  q('#clock-control').onclick=()=>togglePanel('clock');
  q('#sound-control').onclick=()=>quickSection('audio');
  q('#hub').onclick=()=>togglePanel('hub');
  q('#focus').onclick=invoke(()=>desk?togglePanel('focus'):focus());q('#agent').onclick=()=>togglePanel('agents');q('#eye').onclick=invoke(()=>grant?stopGrant():popup==='awareness'?closePanel():panel('awareness'));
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
    if(composingCommand||MagVoice.defer(input,()=>q('#commands').requestSubmit(),context())||!text.trim())return;
    if(QuickVoice.active()){notify('Finish Ask Eclipse first.');return}
    if(text.length>16000){notify('Your full draft is here. Save it to Notes or send a shorter selection of up to 16,000 characters.');return}
    if(state.workspace&&MagChat.busy(context())){
      notify('The current reply is still running. Your text is saved in the bar.');return;
    }
    const voice=MagVoice.source(input);
    if(voice&&state.workspace==='chatgpt'){
      const learn=MagVoice.learning(context(),input);
      input.value='';desk?.collapse();
      invoke(async()=>{
        const sent=await MagChat.submit(context(),text,false,false,voice.account);
        if(sent)learn();
        else if(!input.value&&state.workspace==='chatgpt'&&(await call('agents.status')).chatgpt?.account===voice.account)input.value=text;
      })();return;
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
    if(e.ctrlKey&&e.key.toLowerCase()==='k'&&(!desk||!active||popup==='hub')){e.preventDefault();popup==='hub'?closePanel():panel('hub');return}
    if((!desk||keyboard?.legacy())&&e.metaKey&&e.key==='Tab'){e.preventDefault();if(popup==='stack')closePanel();else{panel('stack');}return}
    if(!desk&&e.code==='Space'&&!e.repeat&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!popup&&!e.target.closest('input,button,textarea,select,[contenteditable]')){
      e.preventDefault();invoke(()=>MagVoice.hold(context(),run))();return;
    }
    if(!desk&&e.altKey&&e.key.toLowerCase()==='m'){e.preventDefault();invoke(listen)()}
  });
  document.addEventListener('keyup',e=>{if(!desk&&e.code==='Space'&&MagVoice.release())e.preventDefault()});
  document.addEventListener('pointerdown',e=>{if(popup&&!e.target.closest('#drawer,#topbar,body > footer,#quick-voice'))closePanel(false,'outside')});
  tick();setInterval(tick,1000);init().catch(e=>{document.documentElement.classList.remove('starting');const n=q('#home');n.hidden=false;n.replaceChildren(el('h1','Desktop unavailable'),el('p',e.message),button('Retry',()=>location.reload(),'ghost'))})
})();
