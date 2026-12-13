'use strict';
// Injected in the isolated top frame only. References never enter page markup.
async function magnesiumPage(cmd,phase,url,seal) {
  const fail=error=>({ok:false,error}), ok=content=>({ok:true,content});
  const changed=()=>fail('This page or control changed. Read it again before acting.');
  const op=cmd.operation;
  if(location.href!==url||!document.body)return changed();
  const state=globalThis.__magnesium55??={nodes:new Map(),approvals:new Map()};
  const clean=s=>String(s||'').replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g,' ').replace(/\s+/g,' ').trim();
  function visible(e){
    return e?.isConnected&&!e.closest('[inert],[hidden],[aria-hidden=true],[aria-disabled=true],dialog:not([open])')&&
      !e.matches(':disabled')&&e.getClientRects().length&&e.checkVisibility({opacityProperty:true,visibilityProperty:true});
  }
  const secret=/(passw|passwd|one[-_ ]?time|otp|security.?code|verif(y|ication)|pin\b|authenticat|credit|debit|card.?num|cc-|cvc|cvv|payment|bank|account.?number|secret|recovery|token|api.?key|social.?security|ssn\b|पासवर्ड|ઓટીપી)/i;
  const label=e=>clean(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||e.placeholder||e.title||e.querySelector('img')?.alt||e.name).slice(0,160);
  const sensitive=e=>e.matches('input[type=password],input[type=file],[autocomplete^="cc-"],[autocomplete="one-time-code"]')||
    secret.test([e.id,e.name,e.autocomplete,e.placeholder,label(e)].join(' '));
  const privateFields='input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]';
  if([...document.querySelectorAll('input:not([type=hidden]),textarea')].slice(0,250).some(e=>visible(e)&&sensitive(e)))
    return fail('This page has a protected field. Complete this step manually.');
  if(document.querySelector(privateFields)&&[...document.querySelectorAll(privateFields)].some(visible))
    return fail('Complete sign-in or payment yourself. This page contains protected fields.');
  function ordinary(e){
    if(sensitive(e))return false;
    const form=e.form||e.closest('form');
    if(!form)return true;
    if(form.elements.length>60)return false;
    return !Array.from(form.elements).some(x=>x.type!=='hidden'&&sensitive(x));
  }
  function describe(e){
    if(!visible(e)||!label(e))return null;
    if(e.matches('a[href]')){
      if(e.hasAttribute('download')||e.protocol!=='https:'||e.username||e.password||e.href.length>2048||/[?&#/](access_token|token|password|session|auth|otp|code|signature|secret)=/i.test(e.href))return null;
      return {kind:'link',label:label(e),href:e.href};
    }
    if(!ordinary(e)||e.closest('[contenteditable=true],[role=textbox]'))return null;
    if(e.matches('input:not([type]),input[type=text],input[type=search],textarea')&&!e.readOnly&&!e.value&&
        !e.hasAttribute('pattern')&&['','on','off','name','given-name','family-name','organization'].includes(e.autocomplete))
      return {kind:'field',label:label(e)};
    if(e.matches('button,input[type=submit],input[type=button],[role=button]')&&!e.matches('input[type=reset],button[type=reset]'))
      return {kind:'button',label:label(e)};
    return null;
  }
  function controls(){
    state.nodes.clear();state.approvals.clear();
    const rows=[],seen=new Set();
    let examined=0,size=0;
    const selector='a[href],button,input,textarea,[role=button]';
    const candidates=[...document.querySelectorAll(selector)].slice(0,650);
    // Prioritize labelled search results over navigation and thumbnail duplicates.
    const important=e=>e.matches('a#video-title,a#video-title-link,a:has(h3),a:has(h2),h3 a,h2 a')?0:1;
    candidates.sort((a,b)=>important(a)-important(b));
    for(const e of candidates){
      if(++examined>450||size>=6400||rows.length>=60)break;
      const desc=describe(e);
      if(!desc||desc.href&&seen.has(desc.href))continue;
      if(desc.href)seen.add(desc.href);
      const id=crypto.randomUUID().replaceAll('-','');
      state.nodes.set(id,{e,desc});
      const row=desc.kind+' '+id+' '+desc.label+(desc.href?' · '+e.hostname:'');
      rows.push(row);size+=row.length;
    }
    return rows.join('\n');
  }
  if(['follow','click','fill'].includes(op)){
    const ref=state.nodes.get(cmd.target);
    if(!ref)return changed();
    const {e,desc}=ref,kind={follow:'link',fill:'field',click:'button'}[op];
    if(desc.kind!==kind||JSON.stringify(describe(e))!==JSON.stringify(desc))return changed();
    if(op==='follow')return {ok:true,destination:desc.href,detail:'Follow link · '+desc.label};
    if(op==='click'&&document.querySelector('[contenteditable=true],[role=textbox]:not(input,textarea)'))
      return fail('Review and send rich text manually.');
    const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
    if(!e.contains(document.elementFromPoint(x,y)))return fail('Scroll this control into view or dismiss the overlay first.');
    const form=e.form||e.closest('form');
    let review='';
    if(form){
      const action=new URL(e.getAttribute('formaction')||form.action,location.href);
      if(action.origin!==location.origin||action.username||action.password)return fail('Complete this external form manually.');
      const fields=Array.from(form.elements).filter(f=>f.type!=='hidden'&&!f.disabled&&f!==e&&f.value&&
        (!['checkbox','radio'].includes(f.type)||f.checked));
      review='\nForm destination · '+action.origin+action.pathname+'\n'+fields.map(f=>label(f)+' · '+clean(f.value)).join('\n');
      if(review.length>850)return fail('Review and submit this large form yourself.');
    }
    if(op==='click'&&!form&&Array.from(document.querySelectorAll('textarea,input:not([type=hidden])')).some(f=>visible(f)&&f.value&&!['submit','button','reset','checkbox','radio'].includes(f.type)))
      return fail('Review this page and submit manually.');
    const detail=(op==='fill'?'Fill ':'Click ')+desc.label+(op==='click'?review+'\nThis may submit a form or change your account.':'');
    // Bind a one-use approval to the exact form data, including hidden fields locally.
    const snapshot=JSON.stringify([desc,review,e.formAction,form?.action,form?.method,
      form&&Array.from(form.elements,f=>[f.type,f.name,f.value,f.checked,f.disabled])]);
    if(phase==='preview'){
      state.approvals.clear();state.approvals.set(seal,snapshot);
      return {ok:true,detail};
    }
    if(state.approvals.get(seal)!==snapshot)return changed();
    state.approvals.delete(seal);state.nodes.delete(cmd.target);
    if(op==='click'){
      e.click();return ok('Clicked the reviewed button. Check the outcome separately.');
    }
    if(e.maxLength>=0&&cmd.value.length>e.maxLength)return fail('The text exceeds the field limit.');
    e.value=cmd.value;
    e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:cmd.value}));
    return e.value===cmd.value?ok('Filled the empty field. No submission requested.'):fail('The page rejected this text.');
  }
  if(phase==='preview')return {ok:true};
  if(op==='read')return ok(controls());
  if(op==='play'||op==='pause'){
    const media=[...document.querySelectorAll('video,audio')].filter(visible).sort((a,b)=>b.clientWidth-a.clientWidth)[0];
    if(!media)return fail('No visible player found. Open the video or audio first.');
    try{
      if(op==='pause')media.pause();
      else await Promise.race([media.play(),new Promise((_,reject)=>setTimeout(reject,4500))]);
      return media.paused===(op==='pause')?ok(op==='pause'?'Paused.':'Playback started.'):fail('Check the player.');
    }catch{return fail('Playback needs a manual click or the media is unavailable.')}
  }
  return ok('');
}
