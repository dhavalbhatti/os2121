"""Exercise the worker and real DOM in Chromium with deterministic extension API fixtures."""
import os
import re
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

base=Path(__file__).resolve().parents[1]
ext=base/'packages/agents/usr/share/os2121/tab'
shell=base/'packages/shell/usr/share/os2121/shell'
mock="""
window.permitted=true;window.doc='doc1';window.calls=[];
const event={addListener(){}}, currentTab={url:location.href,id:7,windowId:1,active:true,title:'Result'};
const tabs=[currentTab,{id:8,url:'https://test.invalid/hidden',incognito:true},{id:9,url:'https://other.invalid/'}];
window.chrome={extension:{},storage:{local:{get:async()=>({})}},
  runtime:{onStartup:event,onInstalled:event,onMessage:event},alarms:{onAlarm:event},
  permissions:{contains:async()=>permitted,onRemoved:event},
  windows:{onCreated:event,getAll:async()=>[{id:1}],get:async()=>({id:1,type:'normal'}),update:async()=>{}},
  tabs:{onRemoved:event,get:async id=>tabs.find(t=>t.id===id),query:async()=>tabs,create:async arg=>{calls.push(arg);return {id:10}},
        remove:async id=>calls.push({id}),update:async(id,arg)=>calls.push(arg)},
  scripting:{executeScript:async({target,func,args})=>[{result:await func(...args),documentId:doc}]}};
"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or which('chromium'),headless=True)
    errors=[]
    p=browser.new_page()
    p.set_default_timeout(6000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.route('https://test.invalid/**',lambda r:r.fulfill(content_type='text/html',body="""
    <h1>Search results</h1><a href="https://other.invalid/result">An article</a>
    <a href="http://unsafe.invalid/">Unapproved</a>
    <form><input placeholder="Search" type=search><button type=button onclick="window.clicked=true">Save</button></form>
    <input placeholder="OTP" hidden><input type="password" hidden><textarea>private draft</textarea>
    <div style="height:1600px"></div>"""))
    p.goto('https://test.invalid/')
    script=(ext/'tab.js').read_text()
    p.add_script_tag(content=mock+script[script.index('function page('):script.index('async function handle')]+
                     (ext/'page-actions.js').read_text()+(ext/'access.js').read_text())
    def request(op,**args):
        return dict(command=dict(operation=op,**args),sites=['https://test.invalid'],titles=True)
    def preview(req):return p.evaluate("req=>magAccess.handle({...req,phase:'preview'})",req)
    def apply(req,ticket):return p.evaluate("req=>magAccess.handle({...req,phase:'apply'})",dict(req,ticket=ticket))
    def run(op,**args):
        req=request(op,**args)
        pre=preview(req)
        assert pre['ok'],pre
        result=apply(req,pre['ticket'])
        assert result['ok'],result
        assert not apply(req,pre['ticket'])['ok']
        return result['content']
    p.evaluate('''()=>{chrome.runtime.sendNativeMessage=async()=>({ok:true,nonce:'a'.repeat(32)});
          chrome.runtime.openOptionsPage=async()=>window.optionsCount=(window.optionsCount||0)+1}''')
    assert p.evaluate("magAccess.offer()") and p.evaluate("magAccess.offer()")
    assert p.evaluate("optionsCount===1")
    p.evaluate("()=>{chrome.runtime.sendNativeMessage=async()=>({ok:true})}")
    assert not p.evaluate('magAccess.offer(true)')
    content=run('read')
    assert 'Search results' in content and 'private draft' not in content and 'OTP' not in content
    ids=dict(re.findall(r'^(link|field|button) ([a-f0-9]{32}) ',content,re.M))
    assert set(ids)=={'button','link','field'},content
    assert preview(request('follow',target=ids['link']))['confirm']
    run('follow',target=ids['link'])
    assert p.evaluate("calls[0].url")=='https://other.invalid/result'
    run('fill',target=ids['field'],value='Magnesium')
    assert p.locator('input[type=search]').input_value()=='Magnesium'
    assert not preview(request('fill',target=ids['field'],value='replace'))['ok']
    req=request('click',target=ids['button'])
    pre=preview(req)
    assert 'Magnesium' in pre['detail']
    p.locator('input[type=search]').fill('changed')
    assert not apply(req,pre['ticket'])['ok'] and not p.evaluate('window.clicked')
    run('click',target=ids['button'])
    assert p.evaluate('clicked')
    tokens=run('tabs')
    assert 'other.invalid' not in tokens and len(tokens.splitlines())==1
    run('switch',tab=tokens.split()[0])
    run('close',tab=tokens.split()[0])
    run('launch')
    run('search',url='https://test.invalid/?q=find',query='find',engine='google')
    assert p.evaluate("calls.at(-1).url")=='https://test.invalid/?q=find'
    req=request('read')
    pre=preview(req)
    p.evaluate("doc='doc2'")
    assert not apply(req,pre['ticket'])['ok']
    pre=preview(req)
    p.evaluate('permitted=false')
    assert not apply(req,pre['ticket'])['ok']
    p.evaluate("permitted=true;document.querySelector('[type=password]').hidden=false")
    assert not preview(req)['ok']
    p.goto((ext/'probe.html').as_uri()+'#test')
    assert p.title()=='OS2121 check test'
    p.evaluate("location.hash='next'")
    p.wait_for_function("document.title==='OS2121 check next'")
    print('Worker operations, scoped tabs, document changes, revocation, protected fields, review integrity, replay and local probe passed')
    p.add_init_script("""window.calls=[];window.cfg={account:'a'.repeat(32),state:'new'};
    window.os2121={call:async(a,x={})=>{calls.push([a,x]);switch(a){
    case 'state.get':return {workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[]};
    case 'system.status':return {display:{},online:true};
    case 'screen.status':return {remaining:0};
    case 'agents.status':return {chatgpt:{connected:true,installed:true,account:cfg.account,accounts:[],label:'Fixture'}};
    case 'access.browser':if(x.operation==='connect')cfg={...x,state:'pending'};return cfg;
    case 'settings.awareness':return true;
    default:return [];
    }}}""")
    p.set_viewport_size(dict(width=1024,height=640))
    p.goto((shell/'index.html').as_uri())
    p.wait_for_selector('.browser-options textarea')
    assert not p.get_by_label('All supported HTTPS sites').is_checked()
    assert not p.get_by_label('Fill empty text fields').is_checked()
    p.get_by_label('Routine permissions').select_option('always')
    p.get_by_text('Continue in Chromium',exact=True).click()
    p.wait_for_selector('text=Finish in Chromium')
    assert p.evaluate("cfg.mode==='always'&&cfg.sites[0]==='https://www.youtube.com'&&!cfg.caps.includes('forms')")
    p.evaluate("cfg.state='paired';cfg.connected=true")
    p.get_by_text('Check connection',exact=True).click()
    p.wait_for_selector('text=Connected to Chromium')
    p.evaluate("magnesiumBrowserActivity(true)")
    p.locator('#browser-stop').click()
    p.wait_for_function("calls.some(([k])=>k==='chat.stop')")
    assert p.locator('#browser-stop').is_hidden()
    assert all(re.fullmatch(r'[a-z]+\.[a-zA-Z]+',name) for name in p.evaluate("calls.map(c=>c[0])"))
    assert not errors,errors
    print('Eclipse onboarding, selected origins, approval duration, connected state and Stop passed')
    browser.close()
