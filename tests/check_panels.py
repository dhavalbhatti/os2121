"""Exercise the real shell with a native app slot and an in-memory X11 bridge."""
from pathlib import Path
import os
import shutil
from playwright.sync_api import sync_playwright

entry = (Path(__file__).resolve().parents[1] / "packages/shell/usr/share/os2121/shell/index.html").as_uri()
bridge = """window.calls=[];window.layers=[];
window.webkit={messageHandlers:{magnesiumPanel:{postMessage(m){layers.push(JSON.parse(m))}}}};
window.native={id:'0x001c0123',title:'Chromium',class:'Chromium',active:true};
window.os2121={call:async(action,p={})=>{
    calls.push(action);
    switch(action){
    case 'state.get':return {workspace:'chatgpt',onboarded:true,pins:[],customApps:[],layout:['calculator']};
    case 'settings.awareness':return true;
    case 'system.status':return {online:true,volume:55,brightness:65,display:{}};
    case 'apps.launch':return {window:native};
    case 'windows.list':return [native];
    case 'screen.status':return {mode:'',remaining:0};
    case 'agents.status':return {chatgpt:{installed:true,connected:true,account:'cafebabecafebabecafebabe',accounts:[]}};
    case 'voice.inputs':return {sources:[]};
    case 'settings.set':return true;
    default:return [];
    }
}};"""


def exercise(browser, width, height, ratio):
    p = browser.new_page(viewport=dict(width=width, height=height), device_scale_factor=ratio)
    p.set_default_timeout(4500)
    errors = []
    p.on("pageerror", lambda error: errors.append(str(error)))
    p.add_init_script(bridge)
    p.goto(entry)
    p.wait_for_selector('[data-app="calculator"]')
    p.evaluate("window.oldPane=document.querySelector('.pane')")
    p.click("#hub")
    p.wait_for_function("()=>layers.at(-1)?.bounds")
    p.click("#hub")
    assert p.evaluate("oldPane.isConnected && !calls.includes('windows.desktop')")
    p.click("#hub")
    p.locator("#drawer").get_by_text("Chromium", exact=True).click()
    p.wait_for_function("()=>calls.includes('windows.place')")
    p.evaluate("window.live=document.querySelector('[data-native-window]');calls=[]; layers=[]")

    def check(name):
        p.wait_for_selector('#drawer[data-panel="' + name + '"]:visible')
        p.wait_for_function("""()=>{
            const loc=layers.at(-1)?.bounds;
            const r=document.querySelector('#drawer').getBoundingClientRect();
            return loc && [r.left/innerWidth,r.top/innerHeight,r.right/innerWidth,r.bottom/innerHeight]
              .every((n,i)=>Math.abs(n-loc[i])<.001)
        }""")
        assert p.evaluate("""()=>live.isConnected && !!live.offsetHeight &&
            document.querySelector('#app-title').textContent==='Chromium' &&
            !calls.some(a=>['windows.desktop','windows.minimize','windows.close'].includes(a))""")

    def closed():
        assert p.evaluate("document.querySelector('#drawer').hidden && layers.at(-1)?.bounds===null && live.isConnected")

    for button, panel in [("#hub", "hub"), ("#stack", "stack"), ("#hardware", "quick"),
                          ("#agent", "agents"), ("#chat-toggle", "chat"), ("#eye", "awareness"),
                          ("#mic", "voice"), ("#window-actions .split", "split")]:
        p.click(button)
        check(panel)
        p.click(button)
        closed()
        assert p.evaluate("layers.at(-1).focus===native.id")
    assert p.evaluate("!calls.includes('windows.place')")
    p.click("#hub")
    check("hub")
    p.fill("#drawer input[type=search]", "Quick settings")
    p.get_by_text("Quick settings", exact=True).click()
    check("quick")
    p.click("#stack")
    check("stack")
    p.keyboard.press("Escape")
    closed()
    p.keyboard.press("Control+k")
    check("hub")
    p.evaluate("magnesiumDismissPanel()")
    closed()
    assert not p.evaluate("layers.at(-1).focus")
    p.evaluate("for(let i=0;i<20;i++) document.querySelector('#hub').click()")
    p.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
    closed()
    p.click("#hardware")
    check("quick")
    p.set_viewport_size(dict(width=width - 100, height=height - 70))
    check("quick")
    p.click("#stack")
    check("stack")
    p.get_by_text("Show desktop", exact=True).click()
    p.wait_for_function("()=>calls.includes('windows.desktop')")
    assert p.evaluate("calls.filter(a=>a==='windows.desktop').length===1")
    assert not errors, errors
    print(f"Passed {width}×{height} at {ratio}×, 8 panel toggles, switching, Escape, outside focus, resize and explicit desktop.")
    p.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"),
                                     headless=True)
        for viewport in [(1280, 800, 1), (800, 600, 1.5), (2560, 1440, 2)]:
            exercise(browser, *viewport)
        browser.close()
