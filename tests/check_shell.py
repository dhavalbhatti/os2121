"""Browser smoke test for the packaged frontend using an in-memory bridge."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import shutil, os

root = Path(__file__).resolve().parents[1]
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True)
    p = browser.new_page(viewport={'width':1280,'height':800})
    p.set_default_timeout(3000)
    errors = []
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script("""let testState={workspace:'',onboarded:false,customApps:[],pins:[],layout:[],finish:'magnesium',extensions:{}};
    let turns=[],enabled=true,sharing={mode:'',remaining:0,frames:0};
    window.calls=[];window.authorized=false;
    window.os2121={call:async(action,x={})=>{
      calls.push([action,x]);
      switch(action){
       case 'state.get':return testState;
       case 'settings.set':testState[x.key]=x.value;return testState;
       case 'system.status':return {online:true,display:{},volume:60};
       case 'settings.awareness':if('enabled' in x)enabled=x.enabled;return enabled;
       case 'screen.arm':sharing={mode:x.mode,remaining:600,grant:3,frames:0};return sharing;
       case 'screen.status':return sharing;
       case 'screen.stop':sharing={mode:'',remaining:0,frames:0};return sharing;
       case 'screen.preview':return '3456 × 2168';
       case 'workspaces.select':testState.workspace=x.id;return testState;
       case 'agents.status':return {chatgpt:{installed:true,connected:authorized,account:'cafebabecafebabecafebabecafebabe',label:'Test account',accounts:[]}};
       case 'chat.account':authorized=x.operation!=='logout';return authorized?'Connected.':'Signed out.';
       case 'files.list':return [{name:'Conversations.json',size:168}];
       case 'files.transcript':return {title:'My exported chat',messages:[{role:'user',text:'Context from my first thread'}]};
       case 'chat.load':return turns.slice();
       case 'chat.new':turns=[];return [];
       case 'chat.ask':if(x.display)sharing.frames++;turns.push({prompt:x.text,reply:'Response from test client'});return {answer:'Response from test client',file:'turn.md'};
       case 'chat.list':return [{session:'a',title:'Saved test',created:'2026-12-12'}];
       case 'voice.inputs':return {sources:[]};
       case 'voice.start':throw new Error('No test microphone');
       case 'notes.list':case 'notes.index':case 'windows.list':case 'projects.list':case 'history.list':return [];
       default:return true
      }
    }};""")
    p.goto((root/'packages/shell/usr/share/os2121/shell/index.html').as_uri())
    p.locator('.choices button').first.click()
    assert p.locator('.setup-permission input').is_checked()
    p.locator('.setup-option').first.click()
    p.wait_for_selector('#eye[data-enabled=true]')
    p.get_by_text('Account',exact=True).wait_for()
    assert p.evaluate("calls.filter(([a])=>a==='chat.account').length") == 1
    p.get_by_text('Account',exact=True).click()
    p.get_by_text('Sign out',exact=True).click()
    p.get_by_text('Continue with ChatGPT',exact=True).wait_for()
    p.fill('#command','What am I looking at right now?')
    p.press('#command','Enter')
    p.get_by_text('Continue with ChatGPT',exact=True).wait_for()
    assert not p.evaluate("calls.some(([a])=>a==='chat.ask'||a==='screen.arm')")
    p.get_by_text('Continue with ChatGPT',exact=True).click()
    p.get_by_text('Account',exact=True).wait_for()
    assert p.locator('#drawer textarea').input_value()=='What am I looking at right now?'
    assert not p.evaluate("calls.some(([a])=>a==='chat.ask'||a==='screen.arm')")
    p.locator('#chat-toggle').click()
    def toggle(which,name):
        p.locator(which).click()
        p.wait_for_selector('#drawer[data-panel='+name+']:visible')
        p.locator(which).click()
        p.wait_for_selector('#drawer[hidden]',state='attached')
    for selector,key in [('#hub','hub'),('#agent','agents'),('#eye','awareness'),('#hardware','quick'),
                         ('#window-actions [aria-label=Notifications]','activity'),('#window-actions [aria-label="Quick settings"]','quick'),
                         ('#chat-toggle','chat'),('#stack','stack'),('#mic','voice')]:
        toggle(selector,key)
    assert not p.evaluate("calls.some(([a])=>a==='voice.start'||a==='apps.launch')")
    p.evaluate('window.calls=[]')
    p.fill('#command','Write a short note')
    p.press('#command','Enter')
    p.get_by_text('Response from test client',exact=True).wait_for()
    assert not p.evaluate('calls.some(([action])=>action==="apps.launch")')
    p.locator('#eye').click()
    p.get_by_text('Ask about screen',exact=True).click()
    assert p.locator('.attach-screen input').is_checked()
    p.fill('#drawer textarea','What is visible?')
    p.get_by_text('Send',exact=True).click()
    p.get_by_text("What is visible?",exact=True).wait_for()
    assert p.evaluate('calls.some(([a,x])=>a==="chat.ask"&&x.screen)')
    p.get_by_text('Saved chats',exact=True).click()
    p.get_by_text('Saved test',exact=True).wait_for()
    assert p.locator('.appnav button').count()==5
    p.get_by_text('Conversations.json',exact=True).click()
    p.get_by_text('Continue in desktop chat',exact=True).click()
    assert 'Context from my first thread' in p.locator('#drawer textarea').input_value()
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length") == 2
    p.locator('#chat-toggle').click()
    toggle('#window-actions .split','split')
    for size in [(800,600),(1728,1084),(1280,800)]:
        p.set_viewport_size(dict(zip(('width','height'),size)))
        p.locator('#chat-toggle').click()
        p.wait_for_selector('#drawer[data-panel=chat]:visible')
        assert p.evaluate("['#topbar','body > footer','#commandbar','#drawer'].every(s=>{let n=document.querySelector(s);return n.scrollWidth<=n.clientWidth+2})"), size
        p.locator('#chat-toggle').click()
    def send_bar(value):
        p.fill('#command',value)
        p.press('#command','Enter')
        p.get_by_text(value,exact=True).first.wait_for()
        return p.evaluate("calls.filter(([a])=>a==='chat.ask').at(-1)[1]")
    a=send_bar('What am I looking at right now?')
    assert a['display']=='smart' and a['grant']==3 and not a['screen']
    assert p.locator('#eye').get_attribute('data-sharing')=='smart'
    p.locator('#chat-toggle').click()
    assert send_bar('What about now?')['display']=='smart'
    p.locator('#chat-toggle').click()
    assert send_bar('Write a thank you note.')['display']==''
    p.locator('#eye').click()
    p.wait_for_selector('#eye[data-sharing=""]')
    p.locator('#eye').click()
    p.get_by_text('Share each turn for 10 min',exact=True).click()
    assert send_bar('Explain this selection')['display']=='session'
    p.locator('#chat-toggle').click()
    assert send_bar('Without a screenshot, write a thank you note.')['display']==''
    p.locator('#eye').click()
    p.wait_for_selector('#eye[data-sharing=""]')
    p.locator('#eye').click()
    p.get_by_text('Turn off',exact=True).click()
    p.locator('#eye').click()
    assert send_bar('Can you see my screen?')['display']==''
    assert not p.evaluate('calls.some(([action])=>action==="apps.launch")')
    p.locator('#chat-toggle').click()
    p.fill('#command','Open Settings')
    p.press('#command','Enter')
    p.locator('[data-app=settings]').wait_for()
    p.fill('#command','Please tell me what section is active.')
    p.press('#command','Enter')
    p.wait_for_function("calls.some(([a,x])=>a==='chat.ask'&&x.app==='settings'&&x.section==='Display'&&x.account==='cafebabecafebabecafebabecafebabe')")
    assert not errors,errors
    browser.close()
    print('Passed first login, 10 menu toggles, embedded chat, screen attachment, Files history 3 viewport sizes, Smart screen requests, follow-ups, session mode, stop and off.')
