'use strict';
window.MagnesiumProjects = (() => {
  const providers = {chatgpt: 'ChatGPT', claude: 'Claude', gemini: 'Gemini'};
  const folders = ['Projects', 'Downloads', 'Shared', 'Generated', 'Chats'];
  const bridge = (method, args = {}) => window.os2121.call('projects.' + method, args);
  const api = {
    list: () => bridge('list'),
    save: record => bridge('save', record),
    open: id => bridge('open', {id}),
    handoff: (location, name, workspace, directory='') => bridge('handoff', {location, directory, name, workspace})
  };

  async function resume(id, c) {
    const record = await api.open(id);
    await window.MagWork.restoreSelection({folder: record.filesTab, directory:record.directory||'', name: record.fileName, noteId: record.noteId}, c);
    await c.restoreLayout(record);
  }

  async function projects(root, c) {
    const name = c.el('input');
    name.type = 'text';
    name.maxLength = 96;
    name.placeholder = 'New or existing project name';
    name.setAttribute('aria-label', 'Project name');
    const saved = c.el('div');
    const form = c.el('form', null, 'toolbar');
    const save = c.el('button', 'Save layout', 'primary');
    save.type = 'submit';
    form.append(name, save);
    root.append(form, saved);

    async function refreshList() {
      const records = await api.list();
      saved.replaceChildren();
      if (!records.length) {
        saved.append(c.el('p', 'Save a project to reopen its workspace, apps, file and note.', 'empty'));
      }
      for (const item of records) {
        const date = new Date(item.updated).toLocaleDateString();
        saved.append(c.list(item.name, date, () => resume(item.id, c)));
      }
    }

    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (save.disabled) return;
      const projectName = name.value.trim();
      if (!projectName) { name.focus(); return; }
      save.disabled = true;
      try {
        const selected = await window.MagWork.workspaceSelection(c);
        const layout = c.getLayout();
        const record = await api.save({...layout, name: projectName, filesTab: selected.folder,
                                      directory:selected.directory||'', fileName: selected.name, noteId: selected.noteId || ''});
        name.value = '';
        await refreshList();
        c.notify('Saved layout for ' + record.name + '.');
      } catch (error) {
        c.notify(error.message || String(error));
      } finally {
        save.disabled = false;
      }
    });
    await refreshList();
  }

  function selector(c, title, values) {
    const label = c.el('label', title);
    const select = c.el('select');
    for (const [id, caption] of values) {
      const option = c.el('option', caption);
      option.value = id;
      select.append(option);
    }
    label.append(select);
    return {label, select};
  }

  async function handoff(root, c) {
    const selected = await window.MagWork.workspaceSelection(c);
    const active = c.getLayout().workspace;
    const places=folders.map(folder => [folder, folder]);
    if(selected.directory)places.unshift(['current',selected.folder+' / '+selected.directory]);
    const location=selector(c,'Folder',places);
    function folderSelection(){
      return location.select.value==='current'?{location:selected.folder,directory:selected.directory}:{location:location.select.value,directory:''};
    }
    const file = selector(c, 'File', []);
    const destination = selector(c, 'Second opinion from', Object.entries(providers).filter(([id]) => id !== active));
    const result = c.el('div');
    result.setAttribute('aria-live', 'polite');
    const copy = c.button('Prepare file', async () => {
      if (copy.disabled) return;
      const place = location.select.value, name = file.select.value, workspace = destination.select.value;
      copy.disabled = true;
      try {
        const source=folderSelection();
        const staged = await api.handoff(source.location, name, workspace, source.directory);
        if (file.select.value !== name || location.select.value !== place || destination.select.value !== workspace) return;
        result.replaceChildren(c.el('p', `Ready in Shared/${staged.name}. Attach this file in ${providers[workspace]} when you want to share it.`, 'drawer-note'),
                               c.button('Open ' + providers[workspace], () => c.activateWorkspace(workspace, true)));
      } finally {
        copy.disabled = !file.select.value || file.select.disabled;
      }
    }, 'primary');
    location.select.value = selected.directory?'current':folders.includes(selected.folder)?selected.folder:folders[0];
    root.append(location.label, file.label, destination.label,
                c.el('p', 'Prepare a local copy of a UTF-8 text file up to 1 MiB. Choose what to attach after opening the provider.', 'drawer-note'), copy, result);
    let revision = 0;
    async function updateFiles(preferred = '') {
      const token = ++revision;
      result.replaceChildren();
      file.select.disabled = true;
      copy.disabled = true;
      file.select.replaceChildren();
      const items = await c.call('files.list', folderSelection());
      if (token !== revision) return;
      for (const item of items) {
        if (item.isDir || item.size > 1048576 || !/\.(txt|md|csv|tsv|json|log)$/i.test(item.name)) continue;
        const option = c.el('option', item.name);
        option.value = item.name;
        file.select.append(option);
      }
      if (!file.select.options.length) {
        file.select.append(c.el('option', 'No supported files in this folder'));
        return;
      }
      const placeholder = c.el('option', 'Choose a file');
      placeholder.value = '';
      file.select.prepend(placeholder);
      file.select.value = Array.from(file.select.options).some(o => o.value === preferred) ? preferred : '';
      file.select.disabled = false;
      copy.disabled = !file.select.value;
    }
    location.select.addEventListener('change', () => updateFiles().catch(error => c.notify(error.message)));
    file.select.addEventListener('change', () => { copy.disabled = !file.select.value; result.replaceChildren(); });
    destination.select.addEventListener('change', () => result.replaceChildren());
    await updateFiles(selected.name);
  }

  async function mount(parent, c, mode = 'projects') {
    const root = c.el('div');
    parent.append(root);
    try {
      if (mode === 'handoff') await handoff(root, c);
      else await projects(root, c);
    } catch (error) {
      root.append(c.el('p', error.message || String(error), 'drawer-note'));
    }
  }
  return Object.freeze({...api, resume, mount});
})();
