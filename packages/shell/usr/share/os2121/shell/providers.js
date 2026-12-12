/* Feature drafts stay on this device. The official site owns the connected account. */
'use strict';
window.MagProviders = (() => {
  const catalog = {
    'chatgpt-projects': ['Projects', 'Project brief', 'Open a project in the ChatGPT sidebar.'],
    'chatgpt-canvas': ['Canvas', 'Canvas draft', 'In ChatGPT, ask to open a canvas for your draft.'],
    'chatgpt-gpts': ['GPTs', 'Instructions', 'Browse GPTs available to your account.'],
    'chatgpt-images': ['Images', 'Image brief', 'Create or view images in ChatGPT.'],
    'chatgpt-library': ['Library', 'File notes', 'Open your files from the ChatGPT sidebar.'],
    'claude-artifacts': ['Artifacts', 'Artifact brief', 'Open your Claude artifacts.'],
    'claude-skills': ['Skills', 'Skill instructions', 'Choose Skills in Claude’s customization or plugins menu.'],
    'claude-projects': ['Projects', 'Project brief', 'Open your Claude projects.'],
    'gemini-images': ['Image Studio', 'Image brief', 'Choose image generation from the Gemini prompt tools.'],
    'gemini-gems': ['Gems', 'Gem instructions', 'Open your Gemini Gems.'],
    'gemini-canvas': ['Canvas', 'Canvas draft', 'Choose Canvas from the Gemini prompt tools.']
  };
  const providerNames = {chatgpt: 'ChatGPT', claude: 'Claude', gemini: 'Gemini'};
  const apps = Object.fromEntries(Object.entries(catalog).map(([key, def]) => [key, def[0]]));
  const selected = new Map();
  const drafts = new Map();

  function localDraft(row) {
    if (!drafts.has(row.id)) drafts.set(row.id, {
      row, edits: 0, saved: 0, timer: null, pending: Promise.resolve(), status: null
    });
    return drafts.get(row.id);
  }

  function flush(draft, c) {
    clearTimeout(draft.timer);
    const save = async () => {
      if (draft.edits === draft.saved) return;
      const revision = draft.edits;
      const row = draft.row;
      const version = await c.call('features.save', {
        id: row.id, feature: row.feature, title: row.title, body: row.body, version: row.version
      });
      row.version = version;
      draft.saved = revision;
      if (draft.status?.isConnected && draft.edits === revision) draft.status.textContent = 'Saved on this device';
    };
    draft.pending = draft.pending.catch(() => {}).then(save);
    return draft.pending;
  }

  function queueSave(draft, c) {
    clearTimeout(draft.timer);
    draft.edits++;
    if (draft.status) draft.status.textContent = 'Saving…';
    draft.timer = setTimeout(() => flush(draft,c).catch(e => {
      if (draft.status) draft.status.textContent = 'Could not save';
      c.notify(e.message);
    }), 300);
  }

  async function render(id, root, c) {
    const [name, kind, hint] = catalog[id];
    const provider = providerNames[id.split('-')[0]];
    const grid = c.el('div',null,'appgrid'), nav = c.el('nav',null,'appnav'), body = c.el('div',null,'appbody');
    grid.append(nav,body); root.replaceChildren(grid);
    const entries = await c.call('features.list',{feature:id});
    if (!grid.isConnected) return;
    const current = selected.get(id);
    const chosen = entries.some(x => x.id === current) ? current : entries[0]?.id;
    let draft;
    if (chosen) {
      draft = drafts.get(chosen) || localDraft(await c.call('features.read',{feature:id,id:chosen}));
      if (!grid.isConnected) return;
      selected.set(id,chosen);
    }
    nav.append(c.el('h3',name),c.el('small','On this device','kicker'));
    const make = c.button('New draft', async () => {
      if (draft) await flush(draft,c);
      const row = await c.call('features.create',{feature:id,title:'Untitled '+kind.toLowerCase()});
      selected.set(id,row.id); localDraft(row);
      await render(id,root,c); root.querySelector('[data-draft-title]')?.select();
    });
    nav.append(make);
    for (const entry of entries) {
      const button = c.button(drafts.get(entry.id)?.row.title || entry.title, async () => {
        if (draft) await flush(draft,c);
        selected.set(id,entry.id); await render(id,root,c);
      },'');
      button.dataset.draftId = entry.id;
      button.setAttribute('aria-current',String(entry.id===chosen));
      nav.append(button);
    }
    c.title(body,name,provider);
    const online = c.machine.online !== false;
    const open = c.button('Open in '+provider,async () => {
      if (draft) await flush(draft,c);
      await c.launch(id);
    },'primary');
    open.disabled = !online;
    body.append(c.el('p',online ? hint : 'Offline · Local drafts are available.','drawer-note'),open);
    if (!draft) {
      body.append(c.el('p','Create a local '+kind.toLowerCase()+' to use in '+provider+'.','empty'));
      return;
    }
    const title = c.el('input');
    title.type = 'text'; title.maxLength = 120; title.value = draft.row.title;
    title.dataset.draftTitle = ''; title.setAttribute('aria-label','Draft title');
    title.addEventListener('input',() => {
      draft.row.title = title.value;
      const current = Array.from(nav.querySelectorAll('[data-draft-id]')).find(b=>b.dataset.draftId===chosen);
      if (current) current.textContent = title.value || 'Untitled';
      queueSave(draft,c);
    });
    const text = c.el('textarea'); text.maxLength = 500000; text.rows = 12; text.value = draft.row.body;
    text.setAttribute('aria-label',kind); text.style.width = '100%'; text.placeholder = kind;
    text.addEventListener('input',() => {draft.row.body = text.value; queueSave(draft,c)});
    const status = c.el('small',draft.edits===draft.saved?'Saved on this device':'Saving…','muted');
    status.setAttribute('role','status'); draft.status = status;
    const actions = c.group(c.button('Save to Files',async () => {
      await flush(draft,c);
      const file = await c.call('features.export',{feature:id,id:chosen});
      c.notify('Saved in Files → Generated: '+file);
    }));
    actions.append(c.button('Copy text',async () => {
      if (!text.value.trim()) {c.notify('Enter some draft text first.'); return}
      if (text.value.length>16000) {text.focus();text.select();c.notify('Draft selected. Press Ctrl+C to copy it.');return}
      await c.call('voice.copy',{text:text.value});
      c.notify('Draft copied to clipboard');
    }));
    if (online) actions.append(c.button('Copy and open '+provider,async () => {
      if (!text.value.trim()) {c.notify('Enter some draft text first.');return}
      if (text.value.length>16000) {text.focus();text.select();c.notify('Draft selected. Copy it, then open '+provider+'.');return}
      await flush(draft,c);
      await c.call('voice.copy',{text:text.value});
      c.notify('Paste your draft in '+provider+' with Ctrl+V');
      await c.launch(id);
    }));
    body.append(c.field('Title','',title),text,status,actions);
  }

  let observed = [], observer, scheduled = 0;
  let pending = null, dirty = false, last = '';
  async function placeLatest() {
    while(dirty) {
      dirty = false;
      if (document.querySelector('#drawer:not([hidden])')) { last=''; return; }
      const slots=[];
      for (const pane of observed) {
        if (!pane.isConnected) continue;
        const box = pane.getBoundingClientRect();
        if (box.width < 1 || box.height < 1) continue;
        const bound = (p,max) => Math.min(1, Math.max(0,p/max));
        slots.push({id:pane.dataset.nativeWindow,left:bound(box.left,innerWidth),
          top:bound(box.top,innerHeight),right:bound(box.right,innerWidth),bottom:bound(box.bottom,innerHeight)});
      }
      if (!slots.length) { last=''; continue; }
      // Relative slots can be unchanged when the guest resolution changes.
      const key = JSON.stringify([innerWidth,innerHeight,devicePixelRatio,slots]);
      if (last===key) continue;
      last=key;
      try { await window.os2121.call('windows.place',{slots}); }
      catch(error) { last=''; if (!dirty) throw error; }
    }
  }
  function placeCurrent(force=true) {
    if (force) last='';
    dirty=true;
    if (!pending) pending=placeLatest().finally(()=>{pending=null});
    return pending;
  }
  function schedulePlacement() {
    if(scheduled)return;
    scheduled = requestAnimationFrame(()=>{
      scheduled=0;
      placeCurrent(false).catch(e=>console.warn(e.message));
    });
  }
  function present(root) {
    if (!root) return;
    last='';
    if (!observer) observer = new ResizeObserver(schedulePlacement);
    observer.disconnect();
    observed = Array.from(root.querySelectorAll('[data-native-window]'));
    for (const pane of observed) observer.observe(pane);
    if(observed.length)schedulePlacement();
  }
  return Object.freeze({apps,has:id=>Object.hasOwn(apps,id),render,present,placeCurrent});
})();
