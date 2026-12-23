/* Baseline Strength site v2 — progressive enhancement only. Every section is complete without this file. */
(() => {
  'use strict';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const saveData = navigator.connection && navigator.connection.saveData;
  const y = document.getElementById('year'); if (y) y.textContent = new Date().getFullYear();

  // Close the mobile menu after choosing a link.
  document.querySelectorAll('.menu nav a').forEach((a) => a.addEventListener('click', () => a.closest('details').removeAttribute('open')));

  // Coaching-tier buttons preselect the matching enquiry option.
  const sel = document.getElementById('f-interest');
  document.querySelectorAll('[data-interest]').forEach((a) => a.addEventListener('click', () => { if (sel) sel.value = a.dataset.interest; }));

  // Phase figures: draw once when first seen. Skipped under reduced motion (figures are already complete).
  if (!reduced.matches && 'IntersectionObserver' in window) {
    const figs = [...document.querySelectorAll('.phase figure.g')];
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
    }), { threshold: 0.35 });
    figs.forEach((f) => {
      const r = f.getBoundingClientRect();
      if (r.top > innerHeight) { f.classList.add('armed'); io.observe(f); }   // never hide what is already on screen
    });
  }

  // Emblem reveal: plays once when visible; never autoplays under reduced motion or Save-Data.
  const tile = document.querySelector('[data-reveal]');
  if (tile) {
    const v = tile.querySelector('video'), btn = tile.querySelector('.replay');
    const play = () => { v.preload = 'auto'; v.currentTime = 0; v.play().then(() => { btn.hidden = true; }).catch(() => { btn.hidden = false; }); };
    v.addEventListener('ended', () => { btn.textContent = 'Replay'; btn.hidden = false; });
    btn.addEventListener('click', play);
    if (reduced.matches || saveData) { btn.hidden = false; }
    else if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect(); setTimeout(play, 350); } }, { threshold: 0.5 });
      io.observe(tile);
    }
  }

  // Enquiry form: same payload and endpoint as the current production site (/api/contact).
  document.querySelectorAll('[data-contact-form]').forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const status = form.querySelector('.status');
      const data = Object.fromEntries(new FormData(form).entries());
      data.site = form.dataset.site || 'Baseline Strength';
      if (!data.name || !data.email || !data.message) {
        status.textContent = 'Please complete your name, email and message.';
        status.classList.add('is-error');
        (form.querySelector(':invalid') || form.querySelector('input')).focus();
        return;
      }
      status.classList.remove('is-error');
      status.textContent = 'Sending…';
      button.disabled = true;
      try {
        const response = await fetch('/api/contact', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.message || 'Send failed');
        form.reset();
        status.textContent = 'Sent. Thanks, I’ll reply using the details you provided.';
      } catch (error) {
        status.textContent = 'Couldn’t send that just now. Please try again, or message @BaselineStrengthAus on Instagram.';
        status.classList.add('is-error');
      } finally {
        button.disabled = false;
      }
    });
  });
})();
