"""Offline DOM smoke checks. Mock host, microphone, account and network. No VM."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys,os,ast,types,contextlib,io
os.chdir(Path(__file__).resolve().parents[1])
d=Path('build/os2121-shell/usr/share/os2121/shell').resolve()
host=Path('build/os2121-platform/usr/lib/os2121/host.py')
program=ast.parse(host.read_text())
compile(program,str(host),'exec')
fn=next(f for c in program.body if getattr(c,'name','')=='Host' for f in c.body if getattr(f,'name','')=='try_previous')
env=dict(ENTRY=d/'index.html',sys=sys)
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(host),'exec'),env)
for ready in [False,True]:
    hits=[]
    target=types.SimpleNamespace(web=types.SimpleNamespace(load_uri=hits.append),url=env['ENTRY'].as_uri(),previous_page=d/'recovery.html',shell_ready=ready)
    with contextlib.redirect_stderr(io.StringIO()):
        for _ in range(2):assert not env['try_previous'](target)
    assert hits==([] if ready else [target.previous_page.as_uri()])
print('PASS startup timeout redirects once, healthy desktop stays')
def until(pg,expr):
    for i in range(100):
        if pg.evaluate(expr):return
        pg.wait_for_timeout(35)
    raise AssertionError((expr,errors))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('HEADLESS','/tmp/chromium'),args=['--no-sandbox'])
 errors=[]
 def page(width,height,entry='index.html',first=False):
    pg=b.new_page(offline=True,viewport={'width':width,'height':height})
    pg.set_default_timeout(3000)
    pg.on('pageerror',lambda e:errors.append(str(e)))
    fixture=Path('qa/mock.js').read_text()
    if first:fixture=fixture.replace('onboarded:true','onboarded:false')
    pg.add_init_script(script=fixture)
    pg.goto((d/entry).as_uri())
    until(pg,"calls.some(x=>x[0]==='display.shellReady')")
    return pg
 pg=page(1280,720,'recovery.html')
 assert not pg.evaluate('!!window.Mg21')
 pg.close()
 pg=page(1024,768,first=True)
 assert pg.locator('.setup-home').is_visible()
 pg.close()
 print('PASS packaged recovery page and first-login page')
 for w,h in [(1440,900),(1024,768),(800,600),(1728,1053)]:
    pg=page(w,h)
    ev=pg.evaluate
    wait=lambda expr:until(pg,expr)
    wait("document.querySelector('#home h1').textContent==='Campaign Review'")
    assert ev("document.querySelectorAll('.planes21 i').length===36")
    assert ev("document.querySelectorAll('.dot21').length===3")
    x=pg.locator('#chat-toggle').bounding_box()['x']
    ev("window.preview='A longer phrase. '.repeat(50);void quick()")
    wait("phase>=2")
    assert ev("document.querySelector('#quick-voice textarea').scrollHeight>document.querySelector('#quick-voice textarea').clientHeight")
    pg.locator('#quick-voice [aria-label="Stop and edit"]').click()
    wait("document.querySelector('#quick-voice')?.dataset.phase==='edit'")
    assert abs(pg.locator('#chat-toggle').bounding_box()['x']-x)<2
    pg.keyboard.press('Escape')
    wait('!MagVoice.active()')
    assert ev("!document.documentElement.classList.contains('quick-inline21') && !sent.length")
    pg.locator('#command').fill('Do not discard this draft.')
    if w < 980:pg.mouse.click(4,4)  # dismiss the compact editor
    pg.locator('.dot21').nth(1).click()
    assert not ev("calls.some(x=>x[0]==='workspaces.select')")
    pg.locator('#command').fill('')
    if w < 980:pg.mouse.click(4,4)  # dismiss the compact editor
    pg.locator('.dot21').nth(1).click()
    wait("calls.some(x=>x[0]==='workspaces.select'&&x[1].id==='claude')")
    assert abs(pg.locator('#chat-toggle').bounding_box()['x']-x)<2
    pg.close()
    print('PASS',w,h,'live text overflow, edit, cancel, orb placement, draft guard and workspace control')
 pg=page(1440,900)
 ev=pg.evaluate
 ev("void quick()")
 until(pg,"phase>=2")
 ev("void quick()")
 until(pg,"sent.length===1 && !MagVoice.active()")
 assert ev('sent.length')==1
 print('PASS second shortcut sends once to mock provider')
 ev("void window.magnesiumOpenUpdates()")
 pg.get_by_role('button',name='Appearance',exact=True).first.click()
 assert ev("getComputedStyle(document.querySelector('#panes .config-row')).backgroundColor")== 'rgb(31, 31, 31)'
 assert ev("getComputedStyle(document.querySelector('#panes .config-row+.config-row')).borderTopWidth")=='1px'
 assert not errors,errors
 print('PASS Settings cards, no uncaught JavaScript errors')
 b.close()
