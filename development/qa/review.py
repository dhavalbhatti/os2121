from pathlib import Path
import json,os
os.chdir(Path(__file__).resolve().parents[1])
errors=[]
from playwright.sync_api import sync_playwright
d=Path('build/os2121-shell/usr/share/os2121/shell').resolve()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('HEADLESS','/tmp/chromium'),args=['--no-sandbox'])
 for case in ('from-chat','from-bar','from-chat-navigate','from-bar-navigate','from-bar-blocked','from-bar-stale','from-bar-simple','from-bar-takeover','from-bar-other-language','from-bar-audit'):
    pg=b.new_page(offline=True,viewport={'width':1440,'height':900})
    pg.set_default_timeout(2000)
    pg.on('pageerror',lambda e:errors.append(str(e)))
    fixture=Path('qa/mock.js').read_text().replace('context:false','context:true,generation:5').replace("case 'settings.awareness':return false","case 'settings.awareness':return true").replace("case 'chat.ask':","""case 'access.resume':return !window.invalidated && b.generation===5;
 case 'chat.load':return window.historyMock||[];
 case 'chat.ask':
    window.waiting=true;
    await new Promise(r=>window.finish=r);
    window.historyMock=[{prompt:b.text,reply:'Review test response.'}];
    return {answer:'Review test response.',session:'session-a',file:'qa',completed:!window.partial};
 case 'unused':""")
    pg.add_init_script(script=fixture)
    ev=pg.evaluate
    pg.goto((d/'index.html').as_uri())
    pg.wait_for_timeout(370)
    ev("window.invalidated="+str('stale' in case).lower()+";window.partial="+str('blocked' in case).lower())
    if case=='from-bar-audit':
        theme=json.loads(Path('src/theme.json').read_text())
        for name,values in theme['finishes'].items():
            raw=ev("""async nm=>{document.documentElement.dataset.finish=nm;return await magnesiumAgentLayout('chatgpt',{operation:'computer',action:'audit',app:'desktop',owner:['mock',1,2]})}""",name)
            got=json.loads(raw)['theme']
            assert all(values[k]==v for k,v in got['palette'].items()),(name,got['palette'])
            assert all(v for part in ('components','type','transitions') for v in got[part].values())
            assert 'Campaign' not in json.dumps(got) and len(raw)<48000
        ev("document.documentElement.dataset.finish='magnesium'")
        report=json.loads(ev("""magnesiumAgentLayout('chatgpt',{operation:'computer',action:'survey',app:'desktop',owner:['mock',1,2]})"""))
        assert not report['interrupted'] and report.get('theme') and len(report['survey'])==13
        assert 'Campaign' not in json.dumps(report['theme']) and len(json.dumps(report))<48000
        assert not ev("calls.some(x=>x[0].startsWith('developer.')||x[0]==='screen.arm')")
        print('PASS 6 finishes, desktop audit, survey, no image prompt or source access')
    if case.startswith('from-chat'):pg.locator('#chat-toggle').click()
    field=pg.locator('[data-dictation=chat]' if case.startswith('from-chat') else '#command')
    field.fill('Examiner le bureau' if 'language' in case else 'Calculate five times six' if case.endswith('simple') else 'Check my desktop, Settings and any app. Tell me about the theme engine.')
    if case=='from-bar':
        assert not pg.locator('#compose-options21').is_visible()
        pg.locator('.compose-more21').click()
        assert pg.locator('#compose-options21').is_visible()
        assert 'Save draft' in pg.locator('#compose-options21').inner_text()
        pg.locator('.compose-more21').click()
        assert not pg.locator('#compose-options21').is_visible()
        field.focus()
    field.press('Enter')
    pg.wait_for_timeout(220)
    assert ev('!!window.waiting'),(case,errors,ev("calls.slice(-4).map(v=>v[0])"))
    assert not ev("calls.some(x=>x[0]==='screen.arm')")
    if case=='from-bar':
        assert pg.locator('#home.task21 .copy21').is_visible()
        assert pg.locator('#home.task21 .spaces21').is_visible()
    if 'language' in case:ev("magnesiumAgentLayout('chatgpt',{operation:'computer',action:'audit',app:'desktop',owner:['mock',1,2]})")
    ev("magnesiumAgentLayout('chatgpt',{section:'Appearance'})")
    pg.wait_for_timeout(190)
    ev("magnesiumAgentLayout('chatgpt',['calculator'])")
    pg.wait_for_timeout(85)
    if 'takeover' in case:
        pg.locator('#command').fill('Keep my new draft')
    if 'navigate' in case:pg.mouse.wheel(0,140)
    pg.wait_for_timeout(120)
    ev("finish()")
    pg.wait_for_timeout(300)
    result=ev("""({attempted:calls.filter(x=>x[0]=='access.resume').length,chat:!!document.querySelector('#drawer.workspace-open:not([hidden])'),message:document.querySelector('#ai-operation').textContent})""")
    assert result['chat']==(not any(word in case for word in ('navigate','stale','simple','takeover'))),(case,result,errors)
    assert result['message']==('Review required' if 'blocked' in case else 'Response ready'),(case,result)
    if 'navigate' in case or 'simple' in case:assert result['attempted']==0
    if 'takeover' in case:assert pg.locator('#command').input_value()=='Keep my new draft'
    if result['chat']:assert 'Review test response.' in pg.locator('#drawer').inner_text()
    assert not errors,errors
    print('PASS',case,result)
    pg.close()
 b.close()
