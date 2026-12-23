/* Header emblem: loops the gold-only opening (0.5 to 2.2 s) of the approved Veo reveal, cross-fading two players.
   The static emblem stays under reduced motion, Save-Data, or if playback is refused. */
(() => {
  'use strict';
  const box = document.querySelector('[data-gold]'), c = navigator.connection;
  if (!box || matchMedia('(prefers-reduced-motion: reduce)').matches || (c && c.saveData)) return;
  const IN = 0.5, OUT = 2.2, FADE = 0.45;
  const make = () => { const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.preload = 'auto'; v.tabIndex = -1; v.setAttribute('aria-hidden', 'true'); v.src = '/assets/v2/media/bs-reveal-v02c4-sq-20261218.mp4#t=' + IN; box.append(v); return v; };
  const vs = [make(), make()]; let i = 0, busy = false;
  const start = (v) => { v.currentTime = IN; return v.play(); };
  const tick = () => {
    const v = vs[i];
    if (!busy && v.currentTime >= OUT - FADE) {
      busy = true; const n = vs[1 - i];
      start(n).then(() => { n.classList.add('on'); v.classList.remove('on'); i = 1 - i; setTimeout(() => { v.pause(); busy = false; }, FADE * 1000); }).catch(() => { busy = false; });
    }
  };
  start(vs[0]).then(() => { vs[0].classList.add('on'); box.classList.add('live'); setInterval(tick, 40); }).catch(() => vs.forEach((v) => v.remove()));
})();
