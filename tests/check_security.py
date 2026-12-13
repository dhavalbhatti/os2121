"""Exercise local policy UI and the private extension page with simulated native APIs."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os
from shutil import which
root=Path(__file__).resolve().parents[1]
url=(root/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
setup=(root/'packages/agents/usr/share/os2121/tab/setup.html').as_uri()
bridge="""window.session='a'.repeat(32);window.calls=[];
const data={subject:'chatgpt/'+session,level:'caution',mode:'normal',revision:1,checked:true,remote:0,
  recording:false,running:[],network:true,familiar:false,known:0,denied:[],days:7,events:[[17123456,'open app','Completed']]};
window.os2121={call:async(a,x={})=>{
  calls.push(a);
  switch(a){
    case 'state.get':return {workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[]};
    case 'agents.status':return {chatgpt:{connected:true,account:session,accounts:[],label:'Fixture'}};
    case 'system.status':return {display:{},online:true};
    case 'screen.status':return {remaining:0};
    case 'security.summary':case 'security.status':return data;
    case 'security.rule':data.denied=x.deny?[x.target]:[];data.revision++;return data;
    case 'security.developer':data.developerSeconds=x.enable?900:0;data.revision++;return data;
    case 'security.paused':data.level=data.mode='paused';return true;
    case 'security.resume':data.level=data.mode='normal';return data;
    case 'security.stop':window.magnesiumEmergency();return true;
    case 'settings.awareness':return true;
    default:return [];
  }
}}"""
extension="""window.posts=[];
window.chrome={storage:{local:{get:async()=>({}),set:async()=>{},remove:async()=>{}}},
permissions:{request:async()=>true,contains:async()=>true},runtime:{id:'fixture',onMessage:{addListener(){}},
sendMessage:async()=>{},sendNativeMessage:async(host,x)=>{
  posts.push(x);
  if(x.type==='pending')return {ok:true,nonce:'c'.repeat(32)};
  if(x.type==='setup')return {ok:true,label:'Test',sites:['https://example.org'],caps:['open','read'],mode:'ten'};
  return {ok:x.type==='pair'&&x.nonce==='c'.repeat(32)};
}}}"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or which('chromium'),headless=True)
    errors=[]
    p=browser.new_page(viewport=dict(width=1440,height=900))
    p.set_default_timeout(6000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script(bridge)
    p.goto(url)
    p.wait_for_selector('#shield[data-level=caution]')
    assert p.locator('#commandbar').bounding_box()==dict(x=480,y=840,width=480,height=48)
    assert p.locator('#wordmark').bounding_box()['x']==36
    p.click('#shield')
    p.wait_for_selector('.security-center summary')
    if os.getenv('OS2121_TEST_IMAGE'):p.screenshot(path=os.environ['OS2121_TEST_IMAGE'])
    p.get_by_text('Developer Mode',exact=True).first.click()
    p.get_by_text('Verify and enable',exact=True).click()
    p.get_by_text('End Developer Mode',exact=True).click()
    assert p.evaluate("calls.filter(a=>a==='security.developer').length===2")
    p.get_by_text('Applications and input',exact=True).click()
    p.locator('[aria-label="Block · Files"]').click()
    p.locator('[aria-label="Remove block · Files"]').click()
    p.get_by_text('Pause AI',exact=True).click()
    p.wait_for_selector('#security-alert')
    p.get_by_text('Resume AI',exact=True).click()
    p.wait_for_selector('#security-alert',state='hidden')
    p.evaluate('magnesiumBrowserActivity(true)')
    p.wait_for_selector('#browser-stop')
    p.get_by_text('Stop all AI',exact=True).click()
    p.wait_for_selector('#browser-stop',state='hidden')
    p.wait_for_selector('#agent')
    p.close()
    p=browser.new_page()
    p.set_default_timeout(6000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script(extension)
    p.goto(setup)
    p.wait_for_selector('#accept')
    assert '#' not in p.url and 'example.org' in p.locator('#scope').inner_text()
    assert p.evaluate("posts.map(x=>x.type)")==['pending','setup']
    p.click('#accept')
    p.wait_for_function("document.querySelector('#status').textContent.startsWith('Connected.')")
    assert p.evaluate("posts.at(-1).type==='pair'&&posts.at(-1).sites[0]==='https://example.org'")
    assert not errors,errors
    print('Eclipse geometry, shield, blocks, pause/resume, Stop and extension page approval passed.')
    browser.close()
