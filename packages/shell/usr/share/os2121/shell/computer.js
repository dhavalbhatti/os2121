'use strict';
// This renderer issues references to selected controls. No page content, selectors,
// arbitrary coordinates, keystroke sequences or native input enter the broker.
window.MagComputer=(()=>{
  let tickets=new Map(),epoch=0;
  const q=s=>document.querySelector(s);
  const round=n=>Math.round(n*10)/10;
  const unit=()=>Math.max(8,Math.min(18,Math.round(Math.min(innerWidth/178,innerHeight/100))));
  function rect(node){
    const r=node.getBoundingClientRect(),s=getComputedStyle(node);
    return {x:round(r.left),y:round(r.top),w:round(r.width),h:round(r.height),
      font:round(parseFloat(s.fontSize)),weight:s.fontWeight,
      padding:[s.paddingTop,s.paddingRight,s.paddingBottom,s.paddingLeft].map(v=>round(parseFloat(v)))};
  }
  function measure(root){
    const w=innerWidth,h=innerHeight,u=unit(),geometry={},issues=[];
    const eclipse=document.documentElement.classList.contains('eclipse');
    function add(id,node,check=true){
      if(!node||!node.getClientRects().length)return;
      const r=geometry[id]=rect(node);
      if(check&&(r.x< -1||r.y< -1||r.x+r.w>w+1||r.y+r.h>h+1||r.w<1||r.h<1))issues.push(id+' outside viewport');
      if(node.clientWidth&&node.scrollWidth>node.clientWidth+2&&!['auto','scroll'].includes(getComputedStyle(node).overflowX))
        issues.push(id+' horizontal overflow by '+(node.scrollWidth-node.clientWidth)+'px');
    }
    for(const [id,sel] of Object.entries({header:'#topbar',logo:'#wordmark',clock:'#hardware',footer:'body > footer',
      hub:'#hub',stack:'#stack',bar:'#commandbar',orb:'#chat-toggle',prompt:'#commands',menu:'#drawer'}))add(id,q(sel));
    if(root){
      add('pane',root);
      add('nav',root.querySelector('.appnav'),false);
      add('body',root.querySelector('.appbody,.single'),false);
      add('title',root.querySelector('h2'),false);
    }
    function expect(id,prop,value,tolerance=1.5){
      const found=geometry[id]?.[prop];
      if(found!==undefined&&Math.abs(found-value)>tolerance)
        issues.push(id+'.'+prop+' measured '+found+'px, expected '+round(value)+'px');
    }
    const {bar,orb,footer,header,logo,prompt,nav,body,pane,hub,stack}=geometry;
    const gaps={};
    if(nav&&body)gaps.navToBody=round(body.x-nav.x-nav.w);
    if(orb&&prompt)gaps.orbToPrompt=round(prompt.x-orb.x-orb.w);
    if(bar&&footer)gaps.belowBar=round(footer.y+footer.h-bar.y-bar.h);
    if(bar&&hub&&hub.x+hub.w>bar.x+1)issues.push('Hub overlaps command bar');
    if(bar&&stack&&stack.x<bar.x+bar.w-1)issues.push('Stack overlaps command bar');
    if(pane&&footer&&pane.y+pane.h>footer.y+1)issues.push('App extends under footer');
    if(orb&&prompt&&orb.x+orb.w>prompt.x+1)issues.push('Assistant overlaps prompt');
    if(footer&&bar&&(bar.y<footer.y-1||gaps.belowBar< -1))issues.push('Command bar extends outside footer');
    if(!prompt||!orb||!footer||!header)issues.push('Missing required desktop controls');
    if(eclipse){
      const rail=Math.min(9*u,Math.max(55,h*.1));
      expect('header','h',rail);expect('footer','h',rail);
      expect('logo','font',2.5*u);
      expect('orb','w',w<=510?32:6*u);expect('orb','h',w<=510?32:6*u);
      if(w>1000){
        expect('logo','x',4.5*u);
        expect('bar','w',60*u);
        if(orb)expect('orb','x',(w-orb.w)/2);
      }
    }
    return {screen:eclipse?'Eclipse':'Classic',viewport:[w,h],deviceScale:devicePixelRatio,unit:u,geometry,gaps,issues};
  }
  function reset(){epoch++;tickets.clear();window.magnesiumComputerActivity?.(false)}
  const stale='The control, view or task changed. Inspect the active app again.';
  const fail=text=>JSON.stringify({error:text});
  const serialize=node=>JSON.stringify([rect(node),node.scrollTop,node.value,node.selectionStart,node.selectionEnd,
    node.getAttribute('aria-current'),node.disabled,node.readOnly,innerWidth,innerHeight]);
  function reachable(node,scroll){
    if(!node.isConnected||node.disabled||node.readOnly||node.closest('[hidden],[inert],[aria-disabled=true]'))return false;
    const r=node.getBoundingClientRect();
    if(!r.width||!r.height)return false;
    const x=r.x+r.width/2,y=r.y+r.height/2;
    const hit=document.elementFromPoint(x,y);
    if(!hit||!node.contains(hit))return false;
    return scroll||r.top>=0&&r.bottom<=innerHeight&&getComputedStyle(node).visibility==='visible';
  }
  function scan(app,root,owner){
    tickets.clear();
    const controls=[];
    function issue(node,name,actions){
      if(!node||!name||!reachable(node,actions[0]==='scroll')||controls.length>=40)return;
      const target=name+':'+Array.from(crypto.getRandomValues(new Uint8Array(16)),i=>i.toString(16).padStart(2,'0')).join('');
      tickets.set(target,{node,app,owner,actions,stamp:serialize(node),expires:performance.now()+45000});
      const item={target,actions,bounds:rect(node)};
      if(actions[0]==='scroll')Object.assign(item,{offset:round(node.scrollTop),max:node.scrollHeight-node.clientHeight});
      if(node.hasAttribute('aria-current'))item.selected=node.getAttribute('aria-current')==='true';
      controls.push(item);
    }
    if(root){
      for(const b of root.querySelectorAll('button[data-computer]'))issue(b,b.dataset.computer,['click']);
      for(const b of root.querySelectorAll('input[data-computer]'))issue(b,b.dataset.computer,['type','key']);
    }
    const spaces=root?Array.from(root.querySelectorAll('.pane-content,.appnav,.appbody,textarea,.single')):[q('#drawer')];
    for(const [i,node] of spaces.entries())if(node&&node.scrollHeight>node.clientHeight+2&&/auto|scroll/.test(getComputedStyle(node).overflowY))
      issue(node,root?'scroll-area-'+i:'menu-panel',['scroll']);
    return controls;
  }
  function enter(node,action,value){
    if(!(node instanceof HTMLInputElement)||!['arithmetic','library-search','conversation-search','pdf-search'].includes(node.dataset.computer))return false;
    const arithmetic=node.dataset.computer==='arithmetic';
    if(arithmetic&&action==='type'&&!/^[0-9. +*/()-]+$/.test(value))return false;
    if(action==='type'){
      if(node.maxLength>=0&&value.length>node.maxLength)return false;
      node.value=value;node.setSelectionRange(value.length,value.length);
    }else{
      let a=node.selectionStart,b=node.selectionEnd;
      const left=()=>a-(Array.from(node.value.slice(0,a)).pop()?.length||0);
      const right=()=>b+(Array.from(node.value.slice(b))[0]?.length||0);
      const to={Home:0,End:node.value.length,ArrowLeft:a===b?left():a,ArrowRight:a===b?right():b};
      if(Object.hasOwn(to,value)){node.setSelectionRange(to[value],to[value]);return true}
      if(value!=='Backspace'&&value!=='Delete')return false;
      if(a===b){if(value==='Backspace')a=left();else b=right()}
      node.setRangeText('',a,b,'end');
    }
    node.dispatchEvent(new Event('input',{bubbles:true}));
    return true;
  }
  async function perform(c,ids){
    const {action,app,target,value}=ids,owner=JSON.stringify(ids.owner);
    const start=performance.now(),current=epoch;
    const active=()=>app==='desktop'||c.getLayout().activeApp===app;
    const root=()=>app==='desktop'?null:Array.from(document.querySelectorAll('#panes .pane[data-active=true]')).find(p=>p.dataset.app===app);
    if(!c.canShare()||!ids.owner||!active()||app!=='desktop'&&!root())return fail('Open or focus the requested app first and check Screen awareness.');
    if(c.panelName()==='chat')c.closePanel(false);
    if(c.panelName()&&(!['quick','hub','stack'].includes(c.panelName())||app!=='desktop'))return fail('Close the open panel first.');
    window.magnesiumComputerActivity?.(true);
    if(action==='menu'){
      if(value==='dismiss')c.closePanel(false);
      else if(['hub','stack','quick'].includes(value))c.panel(value);
      else return fail('Unsupported menu.');
    }else if(!['audit','inspect'].includes(action)){
      const t=tickets.get(target);
      tickets.clear();
      if(!t||t.owner!==owner||t.app!==app||!t.actions.includes(action)||t.expires<performance.now())return fail(stale);
      const n=t.node;
      if(action==='click'&&app==='files'&&!MagWork.saved('files'))return fail('Save open edits before moving to a folder.');
      if(!(root()||q('#drawer')).contains(n)||!reachable(n,action==='scroll')||serialize(n)!==t.stamp)return fail(stale);
      if(action==='click')n.click();
      else if(action==='scroll'){
        const before=n.scrollTop;
        const next={up:before-n.clientHeight*.8,down:before+n.clientHeight*.8,top:0,bottom:n.scrollHeight}[value];
        if(!Number.isFinite(next))return fail(stale);
        n.scrollTo({top:next,behavior:'instant'});
        if(n.scrollTop===before)return fail('Already at that scroll boundary.');
      }else if(!enter(n,action,value))return fail('This control does not accept that edit.');
    }
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
    if(current!==epoch||!c.canShare()||!active()||app!=='desktop'&&!root())return fail(stale);
    const r=root(),result={app,menu:c.panelName(),controls:scan(app,r,owner),elapsedMs:Math.round(performance.now()-start)};
    if(app==='settings'||app==='files')result.section=c.chatSection();
    if(app==='desktop'){
      const layout=c.getLayout(),builtIn=['files','notes','word','settings','calculator','history','library','store','builder'];
      result.active=builtIn.includes(layout.activeApp)?layout.activeApp:null;
      result.visible=layout.layout.filter(id=>builtIn.includes(id));
    }
    if(action==='audit')Object.assign(result,measure(r));
    else result.viewport=[innerWidth,innerHeight];
    return JSON.stringify(result);
  }
  return {perform,reset,measure};
})();
