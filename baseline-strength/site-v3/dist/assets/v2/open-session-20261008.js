(() => {
  'use strict';
  const TZ = 'Australia/Melbourne';
  const SITE = 'https://baselinestrength.com/open';
  const OPEN_BEFORE_MIN = 15;   // embed appears this long before the start
  const OVERRUN_MIN = 30;       // live state holds this long after the planned end
  const YT_ID = /^[A-Za-z0-9_-]{11}$/;

  const raw = window.BASELINE_OPEN_SESSION || {};
  const params = new URLSearchParams(location.search);
  const previewState = params.get('state');
  const isPreview = ['tba', 'upcoming', 'soon', 'live', 'replay', 'ended'].includes(previewState);

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => [...document.querySelectorAll(sel)];
  const setText = (sel, text) => $$(sel).forEach((el) => { el.textContent = text; });

  const yr = document.getElementById('year');
  if (yr) yr.textContent = new Date().getFullYear();

  // ---------- config ----------
  const cfg = {
    number: String(raw.number || '01'),
    title: String(raw.title || 'Open Session'),
    duration: Number(raw.durationMinutes) > 0 ? Number(raw.durationMinutes) : 30,
    videoId: YT_ID.test(String(raw.youtubeVideoId || '')) ? String(raw.youtubeVideoId) : '',
    replay: raw.replayAvailable !== false,
    start: null
  };
  if (raw.start) {
    const d = new Date(raw.start);
    if (!Number.isNaN(d.getTime()) && /[+-]\d{2}:\d{2}$|Z$/.test(String(raw.start))) cfg.start = d;
    else console.warn('[open-session] start must be ISO with offset, e.g. 2026-10-22T19:00:00+11:00');
  }
  if (raw.youtubeVideoId && !cfg.videoId) console.warn('[open-session] youtubeVideoId is not a valid 11-character ID; ignored.');

  // Preview mode (QC only): fabricate nothing visible to the public — the page says it is a preview.
  let nowOffset = 0;
  if (isPreview) {
    const sample = new Date(Date.now() + 3 * 864e5);
    sample.setMinutes(0, 0, 0);
    if (!cfg.start && previewState !== 'tba') cfg.start = sample;
    if (cfg.start) {
      const s = cfg.start.getTime();
      const target = { tba: null, upcoming: s - 3 * 864e5 + 4 * 36e5, soon: s - 6 * 6e4, live: s + 8 * 6e4, replay: s + 2 * 864e5, ended: s + 2 * 864e5 }[previewState];
      if (target) nowOffset = target - Date.now();
    }
    if (previewState === 'tba') cfg.start = null;
    if (previewState === 'ended') cfg.replay = false;
    const banner = $('[data-preview-banner]');
    if (banner) {
      banner.hidden = false;
      banner.textContent = `PREVIEW — “${previewState}” state with ${raw.start ? 'the configured date' : 'a sample date'}${cfg.videoId ? '' : ' and no stream ID'}. Remove ?state= to see the real page.`;
    }
  }
  const now = () => new Date(Date.now() + nowOffset);

  // ---------- formatting ----------
  const fmt = (opts) => new Intl.DateTimeFormat('en-AU', { timeZone: TZ, ...opts });
  const tzName = (d) => (fmt({ timeZoneName: 'short' }).formatToParts(d).find((p) => p.type === 'timeZoneName') || {}).value || 'Melbourne time';
  const longWhen = (d) => `${fmt({ weekday: 'long', day: 'numeric', month: 'long' }).format(d)} · ${fmt({ hour: 'numeric', minute: '2-digit' }).format(d).replace(' ', '\u202f')} ${tzName(d)}`;
  const tickWhen = (d) => `${fmt({ weekday: 'short' }).format(d)} ${fmt({ day: 'numeric', month: 'short' }).format(d)} · ${fmt({ hour: 'numeric', minute: '2-digit' }).format(d)}`.toUpperCase();
  // Show the viewer's own time only when their clock actually differs from Melbourne's.
  const localDiffers = (d) => {
    const o = { weekday: 'short', hour: 'numeric', minute: '2-digit' };
    return new Intl.DateTimeFormat('en-AU', o).format(d) !== fmt(o).format(d);
  };
  const localWhen = (d) => new Intl.DateTimeFormat('en-AU', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' }).format(d);

  // ---------- state ----------
  function stateAt(t) {
    if (!cfg.start) return 'tba';
    const s = cfg.start.getTime();
    const end = s + cfg.duration * 6e4;
    if (t < s - OPEN_BEFORE_MIN * 6e4) return 'upcoming';
    if (t < s) return 'soon';
    if (t < end + OVERRUN_MIN * 6e4) return 'live';
    return cfg.videoId && cfg.replay ? 'replay' : 'ended';
  }

  const COPY = {
    tba: {
      kicker: `Baseline Open Session ${cfg.number} · Online · Free`,
      label: 'Next session', headline: 'Date being confirmed',
      note: 'Leave your email and you’ll hear the date first.',
      primary: ['Register interest', '#reserve'], nav: 'Register interest',
      watchKicker: 'Watch here', watchHeading: 'The stream will open on this page.',
      holding: 'Date being confirmed.', holdingNote: 'Register below and the date comes to your inbox.',
      reserveHeading: 'Register interest.', reserveCopy: 'Free. Leave your email and you’ll be told the date first, then sent the link. Questions in advance are welcome.',
      button: 'Register my interest →', kind: 'interest'
    },
    upcoming: {
      label: 'Next session', note: 'Melbourne time. The stream opens on this page — nothing to install.',
      primary: ['Reserve a place', '#reserve'], nav: 'Reserve a place',
      watchKicker: 'Watch here', watchHeading: 'The stream opens on this page.',
      holding: 'Stream opens here.', holdingNote: 'Come back to this page at the start time.',
      reserveHeading: 'Reserve a place.', reserveCopy: 'Free. You’ll get the link and a reminder by email. Send a question in advance if you have one — it’s the easiest way to make sure it gets answered.',
      button: 'Reserve my place →', kind: 'rsvp'
    },
    soon: {
      label: 'Starting soon', note: 'The stream is open below. It starts on time.',
      primary: ['Go to the stream', '#watch'], nav: 'Watch',
      watchKicker: 'Starting soon', watchHeading: 'Starting in a few minutes.',
      holding: 'Starting in a few minutes.', holdingNote: 'Stay on this page — the player appears here.',
      reserveHeading: 'Send a question.', reserveCopy: 'Send it here and it’ll be picked up in the Q&A if time allows.',
      button: 'Send question →', kind: 'question'
    },
    live: {
      label: 'Live now', headline: 'We’re live.', note: 'Watching here needs nothing but this page.',
      primary: ['Watch now', '#watch'], nav: 'Watch live',
      watchKicker: 'Live now', watchHeading: 'Live now.',
      holding: 'Live now.', holdingNote: 'The stream link is being finalised — check @BaselineStrengthAus on Instagram.',
      reserveHeading: 'Send a question.', reserveCopy: 'Send it here and it’ll be picked up in the Q&A if time allows.',
      button: 'Send question →', kind: 'question'
    },
    replay: {
      label: 'Replay', headline: 'Watch the replay', note: 'Missed it live? The full session is below.',
      primary: ['Watch the replay', '#watch'], nav: 'Next session',
      watchKicker: 'Replay', watchHeading: 'The full session.',
      holding: 'Replay', holdingNote: '',
      reserveHeading: 'Hear about the next one.', reserveCopy: 'Leave your email and you’ll hear the next session date first. A question for next time is welcome too.',
      button: 'Tell me about the next one →', kind: 'interest'
    },
    ended: {
      label: 'Session finished', headline: 'This session has finished', note: 'The next date will be announced here and on Instagram.',
      primary: ['Hear about the next one', '#reserve'], nav: 'Next session',
      watchKicker: 'Finished', watchHeading: 'This session has finished.',
      holding: 'Session finished.', holdingNote: 'A replay isn’t available for this one.',
      reserveHeading: 'Hear about the next one.', reserveCopy: 'Leave your email and you’ll hear the next session date first.',
      button: 'Tell me about the next one →', kind: 'interest'
    }
  };

  let current = null;
  let formKind = 'interest';

  function render() {
    const t = now().getTime();
    const state = stateAt(t);
    updateCountdown(t, state);
    if (state === current) return;
    current = state;
    const c = COPY[state];
    document.body.dataset.state = state;
    // State-aware page hierarchy. During interest gathering, the form sits immediately under
    // the hero; once a session is scheduled, content flows into the session/watch experience.
    const hero = $('.open-hero');
    const session = document.getElementById('session');
    const watch = document.getElementById('watch');
    const reserve = document.getElementById('reserve');
    if (state === 'tba' && hero && reserve && hero.nextElementSibling !== reserve) hero.after(reserve);
    if (state !== 'tba' && watch && reserve && reserve.previousElementSibling !== watch) watch.after(reserve);
    const watchAnchor = (state === 'soon' || state === 'live' || state === 'replay') ? hero : session;
    if (watch && watchAnchor && watchAnchor.nextElementSibling !== watch) watchAnchor.after(watch);

    setText('[data-session-kicker]', state === 'live' ? `Live now · Baseline Open Session ${cfg.number}` : `Baseline Open Session ${cfg.number} · Online · Free`);
    setText('[data-session-number]', cfg.number);
    setText('[data-session-duration]', String(cfg.duration));
    const when = cfg.start ? longWhen(cfg.start) : 'Date being confirmed';
    setText('[data-session-when]', cfg.start && localDiffers(cfg.start) ? `${when} (your time: ${localWhen(cfg.start)})` : when);
    setText('[data-status-label]', c.label);
    setText('[data-status-headline]', c.headline || when);
    setText('[data-status-note]', c.note);
    setText('[data-countdown-sr]', `${c.label}: ${c.headline || when}`);

    const primary = $('[data-status-primary]');
    if (primary) { primary.firstChild.textContent = `${c.primary[0]} `; primary.setAttribute('href', c.primary[1]); }
    $$('[data-reserve-link]').forEach((a) => { a.firstChild.textContent = `${c.nav} `; a.setAttribute('href', c.primary[1]); });

    const cal = $('[data-calendar]');
    if (cal) cal.hidden = !(cfg.start && (state === 'upcoming' || state === 'soon'));

    setText('[data-watch-kicker]', c.watchKicker);
    setText('[data-watch-heading]', c.watchHeading);
    setText('[data-holding-title]', c.holding);
    setText('[data-holding-tick]', cfg.start ? tickWhen(cfg.start) : 'Date being confirmed');
    const showEmbed = cfg.videoId && (state === 'soon' || state === 'live' || state === 'replay');
    let holdingNote = c.holdingNote;
    if ((state === 'soon' || state === 'live') && !cfg.videoId) holdingNote = 'The stream link is being finalised — check @BaselineStrengthAus on Instagram.';
    setText('[data-holding-note]', holdingNote);
    setEmbed(showEmbed ? cfg.videoId : '');
    const wn = $('[data-watch-note]');
    if (wn) {
      wn.textContent = 'The stream is hosted on YouTube and embedded here. Live chat needs a YouTube account; questions sent in advance don’t.';
      if (state === 'live' && cfg.videoId) {
        wn.append(' ');
        const a = document.createElement('a');
        a.href = `https://www.youtube.com/live_chat?v=${cfg.videoId}&is_popout=1`;
        a.target = '_blank'; a.rel = 'noopener'; a.className = 'text-link';
        a.textContent = 'Open live chat on YouTube';
        wn.append(a);
      }
    }

    setText('[data-reserve-heading]', c.reserveHeading);
    setText('[data-reserve-copy]', c.reserveCopy);
    const btn = $('[data-rsvp-button]');
    if (btn) btn.textContent = c.button;
    formKind = c.kind;
    const q = $('[data-rsvp-form] textarea[name="question"]');
    if (q) q.required = formKind === 'question';
  }

  function updateCountdown(t, state) {
    const box = $('[data-countdown]');
    if (!box) return;
    const show = cfg.start && (state === 'upcoming' || state === 'soon');
    box.hidden = !show;
    if (!show) return;
    let ms = Math.max(0, cfg.start.getTime() - t);
    const d = Math.floor(ms / 864e5); ms -= d * 864e5;
    const h = Math.floor(ms / 36e5); ms -= h * 36e5;
    const m = Math.ceil(ms / 6e4);
    const set = (k, v) => { const el = box.querySelector(`[data-cd="${k}"]`); if (el) el.textContent = String(v); };
    set('d', d); set('h', h); set('m', m === 60 ? 59 : m);
  }

  let embedded = '';
  function setEmbed(id) {
    if (id === embedded) return;
    embedded = id;
    const holder = $('[data-embed]');
    const holding = $('[data-holding]');
    if (!holder || !holding) return;
    holder.replaceChildren();
    if (!id) { holder.hidden = true; holding.hidden = false; return; }
    const f = document.createElement('iframe');
    f.src = `https://www.youtube-nocookie.com/embed/${id}?rel=0&modestbranding=1&playsinline=1`;
    f.title = `Baseline Open Session ${cfg.number} — ${cfg.title}`;
    f.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    f.allowFullscreen = true;
    f.referrerPolicy = 'strict-origin-when-cross-origin';
    f.loading = 'lazy';
    holder.append(f);
    holder.hidden = false;
    holding.hidden = true;
  }

  // ---------- calendar ----------
  const utcStamp = (d) => d.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
  const icsEscape = (s) => String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n');
  function calendarText() {
    return `${cfg.title}. Free online teaching session from Baseline Strength. Watch at ${SITE}`;
  }
  function wireCalendar() {
    if (!cfg.start) return;
    const end = new Date(cfg.start.getTime() + cfg.duration * 6e4);
    const summary = `Baseline Open Session ${cfg.number} — ${cfg.title}`;
    const g = $('[data-gcal]');
    if (g) {
      const u = new URL('https://calendar.google.com/calendar/render');
      u.searchParams.set('action', 'TEMPLATE');
      u.searchParams.set('text', summary);
      u.searchParams.set('dates', `${utcStamp(cfg.start)}/${utcStamp(end)}`);
      u.searchParams.set('details', calendarText());
      u.searchParams.set('location', SITE);
      g.href = u.toString();
    }
    const b = $('[data-ics]');
    if (b) b.addEventListener('click', () => {
      const lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Baseline Strength//Open Session//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
        'BEGIN:VEVENT',
        `UID:open-session-${cfg.number}-${utcStamp(cfg.start)}@baselinestrength.com`,
        `DTSTAMP:${utcStamp(new Date())}`,
        `DTSTART:${utcStamp(cfg.start)}`,
        `DTEND:${utcStamp(end)}`,
        `SUMMARY:${icsEscape(summary)}`,
        `DESCRIPTION:${icsEscape(calendarText())}`,
        `LOCATION:${icsEscape(SITE)}`,
        `URL:${SITE}`,
        'BEGIN:VALARM', 'TRIGGER:-PT30M', 'ACTION:DISPLAY', `DESCRIPTION:${icsEscape(summary)}`, 'END:VALARM',
        'END:VEVENT', 'END:VCALENDAR'
      ];
      const blob = new Blob([lines.join('\r\n') + '\r\n'], { type: 'text/calendar;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `baseline-open-session-${cfg.number}.ics`;
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    });
  }

  // ---------- structured data (only when a real date exists) ----------
  function addEventSchema() {
    if (!cfg.start || isPreview) return;
    const end = new Date(cfg.start.getTime() + cfg.duration * 6e4);
    const data = {
      '@context': 'https://schema.org', '@type': 'Event',
      name: `Baseline Open Session ${cfg.number}: ${cfg.title}`,
      description: 'A free online teaching session on how a coach decides when to push a training session and when to adjust it.',
      startDate: cfg.start.toISOString(), endDate: end.toISOString(),
      eventAttendanceMode: 'https://schema.org/OnlineEventAttendanceMode',
      eventStatus: 'https://schema.org/EventScheduled',
      isAccessibleForFree: true,
      location: { '@type': 'VirtualLocation', url: SITE },
      organizer: { '@type': 'Organization', name: 'Baseline Strength', url: 'https://baselinestrength.com/' },
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'AUD', availability: 'https://schema.org/InStock', url: SITE }
    };
    const s = document.createElement('script');
    s.type = 'application/ld+json';
    s.textContent = JSON.stringify(data);
    document.head.append(s);
  }

  // ---------- form ----------
  function wireForm() {
    const form = $('[data-rsvp-form]');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      const status = form.querySelector('.form-status');
      const data = Object.fromEntries(new FormData(form).entries());
      const email = String(data.email || '').trim();
      status.classList.remove('is-error');
      if (!String(data.name || '').trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        status.textContent = 'Please add your first name and a valid email.';
        status.classList.add('is-error');
        return;
      }
      if (formKind === 'question' && !String(data.question || '').trim()) {
        status.textContent = 'Please type your question.';
        status.classList.add('is-error');
        return;
      }
      if (isPreview) {
        status.textContent = 'Preview mode — nothing was sent.';
        return;
      }
      status.textContent = 'Sending…';
      button.disabled = true;
      try {
        const res = await fetch('/api/rsvp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            kind: formKind, name: data.name, email, question: data.question || '', website: data.website || '',
            session: cfg.number, title: cfg.title, start: cfg.start ? cfg.start.toISOString() : ''
          })
        });
        const result = await res.json().catch(() => ({}));
        if (!res.ok || !result.ok) throw new Error(result.message || 'failed');
        form.reset();
        status.textContent = {
          rsvp: 'You’re in. The link and a reminder will come to your inbox before the session.',
          interest: 'Thanks — you’ll hear the date first.',
          question: 'Got it — thanks. It’s on the list for the Q&A.'
        }[formKind];
      } catch (e) {
        status.textContent = 'That didn’t send. Please try again in a moment.';
        status.classList.add('is-error');
      } finally {
        button.disabled = false;
      }
    });
  }

  render();
  wireCalendar();
  addEventSchema();
  wireForm();
  setInterval(render, 15000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) render(); });
})();
