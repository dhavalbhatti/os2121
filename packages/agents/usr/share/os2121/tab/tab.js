'use strict';
let current=null;
function stop(share=current) {
  if (!share || current!==share) return;
  current=null;
  clearTimeout(share.timer);
  share.port.disconnect();
  chrome.action.setBadgeText({text:''});
  chrome.action.setTitle({title:'Share tab with OS2121 for 10 minutes'});
}
// Executed only in the isolated extension world of the approved top-level document.
function page(operation, href, expected, query='') {
  if (location.href!==expected || !/^https?:$/.test(location.protocol)) return {ok:false};
  if (operation==='down'||operation==='up') {
    const y=scrollY;
    window.scrollBy({top:Math.round(innerHeight*.78)*(operation==='up'?-1:1),behavior:'instant'});
    return {ok:true,content:scrollY===y?'Already at the scroll boundary.':'Scrolled '+operation+'.'};
  }
  if(operation==='fill_search'){
    if(location.protocol!=='https:'||!query.trim()||query.length>160)return {ok:false};
    const fields=[...document.querySelectorAll('input[type="search"]')].filter(el=>{
      const r=el.getBoundingClientRect();
      return !el.disabled&&!el.readOnly&&!el.value&&!el.closest('[hidden],[inert],[aria-hidden=true]')&&
        !el.form?.querySelector('input[type="password"]')&&['','off','on'].includes(el.autocomplete)&&
        (el.maxLength<0||el.maxLength>=query.length)&&r.width>40&&r.height>10&&r.top>=0&&r.bottom<=innerHeight&&
        document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el&&
        el.checkVisibility({opacityProperty:true,visibilityProperty:true});
    });
    if(fields.length!==1)return {ok:false};
    const field=fields[0];
    field.value=query;
    field.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:query}));
    return {ok:field.value===query,content:'Filled the search field. No submit action requested.'};
  }
  const selection=operation==='selection'?getSelection():null;
  const rows=[], links=[], walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  let n=0, length=0;
  while (walker.nextNode() && ++n<=8000 && length<5200) {
    const node=walker.currentNode, el=node.parentElement;
    if (!el || el.isContentEditable || el.closest('script,style,textarea,input,select,option,form,[hidden],[aria-hidden=true],[role=textbox]')) continue;
    if(operation==='headings'&&!el.closest('h1,h2,h3,h4,h5,h6,[role=heading]'))continue;
    if(operation==='selection'&&(!selection?.rangeCount||selection.isCollapsed||!selection.containsNode(node,true)))continue;
    let content=node.textContent;
    if(operation==='selection'){
      const selected=selection.getRangeAt(0);
      content=content.slice(selected.startContainer===node?selected.startOffset:0,selected.endContainer===node?selected.endOffset:undefined);
    }
    const text=content.trim().replace(/\s+/g,' ').slice(0,500);
    if (!text) continue;
    const range=document.createRange();
    range.selectNodeContents(node);
    const r=range.getBoundingClientRect();
    if (!r.height || !r.width || (!['find','headings'].includes(operation)&&(r.bottom<=0 || r.right<=0 || r.left>=innerWidth || r.top>=innerHeight)) ||
        getComputedStyle(el).visibility!=='visible' || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    if(operation==='find'){
      if(query.trim()&&text.toLocaleLowerCase().includes(query.toLocaleLowerCase())){
        el.scrollIntoView({block:'center',behavior:'instant'});
        return {ok:true,content:'Scrolled to matching page text.'};
      }
      continue;
    }
    rows.push(text); length+=text.length;
    if(operation==='selection'||operation==='headings')continue;
    const a=el.closest('a[href]');
    if (a && links.length<14 && !a.hasAttribute('download') && a.origin===location.origin &&
        !a.username && !a.password && !a.search && !a.hash && a.href.length<=240 && !links.includes(a.href)) {
      links.push(a.href);rows.push(a.href);length+=a.href.length;
    }
  }
  if (operation==='follow' && links.includes(href)) {
    location.assign(href);
    return {ok:true,content:'Requested navigation. Share the new page to inspect it.'};
  }
  if(operation==='find')return {ok:true,content:'No match in the scanned text.'};
  if (!['read','headings','selection'].includes(operation)) return {ok:false};
  return {ok:true,origin:location.origin,links,content:location.origin+'\n'+rows.join('\n')};
}
async function handle(share, request) {
  try {
    const tab=await chrome.tabs.get(share.id);
    if (current!==share || !tab.active || tab.url!==share.url || Date.now()>=share.until ||
        (request.operation!=='read' && request.session!==share.session)) throw Error();
    const [reply]=await chrome.scripting.executeScript({target:{tabId:share.id,documentIds:[share.documentId]},
      func:page,args:[request.operation,request.href||'',share.url,request.query||'']});
    if (current===share) share.port.postMessage({...reply.result,session:share.session});
  }catch{
    if(current===share)share.port.postMessage({ok:false});
  }
}
chrome.action.onClicked.addListener(async tab=>{
  if(!tab.incognito && await magAccess.offer(true))return;
  const again=current?.id===tab.id;
  stop();
  if(again)return;
  if(tab.incognito||!/^https?:\/\//.test(tab.url||'')){
    chrome.action.setBadgeText({text:'N/A',tabId:tab.id});return
  }
  try {
    const [document]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>location.href});
    if(document.result!==tab.url || !document.documentId || current)return;
    const port=chrome.runtime.connectNative('com.os2121.tab');
    const share=current={port,id:tab.id,windowId:tab.windowId,url:tab.url,documentId:document.documentId,
                         session:crypto.randomUUID(),until:Date.now()+600000};
    share.timer=setTimeout(()=>stop(share),600000);
    port.onDisconnect.addListener(()=>{void chrome.runtime.lastError;stop(share)});
    port.onMessage.addListener(request=>handle(share,request));
    chrome.action.setBadgeText({text:'ON'});
    chrome.action.setBadgeBackgroundColor({color:'#AB3237'});
    chrome.action.setTitle({title:'Stop sharing this tab with OS2121'});
  }catch{chrome.action.setBadgeText({text:'ERR',tabId:tab.id})}
});
chrome.tabs.onActivated.addListener(t=>{if(current&&t.windowId===current.windowId&&t.tabId!==current.id)stop()});
chrome.tabs.onRemoved.addListener(id=>{if(current?.id===id)stop()});
chrome.tabs.onUpdated.addListener((id,change)=>{if(current?.id===id&&(change.url||change.status==='loading'))stop()});
importScripts('page-actions.js','access.js');
