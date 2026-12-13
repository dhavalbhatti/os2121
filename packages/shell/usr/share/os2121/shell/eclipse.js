'use strict';
// Eclipse owns presentation only. All actions still use the desktop bridge.
window.MagEclipse = ({context,q,icon,syncPanel,clearPanelLayer,commandInput,run,label,nativeId,
                     snapshot,home,focus,applyAppearance,tilePair}) => {
  const {state,el,button,group,list,field,pick,app,panel,panelName,call,invoke,notify,setting,closePanel}=context();
  const root=document.documentElement,orb=q('#chat-toggle'),form=q('#commands'),bar=q('#commandbar');
  const tabs=el('nav',null,'window-tabs'),choice=el('div',null,'workspace-choice'),dock=el('div',null,'type-slot');
  const toggle=name=>panelName()===name?closePanel():panel(name);
  tabs.setAttribute('aria-label','Open windows');
  q('.identity').append(tabs);
  q('#context').setAttribute('role','button');
  q('#context').tabIndex=0;
  q('#context').onclick=()=>toggle('projects');
  q('#context').onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();q('#context').click()}};
  choice.append(q('#agent'),q('#eye'),q('#browser-stop'));
  dock.append(form);
  const voice=q('#mic'),access=q('#ai-time');
  bar.replaceChildren(choice,orb,dock);
  const submit=button('↵',()=>form.requestSubmit(),'command-send');
  submit.setAttribute('aria-label','Submit command');
  const tools=group(button('Context',()=>panel('awareness')),button('Voice',()=>panel('voice')),
    button('Close',()=>{collapse();commandInput.blur()}));
  tools.classList.add('compose-tools');
  form.append(submit,tools);
  form.prepend(voice);
  q('footer .right').prepend(access);
  function size(){
    const units=Math.max(8,Math.min(18,Math.round(Math.min(innerWidth/178,innerHeight/100))));
    root.style.setProperty('--u',units+'px');
  }
  size();window.addEventListener('resize',size);
  root.classList.add('eclipse');
  function preferences(){
    root.classList.toggle('contrast',!!state.contrast);
    root.classList.toggle('large-text',!!state.largeText);
  }
  preferences();
  function expanded(){return form.classList.contains('composing')?form:null}
  function collapse(){
    if(!expanded())return false;
    form.classList.remove('composing');
    if(!panelName())clearPanelLayer(false);
    return true;
  }
  function expand(){
    if(panelName()||expanded())return;
    form.classList.add('composing');syncPanel();
  }
  commandInput.onfocus=expand;
  commandInput.onclick=expand;
  commandInput.addEventListener('input',expand);
  document.addEventListener('pointerdown',e=>{if(!form.contains(e.target))collapse()},true);
  form.addEventListener('focusout',()=>requestAnimationFrame(()=>{if(!form.contains(document.activeElement))collapse()}));

  let pointer=null,timer,held=false,suppress=false;
  orb.title='Open assistant · Hold to speak · Escape cancels';
  orb.addEventListener('pointerdown',e=>{
    if(!e.isPrimary||e.button!==0||pointer!==null)return;
    pointer=e.pointerId;orb.setPointerCapture(pointer);suppress=false;
    timer=setTimeout(()=>{
      if(pointer===null)return;
      suppress=true;
      if(MagChat.busy(context()))return notify('Finish or stop your current reply first.');
      held=true;MagVoice.hold(context(),run);
    },420);
  });
  function end(discard){
    if(pointer===null)return false;
    clearTimeout(timer);pointer=null;
    if(discard)suppress=true;
    if(held)MagVoice.release(discard);
    held=false;return true;
  }
  orb.onpointerup=e=>{if(pointer===e.pointerId)end(false)};
  orb.onpointercancel=orb.onlostpointercapture=e=>{if(pointer===e.pointerId)end(true)};
  orb.oncontextmenu=e=>e.preventDefault();
  orb.addEventListener('click',e=>{
    if(suppress&&e.detail){e.stopImmediatePropagation();e.preventDefault()}
    suppress=false;
  },true);
  window.addEventListener('blur',()=>end(true));
  function cancel(){
    if(end(true))return true;
    if(collapse()){commandInput.blur();return true}
    return false;
  }
  let tabKey='',selection=null,pinned=null;
  function forget(){selection=null;pinned=null}
  function checkPin(){
    if(pinned&&(!pinned.pane.isConnected||state.workspace!==pinned.workspace||!context().canShare()))pinned=null;
    return pinned;
  }
  // Read a selection on the explicit pointer action only, never on every keystroke.
  function captureSelection(){
    const pane=q('#panes .pane[data-active=true] .pane-content');
    const range=window.getSelection(),input=document.activeElement;
    let text='';
    if(pane?.contains(input)&&input.matches('textarea,input[type=text]')){
      text=input.value.slice(input.selectionStart,Math.min(input.selectionEnd,input.selectionStart+6000));
    }else if(pane&&range&&!range.isCollapsed&&pane.contains(range.anchorNode)&&pane.contains(range.focusNode)){
      text=range.toString().slice(0,6000);
    }
    if(!text&&snapshot().active==='files')text=MagWork.selectedRows();
    selection=text?{text,pane,workspace:state.workspace}:null;
  }
  document.addEventListener('pointerdown',e=>{
    if(e.target.closest('#eye,.ask-app,#chat-toggle,#command'))captureSelection();
    else if(!e.target.closest('#drawer,#commands'))selection=null;
  },true);
  function ask(){
    if(!context().canShare()||state.workspace!=='chatgpt')return panel('awareness');
    if(checkPin())return panel('review','Pinned window');
    if(nativeId(snapshot().active))return panel('chat','screen');
    panel('review',selection?'Selection':'Active app');
  }
  function update(){
    const {active,visible,open,windows}=snapshot();
    root.classList.toggle('in-app',visible.length>0);
    q('#wordmark').hidden=false;
    q('#command').placeholder='Type a command';
    const badge=context().grant()?'Sharing':context().canShare()?'Smart':'Private';
    q('#eye').dataset.mode=checkPin()&&!context().grant()?'Pinned':badge;
    q('#count').hidden=q('#count').textContent==='0';
    const task=MagChat.task(context());
    orb.dataset.phase=task.running?'running':task.ready?'ready':'idle';
    const ids=Array.from(new Set([...visible,...open,...windows.map(w=>'native-'+w.id)]));
    const key=JSON.stringify([active,visible,ids.map(id=>[id,label(id)])]);
    if(tabKey!==key){
      tabKey=key;tabs.replaceChildren();
      if(visible.length){
        for(const key of ids.slice(0,3)){
          const item=button(label(key),()=>key===snapshot().active?toggle('stack'):app(key),'window-tab');
          item.title=label(key);item.setAttribute('aria-current',String(key===active));tabs.append(item);
        }
        if(ids.length>3)tabs.append(button('+'+(ids.length-3),()=>toggle('stack'),'window-tab'));
      }
    }
    const acts=q('#window-actions');
    if(visible.length&&!acts.querySelector('.ask-app')){
      const b=button('✧  Ask',()=>panelName()==='review'?closePanel():ask(),'ask-app');
      b.title='Ask about the active app';acts.prepend(b);
    }
    if(!visible.length&&!acts.querySelector('.full-view')&&document.fullscreenEnabled){
      const b=button('⛶',()=>document.fullscreenElement?document.exitFullscreen():root.requestFullscreen(),'full-view');
      b.setAttribute('aria-label','Toggle full screen');acts.prepend(b);
    }
  }
  function changed(){
    update();
    if(!snapshot().visible.length&&state.onboarded)home();
    const tab=q('#drawer[data-panel=stack] .task-status');
    if(tab)taskStatus(tab);
  }
  function taskHome(n){
    const {running,ready}=MagChat.task(context());
    if(!running&&!ready)return false;
    n.append(el('div',context().provider(),'kicker'),el('h1',running?'Working…':'Ready for review.'),
      el('p',running?'You can keep working in other apps.':'Your latest reply is available.','project-source'),
      button(running?'View task':'Review output',()=>panel(running?'chat':'output'),'project-open'),
      button('Projects',()=>panel('projects'),'project-tasks'));
    return true;
  }
  function taskStatus(box){
    const {running,answer,message}=MagChat.task(context());
    box.replaceChildren(el('h3',context().provider()||'Assistant'));
    if(running)box.append(field('Working…','You can close this panel.',group(
      button('View',()=>panel('chat')),button('Stop',()=>call('chat.stop',{provider:state.workspace})))));
    else if(answer)box.append(list('Review output','Latest reply',()=>panel('output')));
    else box.append(el('p',message||'No request in progress.','drawer-note'));
    box.append(button('Open assistant',()=>panel(state.workspace?'chat':'agents')));
  }
  function welcome(host){
    const box=el('div',null,'ai-start');
    box.append(el('div','Eclipse','kicker'),el('h3','What’s next?'),
      group(button('Ask about this app',ask),button('Try voice',()=>panel('voice')),
        button('AI tasks',()=>panel('stack','AI tasks'))));
    host.append(box);
  }
  function sharing(host){
    if(state.workspace!=='chatgpt')return;
    const active=button('Active app',()=>panel('review','Active app'));
    active.disabled=!snapshot().active||nativeId(snapshot().active);
    const selected=button('Selection',()=>panel('review','Selection'));
    selected.disabled=!selection?.pane?.isConnected;
    const pins=group();
    if(checkPin()){
      pins.append(button('Ask about '+label(pinned.id),()=>panel('review','Pinned window')),
        button('Unpin',()=>{pinned=null;panel('awareness')}));
    }else{
      for(const pane of document.querySelectorAll('#panes .pane')){
        const id=pane.dataset.app;
        if(!['notes','files','word','settings','calculator','builder','history','store','library'].includes(id))continue;
        pins.append(button('Pin '+label(id),()=>{
          if(!pane.isConnected)return;
          pinned={id,pane,workspace:state.workspace};panel('awareness');
        }));
      }
    }
    host.append(group(selected,active,button('Window or desktop',()=>panel('chat','screen'))),pins,
      ...(pins.childElementCount?[el('p','Pin one visible Magnesium window for Ask. Each use requires review. Hiding the window clears the pin.','drawer-note')]:[]),
      el('p','Review text or choose a window or display for one message. Turn off awareness for private mode.','drawer-note'));
  }
  async function review(d,mode){
    const id=mode==='Pinned window'?checkPin()?.id:snapshot().active,chosen=selection;selection=null;
    const text=mode==='Selection'?(chosen?.pane?.isConnected&&chosen.workspace===state.workspace?chosen.text:''):
      MagChat.excerpt({activeApp:id});
    if(!text||state.workspace!=='chatgpt'||!context().canShare()){
      d.append(el('p','Select text in a supported app, or choose a window to share.'),button('Choose context',()=>panel('awareness')));return;
    }
    const info=(await call('agents.status')).chatgpt;
    if(!d.isConnected)return;
    if(!info?.connected||!info.account){d.append(button('Connect ChatGPT',()=>MagChat.connect(context())));return}
    const excerpt=el('textarea'),prompt=el('textarea');
    excerpt.rows=6;excerpt.maxLength=6000;excerpt.value=text;excerpt.ariaLabel='Context to share';
    prompt.rows=2;prompt.maxLength=16000;prompt.placeholder='Ask about this text';prompt.ariaLabel=prompt.placeholder;
    d.append(el('h3',mode+' · '+label(id)),el('p','Only the text below will be attached to this message. You can edit or remove it.','drawer-note'),
      excerpt,prompt,group(button('Send to ChatGPT',async()=>{
        if(!prompt.value.trim()||!excerpt.value.trim())throw Error('Enter a question and the text to share.');
        if(!context().canShare()||state.workspace!=='chatgpt')throw Error('Context changed. Review again.');
        await MagChat.submit(context(),prompt.value,false,true,info.account,false,excerpt.value);
      },'primary'),button('Cancel',()=>closePanel())));
    prompt.focus({preventScroll:true});
  }
  function drawer(name,tab,d,head){
    if(name==='review'){
      const box=el('section',null,'context-review');d.append(box);
      invoke(()=>review(box,tab))();return true;
    }
    if(name==='chat'){
      const jump=button('AI tasks',()=>panel('stack','AI tasks'),'task-link');
      head.lastChild.before(jump);
    }
    if(name==='output'){
      const {answer}=MagChat.task(context());MagChat.reviewed(context());
      const result=el('article',null,'turns');result.append(MagReply.render(answer));
      d.append(result,group(button('Save a new note',async()=>{
        await call('notes.save',{title:context().provider()+' · '+new Date().toLocaleDateString(),text:answer});
        notify('Saved a new note.');
      },'primary'),button('Continue chat',()=>panel('chat'))));
      return true;
    }
    if(name==='quick'){
      const {sound}=snapshot();
      d.append(field('Focus music','',button(sound?'Stop':'Play',async()=>{await focus();panel('quick')})),
        field('Motion','',pick({on:'On',off:'Reduced'},state.motion===false?'off':'on',async v=>{
          await setting('motion',v==='on');applyAppearance();
        })));
    }
    if(name==='activity'&&MagChat.task(context()).ready)d.append(list('Reply ready','Review',()=>panel('output')));
    if(name!=='stack')return false;
    const index=el('div',null,'tabs'),current=tab==='Apps'?'Windows':tab;
    for(const title of ['Windows','AI tasks','Completed']){
      const b=button(title,()=>panel('stack',title),'');
      b.setAttribute('aria-selected',String(title===current));index.append(b);
    }
    d.append(index);
    if(current==='Windows'){
      const ids=snapshot().visible;
      if(ids.length===2)d.append(button('Swap sides',()=>tilePair(ids[1],ids[0])));
      return false;
    }
    if(current==='AI tasks'){
      const box=el('section',null,'task-status');d.append(box);taskStatus(box);
    }else{
      const box=el('section',null,'completed-tasks');d.append(box);
      invoke(async()=>{
        await MagChat.taskList(context(),box);
        if(!box.children.length)box.append(el('p','No saved tasks for this account.','empty'));
      })();
    }
    return true;
  }
  function settings(side){
    const find=el('input');find.type='search';find.placeholder='Search settings';find.ariaLabel=find.placeholder;
    find.oninput=()=>{for(const b of side.querySelectorAll('button'))b.hidden=!b.textContent.toLowerCase().includes(find.value.toLowerCase().trim())};
    side.append(find);
  }
  function accessibility(body){
    for(const [key,title] of [['largeText','Larger app text'],['contrast','Stronger dividers'],['motion','Motion']]){
      const select=pick({on:'On',off:key==='motion'?'Reduced':'Off'},(key==='motion'?state.motion!==false:!!state[key])?'on':'off',
        async v=>{await setting(key,v==='on');preferences();applyAppearance()});
      select.ariaLabel=title;body.append(field(title,'',select));
    }
  }
  function stack(d){
    const rows=d.querySelectorAll('.stack-row');
    if(!rows.length)return;
    const grid=el('div',null,'window-grid');
    rows[0].before(grid);grid.append(...rows);
  }
  return {stack,forget,update,changed,taskHome,welcome,sharing,drawer,settings,accessibility,expanded,collapse,cancel};
};
