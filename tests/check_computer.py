"""Exercise the real shell and the offline comparison document with a synthetic desktop."""
import json
import os
from pathlib import Path
from shutil import which
import sys
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]/'packages'
SHELL=ROOT/'shell/usr/share/os2121/shell'
sys.path.insert(0,str(ROOT/'agents/usr/lib/os2121/agents'))
import studio75

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or which('chromium'),headless=True)
    p=browser.new_page(viewport=dict(width=1440,height=900))
    p.set_default_timeout(15000)
    errors=[]
    p.on('pageerror',lambda error:errors.append(str(error)))
    p.add_init_script(studio75.BRIDGE)
    p.goto((SHELL/'index.html').as_uri())
    p.wait_for_selector('#home h1')
    def show(app):
        assert p.evaluate("app=>magnesiumAgentLayout('chatgpt',[app])",app)
    def act(app,action='inspect',target='',value='',owner='a'):
        return p.evaluate("async ids=>JSON.parse(await magnesiumAgentLayout('chatgpt',ids))",
                          dict(operation='computer',action=action,app=app,target=target,value=value,owner=[owner,0,1]))
    def ticket(data,prefix):
        return next(row['target'] for row in data['controls'] if row['target'].startswith(prefix+':'))
    for app in studio75.APPS:
        if app!='desktop':show(app)
        data=act(app,'audit')
        assert data['screen']=='Eclipse' and not data['issues'],(app,data['issues'])
    show('calculator')
    first=ticket(act('calculator'),'arithmetic')
    data=act('calculator','type',first,'10+2')
    assert p.locator('input[data-computer=arithmetic]').input_value()=='10+2',data
    data=act('calculator','key',ticket(data,'arithmetic'),'Backspace')
    assert p.locator('input[data-computer=arithmetic]').input_value()=='10+'
    data=act('calculator','click',ticket(data,'key-4'))
    data=act('calculator','click',ticket(data,'key-equals'))
    assert p.locator('.pane h3[aria-live]').text_content()=='14'
    assert 'error' in act('calculator','type',first,'1')
    ref=ticket(act('calculator'),'key-clear')
    assert 'error' in act('calculator','click',ref,owner='b')
    ref=ticket(act('calculator'),'arithmetic')
    p.fill('input[data-computer=arithmetic]','99')
    assert 'error' in act('calculator','type',ref,'1')
    ref=ticket(act('calculator'),'arithmetic')
    show('settings')
    assert 'error' in act('calculator','type',ref,'3')
    page=act('settings')
    assert all(not any(word in r['target'] for word in ('account','privacy','enable')) for r in page['controls'])
    page=act('settings','click',ticket(page,'appearance'))
    assert page.get('section')=='Appearance',page
    for name in ['quick','hub','stack','dismiss']:
        assert act('desktop','menu',value=name)['menu']==('' if name=='dismiss' else name)
        assert p.locator('#panes .pane[data-active=true]').get_attribute('data-app')=='settings'
    show('library')
    data=act('library')
    data=act('library','type',ticket(data,'library-search'),'2026')
    assert p.locator('[data-computer=library-search]').input_value()=='2026'
    p.evaluate("document.querySelector('.appbody').append(Object.assign(document.createElement('div'),{style:'height:1800px'}))")
    data=act('library')
    scroller=next(r['target'] for r in data['controls'] if 'scroll' in r['actions'])
    data=act('library','scroll',scroller,'down')
    assert any(c.get('offset',0)>0 for c in data['controls']),data
    ref=ticket(act('library'),'scroll-area-0') if any('scroll-area-0' in r['target'] for r in data['controls']) else scroller
    assert p.locator('#browser-stop').is_visible()
    p.evaluate('magnesiumEmergency()')
    assert p.locator('#browser-stop').is_hidden()
    assert 'error' in act('library','scroll',ref,'top')
    assert not errors,errors
    print('Nine apps, menus, click, text, key, scroll, revoked, changed and stale controls passed.',flush=True)
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'preview.html'
        def render(document):
            f.write_text(document)
            p=browser.new_page()
            out=[]
            p.on('request',lambda r:out.append(r.url) if not r.url.startswith('file:') else None)
            p.goto(f.as_uri())
            p.wait_for_selector('#measurements',timeout=30000)
            assert not out,out
            data=json.loads(p.locator('#measurements').text_content())
            p.close()
            return data
        with patch.object(studio75,'render',render):
            css=(SHELL/'eclipse.css').read_text()+'\n.eclipse #wordmark {font-size:90px} /* </style><script>throw 1</script> */'
            test=studio75.compare(SHELL,{'eclipse.css':css})
            assert test['views']==30 and any('logo.font' in r[2] for r in test['regressions'])
            assert all(not m['before']['issues'] for r in test['reports'] for m in r['measurements']),str(test)[:800]
            print('Isolated preview measured 30 layouts and detected the seeded logo fault.')
    browser.close()
