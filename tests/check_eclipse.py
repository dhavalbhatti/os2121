"""Eclipse interactions with a deterministic guest bridge and delayed replies."""
import os
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

url=(Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell/index.html').as_uri()
bridge="""window.calls=[];window.layers=[];window.turns=[];window.session='a'.repeat(32);
window.webkit={messageHandlers:{magnesiumPanel:{postMessage:s=>layers.push(JSON.parse(s))}}};
window.os2121={call:async(a,x={})=>{
  calls.push([a,x]);
  switch(a){
    case 'state.get':return {workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[],
       classic:location.hash==='#classic',forceClassic:location.hash==='#rescue'};
    case 'agents.status':return {chatgpt:{connected:true,installed:true,account:session,accounts:[],label:'Fixture'}};
    case 'system.status':return {display:{},online:true};
    case 'screen.status':return {remaining:0};
    case 'settings.awareness':return true;
    case 'chat.load':return turns.slice();
    case 'chat.ask':return new Promise(resolve=>{window.finish=()=>{
      turns.push({prompt:x.text,reply:'Example reply'});resolve({answer:'Example reply',file:'1.md'})}});
    case 'voice.inputs':return {sources:[{id:'default',label:'Guest'}],default:'default'};
    case 'voice.model':return {state:'ready'};
    case 'voice.start':window.phase='recording';return {id:'mic1'};
    case 'voice.cancel':window.phase='cancelled';return true;
    case 'voice.stop':window.phase='done';return true;
    case 'voice.status':return {state:phase,level:0,seconds:1,text:'open calculator'};
    case 'notes.index':case 'notes.list':case 'windows.list':case 'projects.list':case 'chat.tasks':case 'history.list':return [];
    default:return true;
  }
}}"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or which('chromium'),headless=True)
    errors=[]
    for fragment in ['#classic','#rescue','']:
        p=browser.new_page(viewport=dict(width=1280,height=800))
        p.set_default_timeout(12000)
        p.on('pageerror',lambda error:errors.append(str(error)))
        p.add_init_script(bridge)
        p.goto(url+fragment)
        p.wait_for_selector('#home h1')
        assert p.locator('html.eclipse').count()==int(not fragment)
        if fragment:
            p.click('#hub');p.locator('.hub-scroll').wait_for();p.close()
    text=lambda s:p.locator('#drawer').get_by_text(s,exact=True).first
    p.click('#command')
    p.wait_for_function("layers.at(-1)?.bounds?.length===4")
    p.keyboard.type('first');p.keyboard.press('Shift+Enter');p.keyboard.type('second')
    p.keyboard.press('Escape')
    assert p.locator('#command').input_value()=='first\nsecond'
    assert p.evaluate("layers.at(-1).bounds===null")
    p.fill('#command','');p.keyboard.press('Escape')
    p.evaluate("magnesiumAgentLayout('chatgpt',{section:'Privacy'})")
    p.click('#eye')
    text('Pin Settings').click()
    text('Ask about Settings').click()
    view=p.get_by_label('Context to share')
    assert 'Privacy' in view.input_value()
    view.fill('Only this text')
    p.get_by_label('Ask about this text').fill('Explain')
    assert not p.evaluate("calls.some(([a])=>a==='chat.ask')")
    text('Send to ChatGPT').click()
    p.wait_for_function("typeof finish==='function'")
    sent=p.evaluate("calls.find(([a])=>a==='chat.ask')[1]")
    assert sent['reviewed']=='Only this text' and not any(sent.get(k) for k in ('excerpt','screen','display'))
    text('Work in background').click()
    p.wait_for_selector('#drawer[hidden]',state='attached')
    p.click('#stack');text('AI tasks').click();text('Working…').wait_for()
    p.evaluate('finish()')
    text('Review output').click()
    text('Example reply').wait_for()
    text('Save a new note').click()
    p.wait_for_function("calls.some(([a,x])=>a==='notes.save' && x.text==='Example reply' && !x.id)")
    p.keyboard.press('Escape')
    assert p.locator('.settings-grid').is_visible()
    p.click('.ask-app');view.wait_for()
    p.get_by_label('Ask about this text').fill('Check')
    p.evaluate("session='b'.repeat(32)")
    text('Send to ChatGPT').click()
    p.get_by_text('Account changed. Review the attachment again.').wait_for()
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length===1")
    p.keyboard.press('Escape')
    orb=p.locator('#chat-toggle')
    for cancel in (True,False):
        orb.hover()
        p.mouse.down()
        text('Listening…').wait_for()
        if cancel:p.keyboard.press('Escape')
        p.mouse.up()
        if cancel:
            assert p.evaluate("phase==='cancelled'")
            assert p.locator('.settings-grid').is_visible()
        else:
            p.wait_for_selector('[data-app=calculator]')
            assert p.evaluate("phase==='done'")
    assert not errors,errors
    print('Classic recovery, multiline editing, overlay bounds, pinned review, background reply, note export, account switch and hold/cancel passed.')
    browser.close()
