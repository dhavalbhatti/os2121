"""Run the desktop and tab logic without using a real account or accessing websites."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,shutil,json,hashlib,base64
ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'packages/agents/usr/share/os2121/tab'
SHELL=ROOT/'packages/shell/usr/share/os2121/shell'
data=json.loads((EXT/'manifest.json').read_text())
assert set(data['permissions'])=={'activeTab','nativeMessaging','scripting'} and 'host_permissions' not in data
identity=hashlib.sha256(base64.b64decode(data['key'])).hexdigest()[:32].translate(str.maketrans('0123456789abcdef','abcdefghijklmnop'))
host=json.loads((ROOT/'packages/agents/etc/chromium/native-messaging-hosts/com.os2121.tab.json').read_text())
assert host['allowed_origins']==['chrome-extension://'+identity+'/']
with sync_playwright() as pw:
    executable=os.environ.get('CHROMIUM') or shutil.which('chromium')
    browser=pw.chromium.launch(executable_path=executable,headless=True)
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(4000)
    page.route('https://test.invalid/**',lambda r:r.fulfill(content_type='text/html',body="""
    <h2>Public heading</h2><textarea>hidden draft</textarea><form>Billing details</form>
    <div contenteditable="true">private note</div><a href="/public">Pricing</a>
    <a href="https://elsewhere.invalid/private">Other</a><div style="visibility:hidden">secret</div>
    <div style="height:2100px"></div><p>Below fold</p>"""))
    page.goto('https://test.invalid/')
    script=(EXT/'tab.js').read_text()
    page.evaluate("window.examine="+script[script.index('function page('):script.index('async function handle')])
    r=page.evaluate("examine('read','',location.href)")
    assert 'Public heading' in r['content'] and r['links']==['https://test.invalid/public'],r
    assert not any(t in r['content'] for t in ('secret','private note','hidden draft','Billing details','Below fold'))
    assert not page.evaluate("examine('follow','https://elsewhere.invalid/private',location.href).ok")
    assert not page.evaluate("examine('read','','https://other.invalid/').ok")
    assert page.evaluate("examine('down','',location.href).ok&&scrollY>0")
    page.add_init_script("""window.calls=[];window.tasks=[];
      window.os2121={call:async(a,x={})=>{
        calls.push([a,x]);
        switch(a){
          case 'state.get': return {onboarded:true,workspace:'chatgpt',layout:['settings'],customApps:[],pins:[]};
          case 'system.status':return {display:{},online:true};
          case 'agents.status':return {chatgpt:{connected:true,account:'a'.repeat(32),installed:true,accounts:[]}};
          case 'settings.awareness':return true;
          case 'chat.ask':return {session:'test',answer:'Ready'};
          case 'chat.checkpoint':tasks.push({...x,title:'My task',created:'2026-12-12'});return true;
          case 'chat.tasks':return tasks;
          case 'chat.load':case 'chat.resume':case 'notes.list':case 'history.list':
          case 'windows.list':case 'files.list':case 'projects.list':return [];
          default:return true;
        }
      }}""")
    page.goto((SHELL/'index.html').as_uri())
    page.wait_for_selector('[data-app=settings]')
    for change in ({'section':'Privacy'},{'motion':'off'},{'finish':'snow'}):
        assert page.evaluate("arg=>window.magnesiumAgentLayout('chatgpt',arg)",change)
    assert page.locator('html.reduce-motion[data-finish=snow]').count()==1
    page.get_by_text('Revoke app and tab access',exact=True).click()
    page.wait_for_function("()=>calls.some(([a])=>a==='access.revoke')")
    page.fill('#command','Summarize the privacy controls')
    page.press('#command','Enter')
    page.wait_for_function("()=>tasks.length===1")
    assert 'Privacy' in page.evaluate("calls.find(([a])=>a==='chat.ask')[1].excerpt")
    page.fill('#command','Resume my last task')
    page.press('#command','Enter')
    page.wait_for_function("()=>calls.some(([a,x])=>a==='chat.resume'&&x.session==='test')")
    assert not errors,errors
    browser.close()
    print('Passed tab filtering and scrolling, Settings, access revocation, active app excerpt and task resume.')
