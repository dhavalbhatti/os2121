'use strict';
// An independent voice turn. Never take a draft or the cursor from the foreground app.
window.QuickVoice=(()=>{
  let current=null;
  const pause=ms=>new Promise(ok=>setTimeout(ok,ms));
  const valid=q=>current===q&&q.ctx.state.workspace==='chatgpt';
  const geometry=()=>window.dispatchEvent(new Event('mag-geometry'));
  function surface(q){
    const {el,button}=q.ctx;
    const bar=el('section');bar.id='quick-voice';
    bar.setAttribute('aria-label','Ask Eclipse');
    const copy=el('div'),status=el('small');
    status.setAttribute('role','status');
    const editor=el('textarea');editor.rows=1;editor.ariaLabel='Ask Eclipse message';
    editor.placeholder='Speak now…';editor.readOnly=true;
    const close=button('×',cancel),hold=button('■',stop),send=button('↑',()=>finish(true),'primary');
    const save=button('Save',()=>MagVoice.save(q.ctx,editor.value));
    for(const [b,name] of [[close,'Cancel Ask Eclipse'],[hold,'Stop and edit'],[send,'Send to ChatGPT'],[save,'Save entire draft to Notes']]){
      b.title=name;b.setAttribute('aria-label',name);
    }
    editor.onkeydown=e=>{
      if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){
        e.preventDefault();e.stopPropagation();if(!e.repeat)finish(true);
      }
    };
    editor.oninput=()=>{Mg21.fit(q);save.hidden=editor.value.length<=16000};
    copy.append(status,editor);bar.append(close,copy,save,hold,send);document.body.append(bar);
    Object.assign(q,{bar,status,editor,hold,send,save});
    q.observer=new ResizeObserver(geometry);q.observer.observe(bar);
    show(q,'opening','Opening microphone…');
  }
  function show(q,phase,label){
    if(!valid(q))return;
    if(q.phase===phase&&q.lastLabel===label&&q.lastId===q.id){
      if(phase==='listening')Mg21.status('Listening',q.seconds);
      return;
    }
    q.lastLabel=label;q.lastId=q.id;
    q.phase=phase;
    q.status.textContent='ChatGPT · '+label;
    q.bar.firstChild.title=q.bar.firstChild.ariaLabel=phase==='sending'?'Dismiss voice bar':'Cancel Ask Eclipse';
    q.status.title=q.status.textContent;
    q.bar.dataset.phase=phase;
    q.hold.hidden=phase!=='listening';
    q.send.hidden=!['edit','listening'].includes(phase);
    q.save.hidden=phase!=='edit'||q.editor.value.length<=16000;
    q.editor.readOnly=phase!=='edit';
    if(phase==='waiting')q.editor.placeholder='Say “Eclipse” to begin';
    else q.editor.placeholder=phase==='listening'?'Speak now…':'';
    Mg21.phase(q);
    if(phase==='edit')q.editor.focus({preventScroll:true});
    window.MagSurface?.voice(phase==='edit'?null:{id:q.id,processing:['sending','finishing','reply'].includes(phase)});
    geometry();
  }
  function cancel(){
    const q=current;if(!q)return;
    current=null;
    if(q.id)q.ctx.call('voice.cancel',{id:q.id}).catch(()=>{});
    clearInterval(q.guard);
    if(q.phase==='reply')q.ctx.call('voice.silence').catch(()=>{});
    q.observer.disconnect();Mg21.clear(q);q.bar.remove();window.MagSurface?.voice(null);
    window.MagnesiumFocus?.duck(false);geometry();
  }
  function edit(q,label){
    q.hands=false;
    show(q,'edit',label);
  }
  async function identity(q){
    if(!valid(q))return false;
    const ok=await q.ctx.call('voice.check',{account:q.account});
    if(!valid(q)||ok!==true){if(current===q)cancel();return false}
    return true;
  }
  async function send(q){
    if(!valid(q)||q.phase==='sending'||q.phase==='reply')return;
    const text=q.editor.value.trim(),c=q.ctx;
    if(!text){cancel();return}
    if(q.hands&&/^(?:eclipse[, ]+)?(?:that['’]?s all|end conversation|stop listening|cancel)[.!?]*$/i.test(text)){
      cancel();c.notify('Hands-free ended.');return;
    }
    if(text.length>16000)return edit(q,'Long draft · save to Notes or shorten');
    if(MagChat.busy(c))return edit(q,'Busy · your draft is ready');
    show(q,'sending','Sending…');
    if(!await identity(q))return;
    const turn={background:true,session:q.session,valid:()=>valid(q)};
    const completed=await MagChat.submit(c,text,false,true,q.account,false,null,true,null,turn);
    if(!valid(q))return;
    if(!completed)return edit(q,'Check delivery before retrying');
    if(q.corrected)q.corrected();
    if(!q.hands){cancel();return}
    if(!await identity(q))return;
    const answer=String(turn.answer||'');
    show(q,'reply','Reply · Esc to end');
    q.editor.value=answer;Mg21.fit(q);q.editor.scrollTop=0;
    if(answer){
      const spoken=await c.call('voice.speak',{account:q.account,text:answer.slice(0,900)}).catch(()=>false);
      if(!valid(q))return;
      if(!spoken){show(q,'reply','Reply in chat · audio unavailable');await pause(2300)}
      await pause(350);
    }
    if(await identity(q))return capture(q,'follow');
  }
  async function capture(q,mode){
    if(!valid(q))return;
    const c=q.ctx;
    q.mode=mode;q.editor.value='';q.intent='';q.corrected=null;
    show(q,'opening','Opening microphone…');
    if(!valid(q))return;
    q.preparing=false;
    const {id}=await c.call('voice.start',{mode,account:q.account,area:q.area,
        language:c.state.voiceLanguage||'auto',engine:c.state.voiceEngine||'auto'});
    if(!valid(q)){await c.call('voice.cancel',{id});return}
    q.id=id;
    if(mode!=='wake')window.MagnesiumFocus?.duck(true);
    if(q.intent)await c.call('voice.stop',{id});
    let prefix='',ack=0,awoke=0;
    while(valid(q)){
      const r=await c.call('voice.status',{id,ack});
      if(!valid(q))return;
      if(r.state==='cancelled'){cancel();return}
      q.seconds=Math.floor(r.seconds||0);
      const waiting=mode==='wake'&&!r.awake;
      if(!waiting){
        for(const [seq,phrase] of r.lines||[]){
          if(seq>ack){prefix=[prefix,phrase].filter(Boolean).join(' ');ack=seq}
        }
        if(r.state!=='error'||prefix||r.text){
          const value=[prefix,r.text].filter(Boolean).join(' ');
          if(q.editor.value!==value){q.editor.value=value;Mg21.fit(q)}
        }
      }
      if(r.state==='error')throw Error(r.message||'Voice input stopped.');
      if(r.state==='done'){
        q.id=null;window.MagnesiumFocus?.duck(false);
        if(waiting||!q.editor.value.trim())return cancel();
        if(q.intent==='send'||(!q.intent&&q.hands&&r.autoSend))return send(q);
        const before=await MagVoice.polish(c,q.account,q.area,q.editor.value);
        if(!valid(q))return;
        if(before!==q.editor.value){
          q.editor.value=before;c.notify('Applied a learned spelling. Review before sending.');
        }
        q.corrected=()=>{
          const after=q.editor.value;
          if(before!==after&&Math.max(before.length,after.length)<=1500)
            c.call('voice.learn',{before,after,account:q.account,area:q.area}).catch(()=>{});
        };
        return edit(q,'Edit before sending');
      }
      if(!q.intent){
        if(waiting){
          if(r.seconds>=300){cancel();c.notify('Hands-free ended after five idle minutes.');return}
          show(q,'waiting','Listening locally · Esc to end');
        }else{
          if(mode==='wake'&&!awoke){awoke=r.seconds;window.MagnesiumFocus?.duck(true)}
          const left=12-Math.floor(r.seconds-awoke);
          if(q.hands&&!q.editor.value&&left<=0){
            await c.call('voice.cancel',{id});
            q.id=null;window.MagnesiumFocus?.duck(false);
            if(valid(q))return capture(q,'wake');
            return;
          }
          const hint=q.hands?(q.editor.value?'Pause to send':'Listening · '+Math.max(0,left)+'s'):'Press again to send';
          show(q,'listening',hint);
          window.MagSurface?.voice({id,level:r.level});
        }
      }
      await pause(125);
    }
  }
  function fail(q,error){
    if(current!==q)return;
    if(q.id)q.ctx.call('voice.cancel',{id:q.id}).catch(()=>{});
    q.id=null;window.MagnesiumFocus?.duck(false);
    if(q.editor.value&&q.phase!=='reply'&&valid(q))edit(q,'Draft kept · check connection');
    else cancel();
    q.ctx.notify(error.message||'Voice unavailable.');
  }
  async function start(ctx,hands=false){
    if(current||MagVoice.active())return ctx.notify('Finish the current dictation first.');
    if(ctx.state.workspace!=='chatgpt')return ctx.notify('Select the ChatGPT workspace to use Ask Eclipse.');
    if(MagChat.busy(ctx))return ctx.notify('Wait for the current reply or choose Stop.');
    if(ctx.panelName()==='voice')ctx.closePanel(false);
    const q=current={ctx,hands,preparing:true,area:ctx.voiceArea()};
    surface(q);
    try{
      const info=(await ctx.call('agents.status')).chatgpt;
      if(!valid(q))return;
      if(!info?.connected||!info.account)throw Error('Connect ChatGPT before using Ask Eclipse.');
      q.account=info.account;
      q.session=await ctx.call('chat.voiceTarget',{provider:'chatgpt',account:q.account});
      if(!q.session)throw Error('Open the current ChatGPT conversation and try again.');
      if(!valid(q))return;
      // A lock during an agent response must also end the hands-free session.
      q.guard=setInterval(async()=>{
        if(!valid(q)||q.checking||q.id)return;
        q.checking=true;
        try{await identity(q)}catch{if(current===q)cancel()}
        finally{q.checking=false}
      },1200);
      await capture(q,hands?'wake':'quick');
    }catch(error){fail(q,error)}
  }
  async function finish(sendNow){
    const q=current;if(!q)return;
    try{
      if(q.phase==='edit'){if(sendNow)await send(q);return}
      // Retire pending setup before capture can clear the Stop intent.
      if(q.preparing||q.phase==='waiting')return cancel();
      if(q.intent||!['listening','opening'].includes(q.phase))return;
      q.intent=sendNow?'send':'edit';
      show(q,'finishing','Finishing…');
      if(q.id)await q.ctx.call('voice.stop',{id:q.id});
    }catch(e){fail(q,e)}
  }
  function toggle(ctx){return current?finish(true):start(ctx)}
  function stop(){return finish(false)}
  document.addEventListener('keydown',e=>{
    if(current&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();cancel()}
  },true);
  return {start,cancel,toggle,stop,active:()=>!!current};
})();
