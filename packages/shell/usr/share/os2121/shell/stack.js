'use strict';
window.MagStack = (() => {
  // Render a small, inert view of each local pane. Keep it in memory for
  // minimized windows. Browser windows keep their title and system icon.
  const previews = new Map();
  const elements = new Set(['SECTION','ARTICLE','ASIDE','NAV','HEADER','MAIN','DIV','P','PRE',
    'SPAN','STRONG','B','SMALL','H1','H2','H3','H4','UL','OL','LI','TABLE','TR','TH','TD','TBODY','THEAD']);
  function capture(panes, retained = []) {
    for (const pane of panes?.querySelectorAll('.pane[data-app]') || []) {
      // Stay within the preview budget even for long folder listings. Reading
      // innerText here would synchronously lay out the entire previous pane.
      if (retained.includes(pane.dataset.app) || !pane.isConnected || pane.closest('[hidden]') || pane.dataset.app.startsWith('native-')) continue;
      let budget = 150;
      const mirror = node => {
        if (--budget < 0) return null;
        if (node.nodeType === Node.TEXT_NODE) return document.createTextNode(node.textContent.slice(0, 150));
        if (node.nodeType !== Node.ELEMENT_NODE || node.hidden || node.getAttribute('aria-hidden') === 'true'
            || node.matches('script,style,audio,video,iframe,canvas,template,[type=password]')) return null;
        if (node.matches('img,svg,input,select,textarea')) {
          const shape = document.createElement('span');
          shape.className = 'mini-field';
          return shape;
        }
        const clone = document.createElement(elements.has(node.tagName) ? node.tagName.toLowerCase() : 'span');
        if (node.matches('button')) clone.className = 'mini-action';
        else if (typeof node.className === 'string') clone.className = node.className;
        for (const child of node.childNodes) {
          if (budget <= 0) break;
          const part = mirror(child);
          if (part) clone.append(part);
        }
        return clone;
      };
      const snapshot = document.createElement('span');
      snapshot.className = 'mini-canvas';
      for (const child of pane.children) {
        const part = mirror(child);
        if (part) snapshot.append(part);
      }
      previews.set(pane.dataset.app, snapshot);
    }
  }

  function decorate(panel, context) {
    const rows = Array.from(panel.querySelectorAll('[data-stack-key]'));
    if (!rows.length) return;
    const open = new Set(context.open);
    for (const key of previews.keys()) if (!open.has(key)) previews.delete(key);
    for (const row of rows) {
      const key = row.dataset.stackKey;
      const shape = document.createElement('span');
      shape.className = 'mini-window';
      shape.setAttribute('aria-hidden', 'true');
      if (open.has(key) && previews.has(key)) shape.append(previews.get(key).cloneNode(true));
      else shape.textContent = '◫';
      row.prepend(shape);
      row.classList.add('stack-preview-row');
      if (open.has(key)) {
        row.draggable = true;
        row.addEventListener('dragstart', event => {
          event.dataTransfer.setData('application/x-os2121-window', key);
          event.dataTransfer.effectAllowed = 'move';
        });
      }
      row.addEventListener('keydown', event => {
        const idx = rows.indexOf(row);
        const dest = {ArrowDown: (idx + 1) % rows.length, ArrowUp: (idx + rows.length - 1) % rows.length,
                      Home: 0, End: rows.length - 1};
        if (Object.hasOwn(dest, event.key)) { event.preventDefault(); rows[dest[event.key]].focus(); }
      });
    }
    if (open.size < 2 || typeof context.tilePair !== 'function') return;
    const zones = document.createElement('div');
    zones.className = 'stack-drop-zones';
    for (const side of ['left', 'right']) {
      const zone = document.createElement('span');
      zone.textContent = 'Tile ' + side;
      zone.addEventListener('dragover', event => {
        if (event.dataTransfer.types.includes('application/x-os2121-window')) {
          event.preventDefault(); event.dataTransfer.dropEffect = 'move';
        }
      });
      zone.addEventListener('drop', event => {
        event.preventDefault();
        const key = event.dataTransfer.getData('application/x-os2121-window');
        if (!open.has(key)) return;
        const partner = [context.active, ...(context.visible || []), ...open].find(id => open.has(id) && id !== key);
        if (!partner) return;
        Promise.resolve().then(() => side === 'left' ? context.tilePair(key, partner) : context.tilePair(partner, key))
          .catch(error => context.notify(error.message));
      });
      zones.append(zone);
    }
    panel.append(zones);
  }
  return Object.freeze({capture, decorate});
})();
