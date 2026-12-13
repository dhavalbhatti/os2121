"""Offline Chromium fixtures. Candidate CSS is data and has no bridge or resources."""
import base64
import html
import json
from pathlib import Path
import re
import secrets
import subprocess
import tempfile

SIZES=((800,600),(1440,900),(2560,1440))
APPS=('desktop','files','notes','word','settings','calculator','history','library','store','builder')
CHROME='/usr/lib/chromium/chromium'
BRIDGE="""
window.failures=[];
window.addEventListener('error',()=>failures.push('renderer error'));
window.addEventListener('unhandledrejection',()=>failures.push('request error'));
window.os2121={call:async a=>{
  switch(a){
    case 'state.get':return {workspace:'chatgpt',onboarded:true,layout:[],pins:[],customApps:[]};
    case 'agents.status':return {chatgpt:{connected:true,account:'a'.repeat(32),accounts:[],installed:true}};
    case 'system.status':return {display:{},online:false};
    case 'security.summary':return {level:'normal'};
    case 'screen.status':return {remaining:0};
    case 'settings.awareness':return true;
    case 'files.index':return {items:[]};
    case 'browser.status':return {state:'off'};
    case 'state.set':return true;
    default:return [];
  }
}};
"""
RUN="""
window.addEventListener('load',async()=>{
  try{
    const rows=[];
    for(const app of APPS){
      if(app!=='desktop')await magnesiumAgentLayout('chatgpt',[app]);
      await new Promise(done=>setTimeout(done,30));
      const pane=document.querySelector('#panes .pane[data-active=true]');
      if(app!=='desktop'&&(!pane||pane.dataset.app!==app||!pane.querySelector('.appbody,.single,.word-app,.appgrid')))
        throw Error('Missing '+app);
      const m=MagComputer.measure(pane);
      if(m.screen!=='Eclipse')throw Error('Missing shell');
      const g=m.geometry;
      rows.push({app,issues:m.issues,bar:g.bar?.w,orb:g.orb?.w,logo:g.logo?.x,
        rail:g.footer?.h,content:g.body?.x,padding:g.body?.padding,heading:g.title?.font,logoFont:g.logo?.font,gaps:m.gaps});
    }
    parent.postMessage({rows,failures},'*');
  }catch(e){parent.postMessage({error:String(e)},'*')}
});
"""


def b64(text):
    return base64.b64encode(text.encode()).decode('ascii')


def fixture(root,styles,nonce):
    index=(root/'index.html').read_text()
    # Only installed scripts are executed. Styles never enter a markup or script literal.
    body=index.split('<body>',1)[1].split('</body>',1)[0]
    scripts=re.findall(r'<script defer src="([a-z-]+\.js)"',index)
    sheets=re.findall(r'<link href="([a-z-]+\.css)"',index)
    css='\n'.join(styles.get(f,(root/f).read_text()) for f in sheets)
    js="const css=document.createElement('style');css.textContent=new TextDecoder().decode(Uint8Array.from(atob('"+b64(css)+"'),c=>c.charCodeAt(0)));document.head.append(css);"
    items=[js,BRIDGE]+[(root/f).read_text() for f in scripts]+['const APPS='+json.dumps(APPS)+';'+RUN]
    tags=''.join('<script nonce="'+nonce+'">'+s.replace('</script','<\\/script')+'</script>' for s in items)
    return '<!doctype html><html data-finish="magnesium"><head><meta charset="utf-8"></head><body>'+body+tags+'</body></html>'


def page(root,styles):
    nonce=secrets.token_hex(20)
    policy="default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'unsafe-inline'; frame-src 'self' about:; base-uri 'none'; form-action 'none'"
    docs=[b64(fixture(root,s,nonce)) for s in ({},styles)] if styles else [b64(fixture(root,{},nonce))]
    code="""
    const sizes=SIZES,fixtures=DOCS,records=[],pending=new Map();
    window.addEventListener('message',e=>{
      if(!pending.has(e.source))return;
      records[pending.get(e.source)]=e.data;
      pending.delete(e.source);
      if(!pending.size){
        const output=document.createElement('pre');
        output.id='measurements';output.textContent=JSON.stringify(records);
        document.documentElement.replaceChildren(output);
      }
    });
    for(const doc of fixtures)for(const [w,h] of sizes){
      const f=document.createElement('iframe');
      f.setAttribute('sandbox','allow-scripts');
      f.width=w;f.height=h;
      f.srcdoc=new TextDecoder().decode(Uint8Array.from(atob(doc),c=>c.charCodeAt(0)));
      document.body.append(f);pending.set(f.contentWindow,pending.size);
    }
    """.replace('SIZES',json.dumps(SIZES)).replace('DOCS',json.dumps(docs))
    return ('<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+
            policy+'"></head><body><script nonce="'+nonce+'">'+code+'</script></body></html>')


def render(document):
    with tempfile.TemporaryDirectory(prefix='magnesium-ui-') as d:
        root=Path(d)
        sample=root/'fixture.html'
        sample.write_text(document)
        cmd=[CHROME,'--headless','--disable-extensions','--disable-background-networking','--disable-sync',
             '--disable-gpu','--no-first-run','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND',
             '--user-data-dir='+str(root/'profile'),'--virtual-time-budget=3000','--dump-dom',sample.as_uri()]
        env=dict(PATH='/usr/bin:/bin',HOME=d,LANG='C.UTF-8',XDG_CONFIG_HOME=d,XDG_CACHE_HOME=d)
        # Stay in the broker's process group so Stop also terminates this test.
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env) as proc:
            try:
                output,_=proc.communicate(timeout=28)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise ValueError('The isolated test timed out.') from None
        match=re.search(r'<pre id="measurements">([^<]+)</pre>',output.decode('utf-8','replace'))
        if proc.returncode or not match:raise ValueError('The isolated browser test did not complete.')
        return json.loads(html.unescape(match[1]))


def compare(root,styles):
    records=render(page(root,styles))
    n=len(SIZES)
    if len(records)!=(2 if styles else 1)*n or any(r.get('failures') or [i['app'] for i in r.get('rows',[])]!=list(APPS) for r in records):
        raise ValueError('A preview app did not render. No patch exported.')
    reports=[]
    regressions=[]
    for size,a,b in zip(SIZES,records[:n],records[-n:]):
        changes=[]
        for old,new in zip(a['rows'],b['rows']):
            for issue in set(new['issues'])-set(old['issues']):
                regressions.append([size,new['app'],issue])
            if old!=new or old['issues'] or new['app']=='desktop':
                changes.append(dict(app=old['app'],before=old,after=new if new!=old else 'unchanged'))
        reports.append(dict(viewport=size,measurements=changes))
    return dict(views=n*len(APPS),renderer='Chromium with synthetic data',reports=reports,regressions=regressions)
