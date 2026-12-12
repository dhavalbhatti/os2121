'use strict';
// Fusion can deliver many wheel ticks between two software paints. Advance
// the targeted surface once per frame, with no animation queue to drain.
window.MagScroll = (() => {
  let pending = null, frame = 0, enabled = false;
  const fractions = new WeakMap();
  const stage = document.getElementById('stage');
  function flush() {
    const {surface, pixels, pages} = pending;
    frame = 0;
    pending = null;
    if (!surface.isConnected || surface.closest('[hidden]')) return;
    const height = surface.clientHeight;
    if (!height) return;
    const raw = pixels + pages * height;
    const rest = fractions.get(surface) || 0;
    const distance = raw + (Math.sign(rest) === Math.sign(raw) ? rest : 0);
    fractions.set(surface, distance - Math.trunc(distance));
    // A stalled frame must not skip several screens of text on recovery.
    surface.scrollTop += Math.min(height, Math.max(-height, Math.trunc(distance)));
  }
  function cancel() {
    if (frame) cancelAnimationFrame(frame);
    pending = null;
    frame = 0;
  }
  function wheel(event) {
    if (!event.cancelable || event.defaultPrevented || event.ctrlKey || event.altKey ||
        event.metaKey || event.shiftKey || !event.deltaY || Math.abs(event.deltaX) >= Math.abs(event.deltaY)) return;
    const target = event.target;
    // Editors, nested document viewers and horizontal gestures keep native input.
    if (!(target instanceof Element) || target.closest('textarea,select,input,[contenteditable],audio,video,.textpreview,.tablewrap,.native-surface')) return;
    let surface = target.closest('.hub-scroll,.turns,#drawer,.pane-content,#home,#appearance-surface,#pinned');
    if (!surface) return;
    if (surface.id === 'drawer') surface = surface.querySelector('.hub-scroll') || surface;
    event.preventDefault();
    const direction = Math.sign(event.deltaY);
    if (!pending || pending.surface !== surface || pending.direction !== direction) {
      pending = {surface, direction, pixels:0, pages:0};
    }
    if (event.deltaMode === WheelEvent.DOM_DELTA_PAGE) pending.pages += event.deltaY;
    else pending.pixels += event.deltaY * (event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 20 : 1);
    if (!frame) frame = requestAnimationFrame(flush);
  }
  function configure(light) {
    if (light === enabled) return;
    enabled = light;
    document.documentElement.classList.toggle('light-rendering', light);
    if (light) stage.addEventListener('wheel', wheel, {passive:false});
    else {
      stage.removeEventListener('wheel', wheel);
      cancel();
    }
  }
  return Object.freeze({configure, cancel});
})();
