"""Exercise Magnesium wheel bursts, large folders and audio UI using a mock native bridge."""
import os
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
BRIDGE = """window.actions=[];window.mode='buffered';
const state = {onboarded:true, workspace:'chatgpt', layout:['files'], customApps:[], pins:[]};
window.os2121={call:async(action, params={})=>{
  actions.push(action); switch(action){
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
  const frame=()=>new Promise(requestAnimationFrame);
  const fire=(deltaY,options={})=>element.dispatchEvent(new WheelEvent('wheel',
    {deltaY,cancelable:true,bubbles:true,...options}));
  element.scrollTop=0;
  for(let i=0;i<2000;i++)if(!fire(i%2===0?40:-7))return false;
  if(![{ctrlKey:true},{shiftKey:true},{deltaX:100},{cancelable:false},{deltaMode:1},{deltaMode:2}]
    .every(x=>fire(10,x)))return false;
  await frame();await frame();
  // Synthetic events have no default action. Only the browser should move this view.
  return element.scrollTop===0;
}"""

def check_wheel(page, element):
    assert element.evaluate(BURST)
    box=element.bounding_box()
    page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2)
    page.mouse.wheel(0,240)
    page.wait_for_function("p=>p.scrollTop>=100",arg=element.element_handle())
    before=element.evaluate("p=>p.scrollTop")
    page.mouse.wheel(0,-90)
    page.wait_for_function("([p,y])=>p.scrollTop<y",arg=[element.element_handle(),before])

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'), headless=True)
    for width,height,scale,driver in [(800,600,1,'software'),(1728,1084,2,'hardware'),(1440,900,2,'software')]:
        page = browser.new_page(viewport=dict(width=width, height=height), device_scale_factor=scale)
        page.set_default_timeout(5500)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.add_init_script(BRIDGE.replace("graphicsAcceleration:'hardware'", "graphicsAcceleration:'"+driver+"'"))
        page.goto(PAGE)
        pane = page.locator('.pane-content')
        page.locator('.appbody .listbtn').first.wait_for()
        assert page.locator('.appbody .listbtn').count() == 100
        assert page.locator('.material-field').is_hidden()
        assert page.evaluate("document.documentElement.classList.contains('light-rendering')") == (driver=='software')
        assert page.locator('.file-rows').count()==5
        check_wheel(page,pane)
        # Resizing, restoring and tiling should keep the active Files pane alive.
        pane.evaluate('p=>{window.oldPane=p;p.scrollTop=460}')
        page.get_by_role('button',name='Restore window').click()
        page.wait_for_selector('#panes.restored')
        page.get_by_role('button',name='Maximize window').click()
        page.wait_for_selector('#panes:not(.restored)')
        assert pane.evaluate('p=>p===oldPane&&p.scrollTop===460')
        assert page.evaluate("magnesiumAgentLayout('chatgpt',['files','calculator'])")
        assert page.evaluate("document.querySelector('.pane-content')===oldPane")
        page.get_by_role('button',name='End split view').click()
        page.wait_for_selector('#panes:not(.panesplit)')
        assert page.evaluate("actions.filter(a=>a==='files.list').length===1")
        assert page.evaluate("magnesiumAgentLayout('chatgpt',['files'])")
        page.wait_for_selector('.file-rows .listbtn')
        for count in range(100, 1250, 100):
            pane.evaluate('p=>p.scrollTop=p.scrollHeight')
            page.wait_for_function("n=>document.querySelectorAll('.appbody .listbtn').length>n", arg=count)
        assert page.locator('.appbody .listbtn').count() == 1250
        pane.evaluate('p=>p.scrollTop=p.scrollHeight')
        page.wait_for_function("()=>document.querySelector('.file-rows:last-child .listbtn:last-child')?.innerText.startsWith('Document 1249')")
        assert page.locator('.appbody .listbtn').last.inner_text().startswith('Document 1249')
        page.click('#hub')
        hub = page.locator('.hub-scroll')
        hub.wait_for()
        assert page.locator('#drawer').evaluate("d=>getComputedStyle(d).animationName") == ('none' if driver=='software' else 'panel-in')
        # Short desktop menus may fit on tall displays. Stress a large app collection.
        hub.evaluate("h=>{for(let i=0;i<10;i++)h.append(h.firstElementChild.cloneNode(true))}")
        check_wheel(page,hub)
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
        assert page.locator('svg.material-mark path#numerals').count()==1
        assert page.evaluate("getComputedStyle(document.querySelector('.material-mark')).filter")== 'none'
        assert page.evaluate("!performance.getEntriesByType('resource').some(e=>e.name.includes('magnesium.webp'))")
        assert not errors, errors
        print(f'{width}x{height} @ {scale}x {driver} passed. 2,000 events per view stayed native. Wheel reversal, pane reuse, 1,250 files, wallpaper and audio passed.')
        page.close()
    browser.close()
