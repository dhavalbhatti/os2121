'use strict';
window.MagDisplay = (() => {
  function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function options(control, values, selected, title) {
    control.replaceChildren(...values.map(value => new Option(title(value), value)));
    if (values.includes(selected)) control.value = selected;
  }
  async function mount(parent, {call, notify, status}) {
    const form = element('section');
    parent.append(form);
    try {
      const outputs = await call('display.modes');
      if (!form.isConnected || !Object.keys(outputs).length) return;
      function select(caption) {
        const label = element('label');
        label.className = 'config-row';
        const control = element('select');
        label.append(element('strong', caption), control);
        form.append(label);
        return control;
      }
      const output = select('Display'), size = select('Resolution'), rate = select('Refresh rate');
      options(output, Object.keys(outputs), '', name => name);
      function rates() {
        const current = outputs[output.value];
        options(rate, current.sizes[size.value] || [], current.rate, hz => hz + ' Hz');
      }
      function sizes() {
        const current = outputs[output.value];
        options(size, Object.keys(current.sizes), current.size, s => s.replace('x',' × '));
        rates();
      }
      sizes(); size.onchange = rates; output.onchange = sizes;
      const buttons = element('div'), apply = element('button', 'Apply display mode');
      buttons.className = 'toolbar';
      apply.className = 'ghost';
      buttons.append(apply); form.append(buttons);
      apply.onclick = async () => {
        apply.disabled = true;
        try {
          const result = await call('display.tryMode', {output:output.value, size:size.value, rate:rate.value});
          if (!result) {notify('This display mode is already active.'); apply.disabled = false; return;}
          const prompt = element('p', 'Keep this display mode? It will revert in ' + result.seconds + ' seconds.');
          prompt.setAttribute('role', 'status');
          const keep = element('button', 'Keep'), undo = element('button', 'Revert');
          buttons.replaceChildren(prompt, keep, undo);
          const refresh = async () => {
            if (form.isConnected) { form.remove(); await mount(parent,{call,notify,status}); }
            await status();
          };
          const timer = setTimeout(() => refresh().catch(e=>notify(e.message)), (result.seconds + 1) * 1000);
          const answer = async method => {
            keep.disabled = undo.disabled = true;
            try {
              await call(method,{token:result.token}); clearTimeout(timer); await refresh();
            } catch (err) { notify(err.message); }
          };
          keep.onclick = () => answer('display.keepMode');
          undo.onclick = () => answer('display.undoMode');
          keep.focus();
        } catch (err) {apply.disabled = false; notify(err.message);}
      };
    } catch (err) {if (form.isConnected) form.append(element('p', err.message));}
  }
  return {mount};
})();
