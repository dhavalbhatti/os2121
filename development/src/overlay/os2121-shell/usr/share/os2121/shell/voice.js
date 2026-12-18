'use strict';
window.MagVoice = (() => {
  let current = null;
  let mode = 'dictation';
  let draft = '';
  let message = '';
  let widgets = null;
  let held = false;
  let sources=new WeakMap();
  document.addEventListener('input',event=>{
    if(event.target.value==='')sources.delete(event.target);
  },true);
  function source(box) {
    const item=sources.get(box);
    if(!item||!box.value.startsWith(item.prefix)||Date.now()-item.at>1800000)return null;
    return item;
  }
  function learning(ctx,box){
    const item=source(box);
    if(!item)return ()=>{};
    const after=box.value.slice(item.prefix.length).trim();
    return ()=>{
      if(sources.get(box)===item)sources.delete(box);
      if(after&&after!==item.before&&after.length<=1500&&item.before.length<=1500)
        ctx.call('voice.learn',{account:item.account,area:item.area,before:item.before,after}).catch(()=>{});
    };
  }
  async function polish(ctx,account,area,text){
    if(!account||!text||text.length>1500)return text;
    const next=await ctx.call('voice.polish',{account,area,text}).catch(()=>null);
    return typeof next==='string'&&next.trim()?next:text;
  }
  function defer(box,send,ctx){
    if(!current)return false;
    if(current.target!==box){ctx.notify('Use Send in the active voice input.');return true}
    if(!current.ending){
      current.onFinal=send;
      end(false).catch(e=>{if(current?.target===box)current.onFinal=null;ctx.notify(e.message)});
    }
    return true;
  }

  async function checkModel(w,ctx,install=false) {
    clearTimeout(w.timer);
    if (!w.root.isConnected) return;
    try {
      const engine=w.engine.value;
      const info=await ctx.call(install?'voice.prepare':'voice.model',{engine});
      if(!w.root.isConnected||engine!==w.engine.value)return;
      w.ready=info.state==='ready'||info.available;
      const waiting=info.state==='downloading'||(install&&info.state!=='ready');
      w.retry.hidden=info.state==='ready'||waiting;
      w.progress.textContent=info.state==='ready'?info.label+' ready · Audio stays on this device.':
        waiting?'Downloading '+info.label+' · '+(info.percent||0)+'%':
        'Connect to download '+info.label+'.'+(info.available?' A local fallback is ready.':'');
      if(waiting)w.timer=setTimeout(()=>checkModel(w,ctx),850);
    } catch (e) {
      w.retry.hidden=false;
      w.progress.textContent=e.message;
    }
    showStatus();
  }

  function activeWidgets() {
    return widgets?.root.isConnected ? widgets : null;
  }

  function showStatus() {
    if(!window.QuickVoice?.active()){
      window.MagSurface?.voice(current);
      Mg21.status(current?(current.processing?'Finishing':'Dictating'):'',current?.seconds);
    }
    document.querySelectorAll('.discard-voice').forEach(b=>b.hidden=!current||!current.target||!b.parentElement?.parentElement?.contains(current.target));

    const w = activeWidgets();
    const mic = document.querySelector('#mic');
    if (mic) {
      mic.setAttribute('aria-pressed', String(!!current));
      mic.title=current?'Stop dictation':'Dictate in English · Right-click for voice settings';
      mic.setAttribute('aria-label',mic.title);
      const hint=document.querySelector('.compose-hint');
      if(hint)hint.textContent=current?current.status:'Enter to send';
      document.querySelectorAll('.dictate-toggle').forEach(b=>{
        b.textContent=current?(current.ending?'Finishing…':'Stop dictation'):(b.dataset.idle||'Voice');
        b.setAttribute('aria-pressed',String(!!current));
      });
    }
    if (!w) return;
    const status = current?.status;
    w.status.textContent = status || message;
    w.level.value = current?.level || 0;
    w.levelRow.hidden = !current;
    w.seconds.textContent = current ? Math.floor(current.seconds || 0) + 's' : '';
    w.cancel.hidden = !current;
    w.record.textContent = current ? 'Finish' : 'Record';
    w.record.disabled = current ? !current.id || current.ending || current.processing : !w.ready && mode!=='shortcut';
    w.engine.disabled=w.language.disabled=!!current;
    w.editor.readOnly=!!current;
    w.mode.disabled = !!current;
    w.shortcuts.hidden = mode !== 'shortcut';
    w.refresh.disabled = !!current;
    w.inputs.disabled = !!current || !w.inputs.options.length;
    w.review.hidden = !draft && !w.editor.value;
    w.copy.disabled = !draft.trim() || !!current;
    w.save.disabled = w.copy.disabled;
    w.clear.disabled = w.copy.disabled;
    if (w.handoff) w.handoff.disabled = !draft.trim() || !!current;
    if(w.saveIdea)w.saveIdea.disabled=!!current;
  }

  function unduck() {
    window.MagnesiumFocus?.duck(false);
  }

  function finishLocally(session, note) {
    if (session !== current) return;
    if(session.target) {
      session.target.readOnly=false;
      if(session.discard)paint(session,session.before);
    }
    current = null;
    held = false;
    unduck();
    message = note;
    showStatus();
  }

  function setDraft(text) {
    const previous=draft;
    draft = text;
    const command = document.querySelector('#command');
    if(command&&(!command.value||command.value===previous))command.value=text;
    const w = activeWidgets();
    if (w) w.editor.value = text;
    showStatus();
  }

  function join(prefix, text) {
    return !text?prefix:prefix+(!prefix||/\s$/.test(prefix)?'':' ')+text;
  }

  function paint(session, text) {
    if(session.target) {
      const box=session.target;
      if(box.value===text)return;
      box.value=text;
      box.dispatchEvent(new Event('input',{bubbles:true}));
      box.scrollTop=box.scrollHeight;
    }else if(session.mode!=='shortcut'&&draft!==text){
      draft=text;
      const w=activeWidgets();
      if(w){w.editor.value=text;w.editor.scrollTop=w.editor.scrollHeight}
    }
  }

  async function saveLong(ctx,text) {
    if(current)throw Error('Stop dictation before saving.');
    if(!text.trim())throw Error('Dictate or type a message first.');
    // Leave space for JSON escaping at the desktop bridge. No transcript is truncated.
    const parts=[];
    for(let start=0;start<text.length;){
      let end=Math.min(text.length,start+32000);
      if(end<text.length && /[\uD800-\uDBFF]/.test(text[end-1]))end--;
      parts.push(text.slice(start,end));start=end;
    }
    let last;
    for(let i=0;i<parts.length;i++){
      const title=text.trim().split(/\r?\n/,1)[0].slice(0,60)+(parts.length>1?' · '+(i+1)+' of '+parts.length:'');
      last=await ctx.call('notes.save',{title,text:parts[i]});
    }
    await ctx.setting('lastNote',last.id);
    ctx.notify(parts.length===1?'Saved to Notes.':'Saved to Notes in '+parts.length+' numbered parts.');
  }

  function live(ctx,run,target) {
    if(QuickVoice.active())return QuickVoice.stop();
    if(current)return end(false);
    const box=target||document.querySelector('#drawer:not([hidden]) textarea[data-dictation="chat"]')||document.querySelector('#command');
    if(ctx.panelName()==='voice')ctx.closePanel(false);
    if(box.disabled)throw Error('Wait for the account change before dictating.');
    return record(ctx,run,box);
  }

  async function watch(session, ctx, run) {
    while(session===current){
      const result=await ctx.call('voice.status',{id:session.id,ack:session.ack});
      if(session!==current)return;
      if(session.workspace!==ctx.state.workspace){reset();return}
      if(session.target&&!session.target.isConnected&&!session.ending)await end(false);
      if(session!==current)return;
      const shortcut=session.mode==='shortcut';
      if(result.state==='cancelled'){
        session.discard=true;paint(session,session.before);
        return finishLocally(session,'Recording cancelled.');
      }
      if(!shortcut){
        for(const [seq,phrase] of result.lines||[]){
          if(seq<=session.ack)continue;
          session.prefix=join(session.prefix,phrase);
          session.ack=seq;
        }
        if(result.state!=='error'||result.text||session.ack)
          paint(session,join(session.prefix,result.text||''));
      }
      if(result.state==='error'){
        window.MagSurface?.signal('error');
        finishLocally(session,result.message);
        if(!activeWidgets())ctx.notify(result.message);
        return;
      }
      if(result.state==='done'){
        if(session.target){
          const box=session.target;
          let spoken=box.value.slice(session.before.length).trim();
          const send=session.onFinal;
          if(!send&&session.ending&&session.account&&box.isConnected){
            const adjusted=await polish(ctx,session.account,session.area,spoken);
            if(current!==session)return;
            if(adjusted!==spoken){
              spoken=adjusted;
              paint(session,join(session.before,adjusted));ctx.notify('Applied a learned spelling. Review before sending.');
            }
          }
          if(session.account&&spoken){
            sources.set(box,{before:spoken,prefix:session.before,account:session.account,area:session.area,at:Date.now()});
          }
          finishLocally(session,'Draft ready.');
          if(send&&spoken&&!session.discard&&box.isConnected&&session.workspace===ctx.state.workspace){
            if(!session.account&&session.workspace==='chatgpt'){
              ctx.notify('Connect ChatGPT to send. Your draft is ready.');return;
            }
            return send();
          }
          if(session.target.isConnected){
            session.target.focus({preventScroll:true});
            session.target.setSelectionRange(session.target.value.length,session.target.value.length);
          }
          return;
        }
        const spoken=shortcut?String(result.text||'').trim():draft.slice(session.before.length).trim();
        if(session.account){
          const info=(await ctx.call('agents.status')).chatgpt;
          if(session!==current)return;
          if(!info?.connected||info.account!==session.account||ctx.state.workspace!=='chatgpt'){
            paint(session,session.before);
            return finishLocally(session,'Account changed. Voice input discarded.');
          }
        }
        if(!activeWidgets()||session.discard||!spoken)return finishLocally(session,'Recording discarded.');
        const direct=session.mode==='ask'&&session.ending&&spoken.length<=16000;
        if(direct||shortcut){
          if(direct)paint(session,session.before);
          finishLocally(session,'');
          await run(spoken,session.account);
          if(shortcut)ctx.notify(spoken);
        }else{
          voiceOwner=session.account||'';
          finishLocally(session,spoken.length>16000?'Full draft kept. Save it to Notes or send shorter selections.':'Review your transcript.');
          if(!document.querySelector('#command')?.value)setDraft(draft);
        }
        return;
      }
      session.level=result.level;
      session.seconds=result.seconds;
      session.processing=result.state==='processing';
      if(session.processing)unduck();
      session.status=session.processing||session.ending?'Finishing…':result.message||'Listening · '+Math.floor(session.seconds||0)+' s';
      showStatus();
      await new Promise(resolve=>setTimeout(resolve,140));
    }
  }

  async function record(ctx, run, target=null) {
    if (current||QuickVoice.active()) return;
    const session = {id:null, mode:target?'live':mode, language:ctx.state.voiceLanguage||'auto', status:'Opening microphone…', level:0, seconds:0};
    session.target=target;
    session.before=target?target.value:draft;
    if(target&&!session.before)sources.delete(target);
    session.prefix=session.before;
    session.ack=0;
    session.engine=ctx.state.voiceEngine||'auto';
    session.workspace=ctx.state.workspace;
    // Stop or release can arrive while the account lookup is pending.
    session.preparing = true;
    current = session;
    if(target){
      target.readOnly=true;
      target.focus({preventScroll:true});
      target.setSelectionRange(target.value.length,target.value.length);
    }
    message = '';
    window.MagnesiumFocus?.duck(true);
    showStatus();
    try {
      if (session.mode==='ask'||session.mode==='review') {
        const info = (await ctx.call('agents.status')).chatgpt;
        if (session !== current) return;
        if (!info?.connected || !info.account) throw Error('Connect ChatGPT in the desktop chat first.');
        session.account = info.account;
      }
      if(target&&session.workspace==='chatgpt'){
        const info=await ctx.call('agents.status').catch(()=>null);
        if(current!==session)return;
        if(info?.chatgpt?.connected)session.account=info.chatgpt.account;
      }
      session.area=ctx.voiceArea();
      if (current !== session) return;
      session.preparing = false;
      const result = await ctx.call('voice.start', {mode:session.mode,language:session.language,engine:session.engine,account:session.account,area:session.area});
      session.id = result.id;
      if(session!==current){await ctx.call("voice.cancel",{id:session.id});return}
      if (session.ending) await ctx.call(session.discard ? 'voice.cancel' : 'voice.stop', {id:session.id});
      await watch(session, ctx, run);
    } catch (err) {
      if (session !== current && !session.id) return;
      if (session.id) {
        try { await ctx.call('voice.cancel', {id:session.id}); } catch (_) { /* guest bridge closed */ }
      }
      const note = err.message || String(err);
      finishLocally(session, note);
      if (!activeWidgets()) ctx.notify(note);
    }
  }

  async function end(discard) {
    const session = current;
    if (!session || (!discard && (session.ending || session.processing))) return;
    // Retire the pending lookup before it can request capture. Once sent, wait for the ID.
    if (!discard && session.preparing) return finishLocally(session,'Dictation stopped.');
    session.ending = true;
    session.discard = discard;
    if(discard&&!session.target&&session.mode!=='shortcut')paint(session,session.before);
    session.status = discard ? 'Cancelling…' : 'Finishing…';
    showStatus();
    if (discard) finishLocally(session,'Recording cancelled.');
    if (session.id) await window.os2121.call(discard ? 'voice.cancel' : 'voice.stop', {id:session.id});
  }

  function toggle(ctx, run) {
    if (current) return end(false);
    ctx.panel('voice');
    return record(ctx,run);
  }

  function hold(ctx, run) {
    if (current || held || QuickVoice.active()) return;
    held = true;
    return toggle(ctx,run);
  }

  function release(discard=false) {
    if (!held) return false;
    held = false;
    end(discard).catch(err => {
      message = err.message || String(err);
      showStatus();
    });
    return true;
  }

  function review(text, ctx) {
    if (!text.trim()) return;
    setDraft(text);
    message = 'Review your prompt.';
    ctx.panel('voice');
  }

  async function populateInputs(w, ctx) {
    try {
      const {sources, default: selected} = await ctx.call('voice.inputs');
      if (!w.root.isConnected) return;
      w.inputs.replaceChildren();
      for (const source of sources) {
        const opt = ctx.el('option', source.label + (source.muted ? ' · Muted' : ''));
        opt.value = source.id;
        w.inputs.append(opt);
      }
      w.inputs.value = selected;
      if (!w.inputs.value && sources.length) {
        const opt = ctx.el('option', 'Select a microphone');
        opt.value = '';
        opt.disabled = true;
        w.inputs.prepend(opt);
        w.inputs.value = '';
      }
      if (!sources.length && !current) message = 'No guest microphone found. Check the VMware sound input and macOS microphone permission.';
      showStatus();
    } catch (err) {
      if (w.root.isConnected && !current) {
        message = err.message || String(err);
        showStatus();
      }
    }
  }

  let ideaMode=false,voiceOwner='';
  async function idea(ctx){
    if(current||QuickVoice.active())throw Error('Finish the current recording first.');
    if(ctx.state.workspace!=='chatgpt')throw Error('Choose the ChatGPT workspace to capture an idea.');
    if(draft.trim())throw Error('Save or clear your voice draft before recording another idea.');
    ideaMode=true;
    try{ctx.panel('voice')}finally{ideaMode=false}
    if(activeWidgets()&&mode==='review')await record(ctx,()=>{});
  }
  function mount(drawer, ctx, run) {
    const {el,button,field,group,invoke} = ctx;
    const root = el('section', null, 'voice-controls');
    root.setAttribute('aria-label','Voice input');
    drawer.append(root);
    const chat=ctx.state.workspace==='chatgpt';
    if (!current) mode=ideaMode?'review':chat ? (ctx.state.voiceReview ? 'review' : 'ask') : 'dictation';
    const progress=el('p','Checking local speech model…','drawer-note');
    progress.setAttribute('role','status');
    const retry=button('Retry download',()=>checkModel(w,ctx,true));
    retry.hidden=true;
    const language=el('select');
    const engine=el('select');
    engine.ariaLabel='Speech engine';
    for(const [key,label] of [['auto','Automatic'],['tiny','Moonshine Tiny · Fast'],['small','Moonshine Small · Balanced'],
        ['medium','Moonshine Medium · Accuracy'],['whisper','Whisper Base English · Compatibility']]){
      const option=el('option',label);option.value=key;engine.append(option);
    }
    engine.value=ctx.state.voiceEngine||'auto';
    engine.onchange=invoke(async()=>{
      await ctx.setting('voiceEngine',engine.value);
      w.ready=false;showStatus();await checkModel(w,ctx,true);
    });
    language.ariaLabel='English preference';
    for (const [code,label] of [['auto','English · Automatic'],['en-US','English · US'],['en-GB','English · UK'],['en-IN','English · India']]) {
      const opt=el('option',label);
      opt.value=code; language.append(opt);
    }
    language.value=['en-GB','en-US','en-IN'].includes(ctx.state.voiceLanguage)?ctx.state.voiceLanguage:'auto';
    language.onchange=invoke(()=>ctx.setting('voiceLanguage',language.value));
    const shortcut=document.documentElement.dataset.profile==='mac'?'⌘ + Option':'Windows + Left Alt';
    root.append(progress,retry,el('p',ideaMode?'Finish to review your idea. Save it locally when ready.':
      'Stop keeps your text. Send includes your last words.'+(chat&&document.documentElement.dataset.profile!=='legacy'?' '+shortcut+' starts Ask Eclipse. Press again to send.':'')+' Hold Eclipse or use Record for the selected mode.','drawer-note'));
    const modes=chat ? [['ask','Ask on Finish'],['review','Review first']] :
      [['dictation','Dictate a prompt'],['shortcut','Desktop shortcut']];
    const selector = el('select');
    selector.ariaLabel = 'Speech mode';
    for (const [key,label] of modes) {
      const opt = el('option', label);
      opt.value = key;
      selector.append(opt);
    }
    selector.value = mode;
    selector.onchange = invoke(async () => {
      mode=selector.value; message=''; showStatus();
      if (chat) await ctx.setting('voiceReview',mode==='review');
    });
    const inputs = el('select');
    inputs.ariaLabel = 'Microphone input';
    inputs.onchange = invoke(async () => {
      await ctx.call('voice.select', {id:inputs.value});
      message = 'Microphone selected.';
      showStatus();
    });
    const level = el('meter');
    level.min=0; level.max=100; level.value=0;
    level.setAttribute('aria-label','Microphone signal level');
    const seconds = el('output');
    const levelRow = el('div', null, 'voice-level');
    levelRow.append(level,seconds);
    const status = el('p', '', 'drawer-note');
    status.setAttribute('role','status');
    const rec = button('Record', () => current ? end(false) : record(ctx,run), 'primary voice-record');
    const cancel = button('Cancel', () => end(true));
    const sounds = button('Sound devices', () => ctx.launch('audio'));
    const refresh = button('Refresh inputs', () => populateInputs(w,ctx));
    const shortcuts = el('details');
    shortcuts.append(el('summary', 'Available desktop shortcuts'));
    const phrases = ['Open files','Open Word','Open notes','Open terminal','Open settings','Open calculator','Open browser',
      'Open updates','Open agent','Open workspace','Show desktop','Show windows',
      'Start focus','Stop focus','Tile notes and files','Help'];
    const phrasesList = el('ul');
    for (const phrase of phrases) phrasesList.append(el('li',phrase));
    shortcuts.append(phrasesList);
    const form = el('div', null, 'voice-review');
    const editor = el('textarea');
    editor.ariaLabel = 'Review prompt';

    editor.rows=3;
    editor.value=draft;
    editor.oninput = () => {
      const previous=draft;
      draft=editor.value;
      const cmd = document.querySelector('#command');
      if(cmd&&(!cmd.value||cmd.value===previous))cmd.value=draft;
      showStatus();
    };
    const copy = button('Copy prompt', async () => {
      await ctx.call('voice.copy', {text:draft});
      message='Prompt copied.';
      showStatus();
    });
    const save = button('Save to Notes', async () => {
      const text=draft.trim();
      if (!text) return;
      if(text.length>32000)return saveLong(ctx,text);
      const title=text.split(/\r?\n/)[0].slice(0,72);
      const note=await ctx.call('notes.save',{title,text});
      await ctx.setting('lastNote',note.id);
      message='Saved to Notes.';
      showStatus();
    });
    const clear = button('Clear draft', () => {
      setDraft('');
      message='';
      showStatus();
    });
    const provider = ctx.provider();
    const handoff = provider ? button('Ask '+provider, async () => {
      if(draft.length>16000)throw Error('Full draft kept. Save it to Notes or send shorter selections.');
      if(ctx.state.workspace==='chatgpt')return MagChat.submit(ctx,draft);
      await run(draft);
    },'primary') : null;
    const saveIdea=chat?button('Save idea',async()=>{
      if(current||!draft.trim())return;
      const original=draft;
      await EclipseBoard.capture(ctx,original,voiceOwner);
      if(original===draft)setDraft('');
      message='Saved to Brainstorm. Nothing was sent.';showStatus();
    },ideaMode?'primary':'ghost'):null;
    form.append(editor,group(...[saveIdea,handoff,copy,save,clear].filter(Boolean)));
    const name=drawer.querySelector('.drawer-title h2');
    if (name) name.textContent=ideaMode?'Capture an idea':'Voice input';
    if(chat&&!ideaMode){
      const start=button('Start hands-free',()=>QuickVoice.start(ctx,true));
      const forget=button('Forget learned words',async()=>{
        const info=(await ctx.call('agents.status')).chatgpt;
        if(!info?.connected)throw Error('Connect ChatGPT first.');
        if(await ctx.call('voice.forget',{account:info.account})===true)ctx.notify('Learned spellings removed.');
      });
      root.append(group(start,forget),el('p','Hands-free listens locally for “Eclipse”. After a pause, it sends your request to the current ChatGPT chat and reads short replies aloud when available. Speak again within 12 seconds. Esc ends listening.','drawer-note'));
    }
    root.append(field('Speech engine','Local processing',engine),
      field('English','Moonshine vocabulary',language),field('Record mode',chat?'Applies to Record and hold':'English',selector),
      field('Input','',inputs),levelRow,status,group(rec,cancel,sounds,refresh),shortcuts,form);
    const w = {root,ready:false,engine,language,progress,retry,mode:selector,inputs,level,seconds,levelRow,status,record:rec,cancel,review:form,editor,copy,handoff,saveIdea,shortcuts,refresh,save,clear};
    widgets=w;
    showStatus();
    populateInputs(w,ctx);
    checkModel(w,ctx);
  }

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && current) {
      end(true).catch(err => {message = err.message || String(err); showStatus();});
    }
  });

  function finish(){
    if(current&&!current.target)end(true).catch(error=>{message=error.message;showStatus()});
  }
  function clearSent(text){if(draft.trim()===text.trim())setDraft('')}
  function reset(){
    sources=new WeakMap();window.QuickVoice?.cancel();
    const old=current;current=null;held=false;Mg21.status('');
    if(old?.target){old.target.readOnly=false;old.target.value='';old.target.dispatchEvent(new Event('input',{bubbles:true}))}
    if(old?.id)window.os2121.call('voice.cancel',{id:old.id}).catch(()=>{});
    voiceOwner='';unduck();setDraft('');message='';document.querySelector('#command').value='';
  }
  return Object.freeze({polish,defer,learning,source,cancel:()=>end(true),mount,idea,toggle,hold,release,review,finish,reset,clearSent,live,save:saveLong,active:()=>!!current||QuickVoice.active(),stop:()=>QuickVoice.active()?QuickVoice.stop():end(false)});
})();
