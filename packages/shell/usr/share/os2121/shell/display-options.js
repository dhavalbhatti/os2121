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
  const dimensions = value => value.replace('x', ' × ');
  const retinaSize = '3456x2168';
  const sizeLabel = value => dimensions(value) + (value === retinaSize ? ' · Retina' : '');

  function mount(parent, {machine, state, call, notify, status, setting, field, button, el}) {
    const view = el('section');
    view.dataset.displaySettings = '';
    parent.append(view);
    let activeOutput = '', modeKey, modeRevision = 0, monitors = {}, edited = false;
    let busy = false, scaling = false, followsHost = false, previewTimer, preview, lastError = '';
    const scale = el('select');
    options(scale, ['auto','1','1.25','1.33','1.5','1.75','2','2.66','4'], state.scale || 'auto',
      value => value === 'auto' ? 'Automatic' : Math.round(100 * Number(value)) + '%');
    scale.onchange = async () => {
      const value = scale.value;
      scaling = true;
      controls();
      try {
        await setting('scale', value);
        await status();
      } catch (err) { failure(err); }
      finally {
        scale.value = state.scale || 'auto';
        scaling = false;
        controls();
      }
    };
    scale.setAttribute('aria-label', 'Display scale');
    const scaleRow = field('Display scale', 'Reading scale…', scale);
    const scaleText = scaleRow.querySelector('small');

    const form = el('section');
    const output = el('select'), size = el('select'), rate = el('select');
    output.setAttribute('aria-label', 'Display');
    size.setAttribute('aria-label', 'Resolution');
    rate.setAttribute('aria-label', 'Refresh rate');
    const resolution = field('Resolution', 'Reading guest pixels…', size);
    const message = el('p', '', 'drawer-note');
    message.setAttribute('role', 'status');
    function explain(text) {
      message.textContent = text;
      message.hidden = !text;
    }
    function failure(error) {
      lastError = error.message || String(error);
      explain(lastError);
    }
    const apply = button('Preview display mode', () => tryMode(false));
    const retina = button('Preview Retina · 3456 × 2168', async () => {
      size.value = retinaSize;
      selectRates(monitors[output.value].rate);
      await tryMode(true);
    });
    const primary=button('Use for desktop',async()=>{
      if(busy||preview||!monitors[output.value])return;
      busy=true;controls();
      try{
        await call('display.primary',{output:output.value});
        edited=false;
        await status();await readModes(false);
        explain('Magnesium now follows this display.');
      }catch(error){failure(error)}
      finally{busy=false;controls()}
    });
    const rescan = button('Refresh modes', () => readModes(true));
    const keep = button('Keep', () => answer('display.keepMode'));
    const undo = button('Revert', () => answer('display.undoMode'));
    const toolbar = el('div', null, 'toolbar');
    toolbar.append(apply, retina, primary, rescan, keep, undo);
    form.append(field('Display', '', output), resolution, field('Refresh rate', '', rate), message, toolbar);

    const vm = el('section');
    vm.setAttribute('aria-label', 'VMware integration');
    const fit = button('Fit guest display', () => recover('display.fit'));
    const reconnect = button('Reconnect', () => recover('display.reconnect'));
    async function recover(method) {
      busy = true;
      controls();
      try {
        const result = await call(method);
        edited = false;
        await status();
        await readModes(false);
        if (method === 'display.fit' && result?.changed === false) {
          explain('VMware is still reporting the same guest size. Resize the Fusion window, or preview a larger resolution above.');
        } else {
          explain(method === 'display.fit' ? 'Following the VMware window size.' : 'VMware desktop connection restarted.');
        }
      } catch (err) { failure(err); }
      finally { busy = false; controls(); }
    }
    const resizing = field('Window resizing', 'Reading guest sizing policy…', fit);
    const sizingText = resizing.querySelector('small');
    const diagnostics = el('details', null, 'display-diagnostics');
    diagnostics.append(el('summary', 'VMware diagnostics & host settings'));
    const readings = {};
    for (const name of ['System service','Desktop agent','File transfer mount','OpenGL renderer','OpenGL acceleration','Shell rendering','Screen pixel ratio','Scrolling']) {
      readings[name] = el('span', 'Unknown');
      diagnostics.append(field(name, '', readings[name]));
    }
    diagnostics.append(el('p', 'In Fusion’s Display settings, enable full resolution for Retina. Under Single Window and Full Screen, choose the option that resizes the guest when the window changes.', 'drawer-note'));
    diagnostics.append(button('Copy display details', async () => {
      await status();
      const values = [
        ['Display output', activeOutput || 'Unknown'], ['Guest pixels', figure.hidden ? 'Unknown' : screen.textContent],
        ['Display scale', scaleText.textContent], ['Window resizing', sizingText.textContent],
        ...Object.entries(readings).map(([name, node]) => [name, node.textContent]),
        ...Object.entries(monitors).map(([name, m]) => [name + ' reported modes', Object.keys(m.sizes).join(', ') || 'None']),
        ['Last display error', lastError || 'None']
      ];
      await call('voice.copy', {text:values.map(([key, value]) => key+' — '+value).join('\n')});
      notify('Display details copied.');
    }));
    vm.append(field('Guest integration', 'Reconnect the desktop agent for resize and clipboard sharing.', reconnect), diagnostics);
    const figure = el('figure', null, 'display-preview'), screen = el('div', '', 'display-screen'), caption = el('figcaption');
    if(document.documentElement.classList.contains('eclipse')){
      const wallpaper=document.querySelector('#stage > .material-field').cloneNode(true);
      wallpaper.hidden=false;
      wallpaper.querySelector('#setup-tiles')?.remove();
      for(const node of wallpaper.querySelectorAll('[id]'))node.removeAttribute('id');
      figure.append(wallpaper);
    }
    figure.append(screen, caption);
    view.append(resizing, scaleRow, form, vm, figure);

    function controls() {
      const m = monitors[output.value];
      scale.disabled = scaling || busy || !!preview;
      output.disabled = size.disabled = !m || scaling || busy || !!preview;
      rate.disabled = size.disabled || rate.options.length < 2;
      primary.hidden=!!preview||Object.keys(monitors).length<2;
      primary.disabled=!m||scaling||busy||output.value===activeOutput;
      apply.hidden = rescan.hidden = !!preview;
      const hasRetina = m && (m.sizes[retinaSize] || m.suggested?.includes(retinaSize));
      const atRetinaSize = m?.size === retinaSize;
      const needsAuto = (state.scale || 'auto') !== 'auto' || !followsHost;
      retina.hidden = vm.hidden || !!preview || !hasRetina || (atRetinaSize
        ? !needsAuto : Number(m.size.split('x')[0]) >= 3456);
      retina.textContent = atRetinaSize ? 'Use automatic Retina sizing' : 'Preview Retina · 3456 × 2168';
      retina.disabled = busy || scaling;
      keep.hidden = undo.hidden = !preview;
      apply.disabled = busy || scaling || !m || !size.value || (m.size === size.value && m.rate === rate.value);
      rescan.disabled = keep.disabled = undo.disabled = busy;
      fit.disabled = reconnect.disabled = busy || scaling || !!preview;
    }
    function selectRates(wanted) {
      const m = monitors[output.value];
      const rates = m.sizes[size.value] || [];
      options(rate, rates.length ? rates : [''], wanted, hz => Number(hz) > 0 ? hz + ' Hz' : 'Driver default');
      controls();
    }
    function selectSizes(wantedSize, wantedRate) {
      const m = monitors[output.value];
      if (!m) {
        size.replaceChildren(); rate.replaceChildren();
        resolution.querySelector('small').textContent = 'No connected output reported.';
        controls(); return;
      }
      const reported = Object.keys(m.sizes);
      const suggested = (m.suggested || []).filter(s => !reported.includes(s));
      size.replaceChildren();
      const append = (label, values) => {
        if (!values.length) return;
        const group = el('optgroup');
        group.label = label;
        group.append(...values.map(s => new Option(sizeLabel(s), s)));
        size.append(group);
      };
      append('Reported resolutions', reported);
      append('Additional VMware preview sizes', suggested);
      // A visible list works without a native GTK popup in the shell window.
      size.size = Math.min(7, Math.max(2, size.options.length + size.children.length));
      const choices = [...reported, ...suggested];
      size.value = choices.includes(wantedSize) ? wantedSize : choices.includes(m.size) ? m.size : choices[0] || '';
      resolution.querySelector('small').textContent = m.size ? 'Current · '+dimensions(m.size)+' pixels' : 'Choose a size to preview.';
      selectRates(size.value === wantedSize ? wantedRate : m.rate);
    }
    async function readModes(preserve) {
      const revision = ++modeRevision;
      try {
        const next = await call('display.modes');
        if (!view.isConnected || revision !== modeRevision || preview) return;
        const selected = output.value, draftSize = size.value, draftRate = rate.value;
        monitors = next || {};
        const names = Object.keys(monitors);
        const hold = preserve && edited && names.includes(selected);
        options(output, names, hold ? selected : activeOutput, name => name);
        const m = monitors[output.value];
        selectSizes(hold ? draftSize : m?.size, hold ? draftRate : m?.rate);
        edited = !!(hold && draftSize === size.value && draftRate === rate.value);
        if (!names.length) explain('No adjustable display was reported. Reconnect the display, then refresh modes.');
        else if (hold && !edited) explain('The previous choice is no longer offered. Choose a size from the refreshed list.');
        else explain('');
      } catch (err) {
        if (view.isConnected && revision === modeRevision) failure(err);
      }
    }
    output.onchange = () => { edited = true; selectSizes(monitors[output.value].size, monitors[output.value].rate); };
    size.onchange = () => { edited = true; selectRates(monitors[output.value].rate); };
    rate.onchange = () => { edited = true; controls(); };

    async function refreshAfterPreview(text) {
      clearTimeout(previewTimer);
      preview = null;
      edited = false;
      await status();
      await readModes(false);
      explain(text);
    }
    async function retainedMessage(useAdaptive) {
      if (!useAdaptive) return 'Display mode saved.';
      try {
        if ((state.scale || 'auto') !== 'auto') await setting('scale', 'auto');
        scale.value = 'auto';
        return 'Retina size kept. Window sizing and display scale are automatic.';
      } catch (err) {
        lastError = err.message || String(err);
        return 'Display size kept. Select Automatic under Display scale. '+lastError;
      }
    }
    async function tryMode(useAdaptive) {
      busy = true;
      ++modeRevision;
      controls();
      try {
        const request = {output:output.value, size:size.value, rate:rate.value};
        if (useAdaptive) request.followHost = true;
        const result = await call('display.tryMode', request);
        if (!result) {
          await refreshAfterPreview(useAdaptive ? await retainedMessage(true) : 'Current display mode kept.');
        } else {
          const trial = {token:result.token, useAdaptive};
          preview = trial;
          const action = useAdaptive ? ' and enable automatic scaling' : '';
          explain('Keep '+dimensions(size.value)+action+'? The previous mode returns in '+result.seconds+' seconds.');
          previewTimer = setTimeout(async () => {
            if (!view.isConnected || preview !== trial) return;
            try { await refreshAfterPreview('Display preview expired.'); }
            catch (err) { failure(err); }
            finally { controls(); }
          }, (result.seconds+1)*1000);
        }
      } catch (err) { failure(err); }
      finally {
        busy = false; controls();
        if (preview) keep.focus();
      }
    }
    async function answer(method) {
      busy = true;
      controls();
      try {
        const trial = preview;
        const changed = await call(method, {token:trial.token});
        let text = 'The display preview expired or the display changed.';
        if (changed) text = method === 'display.keepMode' ? await retainedMessage(trial.useAdaptive) : 'Previous display mode restored.';
        await refreshAfterPreview(text);
      } catch (err) { failure(err); }
      finally { busy = false; controls(); }
    }

    function render(current) {
      const d = current.display || {};
      followsHost = d.followHost === true;
      vm.hidden = resizing.hidden = current.virtualization !== 'vmware';
      const known = (value, on, off) => typeof value === 'boolean' ? (value ? on : off) : 'Unknown';
      sizingText.textContent = d.followHost === true ? 'Automatic · Follow Fusion when its window moves or changes size.' :
        d.followHost === false ? 'Manual resolution. Select Fit guest display to follow the window.' : 'Fit the guest display to the VMware window.';
      readings['System service'].textContent = known(d.vmwareTools, 'Running', 'Stopped');
      readings['Desktop agent'].textContent = known(d.autoFit, 'Running on this display', 'Disconnected');
      readings['File transfer mount'].textContent = known(d.vmblockMounted, 'Mounted', 'Unmounted');
      readings['OpenGL renderer'].textContent = d.graphicsRenderer || 'Unknown';
      readings['OpenGL acceleration'].textContent = ({hardware:'Hardware', software:'Software'})[d.graphicsAcceleration] || 'Unknown';
      readings['Shell rendering'].textContent = ({automatic:'Automatic',accelerated:'GPU requested',software:'Software fallback'})[d.shellRendering] || 'Unknown';
      readings['Screen pixel ratio'].textContent=Number(window.devicePixelRatio||1).toFixed(2)+'×';
      readings.Scrolling.textContent=state.motion===false||matchMedia('(prefers-reduced-motion: reduce)').matches ? 'Native · Reduced motion' : 'Native · Smooth';
      const reasons = {'manual':'Selected manually','physical-size':'From display density','guest-pixels':'From guest pixel dimensions','default':'System default'};
      const density = d.scaleSource === 'physical-size' && d.detectedDpi > 0 ? ' · ' + Math.round(d.detectedDpi) + ' ppi' : '';
      scaleText.textContent = Number(d.resolvedScale) > 0 ? [Math.round(100*d.resolvedScale)+'%', reasons[d.scaleSource]].filter(Boolean).join(' · ')+density : 'Scale unavailable';
      if(d.requestedScale>d.resolvedScale)scaleText.textContent+=' · Fitted to this screen. Your preferred scale is saved.';
      const width = d.pixelWidth, height = d.pixelHeight;
      figure.hidden = !(width > 0 && height > 0);
      if (!figure.hidden) {
        screen.textContent = width + ' × ' + height;
        screen.style.aspectRatio = width + ' / ' + height;
        caption.textContent = [d.output, vm.hidden ? 'Display pixels' : 'Guest display pixels'].filter(Boolean).join(' · ');
      }
      activeOutput = d.output || '';
      const key = [activeOutput,width,height,d.width,d.height].join('/');
      if (key !== modeKey) {
        modeKey = key;
        if (!preview && !busy) readModes(true);
      }
    }
    controls();
    view.addEventListener('guest-display', event => render(event.detail));
    render(machine);
  }
  return {mount, update};
})();
