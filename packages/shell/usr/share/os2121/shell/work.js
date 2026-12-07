'use strict';
window.MagWork = (() => {
  const folders=['Projects','Downloads','Shared','Generated','Chats'];
  let folder='Projects',fileName='',fileText=null,fileType='',lastCsv=null,selected=new Set(),selectionInit=false;
  let notebook=null,noteRevision=0,savedRevision=0,noteTimer,noteWrite=Promise.resolve(),noteError='',selectedNote=null;
  const supportedKinds={checklist:'Checklist',counter:'Counter',timer:'Countdown'};
  let builderTab='Create';
  const calcState={input:'',output:''};
  function layout(root,c,app,sections,active,choose) {
    const {el,button}=c, grid=el('div',null,'appgrid'), nav=el('nav',null,'appnav'), body=el('div',null,'appbody');
    root.replaceChildren(grid);grid.append(nav,body);nav.ariaLabel=app+' navigation';nav.append(el('h3',app));
    for(const item of sections){const [id,name]=Array.isArray(item)?item:[item,item];const b=button(name,()=>choose(id),'');b.setAttribute('aria-current',String(id===active));nav.append(b)}
    return body;
  }
  function unit(root,c,ttl,kicker){root.replaceChildren();const b=c.el('div',null,'single');root.append(b);c.title(b,ttl,kicker);return b}
  const fmt=v=>Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
  const fileSize=v=>Number(v)>=1048576?(Number(v)/1048576).toFixed(1)+' MB':Number(v)>=1024?Math.round(Number(v)/1024)+' KB':Number(v)+' B';
  function clearFile(){fileName='';fileText=null;fileType='';lastCsv=null;selectionInit=false;selected.clear()}
  function parseCsv(text){
    const out=[];let row=[],value='',quoted=false;
    for(let i=0;i<text.length;i++){const ch=text[i];
      if(quoted){if(ch==='"'&&text[i+1]==='"'){value+='"';i++}else if(ch==='"')quoted=false;else value+=ch;continue}
      if(ch==='"'&&!value){quoted=true;continue}if(ch===','){row.push(value);value='';continue}
      if(ch==='\n'||ch==='\r'){if(ch==='\r'&&text[i+1]==='\n')i++;row.push(value);out.push(row);row=[];value='';continue}value+=ch
    }
    if(quoted)throw new Error('This CSV contains an unclosed quoted value. Open the original to inspect it.');
    if(value||row.length){row.push(value);out.push(row)}return out;
  }
  function dateTime(v){if(!v)return '';const parsed=new Date(typeof v==='number'&&v<1e12?v*1000:v);return Number.isNaN(+parsed)?String(v):parsed.toLocaleString()}
  async function files(root,c){
    const copyFolder=folder;const body=layout(root,c,'Files',folders,folder,id=>{folder=id;clearFile();c.refresh()});
    if(fileName){await fileView(body,c);return}
    c.title(body,folder,'Files');body.append(c.group(c.button('Import file',async()=>{await c.call('files.import',{location:folder});c.refresh()}),c.button('File manager',()=>c.launch('files'))));
    const entries=await c.call('files.list',{location:folder});if(!body.isConnected||copyFolder!==folder)return;
    if(!entries.length){body.append(c.el('p',folder==='Chats'?'Saved conversations and exports placed here are available offline.':'This folder is empty.','empty'));return}
    for(const item of entries){const action=async()=>{if(item.isDir||!(/\.(csv|txt|md|json|log)$/i.test(item.name))||item.size>1048576){await c.call('files.open',{location:folder,name:item.name});return}
        const result=await c.call('files.read',{location:folder,name:item.name});if(copyFolder!==folder||!body.isConnected)return;
        if(typeof result?.text!=='string')throw new Error('The file could not be read as text.');
        clearFile();fileName=item.name;fileText=result.text;fileType=item.name.toLowerCase().endsWith('.csv')?'csv':'text';c.refresh()};
      body.append(c.list(item.name,item.isDir?'Folder':fileSize(item.size),action))}
  }
  function clipboard(text){
    const node=document.createElement('textarea');node.value=text;node.style.position='fixed';node.style.opacity='0';document.body.append(node);node.focus();node.select();const ok=document.execCommand('copy');node.remove();if(!ok)throw new Error('Clipboard unavailable. Select and copy the text manually.');
  }
  function csvValue(cell){const v=String(cell);return /[,"\r\n]/.test(v)?'"'+v.replaceAll('"','""')+'"':v}
  function selectedText(){return lastCsv?[lastCsv[0]||[],...Array.from(selected).sort((a,b)=>a-b).map(i=>lastCsv[i])].map(r=>r.map(csvValue).join(',')).join('\n'):fileText}
  async function fileView(b,c){
    c.title(b,fileName,folder);const actions=c.group(c.button('Back to folder',()=>{clearFile();c.refresh()}),c.button('Open original',()=>c.call('files.open',{location:folder,name:fileName})),c.button('Export copy',()=>c.call('files.export',{location:folder,name:fileName})));
    b.append(actions);if(fileType!=='csv'){b.append(c.el('pre',fileText,'textpreview'));return}
    if(!lastCsv)lastCsv=parseCsv(fileText.replace(/^\uFEFF/,''));
    if(!lastCsv.length){b.append(c.el('p','This CSV has no rows.','empty'));return}
    const headers=lastCsv[0],total=lastCsv.length-1;
    if(!selectionInit){selected.clear();selectionInit=true}
    const summary=c.el('p');summary.setAttribute('aria-live','polite');const viewport=c.el('div',null,'tablewrap'),table=c.el('table'),thead=c.el('thead'),tbody=c.el('tbody'),header=c.el('tr');const master=c.el('input');master.type='checkbox';master.ariaLabel='Select all rows';
    const masterCell=c.el('th');masterCell.append(master);header.append(masterCell);for(const field of headers)header.append(c.el('th',field));thead.append(header);table.append(thead,tbody);viewport.append(table);
    let rendered=0;const more=c.button('Show more rows',()=>addRows());
    function totals(){const stats=[];for(let j=0;j<headers.length;j++){let sum=0, valid=0, bad=false;for(const idx of selected){const v=(lastCsv[idx][j]||'').trim();if(!v)continue;if(!/^-?\d+(\.\d+)?$/.test(v)){bad=true;break}sum+=Number(v);valid++}if(valid&&!bad)stats.push(headers[j]+' '+fmt(sum))}
      return selected.size+' of '+total+' rows selected'+(stats.length?' · '+stats.join(' · '):'')}
    function update(){summary.textContent=totals();master.checked=total>0&&selected.size===total;master.indeterminate=selected.size>0&&selected.size<total;for(const input of tbody.querySelectorAll('input'))input.checked=selected.has(Number(input.value));share.disabled=save.disabled=selected.size===0}
    function addRows(){const end=Math.min(total,rendered+80);for(let i=rendered+1;i<=end;i++){const tr=c.el('tr'), check=c.el('input');check.type='checkbox';check.value=String(i);check.ariaLabel='Select row '+i;check.checked=selected.has(i);check.onchange=()=>{if(check.checked)selected.add(i);else selected.delete(i);update()};const td=c.el('td');td.append(check);tr.append(td);for(let j=0;j<headers.length;j++)tr.append(c.el('td',lastCsv[i][j]||''));tbody.append(tr)}rendered=end;more.hidden=rendered>=total}
    const share=c.button('Copy selected rows',()=>{clipboard(selectedText());c.notify('Selected rows copied. Paste them into the destination you choose.')}),save=c.button('Save totals to Notes',async()=>{await c.call('notes.save',{title:fileName+' · totals',text:totals()+'\nSource: '+fileName});c.notify('Totals saved to Notes.')});
    master.onchange=()=>{selected.clear();if(master.checked)for(let i=1;i<=total;i++)selected.add(i);update()};
    const choices=[share,save];if(c.state.workspace)choices.push(c.button('Open '+c.provider(),()=>c.launch(c.state.workspace)));
    b.append(c.group(...choices),summary,viewport,more);addRows();update();
  }
  function noteStatus(){const n=document.querySelector('[data-note-status]');if(n)n.textContent=noteError||(!notebook?'':savedRevision<noteRevision?'Saving…':'Saved')}
  function forgetNote(){notebook=null;selectedNote=null;noteRevision=savedRevision=0;noteError=''}
  async function saveNote(c){
    clearTimeout(noteTimer);
    noteWrite=noteWrite.catch(()=>{}).then(async()=>{
      if(!notebook||savedRevision>=noteRevision)return;const rev=noteRevision, live=notebook;
      const saved=await c.call('notes.save',{...(live.id?{id:live.id}:{}),title:live.title||'Untitled',text:live.text});
      if(live===notebook){live.id=saved.id;selectedNote=saved.id;savedRevision=rev;noteError='';noteStatus();if(c.state.lastNote!==saved.id)await c.setting('lastNote',saved.id)}
    }).catch(e=>{noteError='Save failed';noteStatus();throw e});
    return noteWrite;
  }
  async function notes(root,c){
    const existing=await c.call('notes.list');if(!root.isConnected)return;
    if(!notebook){const match=existing.find(n=>n.id===(selectedNote||c.state.lastNote))||existing[0];notebook=match?{id:match.id,title:match.title,text:match.text}: {title:'',text:''};selectedNote=notebook.id||null;noteRevision=savedRevision=0}
    const b=layout(root,c,'Notes',existing.map(n=>[n.id,n.title||'Untitled']),selectedNote,async id=>{await saveNote(c);forgetNote();selectedNote=id;await c.setting('lastNote',id);c.refresh()});c.title(b,'Editor','Notes');
    const status=c.el('span','Saved','muted');status.dataset.noteStatus='';const create=c.button('New note',async()=>{await saveNote(c);forgetNote();notebook={title:'',text:''};c.refresh()}), exp=c.button('Export',async()=>{await saveNote(c);if(notebook?.id)await c.call('notes.export',{id:notebook.id});else c.notify('Write a note before exporting it.')}), save=c.button('Save',async()=>{await saveNote(c);c.refresh()});
    b.append(c.group(create,save,exp,status));const input=c.el('input',null,'note-title'),area=c.el('textarea',null,'editor');input.ariaLabel='Note title';input.placeholder='Untitled';input.value=notebook.title;area.ariaLabel='Note text';area.placeholder='Start writing…';area.value=notebook.text;b.append(input,area);
    function change(){notebook.title=input.value;notebook.text=area.value;noteRevision++;noteError='';noteStatus();clearTimeout(noteTimer);noteTimer=setTimeout(()=>saveNote(c).catch(e=>c.notify(e.message)),380)}
    input.oninput=change;area.oninput=change;input.onblur=area.onblur=()=>{if(savedRevision<noteRevision)saveNote(c).catch(e=>c.notify(e.message))};noteStatus()
  }
  function timeAgo(v){return dateTime(v)}
  async function history(root,c){
    const b=unit(root,c,'What changed?','Activity');b.append(c.button('Refresh',()=>c.refresh()));const list=await c.call('history.list');if(!b.isConnected)return;
    if(!list.length)b.append(c.el('p','Desktop actions appear here as you use Magnesium.','empty'));
    for(const item of list){const row=c.el('div',null,'event');row.append(c.el('div',item.action),c.el('p',[item.detail,timeAgo(item.time)].filter(Boolean).join(' · ')));b.append(row)}
  }
  // Expressions use a closed arithmetic grammar. No JavaScript evaluation.
  function calculate(text){
    let at=0;function skip(){while(/\s/.test(text[at]||'!'))at++}function take(ch){skip();if(text[at]!==ch)return false;at++;return true}
    function atom(){skip();if(take('-'))return -atom();if(take('+'))return atom();if(take('(')){const n=expr();if(!take(')'))throw Error('Close the parenthesis.');return n}
      const m=/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?/i.exec(text.slice(at));if(!m)throw Error('Enter a number or a parenthesized expression.');at+=m[0].length;return Number(m[0])}
    function product(){let n=atom();for(;;){if(take('*'))n*=atom();else if(take('/'))n/=atom();else return n}}
    function expr(){let n=product();for(;;){if(take('+'))n+=product();else if(take('-'))n-=product();else return n}}
    const n=expr();skip();if(at!==text.length||!Number.isFinite(n))throw Error('This expression has no finite result.');return String(Number(n.toPrecision(14)))
  }
  function calculator(root,c){
    const b=unit(root,c,'Calculator','Tools'), input=c.el('input'),result=c.el('h3',calcState.output);input.ariaLabel='Arithmetic expression';input.placeholder='0';input.value=calcState.input;
    result.setAttribute('aria-live','polite');b.append(input,c.group(result));const keys=c.el('div',null,'calc');b.append(keys);
    function enter(key){if(key==='='){try{calcState.output=calculate(input.value)}catch(e){calcState.output=e.message}result.textContent=calcState.output}
      else{if(key==='Clear'){input.value='';calcState.output='';result.textContent=''}else{input.value+=key}calcState.input=input.value}}
    for(const k of ['7','8','9','/','4','5','6','*','1','2','3','-','0','.','=','+','(',')','Clear'])keys.append(c.button(k,()=>enter(k),''));
    input.oninput=()=>calcState.input=input.value;input.onkeydown=e=>{if(e.key==='Enter')enter('=')};
  }
  function sanitizeRecipe(obj){
    if(!obj||typeof obj!=='object'||!Object.hasOwn(supportedKinds,obj.kind))throw Error('Choose a supported app type.');
    const name=String(obj.name||'').trim().slice(0,64);if(!name)throw Error('Enter an app name.');
    const labels=(Array.isArray(obj.items)?obj.items:[]).slice(0,80).map(x=>String(x).trim().slice(0,150)).filter(Boolean);
    const mins=Math.min(720,Math.max(1,Number.parseInt(obj.minutes,10)||25));
    return {id:'custom-'+crypto.getRandomValues(new Uint32Array(2)).join('-'),kind:obj.kind,name,items:labels,minutes:mins}
  }
  async function builder(root,c){
    const b=layout(root,c,'App Builder',['Create','Import','Your apps'],builderTab,t=>{builderTab=t;c.refresh()});c.title(b,builderTab,'App Builder');
    if(builderTab==='Your apps'){if(!c.state.customApps?.length)b.append(c.el('p','Your saved apps appear here and in the Hub.','empty'));for(const a of c.state.customApps||[])b.append(c.list(a.name,supportedKinds[a.kind],()=>c.app(a.id)));return}
    async function add(obj){const app=sanitizeRecipe(obj);if((c.state.customApps||[]).length>=100)throw Error('Your app library is full.');await c.setting('customApps',[...(c.state.customApps||[]),app]);await c.app(app.id)}
    if(builderTab==='Import'){b.append(c.el('p','Paste a JSON recipe from your agent. Supported kinds are checklist, counter and timer. A recipe contains a name, kind and optional items or minutes.'));const area=c.el('textarea',null,'editor');area.ariaLabel='App recipe JSON';b.append(area,c.group(c.button('Install recipe',()=>add(JSON.parse(area.value)),'primary'),c.button('Copy recipe format',()=>{clipboard('Create a JSON object with name (string), kind (checklist, counter, or timer), optional items (array of strings), and optional minutes (integer). Output only JSON.');c.notify('Recipe format copied.')})));return}
    const name=c.el('input'),items=c.el('textarea'),minutes=c.el('input');name.placeholder='App name';name.ariaLabel='App name';items.placeholder='One item per line';items.ariaLabel='Checklist items';minutes.type='number';minutes.min='1';minutes.max='720';minutes.value='25';minutes.ariaLabel='Minutes';
    let type='checklist';const input=c.pick(supportedKinds,type,v=>{type=v;items.hidden=v!=='checklist';minutes.hidden=v!=='timer'});input.ariaLabel='App type';minutes.hidden=true;
    b.append(c.group(name,input),items,minutes,c.group(c.button('Create app',()=>add({name:name.value,kind:type,items:items.value.split('\n'),minutes:minutes.value}),'primary')));
  }
  async function custom(id,root,c){
    const recipe=c.state.customApps.find(a=>a.id===id);if(!recipe)throw Error('App unavailable.');const b=unit(root,c,recipe.name,supportedKinds[recipe.kind]);let data=c.state.appData?.[id]||{};
    async function write(delta){data={...data,...delta};await c.setting('appData',{...(c.state.appData||{}),[id]:data})}
    if(recipe.kind==='checklist'){const labels=[...recipe.items,...(data.added||[])];for(const [i,text] of labels.entries()){const ch=c.el('input');ch.type='checkbox';ch.checked=(data.done||[]).includes(i);ch.ariaLabel=text;ch.onchange=c.invoke(async()=>{const done=new Set(data.done||[]);ch.checked?done.add(i):done.delete(i);await write({done:[...done]})});b.append(c.field(text,'',ch))}
      const inp=c.el('input');inp.ariaLabel='New item';inp.placeholder='New item';b.append(c.group(inp,c.button('Add item',async()=>{const v=inp.value.trim().slice(0,150);if(!v)return;await write({added:[...(data.added||[]),v]});c.refresh()})))}
    if(recipe.kind==='counter'){const value=c.el('h2',Number(data.value)||0);b.append(value,c.group(...[-1,1].map(n=>c.button(n<0?'Decrease':'Increase',async()=>{await write({value:(Number(data.value)||0)+n});value.textContent=data.value}))))}
    if(recipe.kind==='timer'){const label=c.el('h2');b.append(label);function clock(){const s=data.end?Math.max(0,Math.ceil((data.end-Date.now())/1000)):recipe.minutes*60;label.textContent=String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}
      clock();const interval=setInterval(()=>{if(!label.isConnected){clearInterval(interval);return}clock()},500);b.append(c.group(c.button('Start',async()=>{await write({end:Date.now()+recipe.minutes*60000});clock()}),c.button('Reset',async()=>{await write({end:0});clock()})))}
  }
  async function render(id,root,c){try{if(id==='files')await files(root,c);else if(id==='notes')await notes(root,c);else if(id==='history')await history(root,c);else if(id==='calculator')calculator(root,c);else if(id==='builder')await builder(root,c);else await custom(id,root,c)}
    catch(e){if(root.isConnected){const b=unit(root,c,'Could not open this view','Magnesium');b.append(c.el('p',e.message),c.group(c.button('Try again',()=>c.refresh()),c.button('Files',()=>{clearFile();return c.app('files')})))}}}
  return {render,parseCsv,calculate,sanitizeRecipe};
})();
