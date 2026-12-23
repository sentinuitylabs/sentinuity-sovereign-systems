/*
  BASELINE OPEN SESSION — the only file to edit per session.

  start           ISO date-time WITH the Melbourne offset, e.g. '2026-10-22T19:00:00+11:00'
                  (AEDT = +11:00 from early October to early April; AEST = +10:00 otherwise).
                  Leave '' until the date is confirmed: the page shows "date being confirmed"
                  and the form becomes "register interest". Never guess a date.

  youtubeVideoId  The 11-character ID of the SCHEDULED YouTube Live broadcast
                  (from its watch URL: youtube.com/watch?v=THIS_PART). Leave '' until the
                  broadcast exists. The same ID shows the live stream, then the replay.
                  Never paste a placeholder — `npm run verify` rejects malformed IDs.

  replayAvailable Set to false if you decide not to keep the replay public.
*/
window.BASELINE_OPEN_SESSION = {
  number: '01',
  title: 'When to push — and when to adjust',
  start: '',
  durationMinutes: 30,
  youtubeVideoId: '',
  replayAvailable: true
};
