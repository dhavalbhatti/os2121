'use strict';
// The shell owns state and geometry. Effects never defer an action, a data write,
// a permission decision or focus. No live view or screenshot is kept on exit.
window.MagMotion = (() => {
  const doc=document.documentElement, root=document.querySelector('#panes');
  const pref=matchMedia('(prefers-reduced-motion: reduce)');
  const running=new Map(), parked=new Set();
  let exit=null, panelExit=null;
  const disabled=()=>document.hidden||pref.matches||!doc.classList.contains('mg21')||
    doc.matches('.starting,.reduce-motion,.motion-off,.motion-hidden,.motion-hold')||!root.animate;
  const light=()=>doc.classList.contains('motion-lean');
  const rect=node=>node?.getBoundingClientRect();
  const valid=r=>r&&r.width>1&&r.height>1;
  const differs=(a,b)=>['left','top','width','height'].some(k=>Math.abs(a[k]-b[k])>.75);
  const center=(r,x)=>x?r.left+r.width/2:r.top+r.height/2;
  const identity={transform:'none',opacity:1};
  function displacement(from,to){
    const dx=center(from,true)-center(to,true), dy=center(from,false)-center(to,false);
    return 'translate('+dx+'px,'+dy+'px) scale('+from.width/to.width+','+from.height/to.height+')';
  }
  function stop(node){running.get(node)?.end(true)}
  function cancel(){
    for(const entry of [...running.values()])entry.end(true);
    if(exit){exit.node.remove();exit=null}
    clearPanelExit();
  }
  function safe(fn){
    return (...args)=>{try{return fn(...args)}catch(_){cancel()}}
  }
  function play(node,name,frames,done,origin='50% 50%'){
    stop(node);
    if(disabled()||!node?.isConnected){done?.();return}
    const style=getComputedStyle(doc);
    const ms=parseFloat(style.getPropertyValue('--'+name+'-time'))||200;
    const duration=light()?Math.min(134,ms):ms;
    const curve=(name==='window-close'||name==='panel-exit')?'--motion-exit':name==='window-min'||name==='window-press'?'--motion-travel':'--motion-settle';
    const easing=style.getPropertyValue(curve).trim()||'ease-out';
    const effect=node.animate(frames.map(f=>({...f,transformOrigin:origin})),{duration,easing,fill:'backwards'});
    let timer;
    function end(interrupt){
      if(running.get(node)?.effect!==effect)return;
      running.delete(node);clearTimeout(timer);
      effect.onfinish=effect.oncancel=null;
      if(interrupt)effect.cancel();
      done?.();
    }
    running.set(node,{effect,end});
    effect.onfinish=effect.oncancel=()=>end(false);
    timer=setTimeout(()=>end(true),duration+200);
    window.MagScroll?.observe(duration);
  }
  function stackBox(to){
    const r=rect(document.querySelector('#stack'));
    if(!valid(r))return;
    const w=Math.min(114,to.width*.26),h=w*to.height/to.width;
    return {left:center(r,true)-w/2,top:center(r,false)-h/2,width:w,height:h};
  }
  function clearExit(){if(exit)stop(exit.node)}
  // A non-interactive window silhouette travels to Stack. Masked or private
  // fields, text and application elements are never copied into this layer.
  function depart(id,box,min){
    if(!valid(box))return;
    clearExit();
    const dock=min&&stackBox(box), node=document.createElement('div');
    node.className='mg-window-outline';node.inert=true;node.setAttribute('aria-hidden','true');
    Object.assign(node.style,{left:box.left+'px',top:box.top+'px',width:box.width+'px',height:box.height+'px'});
    document.querySelector('#stage').append(node);
    exit={id,node};
    const transform=dock&&!light()?displacement(dock,box):'translateY(6px) scale(.982)';
    play(node,min?'window-min':'window-close',[
      {opacity:.74,transform:'none'},{opacity:0,transform}
    ],()=>{node.remove();if(exit?.node===node)exit=null});
  }
  function before(visible,action,id,open){
    for(const key of parked)if(!open.includes(key))parked.delete(key);
    if(action==='min'&&open.includes(id)&&!id.startsWith('native-'))parked.add(id);
    const back=new Set(visible.filter(key=>parked.delete(key)));
    if(disabled()||visible.some(key=>key.startsWith('native-'))||root.querySelector('.native-surface')){
      cancel();return;
    }
    // Read the current interpolated positions before cancelling an interrupted move.
    const old=new Map([...root.children].map(n=>[n.dataset.app,rect(n)]));
    const section=root.querySelector('.settings-grid .appnav [aria-current=true]')?.textContent;
    const reverse=exit&&visible.includes(exit.id)?[exit.id,rect(exit.node)]:null;
    clearExit();
    for(const node of [...running.keys()])if(node===root||root.contains(node))stop(node);
    if(action==='min'||action==='close')depart(id,old.get(id),action==='min');
    return {old,section,back,reverse};
  }
  const masks=()=>window.dispatchEvent(new Event('mag-geometry'));
  function after(prior){
    if(!prior||root.hidden||disabled())return;
    const {old,section,back,reverse}=prior, pair=root.children.length===2;
    const moves=[...root.children].map(p=>({p,id:p.dataset.app,box:rect(pair?p:root)}));
    for(const {p,id,box} of moves){
      if(!valid(box))continue;
      const target=pair?p:root, previous=old.get(id);
      const from=reverse?.[0]===id?reverse[1]:back.has(id)?stackBox(box):null;
      const split=pair||old.size===2;
      if(valid(previous)&&!differs(previous,box)){
        if(id==='settings'&&section&&section!==p.querySelector('.appnav [aria-current=true]')?.textContent){
          const body=p.querySelector('.settings-grid .appbody');
          if(body)play(body,'section',[{opacity:.52,transform:'translateX(9px)'},identity]);
        }
        continue;
      }
      const kind=valid(from)?'window-restore':split?'window-split':previous?'window-resize':
        old.size?'window-switch':'window-open';
      let start;
      if(light())start={opacity:.7,transform:'translateY(4px)'};
      else if(valid(from))start={opacity:.52,transform:displacement(from,box)};
      else if(valid(previous))start={opacity:1,transform:displacement(previous,box)};
      else if(pair||old.size){
        const sign=pair&&moves[0].id===id?-1:1;
        start={opacity:.68,transform:'translateX('+(sign*10)+'px) scale(.994)'};
      }else start={opacity:.68,transform:'translateY(6px) scale(.986)'};
      play(target,kind,[start,identity],masks);
    }
  }
  function clearPanelExit(){
    if(!panelExit)return;
    const old=panelExit;
    panelExit=null;stop(old);old.remove();
  }
  // Keep native input bounds and percentage centering fixed throughout entry.
  // A fresh opening always supersedes a pending exit, including rapid reopens.
  function panel(node,name){
    clearPanelExit();stop(node);
    if(disabled()||!name)return;
    const large=name==='chat'||name==='eclipse';
    play(node,large?'eclipse':'panel',[{opacity:light()?.78:.60},{opacity:1}]);
  }
  // Dismiss synchronously. Only animate a blank, inaccessible shape for
  // standard menus. Never retain the drawer, private text or input targets.
  const canDepart=new Set(['chat','eclipse','system','clock','hub','focus','stack',
    'quick','projects','agents','workspace','cycle','activity','layouts','split']);
  function dismiss(node,name,reason){
    clearPanelExit();
    const show=!disabled()&&!light()&&!doc.classList.contains('native-open')&&
      !node.hidden&&canDepart.has(name)&&(reason==='dismiss'||reason==='outside');
    const bounds=show?rect(node):null;
    const shade=show?getComputedStyle(node):null;
    const alpha=shade?Number(shade.opacity):0, radius=shade?.borderRadius;
    stop(node);
    if(!valid(bounds)||!(alpha>0))return;
    const ghost=document.createElement('div');
    ghost.className='mg-panel-exit';ghost.inert=true;
    ghost.setAttribute('aria-hidden','true');
    Object.assign(ghost.style,{left:bounds.left+'px',top:bounds.top+'px',
      width:bounds.width+'px',height:bounds.height+'px',borderRadius:radius});
    document.querySelector('#stage').append(ghost);
    panelExit=ghost;
    play(ghost,'panel-exit',[{opacity:alpha*.58},{opacity:0}],()=>{
      ghost.remove();if(panelExit===ghost)panelExit=null;
    });
  }
  // Begin the press on the real window while the pointer is still down on
  // the independent top bar. If the user drags off the button, it settles back.
  const press=safe(event=>{
    if(event.button||!event.isPrimary||disabled()||light()||running.has(root)||root.hidden||
       root.children.length!==1||doc.classList.contains('native-open'))return;
    if(!event.target.closest('#window-actions [data-window-depart]'))return;
    play(root,'window-press',[identity,{transform:'translateY(2px) scale(.99)',opacity:.91,offset:.44},identity],masks);
  });
  document.addEventListener('pointerdown',press,true);
  function direct(){
    for(const node of [...running.keys()])if(node===root||root.contains(node))stop(node);
  }
  window.addEventListener('resize',cancel);
  window.addEventListener('pagehide',cancel);
  return Object.freeze({before:safe(before),after:safe(after),panel:safe(panel),dismiss:safe(dismiss),direct:safe(direct),cancel});
})();
