'use strict';
window.MagWord = (() => {
  let current = null;
  let pending = Promise.resolve();
  let timer = 0;
  let savedRevision = 0;
  let revision = 0;
  let switchNumber = 0;

  function select(doc) {
    clearTimeout(timer);
    current = doc;
    revision = savedRevision = 0;
  }

  function flush(c) {
    clearTimeout(timer);
    if (!current || savedRevision === revision) return pending;
    const source=current;
    const doc = {id: current.id, title: current.title, text: current.text};
    const version = revision;
    pending = pending.catch(() => {}).then(async () => {
      if(source.updated)doc.expected=source.updated;
      const saved=await c.call('word.save', doc);
      if(saved?.updated)source.updated=saved.updated;
      if (current && current.id === doc.id) savedRevision = Math.max(savedRevision, version);
    });
    return pending;
  }

  async function choose(method, args, c) {
    const intent = ++switchNumber;
    await flush(c);
    const doc = await c.call('word.' + method, args);
    if (intent !== switchNumber || !doc) return false;
    select(doc);
    return true;
  }

  async function openFile(item, c) {
    if (await choose('import', item, c)) await c.app('word');
  }

  async function mount(root, c) {
    const grid = c.el('div', null, 'appgrid');
    const nav = c.el('nav', null, 'appnav');
    const body = c.el('div', null, 'appbody');
    nav.ariaLabel = 'Word documents';
    grid.append(nav, body);
    root.replaceChildren(grid);
    nav.append(c.el('h3', 'Word'));
    const change = async (method, args = {}) => {
      if (await choose(method, args, c)) c.refresh();
    };
    const web = () => c.call('word.web');
    const actions = c.group(c.button('New document', () => change('new')),
                            c.button('Import .docx', () => change('import')));
    nav.append(actions, c.button('Microsoft Word for web ↗', web));
    const drafts = await c.call('word.list');
    if (!root.isConnected) return;
    if (!current && drafts.length) {
      const initial = await c.call('word.get', {id: drafts[0].id});
      if (!root.isConnected) return;
      if (!current) select(initial);
    }
    nav.append(c.el('p', 'Local drafts', 'kicker'));
    for (const doc of drafts) {
      const item = c.list(doc.title || 'Untitled document', '', () => change('get', {id: doc.id}));
      item.setAttribute('aria-current', String(doc.id === current?.id));
      nav.append(item);
    }
    if (!current) {
      c.title(body, 'Documents', 'Word');
      body.append(c.el('p', 'Start a local draft or import the text of a Word document.'));
      return;
    }
    const id = current.id;
    const title = c.el('input');
    title.setAttribute('aria-label', 'Document title');
    title.placeholder = 'Document title';
    title.maxLength = 180;
    title.value = current.title;
    const editor = c.el('textarea');
    editor.setAttribute('aria-label', 'Document text');
    editor.maxLength = 250000;
    editor.rows = 15;
    editor.style.width = '100%';
    editor.value = current.text;
    const status = c.el('small', savedRevision === revision ? 'Saved on this device' : 'Saving…', 'muted');
    status.setAttribute('role', 'status');
    const wordCount = c.el('small', '', 'muted');
    const count = () => {
      const total = editor.value.trim().split(/\s+/u).filter(Boolean).length;
      wordCount.textContent = total.toLocaleString() + (total === 1 ? ' word' : ' words');
    };
    const save = async () => {
      try {
        await flush(c);
        if (id === current?.id && revision === savedRevision) status.textContent = 'Saved on this device';
      } catch (err) {
        status.textContent = 'Save failed. Copy your changes before reopening.';
        throw err;
      }
    };
    const edit = () => {
      if (current?.id !== id) return;
      current.title = title.value;
      current.text = editor.value;
      revision++;
      count();
      status.textContent = 'Saving…';
      clearTimeout(timer);
      timer = setTimeout(() => save().catch(error => c.notify(error.message)), 280);
    };
    title.oninput = editor.oninput = edit;
    title.onblur = editor.onblur = () => { if (revision !== savedRevision) save().catch(error => c.notify(error.message)); };
    const exportCopy = async () => {
      await save();
      const name = await c.call('word.export', {id});
      if (name) c.notify('Exported ' + name);
    };
    const localActions = c.group(c.button('Save draft', save),
                                 c.button('Export .docx copy', exportCopy, 'primary'), status);
    body.append(c.el('div', 'Local editor', 'kicker'), title, localActions, editor, wordCount,
                c.el('p', 'The local editor works with document text. Use Microsoft Word for web to edit formatting, images and layout.', 'drawer-note'));
    count();
  }
  async function reloadSaved(c){
    if(!current||revision!==savedRevision)return false;
    const doc=current,version=revision;
    const fresh=await c.call('word.get',{id:doc.id});
    if(current!==doc||version!==revision||!fresh||fresh.id!==doc.id)return false;
    if(doc.title===fresh.title&&doc.text===fresh.text)return false;
    select(fresh);return true;
  }
  return Object.freeze({saved:()=>revision===savedRevision,reloadSaved,mount, openFile, selectDraft:(id,c)=>choose('get',{id},c), flush});
})();
