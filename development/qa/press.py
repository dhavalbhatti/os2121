"""Exercise actual release controls against a synthetic bridge. No VM, no real voice."""
from pathlib import Path as P
import os
from playwright.sync_api import sync_playwright
os.chdir(P(__file__).resolve().parents[1])
d=P('build/os2121-shell/usr/share/os2121/shell').resolve()
errors=[]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=os.environ['HEADLESS'])
 for scale in [1,2]:
    p=b.new_page(offline=True,viewport={'width':1440,'height':900},device_scale_factor=scale)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script(script=P('qa/mock.js').read_text()+"""
;window.entries=[];
const anim=Element.prototype.animate;
Element.prototype.animate=function(k,o){
 const a=anim.call(this,k,o);
 entries.push({target:this.id||this.className,k,ms:o.duration,private:this.classList.contains('mg-panel-exit')&&!!(this.children.length||this.textContent||!this.inert||getComputedStyle(this).pointerEvents!=='none')});
 return a;
}
""")
    p.goto((d/'index.html').as_uri())
    p.set_default_timeout(3500)
    def until(expr):
        for i in range(120):
            if p.evaluate(expr):return
            p.wait_for_timeout(30)
        raise AssertionError((expr,errors))
    until("calls.some(x=>x[0]==='display.shellReady')&&!document.documentElement.classList.contains('starting')")
    ev=p.evaluate
    p.wait_for_timeout(400)
    def settle():
        until("!document.querySelector('.mg-window-outline,.mg-panel-exit')&&!document.querySelector('#panes').getAnimations().length")
        assert not errors,errors
    def down(id):
        x=p.locator('#'+id).bounding_box()
        p.mouse.move(x['x']+x['width']/2,x['y']+x['height']/2)
        p.mouse.down()
    for id in ['chat-toggle','clock-control','stack','focus','hub','wordmark']:
        ev("entries.length=0")
        down(id)
        assert ev("document.querySelector('#drawer').hidden")
        if id=='chat-toggle':
            assert ev("getComputedStyle(document.querySelector('#chat-toggle')).outlineWidth==='2px'")
        else:assert ev("id=>getComputedStyle(document.getElementById(id)).boxShadow!=='none'",id)
        p.mouse.up()
        p.locator('#drawer').wait_for()
        a=ev("entries.find(x=>x.target==='drawer')")
        assert a and a['ms']==(200 if id=='chat-toggle' else 167) and all('clipPath' not in f and 'transform' not in f for f in a['k']), (id,a,ev('document.documentElement.className'))
        p.wait_for_timeout(245)
        p.keyboard.press('Escape')
        assert ev("document.querySelector('#drawer').hidden&&!document.querySelector('#drawer').childElementCount")
        assert ev("entries.some(x=>x.target==='mg-panel-exit'&&!x.private&&x.ms===134)"),(id,ev("entries.map(x=>x.target)"),ev("document.documentElement.className"))
        settle()
    print('PASS',scale,'x six press states before release, steady bounds, no wipe, Escape clears contents, empty exit and cleanup')
    ev("""()=>{for(let i=0;i<6;i++)document.querySelector('#hub').click();document.querySelector('#clock-control').click()}""")
    assert ev("!document.querySelector('.mg-panel-exit')&&document.querySelector('#drawer').dataset.panel==='clock'")
    p.keyboard.press('Escape');settle()
    down('chat-toggle')
    p.keyboard.press('Escape')
    p.mouse.up()
    assert ev("document.querySelector('#drawer').hidden&&!calls.some(x=>x[0]==='voice.start')")
    p.locator('#chat-toggle').focus()
    p.keyboard.press('Enter')
    assert ev("document.querySelector('#drawer').dataset.panel==='chat'&&!document.querySelector('#drawer').hidden")
    p.keyboard.press('Escape');settle()
    down('chat-toggle')
    p.wait_for_timeout(535)
    assert ev("calls.some(x=>x[0]==='voice.start')"),ev("calls.slice(-5).map(x=>x[0])")
    p.mouse.up()
    p.wait_for_timeout(140)
    assert ev("document.querySelector('#drawer').hidden||document.querySelector('#drawer').dataset.panel!=='chat'")
    p.keyboard.press('Escape');settle()
    print('PASS',scale,'x re-open, Escape during press, Enter, hold-to-speak and no duplicate chat')
    p.reload()
    until("calls.some(x=>x[0]==='display.shellReady')&&!document.documentElement.classList.contains('starting')")
    for attempt in range(3):
        p.locator('#hub').click()
        p.get_by_text('Calculator',exact=True).first.click();settle()
        assert p.locator('#panes [data-app=calculator]').is_visible()
        p.locator('[data-window-depart=min]').click()
        assert ev("document.querySelector('#panes').hidden")
        if attempt: settle()
        p.locator('#stack').click()
        p.locator('[data-stack-key=calculator]').click();settle()
        assert p.locator('#panes [data-app=calculator]').is_visible()
        p.locator('[data-window-depart=close]').click();settle()
        assert ev("document.querySelector('#panes').hidden")
        p.locator('#stack').click()
        assert p.locator('[data-stack-key=calculator]').count()==0
        p.keyboard.press('Escape');settle()
    print('PASS',scale,'x three real Hub / Calculator / minimize / Stack / restore / close cycles')
    for flag in ['reduce-motion','motion-off','motion-hold','native-open']:
        ev("""key=>{MagScroll.cancel();document.documentElement.classList.add(key);entries.length=0}""",flag)
        p.locator('#clock-control').click()
        p.keyboard.press('Escape')
        assert ev("!entries.some(x=>x.target==='mg-panel-exit')")
        if flag!='native-open':assert ev("!entries.some(x=>x.target==='drawer')")
        ev("key=>document.documentElement.classList.remove(key)",flag)
    assert not errors,errors
    print('PASS',scale,'x Reduced, Off, automatic hold and simulated native flag guard')
    p.close()
 b.close()
