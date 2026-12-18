"""Offline window motion and geometry tests with a synthetic account."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys,os
os.chdir(Path(__file__).resolve().parents[1])
d=Path('build/os2121-shell/usr/share/os2121/shell').resolve()
errors=[]
def until(pg,expr):
 for _ in range(90):
    if pg.evaluate(expr):return
    pg.wait_for_timeout(35)
 raise AssertionError((expr,errors))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('HEADLESS','/tmp/chromium'),args=['--no-sandbox'])
 def fresh(extra='',width=1440,height=900):
    pg=b.new_page(offline=True,viewport={'width':width,'height':height})
    pg.set_default_timeout(3000)
    pg.on('pageerror',lambda e:errors.append(str(e)))
    pg.add_init_script(script=Path('qa/mock.js').read_text()+"""
;window.framesSeen=[];
const animate=Element.prototype.animate;
Element.prototype.animate=function(k,opts){
 const a=animate.call(this,k,opts);
 framesSeen.push([this.id||this.className,opts.duration,k[0].transform||'',k[k.length-1].transform||'']);
 return a;
};
"""+extra)
    pg.goto((d/'index.html').as_uri())
    until(pg,"calls.some(x=>x[0]==='display.shellReady') && !document.documentElement.classList.contains('starting')")
    pg.evaluate("""window.runCase=x=>window.magnesiumAgentLayout('chatgpt',x);void 0""")
    return pg
 pg=fresh()
 ev=pg.evaluate
 def see(command,who,ms):
    rec=ev('async()=>{framesSeen.length=0;await ('+command+');return framesSeen}')
    assert any(x[0]==who and x[1]==ms for x in rec),(command,who,ms,rec,errors,ev('document.documentElement.className'))
    return rec
 def settle():
    until(pg,"!document.querySelector('.mg-window-outline') && !document.querySelector('#panes').getAnimations().length")
    assert not errors,errors
 def box():return pg.locator('#panes').bounding_box()
 def clickmax():return "document.querySelector('#maximize-control').click()"
 see("runCase(['calculator'])",'panes',200)
 assert ev("document.querySelector('#panes').getAnimations()[0].effect.getKeyframes()[0].transform!=='none'")
 settle()
 full=box()
 seen=see(clickmax(),'panes',280)
 assert ev("document.querySelector('#panes').classList.contains('restored')")
 settle()
 part=box()
 assert full['width']>part['width'] and full['height']>part['height']
 print('PASS opening and restored dimensions',full,part)
 # Exercise actual resize handles, final position and Escape while dragging.
 def drag(escape):
    h=pg.locator('.resize-handle[data-edge=se]').bounding_box()
    x,y=h['x']+h['width']/2,h['y']+h['height']/2
    pg.mouse.move(x,y);pg.mouse.down()
    pg.mouse.move(x-94,y-58,steps=7)
    if escape:pg.keyboard.press('Escape')
    pg.mouse.up()
    pg.wait_for_timeout(65)
 drag(True)
 assert box()==part,(part,box(),errors)
 drag(False)
 small=box()
 assert abs(small['width']-part['width']+94)<2 and abs(small['height']-part['height']+58)<2,(small,part,errors)
 see(clickmax(),'panes',280)
 settle()
 assert box()==full
 see(clickmax(),'panes',280)
 settle()
 assert box()==small
 print('PASS resize handle, cancel, maximize and remembered size',small)
 see("runCase({operation:'minimize',app:'calculator'})",'mg-window-outline',233)
 assert ev("""!!document.querySelector('#panes[hidden]')&&[...document.querySelectorAll('.mg-window-outline')].every(n=>n.inert&&getComputedStyle(n).pointerEvents==='none'&&!n.textContent)""")
 rec=see("runCase(['calculator'])",'panes',233)
 settle()
 assert box()==full
 see("runCase(['notes'])",'panes',200)
 settle()
 rec=see("runCase(['notes','calculator'])",'pane',300)
 assert len([r for r in rec if r[1]==300])==2,rec
 pg.wait_for_timeout(370)
 assert ev("document.querySelectorAll('#panes .pane').length===2")
 see("document.querySelector('#window-actions .split').click()",'panes',300)
 settle()
 who=ev("document.querySelector('#panes .pane').dataset.app")
 see("runCase({operation:'close',app:'"+who+"'})",'mg-window-outline',167)
 settle()
 assert ev("document.querySelector('#panes').hidden")
 print('PASS minimize and immediate restore, switch, split, unsplit, close and cleanup')
 see("runCase({section:'Display'})",'panes',200)
 settle()
 rec=ev("""async()=>{framesSeen.length=0;await runCase({section:'Appearance'});return framesSeen}""")
 assert any('appbody' in x[0] and x[1]==180 for x in rec),rec
 see("runCase({operation:'quick_panel',value:'network'})",'drawer',167)
 ev("magnesiumDismissPanel()")
 assert ev("!document.querySelector('#drawer').getAnimations().length")
 see("document.querySelector('#chat-toggle').click()",'drawer',200)
 ev("magnesiumDismissPanel()")
 print('PASS Settings navigation, quick panel and Eclipse')
 ev("""async()=>{await runCase(['calculator']);for(let i=0;i<12;i++)document.querySelector('#maximize-control').click()}""")
 settle()
 assert box()==full and ev("!document.querySelector('.resize-handle')")
 ev("runCase({operation:'minimize',app:'calculator'})")
 pg.emulate_media(reduced_motion='reduce')
 until(pg,"!document.querySelector('.mg-window-outline')")
 assert ev("async()=>{framesSeen.length=0;await runCase(['calculator']);document.querySelector('#maximize-control').click();return !framesSeen.length}")
 pg.emulate_media(reduced_motion='no-preference')
 for cls,expected in [('reduce-motion',0),('motion-off',0),('motion-hold',0),('motion-lean',134)]:
    result=ev("""async c=>{MagScroll.cancel();framesSeen.length=0;const d=document.documentElement;d.classList.add(c);document.querySelector('#maximize-control').click();await new Promise(r=>setTimeout(r,0));d.classList.remove(c);return framesSeen.filter(r=>r[0]==='panes').map(r=>r[1])}""",cls)
    assert result==([expected] if expected else []),(cls,result)
 ev("MagMotion.cancel()")
 assert not errors,errors
 print('PASS interrupted transitions, reduced motion, off, held and light tiers')
 pg.close()
 pg=fresh(width=1024,height=768)
 ev=pg.evaluate
 ev("runCase(['calculator'])")
 settle()
 button=pg.locator('[data-window-depart=close]').bounding_box()
 pg.mouse.move(button['x']+button['width']/2,button['y']+button['height']/2)
 pg.mouse.down()
 assert ev("framesSeen.some(x=>x[0]==='panes'&&x[1]===167)")
 pg.mouse.move(414,383)
 pg.mouse.up()
 settle()
 assert ev("!!document.querySelector('.pane[data-app=calculator]')")
 pg.locator('[data-window-depart=close]').click()
 settle()
 assert ev("document.querySelector('#panes').hidden")
 print('PASS cancelled press preserves the app, actual close button dismisses it')
 pg.close()
 pg=fresh('Element.prototype.animate=undefined;',800,600)
 assert pg.evaluate("runCase(['settings'])")
 assert pg.evaluate("runCase({operation:'close',app:'settings'})")
 assert pg.evaluate("document.querySelector('#panes').hidden&&!document.querySelector('.mg-window-outline')")
 pg.close()
 assert not errors,errors
 print('PASS unavailable animation API and compact display fallback')
 b.close()
# Isolate the real timing logic with synthetic callback gaps. This tests the
# policy, without treating a virtualized browser as a physical FPS measurement.
import subprocess
subprocess.run(['node','-e',"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const classes=new Set(),callbacks=new Map();
let i=0,now=0,stops=0;
const ctx={window:{MagMotion:{cancel(){stops++}}},matchMedia:()=>({matches:false,addEventListener(){}}),
document:{addEventListener(){},documentElement:{classList:{contains:key=>classes.has(key),
toggle:(key,on)=>on?classes.add(key):classes.delete(key)}}},
performance:{now:()=>now},requestAnimationFrame(cb){callbacks.set(++i,cb);return i},
cancelAnimationFrame:id=>callbacks.delete(id)};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),ctx);
const t=ctx.window.MagScroll;
function tick(gap){now+=gap;const cbs=[...callbacks.values()];callbacks.clear();for(let cb of cbs)cb(now)}
for(const hz of [30,60]){
 t.cancel();t.observe(320);t.observe(320);assert.equal(callbacks.size,1);
 for(let j=0;j<30;j++)tick(1000/hz);
 assert.equal(t.health().tier,0);assert.equal(callbacks.size,0);
}
const start=stops;
t.observe(320);tick(16);tick(40);tick(40);tick(40);assert.equal(t.health().tier,1);
tick(55);tick(55);assert.equal(t.health().tier,2);assert.equal(stops,start+2);
for(let j=0;j<48;j++){t.observe();tick(1000/30)}
assert.equal(t.health().tier,0);for(let j=0;j<15;j++)tick(1000/30);assert.equal(callbacks.size,0);
console.log('PASS synthetic 30/60 Hz, sustained slow frames, pause, recovery, no idle sampler');
""",str(d/'scroll.js')],check=True)
for name in ['canvas.js','recovery.html',*[p.name for p in d.glob('recovery-*.js')]]:
 assert (d/name).read_bytes()==(Path('base')/d.relative_to(Path.cwd()/'build')/name).read_bytes(),name
print('PASS recovery entry, dedicated scripts and original canvas unchanged')
