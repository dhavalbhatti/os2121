'use strict';
window.MagnesiumFocus = (() => {
  const periods = [
    {start: 5, end: 12, title: 'Morning', notes: [146.83, 220, 277.18]},
    {start: 12, end: 18, title: 'Afternoon', notes: [130.81, 196, 246.94]},
    {start: 18, end: 22, title: 'Evening', notes: [110, 164.81, 196]},
    {start: 0, end: 24, title: 'Night', notes: [98, 146.83, 174.61]}
  ];
  let session = null;
  let quiet = false;

  function currentPeriod() {
    const hour = new Date().getHours();
    return periods.find(period => hour >= period.start && hour < period.end);
  }

  function mix() {
    if (!session) return;
    session.master.gain.setTargetAtTime(quiet ? 0.006 : 0.025, session.audio.currentTime, 0.12);
  }

  function tune() {
    const period = currentPeriod();
    if (!session || session.period === period) return;
    session.period = period;
    session.tones.forEach((tone, i) => tone.frequency.setTargetAtTime(period.notes[i], session.audio.currentTime, 2));
  }

  async function set(enabled) {
    if (Boolean(session) === enabled) return;
    if (!enabled) {
      const {audio, master, timer} = session;
      session = null;
      clearInterval(timer);
      master.gain.setTargetAtTime(0, audio.currentTime, 0.04);
      window.setTimeout(() => audio.close().catch(() => {}), 240);
      return;
    }
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) throw new Error('Focus audio is unavailable.');
    const audio = new Audio();
    const master = audio.createGain();
    master.gain.value = 0;
    master.connect(audio.destination);
    const tones = [];
    const period = currentPeriod();
    for (const [i, hz] of period.notes.entries()) {
      const tone = audio.createOscillator(), volume = audio.createGain();
      const lfo = audio.createOscillator(), depth = audio.createGain();
      tone.frequency.value = hz;
      volume.gain.value = 0.44 - i * 0.06;
      lfo.frequency.value = 0.037 + 0.011 * i;
      depth.gain.value = 0.08;
      lfo.connect(depth).connect(volume.gain);
      tone.connect(volume).connect(master);
      lfo.start();
      tone.start();
      tones.push(tone);
    }
    const started = {audio, master, tones, period, timer: window.setInterval(tune, 60000)};
    session = started;
    try {
      await audio.resume();
      mix();
    } catch (error) {
      if (session === started) await set(false);
      throw error;
    }
  }

  return Object.freeze({
    set,
    get active() { return Boolean(session); },
    period: () => currentPeriod().title,
    duck(enabled) { quiet = Boolean(enabled); mix(); }
  });
})();
