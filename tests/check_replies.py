"""Exercise the native chat markup with a mock bridge and Debian's local lexer."""
import os
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

shell=Path(os.environ.get('OS2121_SHELL',Path(__file__).resolve().parents[1]/'packages/shell/usr/share/os2121/shell'))
prompt='**Which settings?**'
answer="""## ⚙️ Settings

| Setting | Open | Change |
|---|:---:|---|
| 🖥️ Display | ✅ | ❌ Resolution |
| Appearance | ✅ | **Finish** and motion |
| Sound & network | ✅ | 🔊 Volume and mute |

### Examples

- Change volume to **30%**
- Open *Display*

ગુજરાતી ભાષા • हिन्दी भाषा • 👩🏽‍💻 • 🇮🇳

> Use the eye control to share the screen.

1. Open Files
2. Show Chats

5 < 7 & 8 > 4 &#x2705;

~~~text
<code> & **literal**
~~~

![remote](https://example.invalid/remote.jpg)
[bad link](javascript:alert(1))
<img src=x onerror="window.injected=true">

<script>window.injected=true</script>
"""

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True)
    p=browser.new_page(viewport={'width':1280,'height':840})
    p.set_default_timeout(4000)
    errors=[]
    p.on('pageerror',lambda error:errors.append(str(error)))
    p.on('request',lambda r:errors.append(r.url) if r.url.startswith('http') else None)
    lexer=shell/'../../javascript/marked/marked.min.js'
    if not lexer.exists():
        local=Path(os.environ.get('MARKED_PATH','/usr/share/javascript/marked/marked.min.js'))
        assert local.exists(),'Install libjs-marked or set MARKED_PATH'
        p.route('**/javascript/marked/marked.min.js',lambda route:route.fulfill(path=local))
    p.add_init_script("""window.turns=[]; window.os2121={call:async(action,x={})=>{
      switch(action){
       case 'state.get':return {workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[]};
       case 'agents.status':return {chatgpt:{connected:true,account:'a'.repeat(32),accounts:[]}};
       case 'system.status':return {display:{},online:true};
       case 'chat.ask':turns.push({prompt:x.text,reply:answer});return {answer,file:'turn.md'};
       case 'chat.load':return turns.slice();
       case 'files.list':return [{name:'Conversations.json',size:744},{name:'turn.md',size:712}];
       case 'files.transcript':return {title:'History test',messages:[{role:'assistant',text:answer}]};
       case 'files.preview':return {kind:'text',text:answer};
       case 'notes.list':case 'notes.index':case 'chat.tasks':case 'projects.list':case 'history.list':
       case 'chat.list':case 'windows.list':return [];
       default:return true;
      }
    }}""")
    p.goto((shell/'index.html').as_uri())
    p.evaluate('s=>window.answer=s',answer)
    p.fill('#command',prompt)
    p.press('#command','Enter')
    p.wait_for_selector('.turns .reply h4')
    assert p.locator('.turns .turn-text').first.text_content()==prompt
    assert p.locator('.turns .turn-text').first.locator('strong').count()==0
    reply=p.locator('.turns .reply')
    assert reply.locator('h4').text_content()=='⚙️ Settings'
    assert reply.locator('tbody tr').count()==3 and reply.locator('th').count()==3
    assert reply.locator('td strong').text_content()=='Finish'
    assert reply.locator('ul li').count()==reply.locator('ol li').count()==2
    assert reply.locator('blockquote').count()==1 and reply.locator('em').count()==1
    assert reply.locator('pre code').text_content()=='<code> & **literal**'
    assert '5 < 7 & 8 > 4 ✅' in reply.text_content()
    assert reply.locator('a,img,script,iframe,button').count()==0
    assert not p.evaluate('window.injected')
    assert p.evaluate('answer===turns[0].reply')
    glyphs=reply.locator('.reply-emoji').all_text_contents()
    assert all(x in glyphs for x in ('⚙️','👩🏽‍💻','🇮🇳','❌','🔊','🖥️'))
    p.evaluate('document.fonts.ready')
    if os.environ.get('PREVIEW'):
        p.locator('#drawer').screenshot(path=os.environ['PREVIEW'])
    cdp=p.context.new_cdp_session(p)
    cdp.send('DOM.enable')
    cdp.send('CSS.enable')
    doc=cdp.send('DOM.getDocument')['root']['nodeId']
    nodes=cdp.send('DOM.querySelectorAll',dict(nodeId=doc,selector='.reply-emoji,.reply p'))['nodeIds']
    fonts={f['familyName'] for n in nodes for f in cdp.send('CSS.getPlatformFontsForNode',dict(nodeId=n))['fonts'] if f['glyphCount']}
    print('Rendered fonts',sorted(fonts),flush=True)
    assert {'Noto Color Emoji','Noto Sans Gujarati','Noto Sans Devanagari'}<=fonts
    for w,h,finish in [(800,600,'magnesium'),(1728,1084,'space'),(1280,800,'snow')]:
        p.locator('#chat-toggle').click()
        p.set_viewport_size({'width':w,'height':h})
        p.evaluate('f=>document.documentElement.dataset.finish=f',finish)
        p.locator('#chat-toggle').click()
        reply.wait_for()
        assert p.evaluate("""()=>['#drawer','.turns','.reply'].every(selector=>{
          const el=document.querySelector(selector);return el.scrollWidth<=el.clientWidth+1})""")
        assert p.evaluate("""()=>Math.abs(document.querySelector('.turns article:last-child').getBoundingClientRect().top-
          document.querySelector('.turns').getBoundingClientRect().top)<2""")
    p.get_by_text('Saved chats',exact=True).click()
    p.get_by_text('turn.md',exact=True).click()
    p.wait_for_selector('.textpreview.reply table')
    p.get_by_text('Back to folder',exact=True).click()
    p.get_by_text('Conversations.json',exact=True).click()
    p.wait_for_selector('.transcript-turn .reply table')
    assert p.evaluate("""()=>{const s='*'.repeat(66000);return MagReply.render(s).textContent===s}""")
    assert p.evaluate("""()=>{window.marked=undefined;return MagReply.render(answer).textContent===answer}""")
    assert not errors,errors
    browser.close()
    print('Passed desktop reply, three viewport sizes, emoji, Hindi, Gujarati, saved, imported and plain fallback.')
