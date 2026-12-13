'use strict';
window.MagVoice = (() => {
  let current = null;
  let mode = 'dictation';
  let draft = '';
  let message = '';
  let widgets = null;
  let held = false;

  async function checkModel(w,ctx,install=false) {
    clearTimeout(w.timer);
    if (!w.root.isConnected) return;
    try {
      const info = await ctx.call(install ? 'voice.prepare' : 'voice.model');
      if (!w.root.isConnected) return;
      w.ready = info.state === 'ready';
      const waiting = install || info.state === 'downloading';
      w.retry.hidden = w.ready || waiting;
      w.progress.textContent = w.ready ? 'Whisper ready · Audio stays on this device.' :
        waiting ? 'Downloading local Whisper model · ' + (info.percent || 0) + '%' :
        'Connect to the internet to download the 57 MB speech model.';
      if (!w.ready && waiting) w.timer=setTimeout(()=>checkModel(w,ctx),900);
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
    const w = activeWidgets();
    const mic = document.querySelector('#mic');
    if (mic) {
      mic.setAttribute('aria-pressed', String(!!current));
      mic.title = current ? 'Close and discard voice input' : 'Voice input';
    }
    if (!w) return;
    const status = current?.status;
    w.status.textContent = status || message;
    w.level.value = current?.level || 0;
    w.levelRow.hidden = !current;
    w.seconds.textContent = current ? Math.floor(current.seconds || 0) + 's' : '';
    w.cancel.hidden = !current;
    w.record.textContent = current ? 'Finish' : 'Record';
    w.record.disabled = current ? !current.id || current.ending || current.processing : !w.ready;
    w.language.disabled = !!current;
    w.mode.disabled = !!current;
    w.shortcuts.hidden = mode !== 'shortcut';
    w.refresh.disabled = !!current;
    w.inputs.disabled = !!current || !w.inputs.options.length;
    w.review.hidden = !draft && !w.editor.value;
    w.copy.disabled = !draft.trim() || !!current;
    w.save.disabled = w.copy.disabled;
    w.clear.disabled = w.copy.disabled;
    if (w.handoff) w.handoff.disabled = !draft.trim() || !!current;
  }

  function unduck() {
    window.MagnesiumFocus?.duck(false);
  }

  function finishLocally(session, note) {
    if (session !== current) return;
    current = null;
    held = false;
    unduck();
    message = note;
    showStatus();
  }

  function setDraft(text) {
    draft = text;
    const command = document.querySelector('#command');
    if (command) command.value = text;
    const w = activeWidgets();
    if (w) w.editor.value = text;
    showStatus();
  }

  async function watch(session, ctx, run) {
    while (session === current) {
      const result = await ctx.call('voice.status', {id:session.id});
      if (session !== current) return;
      if (result.state === 'done') {
        const shortcut = session.mode === 'shortcut';
        const spoken = String(result.text || '').trim();
        if (session.account) {
          const info = (await ctx.call('agents.status')).chatgpt;
          if (session !== current) return;
          if (!info?.connected || info.account !== session.account || ctx.state.workspace !== 'chatgpt')
            return finishLocally(session, 'Account changed. Voice input discarded.');
        }
        if (!activeWidgets() || session.discard || !spoken) return finishLocally(session,'Recording discarded.');
        // A language mismatch should be editable before any text is sent.
        const uncertain = (session.language === 'hi' && !/[\u0900-\u097F]/u.test(spoken)) ||
                          (session.language === 'gu' && !/[\u0A80-\u0AFF]/u.test(spoken));
        const direct = session.mode === 'ask' && session.ending && !uncertain;
        finishLocally(session, direct || shortcut ? '' :
          uncertain ? 'Check the transcript. It may not match your language.' : 'Review your transcript.');
        if (direct || shortcut) {
          await run(spoken,session.account);
          if (shortcut) ctx.notify(spoken);
        } else {
          setDraft(draft.trim() ? draft.trim() + ' ' + spoken : spoken);
          if (!activeWidgets()) ctx.notify('Voice draft ready in the command bar.');
        }
        return;
      }
      if (result.state === 'error' || result.state === 'cancelled') {
        const note = result.state === 'error' ? result.message : 'Recording cancelled.';
        finishLocally(session, note);
        if (!activeWidgets()) ctx.notify(note);
        return;
      }
      session.level = result.level;
      session.seconds = result.seconds;
      session.processing = result.state === 'processing';
      if (session.processing) unduck();
      session.status = session.processing ? 'Transcribing on this device…' : session.ending ? 'Finishing…' : 'Listening…';
      showStatus();
      await new Promise(resolve => setTimeout(resolve, 180));
    }
  }

  async function record(ctx, run) {
    if (current) return;
    const session = {id:null, mode, language:ctx.state.voiceLanguage||'auto', status:'Opening microphone…', level:0, seconds:0};
    current = session;
    message = '';
    window.MagnesiumFocus?.duck(true);
    showStatus();
    try {
      if (session.mode==='ask' || session.mode==='review') {
        const info = (await ctx.call('agents.status')).chatgpt;
        if (session !== current) return;
        if (!info?.connected || !info.account) throw Error('Connect ChatGPT in the desktop chat first.');
        session.account = info.account;
      }
      const result = await ctx.call('voice.start', {mode:session.mode,language:session.language});
      session.id = result.id;
      if(session!==current){await ctx.call("voice.cancel",{id:session.id});return}
      if (session.ending) await ctx.call(session.discard ? 'voice.cancel' : 'voice.stop', {id:session.id});
      await watch(session, ctx, run);
    } catch (err) {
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
    session.ending = true;
    session.discard = discard;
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
    if (current || held) return;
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

  function mount(drawer, ctx, run) {
    const {el,button,field,group,invoke} = ctx;
    const root = el('section', null, 'voice-controls');
    root.setAttribute('aria-label','Voice input');
    drawer.append(root);
    const chat=ctx.state.workspace==='chatgpt';
    if (!current) mode=chat ? (ctx.state.voiceReview ? 'review' : 'ask') : 'dictation';
    const progress=el('p','Checking local speech model…','drawer-note');
    progress.setAttribute('role','status');
    const retry=button('Retry download',()=>checkModel(w,ctx,true));
    retry.hidden=true;
    const language=el('select');
    language.ariaLabel='Language';
    for (const [code,label] of [['auto','Automatic'],['en','English'],['hi','हिन्दी'],['gu','ગુજરાતી']]) {
      const opt=el('option',label);
      opt.value=code; language.append(opt);
    }
    language.value=ctx.state.voiceLanguage||'auto';
    language.onchange=invoke(()=>ctx.setting('voiceLanguage',language.value));
    if (chat) root.append(progress,retry,el('p','Record a command. Finish runs a shortcut or sends the text to ChatGPT. Close to discard. At 24 seconds, review the text before sending.','drawer-note'));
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
    editor.maxLength=16000;
    editor.rows=3;
    editor.value=draft;
    editor.oninput = () => {
      draft=editor.value;
      const cmd = document.querySelector('#command');
      if (cmd) cmd.value=draft;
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
      if(ctx.state.workspace==='chatgpt')return MagChat.submit(ctx,draft);
      await run(draft);
    },'primary') : null;
    form.append(editor,group(...[handoff,copy,save,clear].filter(Boolean)));
    const name=drawer.querySelector('.drawer-title h2');
    if (name) name.textContent='Voice input';
    if (chat) root.append(field('Language','Choose one to skip detection',language));
    root.append(field('Mode',chat ? 'Local Whisper' : 'English speech recognition',selector),
      field('Input','',inputs),levelRow,status,group(rec,cancel,sounds,refresh),shortcuts,form);
    const w = {root,ready:!chat,language,progress,retry,mode:selector,inputs,level,seconds,levelRow,status,record:rec,cancel,review:form,editor,copy,handoff,shortcuts,refresh,save,clear};
    widgets=w;
    showStatus();
    populateInputs(w,ctx);
    if (chat) checkModel(w,ctx);
  }

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && current) {
      end(true).catch(err => {message = err.message || String(err); showStatus();});
    }
  });

  function finish(){
    if(current)end(true).catch(error=>{message=error.message;showStatus()});
  }
  function clearSent(text){if(draft.trim()===text.trim())setDraft('')}
  function reset(){
    const old=current;current=null;held=false;
    if(old?.id)window.os2121.call('voice.cancel',{id:old.id}).catch(()=>{});
    unduck();setDraft('');message='';
  }
  return Object.freeze({mount,toggle,hold,release,review,finish,reset,clearSent});
})();
