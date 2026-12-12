"""Exercise Magnesium wheel bursts, large folders and audio UI using a mock native bridge."""
import os
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
BRIDGE = """window.mode='buffered';
const state = {onboarded:true, workspace:'chatgpt', layout:['files'], customApps:[], pins:[]};
window.os2121={call:async(action, params={})=>{
  switch(action){
    case 'state.get':return state;
    case 'settings.set':state[params.key]=params.value;return state;
    case 'settings.awareness':return true;
    case 'system.status':return {virtualization:'vmware', online:true, display:{graphicsAcceleration:'hardware'}};
    case 'audio.playback':mode=params.mode||mode;return {mode,matched:true,name:'Virtual sound',rate:'48000',headroom:'3072'};
    case 'files.list':return Array.from({length:1250},(_,i)=>({name:'Document '+i,size:123}));
    case 'windows.list':case 'projects.list':return [];
    default:return true;
  }
}};
"""
BURST = """async element=>{
  let writes=0;
  const native=Object.getOwnPropertyDescriptor(Element.prototype,'scrollTop');
  Object.defineProperty(element,'scrollTop',{configurable:true,get(){return native.get.call(this)},
    set(v){writes++;native.set.call(this,v)}});
  const frame=()=>new Promise(requestAnimationFrame);
  const fire=(deltaY,options={})=>element.dispatchEvent(new WheelEvent('wheel',
    {deltaY,cancelable:true,bubbles:true,...options}));
  element.scrollTop=0;writes=0;
  for(let i=0;i<2000;i++)fire(4);
  await frame();
  const count=writes, start=element.scrollTop;
  for(let i=0;i<200;i++)fire(4);
  fire(-31);
  await frame();
  const end=element.scrollTop;
  const passthrough=[{ctrlKey:true},{shiftKey:true},{deltaX:100},{cancelable:false}].every(x=>fire(10,x));
  await frame();await frame();
  const stopped=element.scrollTop===end&&writes===2;
  delete element.scrollTop;
  return [count,start>31,start<=element.clientHeight,start-end===31,passthrough,stopped];
}"""

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'), headless=True)
    for width, height, scale in [(800, 600, 1), (1440, 900, 2)]:
        page = browser.new_page(viewport=dict(width=width, height=height), device_scale_factor=scale)
        page.set_default_timeout(5500)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.add_init_script(BRIDGE)
        page.goto(PAGE)
        pane = page.locator('.pane-content')
        page.locator('.appbody .listbtn').first.wait_for()
        assert page.locator('.appbody .listbtn').count() == 100
        assert page.locator('.material-field').is_hidden()
        assert pane.evaluate(BURST) == [1, True, True, True, True, True]
        page.mouse.move(width//2, height//2)
        previous = pane.evaluate('p=>p.scrollTop')
        page.mouse.wheel(0, 120)
        page.wait_for_function("y=>document.querySelector('.pane-content').scrollTop>y", arg=previous)
        for count in range(100, 1250, 100):
            pane.evaluate('p=>p.scrollTop=p.scrollHeight')
            page.wait_for_function("n=>document.querySelectorAll('.appbody .listbtn').length>n", arg=count)
        assert page.locator('.appbody .listbtn').count() == 1250
        assert page.locator('.appbody .listbtn').last.inner_text().startswith('Document 1249')
        page.click('#hub')
        hub = page.locator('.hub-scroll')
        hub.wait_for()
        assert page.locator('#drawer').evaluate("d=>getComputedStyle(d).animationName") == 'none'
        # Short desktop menus may fit on tall displays. Stress a large app collection.
        hub.evaluate("h=>{for(let i=0;i<10;i++)h.append(h.firstElementChild.cloneNode(true))}")
        assert hub.evaluate(BURST) == [1, True, True, True, True, True]
        page.click('#hub')
        page.fill('#command', 'Open Settings')
        page.press('#command', 'Enter')
        page.locator('.appnav').get_by_text('Sound & network', exact=True).click()
        profile = page.get_by_role('combobox', name='VMware playback')
        assert profile.input_value() == 'buffered'
        profile.select_option('standard')
        page.wait_for_function("()=>mode==='standard'")
        assert profile.input_value() == 'standard'
        page.fill('#command', 'Show desktop')
        page.press('#command', 'Enter')
        page.locator('#stage > .material-field').wait_for()
        assert not errors, errors
        print(f'{width}x{height} @ {scale}x passed. Files and Hub each received 2,000 ticks in one frame, one scroll write, immediate reversal. All 1,250 files available. Sound switch passed.')
        page.close()
    browser.close()
