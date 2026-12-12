"""Check the real bottom bar with an in-memory guest bridge and recorded events."""
from pathlib import Path
import os,shutil
from playwright.sync_api import sync_playwright

shell=Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell'
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True)
    p=browser.new_page()
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    p.set_default_timeout(4500)
    p.add_init_script("""window.calls=[];window.state={workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[]};
      window.spoken='મારી ફાઇલો ક્યાં છે?';window.account='a'.repeat(32);
      window.model={state:'downloading',percent:38};
      window.os2121={call:async(a,x={})=>{
        calls.push([a,x]);
        switch(a){
          case 'state.get':return state;
          case 'settings.set':state[x.key]=x.value;return state;
          case 'system.status':return {display:{},online:true};
          case 'agents.status':return {chatgpt:{connected:true,account,installed:true,accounts:[]}};
          case 'voice.inputs':return {sources:[{id:'example',label:'Guest mic'}],default:'example'};
          case 'voice.model':return model;
          case 'voice.prepare':return model={state:'ready',percent:100};
          case 'voice.start':window.phase='listening';return {id:'abc'};
          case 'voice.stop':window.phase='done';return true;
          case 'voice.cancel':window.phase='cancelled';return true;
          case 'voice.status':return {state:phase,text:spoken,seconds:2,level:40};
          case 'chat.ask':return {answer:'Ready'};
          case 'chat.load':case 'chat.tasks':case 'notes.list':case 'windows.list':case 'files.list':
          case 'history.list':case 'projects.list':return [];
          default:return true;
        }
      }}""")
    p.goto((shell/'index.html').as_uri())
    mic=p.locator('#mic')
    record=p.locator('.voice-record')
    mic.click()
    p.get_by_text('Downloading local Whisper model · 38%').wait_for()
    assert record.is_disabled()
    p.evaluate("model={state:'missing'}")
    p.get_by_text('Retry download',exact=True).click()
    p.locator('[aria-label=Language]').select_option('gu')
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    assert p.evaluate("calls.find(([a])=>a==='voice.start')[1]")=={'mode':'ask','language':'gu'}
    record.click()
    p.wait_for_function("()=>calls.some(([a,x])=>a==='chat.ask' && x.text===spoken)")
    mic.click()
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    p.keyboard.press('Escape')
    p.wait_for_function("()=>calls.some(([a])=>a==='voice.cancel')")
    if not record.is_visible():mic.click()
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    p.evaluate("account='b'.repeat(32)")
    record.click()
    p.get_by_text('Account changed. Voice input discarded.').wait_for()
    p.locator('[aria-label="Speech mode"]').select_option('review')
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    record.click()
    p.get_by_text('Review your transcript.',exact=True).wait_for()
    assert p.locator('[aria-label="Review prompt"]').input_value()==p.evaluate('spoken')
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length===1")
    p.evaluate("spoken='Open the settings.'")
    p.locator('[aria-label="Speech mode"]').select_option('ask')
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    record.click()
    p.get_by_text('Check the transcript. It may not match your language.').wait_for()
    assert p.evaluate("calls.filter(([a])=>a==='chat.ask').length===1")
    p.locator('[aria-label=Language]').select_option('en')
    record.click()
    p.get_by_text('Listening…',exact=True).wait_for()
    record.click()
    p.wait_for_selector('[data-app=settings]')
    assert not errors,errors
    print('Voice bar passed download, retry, language, direct text, cancellation, account switch, review and local command checks.')
    browser.close()
