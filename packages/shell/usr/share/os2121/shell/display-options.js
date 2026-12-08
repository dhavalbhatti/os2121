'use strict';
window.MagDisplay = (() => {
  function update(machine) {
    const view = document.querySelector('[data-display-settings]');
    if (view) view.dispatchEvent(new CustomEvent('guest-display', {detail:machine}));
  }

  function options(control, values, selected, label) {
    control.replaceChildren(...values.map(value => new Option(label(value), value)));
    if (values.includes(selected)) control.value = selected;
  }

  function mount(parent, {machine, state, call, notify, status, setting, field, pick, button, el}) {
    const view = el('section');
    view.dataset.displaySettings = '';
    parent.append(view);

    const scale = pick({auto:'Automatic', '1':'100%', '1.25':'125%', '1.5':'150%', '1.75':'175%', '2':'200%'}, state.scale || 'auto', async value => {
      scale.disabled = true;
      try {
        await setting('scale', value);
        await status();
      } finally {
        scale.value = state.scale || 'auto';
        scale.disabled = false;
      }
    });
    scale.setAttribute('aria-label', 'Display scale');
    const scaleRow = field('Display scale', 'Reading scale…', scale);
    const scaleText = scaleRow.querySelector('small');

    const vm = el('section');
    vm.setAttribute('aria-label', 'VMware integration');
    const fit = button('Fit guest display', () => recover('display.fit'));
    const reconnect = button('Reconnect', () => recover('display.reconnect'));
    async function recover(method) {
      fit.disabled = reconnect.disabled = true;
      try {
        await call(method);
        notify(method === 'display.fit' ? 'Automatic window resizing selected.' : 'VMware desktop connection restarted.');
      } finally {
        try { await status(); }
        finally { fit.disabled = reconnect.disabled = false; }
      }
    }
    const resizing = field('Window resizing', 'Reading guest sizing policy…', fit);
    const sizingText = resizing.querySelector('small');
    vm.append(resizing,
      field('Guest integration', 'Reconnect the desktop agent for resize and clipboard sharing.', reconnect));
    const diagnostics = el('details', null, 'display-diagnostics');
    const item = name => {
      const text = el('span', 'Unknown');
      diagnostics.append(field(name, '', text));
      return text;
    };
    diagnostics.append(el('summary', 'VMware diagnostics & host settings'));
    const service = item('System service'), session = item('Desktop agent'), fileTransfer = item('File transfer mount');
    diagnostics.append(el('p', 'On your Mac, open Fusion’s virtual machine settings. Under Display, enable full resolution for Retina and choose to resize the virtual machine to fit its window. Under Isolation, enable copy and paste.', 'drawer-note'));
    diagnostics.append(button('Copy display details', async () => {
      await status();
      const values = [
        ['Display output', activeOutput || 'Unknown'],
        ['Guest pixels', figure.hidden ? 'Unknown' : screen.textContent],
        ['Display scale', scaleText.textContent],
        ['Window resizing', sizingText.textContent],
        ['System service', service.textContent],
        ['Desktop agent', session.textContent],
        ['File transfer mount', fileTransfer.textContent]
      ];
      await call('voice.copy', {text:values.map(([key, value]) => key+' — '+value).join('\n')});
      notify('Display details copied.');
    }));
    vm.append(diagnostics);

    const form = el('section');
    const figure = el('figure', null, 'display-preview');
    const screen = el('div', '', 'display-screen');
    const caption = el('figcaption');
    figure.append(screen, caption);
    view.append(scaleRow, vm, form, figure);

    let modeKey, modeRevision = 0, edited = false, previewPending = false;
    let activeOutput = '';
    function render(current) {
      const d = current.display || {};
      vm.hidden = current.virtualization !== 'vmware';
      const known = (value, on, off) => typeof value === 'boolean' ? (value ? on : off) : 'Unknown';
      sizingText.textContent = d.followHost === true ? 'Automatic · Use VMware’s preferred resolution.' :
        d.followHost === false ? 'Manual resolution. Fit guest display to follow the VMware window.' :
          'Fit the guest display to the VMware window.';
      service.textContent = known(d.vmwareTools, 'Running', 'Stopped');
      session.textContent = known(d.autoFit, 'Running on this display', 'Disconnected');
      fileTransfer.textContent = known(d.vmblockMounted, 'Mounted', 'Unmounted');
      const reasons = {'manual':'Selected manually','physical-size':'From display density','guest-pixels':'From guest pixel dimensions','default':'System default'};
      const density = d.scaleSource === 'physical-size' && d.detectedDpi > 0 ? ' · ' + Math.round(d.detectedDpi) + ' ppi' : '';
      scaleText.textContent = Number(d.resolvedScale) > 0 ? [Math.round(100*d.resolvedScale)+'%', reasons[d.scaleSource]].filter(Boolean).join(' · ')+density : 'Scale unavailable';
      const width = d.pixelWidth, height = d.pixelHeight;
      figure.hidden = !(width > 0 && height > 0);
      if (!figure.hidden) {
        screen.textContent = width + ' × ' + height;
        screen.style.aspectRatio = width + ' / ' + height;
        caption.textContent = [d.output, vm.hidden ? 'Display pixels' : 'Guest display pixels'].filter(Boolean).join(' · ');
      }
      activeOutput = d.output || '';
      const key = [activeOutput,width,height,d.width,d.height].join('/');
      if (key !== modeKey && !edited && !previewPending) {
        modeKey = key;
        loadModes();
      }
    }

    async function loadModes() {
      const revision = ++modeRevision;
      try {
        const outputs = await call('display.modes');
        if (!view.isConnected || revision !== modeRevision) return;
        form.replaceChildren();
        const names = Object.keys(outputs || {}).filter(n => Object.keys(outputs[n].sizes || {}).length);
        if (!names.length) {
          form.append(el('p', 'No adjustable display modes reported.', 'drawer-note'));
          return;
        }
        function select(title) {
          const label = el('label', null, 'config-row'), control = el('select');
          label.append(el('strong', title), control);
          form.append(label);
          return control;
        }
        const output = select('Display'), size = select('Resolution'), rate = select('Refresh rate');
        options(output, names, activeOutput, name => name);
        function rates() {
          const current = outputs[output.value];
          options(rate, current.sizes[size.value] || [], current.rate, hz => hz + ' Hz');
        }
        function sizes() {
          const current = outputs[output.value];
          options(size, Object.keys(current.sizes), current.size, s => s.replace('x',' × '));
          rates();
        }
        sizes();
        output.onchange = () => { edited = true; sizes(); };
        size.onchange = () => { edited = true; rates(); };
        rate.onchange = () => { edited = true; };
        const buttons = el('div', null, 'toolbar');
        const apply = button('Apply display mode', async () => {
          apply.disabled = previewPending = true;
          try {
            const result = await call('display.tryMode', {output:output.value, size:size.value, rate:rate.value});
            if (!result) {
              edited = previewPending = apply.disabled = false;
              await status();
              notify('Current display mode kept.');
              return;
            }
            output.disabled = size.disabled = rate.disabled = true;
            const prompt = el('p', 'Keep this display mode? It will revert in '+result.seconds+' seconds.');
            prompt.setAttribute('role', 'status');
            async function refresh() {
              edited = previewPending = false;
              modeKey = undefined;
              await status();
            }
            let finished = false;
            const timer = setTimeout(() => { finished = true; refresh().catch(e => notify(e.message)); }, (result.seconds+1)*1000);
            async function answer(method) {
              keep.disabled = undo.disabled = true;
              try {
                const changed = await call(method, {token:result.token});
                if (!changed && !finished) notify('The display preview has expired.');
                if (!finished) {
                  finished = true;
                  clearTimeout(timer);
                  await refresh();
                }
              } finally { keep.disabled = undo.disabled = false; }
            }
            const keep = button('Keep', () => answer('display.keepMode'));
            const undo = button('Revert', () => answer('display.undoMode'));
            buttons.replaceChildren(prompt, keep, undo);
            keep.focus();
          } catch (err) {
            apply.disabled = previewPending = false;
            throw err;
          }
        });
        buttons.append(apply);
        form.append(buttons);
      } catch (err) {
        if (view.isConnected && revision === modeRevision) {
          form.replaceChildren(el('p',err.message,'drawer-note'),button('Read display modes again', loadModes));
        }
      }
    }
    view.addEventListener('guest-display', event => render(event.detail));
    render(machine);
  }
  return {mount, update};
})();
