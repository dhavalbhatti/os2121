'use strict';
window.MagWork = (() => {
  const folders=['Projects','Downloads','Shared','Generated','Chats'];
  let folder='Projects',directory='',fileName='',fileText=null,fileType='',lastCsv=null,selected=new Set(),selectionInit=false;
  let documentPreview=null,editingFile=false,draftWrite=Promise.resolve();
  const liveDrafts=new Map();
  let notebook=null,noteRevision=0,savedRevision=0,noteTimer,noteWrite=Promise.resolve(),noteError='',selectedNote=null;
  const supportedKinds={checklist:'Checklist',counter:'Counter',timer:'Countdown',pad:'Writing pad',tracker:'Record tracker'};
  const extensions={wordCount:'Word count',readingTime:'Reading time'};
  let extensionTab='Browse', libraryTab='All', activityTab='All', notesTrash=false;
  let conversationIndex=null, conversationMode=false, appWrite=Promise.resolve();
  let builderTab='Create';
  const calcState={input:'',output:''};
  function layout(root,c,app,sections,active,choose) {
    const {el,button}=c, grid=el('div',null,'appgrid'), nav=el('nav',null,'appnav'), body=el('div',null,'appbody');
    root.replaceChildren(grid);grid.append(nav,body);nav.ariaLabel=app+' navigation';nav.append(el('h3',app));
    for(const item of sections){const [id,name]=Array.isArray(item)?item:[item,item];const b=button(name,()=>choose(id),'');if(typeof id==='string'&&['Files','Library','Activity','Extensions','App Builder'].includes(app)&&!(app==='Files'&&fileName))
        b.dataset.computer=String(id).toLowerCase().replace(/[^a-z]+/g,'-');
      b.setAttribute('aria-current',String(id===active));nav.append(b)}
    return body;
  }
  function unit(root,c,ttl,kicker){root.replaceChildren();const b=c.el('div',null,'single');root.append(b);c.title(b,ttl,kicker);return b}
  const fmt=v=>Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
  const fileSize=v=>Number(v)>=1048576?(Number(v)/1048576).toFixed(1)+' MB':Number(v)>=1024?Math.round(Number(v)/1024)+' KB':Number(v)+' B';
  function clearFile(){conversationIndex=null;conversationMode=false;fileName='';fileText=null;fileType='';documentPreview=null;editingFile=false;lastCsv=null;selectionInit=false;selected.clear()}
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
    const copyFolder=folder,sub=directory;const body=layout(root,c,'Files',folders,folder,id=>{folder=id;directory='';clearFile();c.refresh()});
    if(fileName){
      const name=fileName,location=folder;
      if(folder==='Chats' && name.toLowerCase().endsWith('.json') && (conversationMode||!documentPreview)){
        try {
          const data=await c.call('files.transcript',{location,directory:sub,name,index:conversationIndex});
          if(!body.isConnected||name!==fileName||folder!==location)return;
          conversationMode=true;
          drawTranscript(body,c,name,data,sub);return;
        } catch(error){
          if(!body.isConnected||name!==fileName||folder!==location)return;
          if(conversationMode){c.title(body,name,'Chats');body.append(c.el('p',error.message),c.button('Back to conversations',()=>{conversationIndex=null;c.refresh()}));return}
          // Ordinary JSON files in Chats still open in the standard text reader.
        }
      }
      if(!documentPreview){
        try {const result=await c.call('files.preview',{location,directory:sub,name});
          if(!body.isConnected||fileName!==name||folder!==location)return;
          documentPreview=result;fileType=result.kind;fileText=result.text??null;editingFile=Boolean(result.draft);
        } catch(e){
          if(!body.isConnected||fileName!==name||folder!==location)return;
          c.title(body,name,location);body.append(c.el('p',e.message),c.group(c.button('Back to folder',()=>{clearFile();c.refresh()}),c.button('Open original',()=>c.call('files.open',{location,directory:sub,name}))));return
        }
      }
      await fileView(body,c);return
    }
    c.title(body,sub?sub.split('/').at(-1):folder,sub?[folder,...sub.split('/').slice(0,-1)].join(' / '):'Files');
    const toolbar=c.group();
    if(sub)toolbar.append(c.button('Up one folder',()=>{directory=sub.split('/').slice(0,-1).join('/');clearFile();c.refresh()}));
    toolbar.append(c.button('Import file',async()=>{await c.call('files.import',{location:copyFolder,directory:sub});c.refresh()}),c.button('New folder',()=>{
      if(body.querySelector('.new-folder'))return;
      const form=c.el('form',null,'toolbar new-folder'),input=c.el('input'),save=c.el('button','Create','primary');
      input.ariaLabel='Folder name';input.placeholder='Folder name';input.required=true;save.type='submit';
      form.append(input,save,c.button('Cancel',()=>form.remove()));toolbar.after(form);input.focus();
      form.onsubmit=e=>{e.preventDefault();if(save.disabled)return;save.disabled=true;
        c.call('files.mkdir',{location:copyFolder,directory:sub,name:input.value.trim()}).then(()=>c.refresh(),e=>{save.disabled=false;c.notify(e.message)})}
    }));body.append(toolbar);
    if(folder==='Chats'&&!sub){
      const id=c.state.workspace;
      const tools=c.group(c.button('Import chat export…',()=>c.launch('chat-archive')),c.button('Refresh',()=>c.refresh()));
      if(id)tools.append(c.button('Open '+c.provider()+' history',()=>c.launch(id)));
      body.append(tools,c.el('p','Desktop chats are saved automatically. Import a web export once, or drop it into Chats / Inbox for the next sign-in.','drawer-note'));
      if(id){
        const saved=await c.call('chat.list',{provider:id});
        if(!body.isConnected)return;
        if(saved.length){
          body.append(c.el('h3','Continue with '+c.provider()));
          for(const t of saved)body.append(c.list(t.title,dateTime(t.created),()=>MagChat.resume(c,t.session)));
        }
      }
      body.append(c.el('h3','Local files'));
    }
    const entries=await c.call('files.list',{location:copyFolder,directory:sub});if(!body.isConnected||copyFolder!==folder||directory!==sub)return;
    if(!entries.length){body.append(c.el('p',folder==='Chats'?'Saved conversations and exports placed here are available offline.':'This folder is empty.','empty'));return}
    toolbar.append(c.button('Create ZIP…',()=>zipSelection(body,c,copyFolder,sub,entries)));
    // Keep opening and repainting large folders bounded. Load the next
    // block just before it enters view, with a keyboard fallback.
    let next=0,observer;
    const more=c.button('Show more files',appendRows);
    body.append(more);
    function appendRows(){
      if(!more.isConnected){observer?.disconnect();return}
      const rows=document.createDocumentFragment(),end=Math.min(entries.length,next+100);
      // Group rows so WebKit can skip layout and painting outside the viewport.
      // Keep the native tab order and a stable scroll range for every group.
      while(next<end){
        const block=c.el('div',null,'file-rows'),until=Math.min(next+20,end);
        block.style.setProperty('--count',String(until-next));
        while(next<until){
          const item=entries[next++];
          const button=c.list(item.name,item.isDir?'Folder':fileSize(item.size),async()=>{
            if(item.isDir){directory=[sub,item.name].filter(Boolean).join('/');clearFile();c.refresh();return}
            clearFile();fileName=item.name;c.refresh()
          });
          button.title=item.name;
          block.append(button);
        }
        rows.append(block);
      }
      const focused=document.activeElement===more,first=focused&&rows.querySelector('button');
      more.before(rows);
      if(next>=entries.length){observer?.disconnect();more.remove()}
      else if(observer){
        // A second jump to the end can happen before the observer has seen
        // the marker leave view. Re-arm it for the newly appended block.
        observer.unobserve(more);observer.observe(more);
      }
      if(focused)first?.focus();
    }
    appendRows();
    if(more.isConnected&&window.IntersectionObserver){
      observer=new IntersectionObserver(changes=>{
        if(!more.isConnected)observer.disconnect();
        else if(changes.some(change=>change.isIntersecting))appendRows();
      },{root:body.closest('.pane-content'),rootMargin:'600px 0px'});
      observer.observe(more);
    }
  }
  function zipSelection(body,c,location,sub,entries){
    body.replaceChildren();
    c.title(body,'Create ZIP',[location,sub].filter(Boolean).join(' / '));
    const chosen=new Set(),name=c.el('input');
    name.value='Archive.zip';name.ariaLabel='ZIP filename';name.maxLength=200;
    const save=c.button('Create ZIP',async()=>{
      save.disabled=true;
      try{
        const archive=await c.call('files.createZip',{location,directory:sub,name:name.value.trim(),items:[...chosen]});
        if(body.isConnected)c.refresh();
        c.notify('Created '+archive+'.');
      }finally{save.disabled=!chosen.size}
    },'primary');
    save.disabled=true;
    body.append(c.group(name,save,c.button('Cancel',()=>c.refresh())));
    for(const item of entries){
      const box=c.el('input');box.type='checkbox';box.ariaLabel='Include '+item.name;
      box.onchange=()=>{box.checked?chosen.add(item.name):chosen.delete(item.name);save.disabled=!chosen.size};
      body.append(c.field(item.name,item.isDir?'Folder':fileSize(item.size),box));
    }
  }
  function drawTranscript(body,c,name,data,sub){
    c.title(body,data.title||name,'Saved conversations');
    body.append(c.group(c.button(data.title?'Conversations':'Back to Chats',()=>{
      if(data.title)conversationIndex=null;else clearFile();c.refresh()
    }),c.button('Export copy',()=>c.call('files.export',{location:'Chats',directory:sub,name}))));
    if(!data.title){
      const search=c.el('input');search.type='search';search.ariaLabel='Find a conversation';search.dataset.computer='conversation-search';search.placeholder='Find a conversation';
      const results=c.el('div');body.append(search,results);
      function update(){
        results.replaceChildren();
        const matches=data.titles.map((title,index)=>({title,index})).filter(r=>r.title.toLowerCase().includes(search.value.toLowerCase()));
        let shown=0;
        function more(){
          const end=Math.min(shown+100,matches.length);
          for(const row of matches.slice(shown,end))results.append(c.list(row.title,'',()=>{conversationIndex=row.index;c.refresh()}));
          shown=end;
          if(shown<matches.length){const next=c.button('Show more',()=>{next.remove();more()});results.append(next)}
        }
        more();if(!matches.length)results.append(c.el('p','No matching conversations.','empty'));
      }
      search.oninput=update;update();
      if(data.total>data.titles.length)body.append(c.el('p','Showing the first '+data.titles.length+' conversations.','muted'));
    }else{
      if(data.messages.length&&c.state.workspace){
        body.append(c.button('Continue in desktop chat',()=>MagChat.prepare(c,data)),
          c.el('p','Review an excerpt of up to 12 displayed messages in a new draft for '+c.provider()+'.','muted'));
      }
      for(const turn of data.messages){
        const article=c.el('article',null,'transcript-turn');
        article.append(c.el('strong',turn.role==='user'?'You':'Assistant'),turn.role==='user'?MagReply.plain(turn.text):MagReply.render(turn.text));body.append(article)
      }
      if(!data.messages.length)body.append(c.el('p','There are no exported messages in this conversation.','empty'));
      if(data.truncated)body.append(c.el('p','Showing the first part of this conversation. Export a copy to read the original.','muted'));
    }
  }
  function clipboard(text){
    const node=document.createElement('textarea');node.value=text;node.style.position='fixed';node.style.opacity='0';document.body.append(node);node.focus();node.select();const ok=document.execCommand('copy');node.remove();if(!ok)throw new Error('Clipboard unavailable. Select and copy the text manually.');
  }
  function csvValue(cell){const v=String(cell);return /[,"\r\n]/.test(v)?'"'+v.replaceAll('"','""')+'"':v}
  function selectedText(){return lastCsv?[lastCsv[0]||[],...Array.from(selected).sort((a,b)=>a-b).map(i=>lastCsv[i])].map(r=>r.map(csvValue).join(',')).join('\n'):fileText}
  function writeDraft(c,entry){
    clearTimeout(entry.timer);
    if(!entry.dirty)return draftWrite;
    const {location,directory,name,revision,text}=entry;
    draftWrite=draftWrite.catch(()=>{}).then(()=>c.call('files.draft',{location,directory,name,revision,text})).then(()=>{
      if(entry.text===text){entry.dirty=false;if(entry.label?.isConnected)entry.label.textContent='Draft saved locally'}
    });
    return draftWrite;
  }
  function fileEditor(b,c,doc,location,sub,name){
    const key=[location,sub,name].join('\u0000');
    let entry=liveDrafts.get(key);
    if(!entry){
      entry={location,directory:sub,name,revision:doc.draft?.revision||doc.revision,text:doc.draft?.text??doc.text,dirty:false};
      liveDrafts.set(key,entry);
    }
    const area=c.el('textarea',null,'editor');area.setAttribute('aria-label','File contents');area.value=entry.text;
    const status=c.el('span',entry.revision!==doc.revision?'Original changed on disk':doc.draft?'Recovered draft':'Editing','muted');
    status.setAttribute('aria-live','polite');entry.label=status;
    function edited(){
      entry.text=area.value;
      if(doc.text.includes('\r\n')&&!doc.text.replaceAll('\r\n','').includes('\n'))entry.text=entry.text.replace(/\r?\n/g,'\r\n');
      entry.dirty=true;status.textContent='Saving draft…';clearTimeout(entry.timer);
      entry.timer=setTimeout(()=>writeDraft(c,entry).catch(e=>{status.textContent='Draft could not be saved';c.notify(e.message)}),300)
    }
    area.oninput=edited;area.onblur=()=>{if(entry.dirty)writeDraft(c,entry).catch(e=>c.notify(e.message))};
    async function save(){
      await writeDraft(c,entry);const text=entry.text;
      const out=await c.call('files.save',{location,directory:sub,name,revision:entry.revision,text});
      if(entry.text!==text){entry.revision=out.revision;entry.dirty=true;await writeDraft(c,entry);return}
      liveDrafts.delete(key);
      if(folder===location&&directory===sub&&fileName===name){documentPreview=null;editingFile=false;lastCsv=null;selected.clear();selectionInit=false;c.refresh()}
      c.notify('File saved.')
    }
    async function discard(){
      await writeDraft(c,entry);
      await c.call('files.discard',{location,directory:sub,name});liveDrafts.delete(key);
      if(folder===location&&directory===sub&&fileName===name){documentPreview=null;editingFile=false;c.refresh()}
    }
    b.append(c.group(c.button('Save file',save,'primary'),c.button('Save draft to Notes',async()=>{
      await c.call('notes.save',{title:name+' · draft',text:entry.text});c.notify('Draft saved to Notes.')
    }),c.button('Discard edits',discard),status),area);
  }
  function previewImage(c,b,url,label){
    const img=c.el('img');img.src=url;img.alt=label;
    Object.assign(img.style,{maxWidth:'100%',height:'auto',objectFit:'contain',display:'block',margin:'12px auto'});
    b.append(img)
  }
  async function fileView(b,c){
    const doc=documentPreview,location=folder,sub=directory,name=fileName;
    c.title(b,name,[location,sub].filter(Boolean).join(' / '));const actions=c.group(c.button('Back to folder',()=>{clearFile();c.refresh()}),c.button('Open original',()=>c.call('files.open',{location,directory:sub,name})),c.button('Export copy',()=>c.call('files.export',{location,directory:sub,name})));
    b.append(actions);
    if(name.toLowerCase().endsWith('.docx')){
      actions.append(c.button('Edit text in Word',()=>MagWord.openFile({location,directory:sub,name},c)));
    }
    if(c.machine.virtualization==='vmware'){
      actions.append(c.button('Send to host…',async()=>{
        if(await c.call('files.hostExport',{location,directory:sub,name}))c.notify('Copied to the shared folder.');
      }));
    }
    const editable=fileType==='csv'||fileType==='text';
    if(editable){
      if(editingFile||liveDrafts.has([location,sub,name].join('\u0000'))){fileEditor(b,c,doc,location,sub,name);return}
      actions.append(c.button('Edit text',()=>{editingFile=true;c.refresh()}))
    }
    if(c.panel&&c.state.workspace&&editable)actions.append(c.button('Second opinion',()=>c.panel('handoff')));
    if(fileType==='archive'){
      const description=doc.count+' items · '+fileSize(doc.size)+' unpacked';
      b.append(c.el('p',description,'muted'));
      actions.append(c.button('Extract to new folder',async()=>{
        const result=await c.call('files.extract',{location,directory:sub,name});
        if(folder===location&&directory===sub&&fileName===name){clearFile();c.refresh()}
        c.notify('Extracted to '+result.folder+'.');
      },'primary'));
      const list=c.el('div',null,'archive-list');
      for(const item of doc.entries){const line=c.el('div',null,'config-row');line.append(c.el('span',item.name),c.el('small',item.directory?'Folder':fileSize(item.size)));list.append(line)}
      b.append(list);if(doc.count>doc.entries.length)b.append(c.el('p','Showing the first '+doc.entries.length+' entries.','muted'));return;
    }
    if(fileType==='pdf'){
      const controls=c.group(),pageLabel=c.el('span','Page '+doc.page+' of '+doc.pages,'muted');
      const turn=async n=>{const next=await c.call('files.preview',{location,directory:sub,name,page:n});
        if(b.isConnected&&folder===location&&directory===sub&&fileName===name){
          next.find=doc.find;documentPreview=next;c.refresh();
        }};
      const previous=c.button('Previous',()=>turn(doc.page-1)),next=c.button('Next',()=>turn(doc.page+1));
      previous.disabled=doc.page<=1;next.disabled=doc.page>=doc.pages;
      controls.append(previous,pageLabel,next);b.append(controls);
      const form=c.el('form',null,'toolbar'),query=c.el('input'),find=c.el('button','Find'),results=c.el('div');
      query.type='search';query.ariaLabel='Find in PDF';query.dataset.computer='pdf-search';query.placeholder='Find in PDF';query.maxLength=160;
      query.value=doc.find?.query||'';find.type='submit';results.setAttribute('aria-live','polite');
      function show(data){
        results.replaceChildren();
        if(!data)return;
        if(!data.matches.length){results.append(c.el('p',data.hasText?'No matching pages.':'This PDF has no searchable text layer.','muted'));return}
        const group=c.el('details');
        group.open=Boolean(doc.find?.expanded);
        group.append(c.el('summary',data.limited?'First 100 matching pages':data.matches.length+' matching '+(data.matches.length===1?'page':'pages')));
        for(const hit of data.matches)group.append(c.list('Page '+hit.page,hit.snippet,()=>{doc.find.expanded=false;return turn(hit.page)}));
        results.append(group);
      }
      form.onsubmit=async e=>{
        e.preventDefault();const value=query.value.trim();if(find.disabled||!value)return;
        find.disabled=true;results.textContent='Searching…';
        try{
          const data=await c.call('files.pdfSearch',{location,directory:sub,name,query:value});
          if(b.isConnected){doc.find={query:value,data,expanded:true};show(data)}
        }catch(error){if(b.isConnected)results.textContent=error.message}
        finally{find.disabled=false}
      };
      form.append(query,find);b.append(form,results);show(doc.find?.data);previewImage(c,b,doc.url,'Page '+doc.page);return
    }
    if(fileType==='image'){previewImage(c,b,doc.url,name);return}
    if(fileType==='audio'||fileType==='video'){
      const player=c.el(fileType);player.controls=true;player.preload='metadata';player.src=doc.url;
      Object.assign(player.style,{maxWidth:'100%',width:fileType==='video'?'100%':'min(34rem, 100%)',marginTop:'16px'});
      player.addEventListener('error',()=>{if(b.isConnected)b.append(c.el('p','Use Open original to play this file in the system viewer.','muted'))},{once:true});
      b.append(player);return
    }
    if(fileType==='sheet'){
      b.append(c.el('p',doc.description+(doc.limited?' · partial preview':''),'muted'));
      const wrap=c.el('div',null,'tablewrap'),table=c.el('table'),tbody=c.el('tbody');
      for(const cells of doc.rows){const row=c.el('tr');for(const s of cells)row.append(c.el('td',s));tbody.append(row)}
      table.append(tbody);wrap.append(table);b.append(wrap);return
    }
    if(fileType==='office'){b.append(c.el('p',doc.description+(doc.limited?' · partial preview':''),'muted'),c.el('pre',doc.text,'textpreview'));return}
    if(fileType==='text'){
      const preview=location==='Chats'&&/\.md$/i.test(name)?MagReply.render(fileText):c.el('pre',fileText);
      preview.classList.add('textpreview');
      b.append(preview);
      if(c.state.workspace) {
        const review=c.button('Review selected passage',()=>{
          const selection=window.getSelection();
          if(!selection||selection.isCollapsed||!preview.contains(selection.anchorNode)||!preview.contains(selection.focusNode)){
            c.notify('Select text from this document first.');return
          }
          reviewExcerpt(selection.toString(),b,c);
        });actions.append(review);
      }
      return
    }
    if(fileType!=='csv'){b.append(c.el('p','Use Open original to locate this file in the system viewer.','empty'));return}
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
    const choices=[share,save];if(c.state.workspace)choices.push(c.button('Review for '+c.provider(),()=>{
      if(!selected.size){c.notify('Select rows first.');return}reviewExcerpt(selectedText(),b,c)
    }));
    b.append(c.group(...choices),summary,viewport,more);addRows();update();
  }
  function reviewExcerpt(text,b,c){
    if(!text||text.length>16000){c.notify('Select a passage or rows of up to 16,000 characters.');return}
    b.querySelector('.excerpt-review')?.remove();
    const box=c.el('section',null,'excerpt-review'),preview=c.el('textarea');
    preview.value=text;preview.ariaLabel='Content to copy';const destination=c.provider();
    box.append(c.el('h3','Review for '+destination),preview,
      c.group(c.button('Copy and open '+destination,()=>{
        clipboard(preview.value);box.remove();return c.launch(c.state.workspace);
      },'primary'),c.button('Cancel',()=>box.remove())),
      c.el('small','Paste into the conversation when you are ready to send.','muted'));
    b.append(box);box.scrollIntoView({block:'nearest'});preview.focus()
  }
  function noteStatus(){const n=document.querySelector('[data-note-status]');if(n)n.textContent=noteError||(!notebook?'':savedRevision<noteRevision?'Saving…':'Saved')}
  function forgetNote(){notebook=null;selectedNote=null;noteRevision=savedRevision=0;noteError=''}
  function currentSelection(){
    return {filesTab:folder,directory,fileName,noteId:notebook?.id||selectedNote||''}
  }
  async function workspaceSelection(c){
    await saveNote(c);
    for(const draft of liveDrafts.values())if(draft.dirty)await writeDraft(c,draft);
    return {folder,directory,name:fileName,noteId:notebook?.id||selectedNote||c.state.lastNote||''}
  }
  async function openSelectedFile(location,name,c,sub=''){
    if(!folders.includes(location)||typeof name!=='string'||!name||name==='.'||name==='..'||name.includes('/')||name.includes('\0'))throw Error('Choose a file inside a Magnesium folder.');
    await saveNote(c);
    for(const draft of liveDrafts.values())if(draft.dirty)await writeDraft(c,draft);
    clearFile();folder=location;directory=sub;fileName=name;
  }
  async function restoreSelection(record,c){
    await workspaceSelection(c);forgetNote();notesTrash=false;clearFile();
    folder=folders.includes(record?.folder)?record.folder:'Projects';
    directory=record?.directory||'';
    let rows;
    try{rows=await c.call('files.list',{location:folder,directory})}
    catch(e){if(!directory)throw e;directory='';rows=[]}
    const name=record?.name;
    if(typeof name==='string'&&name&&name.length<=255&&!name.includes('/')&&name!=='.'&&name!=='..'){
      if(rows.some(r=>r.name===name&&!r.isDir))fileName=name;
    }
    if(typeof record?.noteId==='string'&&record.noteId){
      const known=await c.call('notes.list');
      if(known.some(n=>n.id===record.noteId))selectedNote=record.noteId;
    }
    if(!selectedNote)notebook={title:'',text:''};
    if(c.state.lastNote!==(selectedNote||''))await c.setting('lastNote',selectedNote||'')
  }
  async function saveNote(c){
    clearTimeout(noteTimer);
    noteWrite=noteWrite.catch(()=>{}).then(async()=>{
      if(!notebook||savedRevision>=noteRevision)return;const rev=noteRevision, live=notebook;
      const saved=await c.call('notes.save',{...(live.id?{id:live.id}:{}),title:live.title||'Untitled',text:live.text,...(live.updated?{expected:live.updated}:{})});
      if(live===notebook){live.id=saved.id;live.updated=saved.updated;selectedNote=saved.id;savedRevision=rev;noteError='';noteStatus();if(c.state.lastNote!==saved.id)await c.setting('lastNote',saved.id)}
    }).catch(e=>{noteError='Save failed';noteStatus();throw e});
    return noteWrite;
  }
  async function notes(root,c){
    if(notesTrash){
      const bin=layout(root,c,'Notes',[['editor','Editor'],['trash','Recently deleted']],'trash',id=>{notesTrash=id==='trash';c.refresh()});
      c.title(bin,'Recently deleted','Notes');const rows=await c.call('notes.trash');if(!bin.isConnected)return;
      if(!rows.length)bin.append(c.el('p','No deleted notes.','empty'));
      for(const row of rows)bin.append(c.field(row.title||'Untitled',dateTime(row.updated),c.button('Restore',async()=>{await c.call('notes.restore',{id:row.id});c.refresh()})));
      return
    }
    const existing=await c.call('notes.list');if(!root.isConnected)return;
    if(!notebook){const match=existing.find(n=>n.id===(selectedNote||c.state.lastNote))||existing[0];notebook=match?{id:match.id,title:match.title,text:match.text,updated:match.updated}: {title:'',text:''};selectedNote=notebook.id||null;noteRevision=savedRevision=0}
    const b=layout(root,c,'Notes',existing.map(n=>[n.id,n.title||'Untitled']),selectedNote,async id=>{await saveNote(c);forgetNote();selectedNote=id;await c.setting('lastNote',id);c.refresh()});c.title(b,'Editor','Notes');
    const status=c.el('span','Saved','muted');status.dataset.noteStatus='';const create=c.button('New note',async()=>{await saveNote(c);forgetNote();notebook={title:'',text:''};c.refresh()}), exp=c.button('Export',async()=>{await saveNote(c);if(notebook?.id)await c.call('notes.export',{id:notebook.id});else c.notify('Write a note before exporting it.')}), save=c.button('Save',async()=>{await saveNote(c);c.refresh()});
    const trash=c.button('Recently deleted',async()=>{await saveNote(c);notesTrash=true;c.refresh()});
    const actions=c.group(create,save,exp,status);
    if(notebook.id)actions.append(c.button('Move to trash',async()=>{
      await saveNote(c);await c.call('notes.delete',{id:notebook.id});await c.setting('lastNote','');
      forgetNote();c.refresh();c.notify('Moved to Recently deleted.')
    }));
    actions.append(trash);b.append(actions);const input=c.el('input',null,'note-title'),area=c.el('textarea',null,'editor');input.ariaLabel='Note title';input.placeholder='Untitled';input.value=notebook.title;area.ariaLabel='Note text';area.placeholder='Start writing…';area.value=notebook.text;b.append(input,area);
    function change(){notebook.title=input.value;notebook.text=area.value;noteRevision++;noteError='';noteStatus();clearTimeout(noteTimer);noteTimer=setTimeout(()=>saveNote(c).catch(e=>c.notify(e.message)),380)}
    const metrics=c.el('small','', 'muted');
    const prefs=c.state.extensions||{};
    function updateMetrics(){
      const words=(area.value.trim().match(/\S+/g)||[]).length;
      metrics.textContent=[prefs.wordCount?words+' words':'',prefs.readingTime?(words?Math.ceil(words/220):0)+' min read':''].filter(Boolean).join(' · ');
    }
    if(prefs.wordCount||prefs.readingTime){b.append(metrics);updateMetrics()}
    input.oninput=change;area.oninput=()=>{change();updateMetrics()};input.onblur=area.onblur=()=>{if(savedRevision<noteRevision)saveNote(c).catch(e=>c.notify(e.message))};noteStatus()
  }
  async function history(root,c){
    const filters=['All','Files','Notes','Projects','Workspaces'];
    const b=layout(root,c,'Activity',filters,activityTab,tab=>{activityTab=tab;c.refresh()});
    c.title(b,'What changed?','Activity');b.append(c.button('Refresh',()=>c.refresh()));
    if(c.state.workspace==='chatgpt' && activityTab==='All'){
      const tasks=c.el('section');b.append(tasks);c.invoke(()=>MagChat.taskList(c,tasks))();
    }
    const entries=await c.call('history.list');if(!b.isConnected)return;
    const match={Files:/file|ZIP|draft/i,Notes:/note/i,Projects:/project|second opinion/i,Workspaces:/workspace|application/i};
    const rows=activityTab==='All'?entries:entries.filter(item=>match[activityTab].test(item.action));
    if(!rows.length)b.append(c.el('p','No recorded actions in this view.','empty'));
    for(const item of rows){const row=c.el('article',null,'activity-line'),description=c.el('div');
      description.append(c.el('strong',item.action),c.el('small',item.detail));
      row.append(c.el('time',dateTime(item.time)),description);
      if(item.action==='Removed note')row.append(c.button('Recently deleted',async()=>{await saveNote(c);notesTrash=true;await c.app('notes')}));
      b.append(row)}
  }
  async function library(root,c){
    const categories=['All','Documents','Media','Conversations','Notes'];
    const b=layout(root,c,'Library',categories,libraryTab,tab=>{libraryTab=tab;c.refresh()});
    c.title(b,libraryTab==='All'?'Library':libraryTab,'On this device');
    const search=c.el('input');search.type='search';search.ariaLabel='Search library';search.dataset.computer='library-search';search.placeholder='Search titles and filenames';
    const results=c.el('div');b.append(search,results);
    if(libraryTab==='Conversations')b.append(c.group(c.button('Import chat export…',()=>c.launch('chat-archive')),c.button('Refresh',()=>c.refresh())));
    const [notes,...groups]=await Promise.all([c.call('notes.index'),...folders.map(location=>c.call('files.index',{location}))]);
    if(!b.isConnected)return;
    const rows=notes.map(note=>({name:note.title||'Untitled',group:'Notes',source:'Notes',date:note.updated,open:async()=>{
      await saveNote(c);forgetNote();notesTrash=false;selectedNote=note.id;await c.setting('lastNote',note.id);await c.app('notes')
    }}));
    groups.forEach((group,i)=>{const location=folders[i];for(const item of group.items){
      if(item.isDir)continue;
      const category=location==='Chats'?'Conversations':/\.(png|jpe?g|webp|gif|bmp|tiff?|mp3|wav|flac|ogg|oga|m4a|opus|mp4|m4v|mkv|ogv|webm|mov)$/i.test(item.name)?'Media':'Documents';
      rows.push({name:item.name,group:category,source:[location,item.directory].filter(Boolean).join(' / '),date:item.mtime,open:async()=>{await openSelectedFile(location,item.name,c,item.directory);await c.app('files')}});
    }});
    rows.sort((a,b)=>String(b.date).localeCompare(String(a.date)));
    let limit=100;
    function show(){
      results.replaceChildren();
      const query=search.value.trim().toLowerCase();
      const filtered=rows.filter(r=>(libraryTab==='All'||r.group===libraryTab)&&r.name.toLowerCase().includes(query));
      for(const row of filtered.slice(0,limit))results.append(c.list(row.name,row.source+(row.date?' · '+dateTime(row.date):''),row.open));
      if(filtered.length>limit)results.append(c.button('Show more',()=>{limit+=100;show()}));
      if(!filtered.length)results.append(c.el('p',query?'No matching items.':libraryTab==='Conversations'?'Import a ChatGPT or Claude conversations JSON file, or add a saved transcript to Chats.':'No items in this view.','empty'));
    }
    search.oninput=()=>{limit=100;show()};show();if(groups.some(g=>g.partial))b.append(c.el('p','Large folders are partially indexed. Open Files to browse every item.','muted'))
  }
  async function store(root,c){
    const b=layout(root,c,'Extensions',['Browse','Installed'],extensionTab,tab=>{extensionTab=tab;c.refresh()});
    c.title(b,extensionTab,'Extensions');
    const installed=c.state.extensions||{}, descriptions={wordCount:'Count words as you write in Notes.',readingTime:'Estimate reading time for the current note.'};
    const entries=Object.entries(extensions).filter(([id])=>extensionTab==='Browse'||installed[id]);
    if(!entries.length)b.append(c.el('p','No extensions installed.','empty'));
    for(const [id,name] of entries){
      const change=c.button(installed[id]?'Remove':'Install',async()=>{
        change.disabled=true;
        try{await c.setting('extensions',{...c.state.extensions,[id]:!installed[id]});c.refresh()}finally{change.disabled=false}
      });
      b.append(c.field(name,descriptions[id],change))
    }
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
    const b=unit(root,c,'Calculator','Tools'), input=c.el('input'),result=c.el('h3',calcState.output);input.ariaLabel='Arithmetic expression';input.dataset.computer='arithmetic';input.placeholder='0';input.value=calcState.input;
    result.setAttribute('aria-live','polite');b.append(input,c.group(result));const keys=c.el('div',null,'calc');b.append(keys);
    function enter(key){if(key==='='){try{calcState.output=calculate(input.value)}catch(e){calcState.output=e.message}result.textContent=calcState.output}
      else{if(key==='Clear'){input.value='';calcState.output='';result.textContent=''}else{input.value+=key}calcState.input=input.value}}
    for(const k of ['7','8','9','/','4','5','6','*','1','2','3','-','0','.','=','+','(',')','Clear']){
      const button=c.button(k,()=>enter(k),'');
      button.dataset.computer='key-'+({'.':'decimal','/':'divide','*':'multiply','-':'minus','+':'plus','(':'open',')':'close','=':'equals',Clear:'clear'}[k]||k);
      keys.append(button);
    }
    input.oninput=()=>calcState.input=input.value;input.onkeydown=e=>{if(e.key==='Enter')enter('=')};
  }
  function sanitizeRecipe(obj){
    if(!obj||typeof obj!=='object'||!Object.hasOwn(supportedKinds,obj.kind))throw Error('Choose a supported app type.');
    const name=String(obj.name||'').trim().slice(0,64);if(!name)throw Error('Enter an app name.');
    const labels=(Array.isArray(obj.items)?obj.items:[]).slice(0,80).map(x=>String(x).trim().slice(0,150)).filter(Boolean);
    const mins=Math.min(720,Math.max(1,Number.parseInt(obj.minutes,10)||25));
    const fields=Array.isArray(obj.fields)?obj.fields.slice(0,12).map(field=>{
      if(!field||typeof field.label!=='string'||!field.label.trim()||!['text','number','date','checkbox'].includes(field.type))throw Error('Give each tracker field a label and a text, number, date or checkbox type.');
      return {label:field.label.trim().slice(0,70),type:field.type}
    }):[];
    if(obj.kind==='tracker'&&!fields.length)throw Error('Add at least one field for the tracker.');
    return {fields,id:'custom-'+crypto.getRandomValues(new Uint32Array(2)).join('-'),kind:obj.kind,name,items:labels,minutes:mins}
  }
  async function builder(root,c){
    const b=layout(root,c,'App Builder',['Create','Import','Your apps'],builderTab,t=>{builderTab=t;c.refresh()});c.title(b,builderTab,'App Builder');
    if(builderTab==='Your apps'){if(!c.state.customApps?.length)b.append(c.el('p','Your saved apps appear here and in the Hub.','empty'));for(const a of c.state.customApps||[])b.append(c.list(a.name,supportedKinds[a.kind],()=>c.app(a.id)));return}
    async function add(obj){const app=sanitizeRecipe(obj);if((c.state.customApps||[]).length>=100)throw Error('Your app library is full.');await c.setting('customApps',[...(c.state.customApps||[]),app]);await c.app(app.id)}
    if(builderTab==='Import'){b.append(c.el('p','Paste the JSON recipe from your agent. Use Copy recipe format to give it the supported fields.'));const area=c.el('textarea',null,'editor');area.ariaLabel='App recipe JSON';b.append(area,c.group(c.button('Install recipe',()=>add(JSON.parse(area.value)),'primary'),c.button('Copy recipe format',()=>{clipboard('Design an OS2121 app recipe for my request. Return one JSON object. Include name and kind (checklist, counter, timer, pad, or tracker). For checklist include items as strings. For timer include minutes (1–720). For tracker include fields, an array of up to 12 objects with label and type (text, number, date, or checkbox). Output only JSON, without markdown fences. The app runs locally in Magnesium.');c.notify('Recipe format copied.')})));return}
    const name=c.el('input'),items=c.el('textarea'),minutes=c.el('input');name.placeholder='App name';name.ariaLabel='App name';items.placeholder='One item per line';items.ariaLabel='Checklist items';minutes.type='number';minutes.min='1';minutes.max='720';minutes.value='25';minutes.ariaLabel='Minutes';
    const fields=c.el('textarea');fields.ariaLabel='Tracker fields';fields.placeholder='One field per line, for example: Date | date';fields.hidden=true;
    let type='checklist';const input=c.pick(supportedKinds,type,v=>{type=v;items.hidden=v!=='checklist';minutes.hidden=v!=='timer';fields.hidden=v!=='tracker'});input.ariaLabel='App type';minutes.hidden=true;
    b.append(c.group(name,input),items,minutes,fields,c.group(c.button('Create app',()=>{
      const schema=type==='tracker'?fields.value.split('\n').map(s=>s.trim()).filter(Boolean).map(line=>{
        const [label,kind='text']=line.split('|');return {label:label.trim(),type:kind.trim()}
      }):[];
      return add({name:name.value,kind:type,items:items.value.split('\n'),minutes:minutes.value,fields:schema})
    },'primary')));
  }
  async function custom(id,root,c){
    const recipe=c.state.customApps.find(a=>a.id===id);if(!recipe)throw Error('App unavailable.');const b=layout(root,c,recipe.name,[['current',supportedKinds[recipe.kind]],['builder','App Builder']],'current',tab=>{if(tab==='builder')c.app('builder')});
    c.title(b,recipe.name,supportedKinds[recipe.kind]);let data=c.state.appData?.[id]||{};
    async function write(delta){
      data={...data,...delta};const snapshot=data;
      appWrite=appWrite.catch(()=>{}).then(()=>c.setting('appData',{...(c.state.appData||{}),[id]:snapshot}));
      await appWrite;
    }
    if(recipe.kind==='pad'){
      const area=c.el('textarea',null,'editor');area.ariaLabel=recipe.name;area.placeholder='Start writing…';area.value=data.text||'';
      const status=c.el('small','Saved locally','muted');let pending=null;
      const save=()=>{clearTimeout(pending);pending=null;const value=area.value;return write({text:value}).then(()=>{if(area.value===value)status.textContent='Saved locally'},e=>{status.textContent='Could not save';c.notify(e.message)})};
      area.oninput=()=>{status.textContent='Saving…';clearTimeout(pending);pending=setTimeout(save,300)};
      area.onblur=()=>{if(pending)save()};b.append(status,area);
    }
    if(recipe.kind==='tracker'){
      const fields=recipe.fields||[],form=c.el('form',null,'tracker-form'), inputs=[];
      for(const field of fields){
        const label=c.el('label',field.label);const input=c.el('input');input.type=field.type;input.ariaLabel=field.label;
        if(input.type==='text')input.maxLength=400;if(input.type==='number')input.step='any';
        label.append(input);form.append(label);inputs.push(input);
      }
      const add=c.el('button','Add entry','primary');add.type='submit';form.append(add);
      const entries=c.el('div',null,'tablewrap');
      function draw(){
        entries.replaceChildren();if(!data.rows?.length){entries.append(c.el('p','No entries yet.','empty'));return}
        const table=c.el('table'),headers=c.el('tr');
        for(const field of fields)headers.append(c.el('th',field.label));
        table.append(headers);for(const row of [...data.rows].reverse()){
          const tr=c.el('tr');row.forEach((v,i)=>tr.append(c.el('td',fields[i]?.type==='checkbox'?(v?'Yes':'No'):String(v))));table.append(tr)
        }
        entries.append(table)
      }
      form.addEventListener('submit',e=>{e.preventDefault();if(add.disabled)return;
        const row=inputs.map(input=>input.type==='checkbox'?input.checked:input.value.trim());
        if(row.every(v=>!v)){c.notify('Enter a value first.');return}
        if((data.rows||[]).length>=500){c.notify('This tracker holds 500 entries. Use Copy CSV to take your data with you.');return}
        add.disabled=true;write({rows:[...(data.rows||[]),row]}).then(()=>{form.reset();draw()},e=>c.notify(e.message)).finally(()=>{add.disabled=false})
      });
      b.append(form,c.button('Copy CSV',()=>{clipboard([fields.map(f=>f.label),...(data.rows||[])].map(r=>r.map(csvValue).join(',')).join('\n'));c.notify('CSV copied.')}),entries);draw()
    }
    if(recipe.kind==='checklist'){const labels=[...recipe.items,...(data.added||[])];for(const [i,text] of labels.entries()){const ch=c.el('input');ch.type='checkbox';ch.checked=(data.done||[]).includes(i);ch.ariaLabel=text;ch.onchange=c.invoke(async()=>{const done=new Set(data.done||[]);ch.checked?done.add(i):done.delete(i);await write({done:[...done]})});b.append(c.field(text,'',ch))}
      const inp=c.el('input');inp.ariaLabel='New item';inp.placeholder='New item';b.append(c.group(inp,c.button('Add item',async()=>{const v=inp.value.trim().slice(0,150);if(!v)return;await write({added:[...(data.added||[]),v]});c.refresh()})))}
    if(recipe.kind==='counter'){const value=c.el('h2',Number(data.value)||0);b.append(value,c.group(...[-1,1].map(n=>c.button(n<0?'Decrease':'Increase',async()=>{await write({value:(Number(data.value)||0)+n});value.textContent=data.value}))))}
    if(recipe.kind==='timer'){const label=c.el('h2');b.append(label);function clock(){const s=data.end?Math.max(0,Math.ceil((data.end-Date.now())/1000)):recipe.minutes*60;label.textContent=String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}
      clock();const interval=setInterval(()=>{if(!label.isConnected){clearInterval(interval);return}clock()},500);b.append(c.group(c.button('Start',async()=>{await write({end:Date.now()+recipe.minutes*60000});clock()}),c.button('Reset',async()=>{await write({end:0});clock()})))}
  }
  async function render(id,root,c){try{if(id==='files')await files(root,c);else if(id==='notes')await notes(root,c);else if(id==='history')await history(root,c);else if(id==='library')await library(root,c);else if(id==='store')await store(root,c);else if(id==='calculator')calculator(root,c);else if(id==='builder')await builder(root,c);else await custom(id,root,c)}
    catch(e){if(root.isConnected){const b=unit(root,c,'Could not open this view','Magnesium');b.append(c.el('p',e.message),c.group(c.button('Try again',()=>c.refresh()),c.button('Files',()=>{clearFile();return c.app('files')})))}}}
  function showChats(){folder='Chats';directory='';clearFile()}
  function solve(input){const output=calculate(input);Object.assign(calcState,{input,output});return output}
  async function reloadSaved(c){
    if(!notebook?.id||noteRevision!==savedRevision)return false;
    const doc=notebook,version=noteRevision;
    const fresh=(await c.call('notes.list')).find(n=>n.id===doc.id);
    if(notebook!==doc||version!==noteRevision||!fresh)return false;
    if(doc.title===fresh.title&&doc.text===fresh.text)return false;
    Object.assign(notebook,fresh);return true;
  }
  function saved(app){
    return app==='notes'? !noteError&&savedRevision===noteRevision :
      app==='files'&&![...liveDrafts.values()].some(draft=>draft.dirty);
  }
  return {selectedRows:()=>lastCsv&&selected.size?selectedText().slice(0,6000):"",saved,reloadSaved,solve,render,currentSelection,currentFolder:()=>folder,showChats,parseCsv,calculate,sanitizeRecipe,workspaceSelection,restoreSelection,openSelectedFile};
})();
