'use strict';
// Native overflow scrolling lets WebKit merge wheel events without waiting
// for JavaScript. Never synthesize movement, cancel input or alter momentum.
window.MagScroll = (() => {
  const root = document.documentElement;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let entering = null;
  function configure(display = {}) {
    const gpu = display.graphicsAcceleration === 'hardware' && display.shellRendering !== 'software';
    root.classList.toggle('light-rendering', !gpu);
  }
  function cancel() {
    entering?.cancel();
    entering = null;
  }
  function enter(pane) {
    cancel();
    if (!pane || reduced.matches || root.classList.contains('reduce-motion') || document.hidden) return;
    // Never blend two Retina frames. On software, limit repainting to
    // the title, keeping the newly selected app ready for immediate input.
    const light = root.classList.contains('light-rendering');
    const target = light ? document.getElementById('app-title') : pane;
    if (!target?.animate) return;
    const frames = light ? [{opacity:.65},{opacity:1}] :
      [{transform:'translateX(7px)'},{transform:'translateX(0px)'}];
    entering = target.animate(frames, {duration:light ? 100 : 135,easing:'cubic-bezier(.2,.7,.3,1)'});
    entering.onfinish = event => { if (event.target === entering) entering = null; };
  }
  reduced.addEventListener('change',cancel);
  return Object.freeze({configure, cancel, enter});
})();
