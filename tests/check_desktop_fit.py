"""Run with Chromium and a local desktop bridge. No external account or display required."""
from pathlib import Path
import os,shutil
from playwright.sync_api import sync_playwright

page=(Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
bridge="""window.calls=[];window.turns=[];window.answer=null;window.known=true;window.primary='eDP-1';
window.os2121={call:async(a,x={})=>{
  calls.push([a,x]);
  switch(a){
    case 'state.get':return {onboarded:true,workspace:'chatgpt',customApps:[],pins:[],layout:[],scale:'auto'};
    case 'agents.status':return {chatgpt:{connected:true,account:'0'.repeat(32),installed:true,accounts:[]}};
    case 'system.status':return {online:true,virtualization:'none',display:{output:primary,width:7040,height:2880,pixelWidth:1920,pixelHeight:1080,resolvedScale:1}};
    case 'display.modes':return Object.fromEntries(['eDP-1','DP-1'].map(name=>[name,{size:'1920x1080',rate:'60',primary:name===primary,sizes:{'1920x1080':['60']}}]));
    case 'display.primary':primary=x.output;return true;
    case 'screen.status':return {remaining:0};
    case 'chat.load':if(!known)throw Error('History is unavailable');return turns.slice();
    case 'chat.ask':return new Promise((resolve,reject)=>{window.fail=()=>reject(Error('Offline'));
      window.answer=()=>{turns.push({prompt:x.text,reply:'Ready'});resolve({answer:'Ready',file:'file.md'});}});
    case 'settings.awareness':return true;
    case 'windows.list':case 'history.list':case 'projects.list':case 'chat.tasks':return [];
    default:return true;
  }
}}"""
fits="""()=>{let bad=[];
 const selectors=['#topbar','body > footer','#commandbar','#commands','#command','#eye','#mic','#hub','#focus','#agent','#chat-toggle','#stack','#ai-time','#drawer','#drawer textarea','#window-actions button'];
 const footer=document.querySelector('footer').getBoundingClientRect();
 for(const selector of selectors) for(const n of document.querySelectorAll(selector)){
   if(!n.getClientRects().length)continue;
   const r=n.getBoundingClientRect();
   if(r.left<-.6||r.right>innerWidth+.6||r.width<=0||r.top<-.6||r.bottom>innerHeight+.6||
      (selector==='#drawer'&&r.bottom>footer.top+.6)||
      (selector==='#command'&&!n.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))))
      bad.push([selector,r.left,r.top,r.right,r.bottom]);
 }
 const hub=document.querySelector('footer .left').getBoundingClientRect(),bar=document.querySelector('#commandbar').getBoundingClientRect();
 if(hub.right>bar.left+.5||document.querySelector('#stack').getBoundingClientRect().left<bar.right-.5)bad.push('bar overlap');
 if(Math.abs(footer.bottom-innerHeight)>1)bad.push('footer clipped');
 return bad}"""
sizes=[(2560,1440),(2048,1152),(1920,1080),(1728,1117),(1536,864),(1440,900),
       (1280,720),(1024,768),(900,1600),(860,610),(801,600),(800,600),(640,480),(540,360),(390,844),(320,568)]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True)
    for ratio in [1,1.25,2]:
        p=browser.new_page(viewport=dict(width=2048,height=1152),device_scale_factor=ratio)
        p.set_default_timeout(5000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.add_init_script(bridge)
        p.goto(page);p.wait_for_selector('#home h1')
        assert not p.evaluate(fits)
        p.evaluate("magnesiumPermissions([{id:'demo',remaining:599,label:'Windows'}])")
        p.click('#chat-toggle')
        p.locator('#drawer textarea').wait_for()
        for w,h in sizes:
            p.set_viewport_size(dict(width=w,height=h))
            p.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))")
            issues=p.evaluate(fits)
            assert not issues,(ratio,w,h,issues)
        p.set_viewport_size(dict(width=1440,height=900))
        p.click('#chat-toggle')
        p.evaluate("magnesiumAgentLayout('chatgpt',{section:'Display'})")
        p.get_by_label('Display',exact=True).select_option('DP-1')
        p.get_by_text('Use for desktop',exact=True).click()
        p.wait_for_function("primary==='DP-1'")
        assert not p.evaluate(fits)
        assert not errors,errors
        p.close()
    print('Checked header, footer, timer, input hit area, chat and display switching at 16 viewport sizes and three pixel ratios.')
    p=browser.new_page(viewport=dict(width=1440,height=900))
    p.set_default_timeout(5000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script(bridge);p.goto(page);p.wait_for_selector('#home h1')
    bar=p.locator('#command'); editor=p.locator('#drawer textarea')
    bar.click();p.keyboard.type('Research ')
    # Playwright's bare Numpad1 maps to End. Supply the numeric XKB mapping.
    cdp=p.context.new_cdp_session(p)
    for n in '12':
        key=dict(code='Numpad'+n,key=n,isKeypad=True,windowsVirtualKeyCode=96+int(n))
        cdp.send('Input.dispatchKeyEvent',dict(type='keyDown',text=n,**key))
        cdp.send('Input.dispatchKeyEvent',dict(type='keyUp',**key))
    assert bar.input_value()=='Research 12',bar.input_value()
    p.keyboard.press('NumpadEnter')
    p.wait_for_function("answer!==null")
    assert editor.is_editable()
    editor.click();p.keyboard.insert_text('ગુજરાતી next')
    p.keyboard.press('Shift+Enter');p.keyboard.type('line')
    p.keyboard.press('Enter')
    draft='ગુજરાતી next\nline'
    assert editor.input_value()==draft
    bar.fill('Pending bar draft');p.keyboard.press('Enter')
    assert bar.input_value()=='Pending bar draft'
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length")==1
    p.evaluate('answer()')
    p.get_by_text('Ready',exact=True).wait_for()
    assert editor.input_value()==draft and bar.input_value()=='Pending bar draft'
    assert bar.evaluate('el=>document.activeElement===el')
    editor.click()
    editor.evaluate("""el=>{el.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
       el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,isComposing:true}));
       el.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}))}""")
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length")==1
    p.keyboard.press('Enter')
    p.wait_for_function("calls.filter(([a])=>a==='chat.ask').length===2")
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').at(-1)[1].text")==draft
    p.keyboard.insert_text('हिंदी draft')
    editor.evaluate("el=>el.setSelectionRange(1,3)")
    p.evaluate("answer()")
    p.wait_for_function("turns.length===2 && !document.querySelector('#drawer button.primary')?.disabled")
    assert editor.evaluate("el=>[el.value,el.selectionStart,el.selectionEnd,document.activeElement===el]")==['हिंदी draft',1,3,True]
    p.keyboard.press('Enter');p.wait_for_function("calls.filter(([a])=>a==='chat.ask').length===3")
    p.evaluate('fail()')
    p.wait_for_function("document.querySelector('#drawer textarea').value==='हिंदी draft'")
    p.evaluate("known=false")
    p.click('#chat-toggle');p.click('#chat-toggle')
    p.get_by_text('History is unavailable',exact=True).wait_for()
    assert editor.is_editable() and p.get_by_text('Send',exact=True).is_enabled()
    assert editor.input_value()=='हिंदी draft'
    assert not errors,errors
    browser.close()
    print('Typing, keypad Enter, composition, Shift+Enter, independent drafts, focus, selection and error recovery passed.')
