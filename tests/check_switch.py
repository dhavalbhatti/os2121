"""Stress switching with intentionally stalled system calls and storage."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,shutil

page=(Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
bridge="""window.requests=[]; window.release=[]; window.placement=[];
window.state={onboarded:true,workspace:'chatgpt',layout:[],customApps:[],pins:[],motion:true};
window.os2121={call:async(a,x={})=>{
  requests.push([a,x]);
  if(a==='state.get')return state;
  if(a==='system.status')return new Promise(resolve=>window.resumeStatus=()=>resolve({
    virtualization:'vmware',display:{graphicsAcceleration:'hardware',shellRendering:'accelerated'}
  }));
  if(a==='windows.desktop')return new Promise(()=>{});
  if(a==='windows.place')return new Promise(resolve=>placement.push(resolve));
  if(a==='settings.set'){
    if (!x.ackOnly)throw Error('Expected small preference replies');
    if(['layout','lastApp'].includes(x.key))await new Promise(resolve=>release.push(resolve));
    state[x.key]=x.value; return true;
  }
  if(a==='settings.awareness')return true;
  if(a==='screen.status')return {mode:'',remaining:0};
  return [];
}};"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True)
    errors=[]
    p=browser.new_page(viewport=dict(width=1728,height=1084),device_scale_factor=2)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(5000)
    p.add_init_script(bridge)
    p.goto(page)
    p.wait_for_selector('#home h1')
    p.evaluate('resumeStatus()')
    p.wait_for_function("()=>!document.documentElement.classList.contains('light-rendering')")
    p.evaluate("""()=>{
      window.jobs=[];
      for(let i=0;i<50;i++)jobs.push(magnesiumAgentLayout('chatgpt',[i%2?'calculator':'settings']));
    }""")
    p.wait_for_selector('.pane[data-app=calculator]')
    assert p.evaluate("release.length===2 && !requests.some(([m])=>m==='windows.desktop')")
    p.evaluate("release.splice(0).forEach(resolve=>resolve())")
    p.wait_for_function("()=>release.length===2")
    p.evaluate("release.splice(0).forEach(resolve=>resolve());Promise.all(jobs)")
    assert p.evaluate("state.layout[0]==='calculator'&&state.lastApp==='calculator'")
    assert p.evaluate("requests.filter(([a])=>a==='settings.set').length===4")
    p.emulate_media(reduced_motion='reduce')
    p.evaluate("()=>{window.job=magnesiumAgentLayout('chatgpt',['settings'])}")
    p.wait_for_selector('.pane[data-app=settings]')
    assert p.evaluate("document.getAnimations().length===0")
    p.evaluate("release.splice(0).forEach(resolve=>resolve())")
    # Multiple native geometry events while the first placement is outstanding.
    p.evaluate("""()=>{
      const pane=document.querySelector('.pane-content'); pane.dataset.nativeWindow='0x42';
      MagProviders.present(document.querySelector('#panes'));
    }""")
    p.wait_for_function("()=>placement.length===1")
    p.evaluate("""async()=>{
      for(let i=0;i<20;i++){
        document.querySelector('.pane-content').style.width=(500+i)+'px';
        MagProviders.placeCurrent(false);
        await new Promise(requestAnimationFrame);
      }
      placement.shift()(true);
    }""")
    p.wait_for_function("()=>placement.length===1")
    p.evaluate("placement.shift()(true)")
    assert p.evaluate("requests.filter(([a])=>a==='windows.place').length===2")
    assert not errors,errors
    print('Passed delayed first paint, 50 app switches, 4 settings writes, reduced motion and 20 coalesced native resizes.')
    browser.close()
