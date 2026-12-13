"""Run the desktop and tab logic without using a real account or accessing websites."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,shutil,json,hashlib,base64
ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'packages/agents/usr/share/os2121/tab'
SHELL=ROOT/'packages/shell/usr/share/os2121/shell'
data=json.loads((EXT/'manifest.json').read_text())
assert set(data['permissions'])=={'activeTab','nativeMessaging','scripting','storage','alarms'} and 'host_permissions' not in data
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
    <h2>Public heading</h2><input type='search' aria-label='Search'><textarea>hidden draft</textarea><form>Billing details</form>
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
    assert 'Public heading' in page.evaluate("examine('headings','',location.href).content")
    page.evaluate("getSelection().setBaseAndExtent(document.querySelector('h2').firstChild,0,document.querySelector('h2').firstChild,6)")
    assert page.evaluate("examine('selection','',location.href).content.split('\\n').pop()")=='Public'
    assert page.evaluate("examine('fill_search','',location.href,'reviewed').ok")
    assert page.locator('input').input_value()=='reviewed'
    assert not page.evaluate("examine('fill_search','',location.href,'replace').ok")
    assert page.evaluate("examine('find','',location.href,'Below fold').ok&&scrollY>0")
    page.evaluate("scrollTo(0,0)")
    assert page.evaluate("examine('down','',location.href).ok&&scrollY>0")
    page.add_init_script("""window.calls=[];window.tasks=[];
      window.os2121={call:async(a,x={})=>{
        calls.push([a,x]);
        switch(a){
          case 'state.get': return {onboarded:true,workspace:'chatgpt',layout:['settings'],customApps:[],pins:[]};
          case 'system.status':return {display:{},online:true};
          case 'agents.status':return {chatgpt:{connected:true,account:'a'.repeat(32),installed:true,accounts:[]}};
          case 'settings.awareness':return true;
          case 'access.read':case 'access.configure':case 'access.remove':case 'access.end':
            return {account:'a'.repeat(32),blocked:x.blocked||[],activity:[],temporary:[],
              permanent:[{id:'1'.repeat(64),label:'Create new files · Projects',target:'Projects'}],
              reviews:[{stamp:'2026-12-13',decision:'ten',kind:'List filenames'}]};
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
    page.get_by_label('Window management').select_option('off')
    page.wait_for_function("()=>calls.some(([a,x])=>a==='access.configure'&&x.blocked.includes('windows'))")
    live=json.loads(page.evaluate("magnesiumAgentLayout('chatgpt',{operation:'live'})"))
    assert live['active']=='settings' and live['section']=='Privacy' and 'Privacy' in live['excerpt']
    page.get_by_text('Authorized folders · 1',exact=True).click()
    assert page.get_by_text('Create new files · Projects',exact=True).is_visible()
    page.locator('details[open]').get_by_text('Revoke',exact=True).click()
    page.wait_for_function("()=>calls.some(([a,x])=>a==='access.remove'&&x.id==='1'.repeat(64))")
    page.evaluate("magnesiumPermissions([{id:'2'.repeat(64),label:'List filenames',remaining:599}])")
    assert page.locator('#ai-time').is_visible()
    assert page.locator('#ai-time output').text_content().startswith('9:')
    page.click('#ai-time')
    assert page.locator('#drawer').get_by_text('List filenames',exact=True).is_visible()
    page.click('#ai-time')
    assert not page.locator('#drawer').is_visible()
    page.click('#ai-time')
    page.locator('#drawer').get_by_text('End access',exact=True).click()
    page.wait_for_function("()=>calls.some(([a])=>a==='access.end')&&document.querySelector('#ai-time').hidden")
    page.get_by_text('Revoke app and tab access' ,exact=True).click()
    page.wait_for_function("()=>calls.some(([a])=>a==='access.revoke')")
    page.fill('#command','Summarize the privacy controls')
    page.press('#command','Enter')
    page.wait_for_function("()=>tasks.length===1")
    assert 'Privacy' in page.evaluate("calls.find(([a])=>a==='chat.ask')[1].excerpt")
    page.fill('#command','Resume my last task')
    page.press('#command','Enter')
    page.wait_for_function("()=>calls.some(([a,x])=>a==='chat.resume'&&x.session==='test')")
    assert page.evaluate("magnesiumAgentLayout('chatgpt',{operation:'calculate',value:'(12+3)*2'})")=='30'
    assert page.get_by_label('Arithmetic expression').input_value()=='(12+3)*2'
    assert page.evaluate("magnesiumAgentLayout('chatgpt',{operation:'minimize',app:'calculator'})")
    assert page.evaluate("magnesiumAgentLayout('chatgpt',{operation:'build',kind:'checklist',value:'Brief',items:['Review']})")
    assert page.evaluate("calls.some(([a,x])=>a==='settings.set'&&x.key==='customApps'&&x.value[0].name==='Brief')")
    assert page.evaluate("magnesiumAgentLayout('chatgpt',{operation:'extension',name:'readingTime',value:'on'})")
    assert page.evaluate("calls.some(([a,x])=>a==='settings.set'&&x.key==='extensions'&&x.value.readingTime)")
    assert not errors,errors
    browser.close()
    print('Passed tab filtering and scrolling, Settings, access revocation, active app excerpt and task resume.')
