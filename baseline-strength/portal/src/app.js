import { EXERCISES, FAMILIES, EQUIPMENT, DEMANDS, CATALOGUE_VERSION, byId } from './catalogue.js';
import * as E from './engine.js';
import { id, token, sha, hashPw, same, pwProblem, setCookie, readCookie } from './auth.js';
import * as M from './mfa.js';
import { CHECKS, STOP, PAUSES } from './details.js';
import * as T from './transfer.js';
import * as R from './resources.js';
export const VIDEO_CONSENT = '2026-12-26';
const VIDEO_MAX = 50e6, VIDEO_DAYS = 90, VIDEO_TYPES = { 'video/mp4': 1, 'video/quicktime': 1, 'video/webm': 1 };
export const CONSENT_VERSION = '2026-12-23';
const HOUR = 3600e3, IDLE = 12 * HOUR, LIFE = 14 * 24 * HOUR;
class Fail extends Error { constructor(status, message, extra) { super(message); this.status = status; this.extra = extra; } }
const bad = (m, x) => { throw new Fail(400, m, x); }, gone = () => { throw new Fail(404, 'Not found.'); };
const json = (b, status = 200, h = {}) => new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', ...h } });
const str = (v, max, name, req = true) => { if (v == null || v === '') { if (req) bad(`${name} is needed.`); return null; } if (typeof v !== 'string') bad(`${name} isn't valid.`); v = v.trim(); if (req && !v) bad(`${name} is needed.`); if (v.length > max) bad(`${name} is too long.`); return v || null; };
const one = (v, list, name) => (list.includes(v) ? v : bad(`${name}: choose one of the options.`));
const num = (v, lo, hi, name, req = true) => { if (v == null || v === '') { if (req) bad(`${name} is needed.`); return null; } if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi) bad(`${name} should be between ${lo} and ${hi}.`); return v; };
const int = (v, lo, hi, name, req) => { const n = num(v, lo, hi, name, req); if (n != null && !Number.isInteger(n)) bad(`${name} should be a whole number.`); return n; };
const date = (v, name) => (typeof v === 'string' && /^\d{4}-\d\d-\d\d$/.test(v) && !Number.isNaN(Date.parse(v)) ? v : bad(`${name} isn't a valid date.`));
const many = (v, keys, max, name) => { if (v == null) return []; if (!Array.isArray(v) || v.length > max || v.some((x) => !keys.includes(x)) || new Set(v).size !== v.length) bad(`${name}: check your choices.`); return v; };
const P = (r) => r && { ...r, data: JSON.parse(r.data), overrides: JSON.parse(r.overrides) };

export async function app(request, env) {
  const db = env.DB, now = Date.now(), iso = new Date(now).toISOString(), url = new URL(request.url), path = url.pathname.replace(/^\/api/, ''), method = request.method;
  const q = (s, ...a) => db.prepare(s).bind(...a), first = (s, ...a) => q(s, ...a).first(), all = async (s, ...a) => (await q(s, ...a).all()).results, run = (s, ...a) => q(s, ...a).run();
  const audit = (actor, action, entity, eid) => q('INSERT INTO audit VALUES (?,?,?,?,?,?)', id(), actor, action, entity ?? null, eid ?? null, iso);
  try {
    let body = {};
    if (method !== 'GET') {
      if (request.headers.get('origin') !== url.origin) throw new Fail(403, 'Request blocked.');
      if (path === '/client/videos' && method === 'POST') body = null;
      else {
      if (!(request.headers.get('content-type') || '').startsWith('application/json')) throw new Fail(415, 'Request blocked.');
      const t = await request.text(); if (t.length > 60000) throw new Fail(413, 'That is too much to save at once.');
      try { body = JSON.parse(t || '{}'); } catch { bad('Request not understood.'); }
      if (!body || typeof body !== 'object' || Array.isArray(body)) bad('Request not understood.');
      }
    }
    const hit = async (k, max, win) => { // counts first, so parallel guesses can't slip through
      const key = await sha(k), r = await first('INSERT INTO throttle VALUES (?,1,?) ON CONFLICT(k) DO UPDATE SET n = CASE WHEN since < ? THEN 1 ELSE n+1 END, since = CASE WHEN since < ? THEN excluded.since ELSE since END RETURNING n', key, now, now - win, now - win);
      if (r.n > max) throw new Fail(429, 'Too many tries. Wait 15 minutes and try again.'); return key;
    };
    const ip = request.headers.get('cf-connecting-ip') || 'local';
    const start = async (u) => { const t = token(); await db.batch([q('INSERT INTO sessions VALUES (?,?,?,?,?)', await sha(t), u.id, now, now, now + LIFE), audit(u.id, 'sign_in', 'user', u.id)]); return setCookie(t, LIFE / 1000); };

    if (path === '/health' && method === 'GET') { await hit(`health:${ip}`, 10, HOUR / 4); const t = await first('SELECT COUNT(*) n FROM users'); return json({ ok: t.n >= 0 && (await hashPw('health-check', 'health', env.PEPPER)).length === 64, mode: env.MODE || 'demo', rules: E.RULE_VERSION }); }
    if (path === '/login' && method === 'POST') {
      const email = str(body.email, 200, 'Email').toLowerCase(), pw = typeof body.password === 'string' ? body.password.slice(0, 200) : '';
      await hit(`ip:${ip}`, 40, HOUR / 4); const k = await hit(`login:${email}`, 6, HOUR / 4);
      const u = await first('SELECT * FROM users WHERE email=?', email), h = await hashPw(pw, u?.pw_salt || 'none', env.PEPPER);
      if (!u || u.status !== 'active' || !u.pw_hash || !same(h, u.pw_hash)) throw new Fail(401, 'That email and password don\'t match.');
      await run('DELETE FROM throttle WHERE k=?', k); return json({ role: u.role }, 200, { 'set-cookie': await start(u) });
    }
    if (path === '/accept' && method === 'POST') {
      await hit(`accept:${ip}`, 20, HOUR / 4);
      const h = await sha(String(body.token || '')), t = await first('SELECT t.*, u.email, u.role, u.status FROM tokens t JOIN users u ON u.id=t.user_id WHERE t.hash=?', h);
      if (!t || t.used_at || t.expires < now || t.status === 'disabled') throw new Fail(410, 'This link has expired or been used. Ask your coach for a new one.');
      const p = pwProblem(body.password, t.email); if (p) bad(p);
      const salt = token(), pw = await hashPw(body.password, salt, env.PEPPER);
      const claim = await run('UPDATE tokens SET used_at=? WHERE hash=? AND used_at IS NULL', now, h); if (!claim.meta.changes) throw new Fail(410, 'This link has expired or been used. Ask your coach for a new one.');
      await db.batch([q("UPDATE users SET pw_hash=?, pw_salt=?, status='active' WHERE id=?", pw, salt, t.user_id), q('DELETE FROM sessions WHERE user_id=?', t.user_id), q('UPDATE tokens SET used_at=? WHERE user_id=? AND used_at IS NULL', now, t.user_id), audit(t.user_id, `password_set_${t.purpose}`, 'user', t.user_id)]);
      return json({ role: t.role }, 200, { 'set-cookie': await start({ id: t.user_id }) });
    }
    const raw = readCookie(request), sh = raw && await sha(raw), me = sh && await first("SELECT u.id,u.email,u.name,u.role,u.coach_id,u.synthetic,s.seen,s.expires FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND u.status='active'", sh);
    if (!me || me.expires < now || me.seen < now - IDLE) { if (sh) await run('DELETE FROM sessions WHERE hash=?', sh); return json({ error: 'Please sign in.' }, 401, raw ? { 'set-cookie': setCookie('', 0) } : {}); }
    if (now - me.seen > 300e3) await run('UPDATE sessions SET seen=? WHERE hash=?', now, sh);
    if (path === '/logout' && method === 'POST') { await db.batch([q('DELETE FROM sessions WHERE hash=?', sh), q('DELETE FROM mfa_sessions WHERE hash=?', sh)]); return json({ ok: true }, 200, { 'set-cookie': setCookie('', 0) }); }
    if (path === '/password' && method === 'POST') {
      const k = await hit(`pw:${me.id}`, 6, HOUR / 4), u = await first('SELECT * FROM users WHERE id=?', me.id);
      if (!same(await hashPw(String(body.current || '').slice(0, 200), u.pw_salt, env.PEPPER), u.pw_hash)) throw new Fail(400, 'Your current password doesn\'t match.');
      const p = pwProblem(body.password, u.email); if (p) bad(p); const salt = token();
      await db.batch([q('UPDATE users SET pw_hash=?, pw_salt=? WHERE id=?', await hashPw(body.password, salt, env.PEPPER), salt, me.id), q('DELETE FROM sessions WHERE user_id=? AND hash<>?', me.id, sh), q('DELETE FROM throttle WHERE k=?', k), audit(me.id, 'password_change', 'user', me.id)]); return json({ ok: true });
    }
    // Coaches need a second step. Until this session has passed it, nothing below is reachable.
    if (me.role === 'coach') {
      const f = await first('SELECT * FROM mfa WHERE user_id=?', me.id), on = !!f?.enabled_at, passed = on && await first('SELECT 1 x FROM mfa_sessions WHERE hash=? AND user_id=?', sh, me.id);
      if (!passed) {
        if (path === '/mfa/start' && method === 'POST' && !on) { const s = M.newSecret(); await run('INSERT INTO mfa VALUES (?,?,NULL,0) ON CONFLICT(user_id) DO UPDATE SET secret=excluded.secret, last_step=0 WHERE enabled_at IS NULL', me.id, await M.seal(s, env.PEPPER)); return json({ secret: s, uri: `otpauth://totp/Baseline%20Strength:${encodeURIComponent(me.email)}?secret=${s}&issuer=Baseline%20Strength` }); }
        if (path === '/mfa/verify' && method === 'POST') {
          const k = await hit(`mfa:${me.id}`, 6, HOUR / 4), c = String(body.code || '').toLowerCase().replace(/\s/g, ''); if (!f) bad('Set up the second step first.'); let codes = null;
          if (/^\d{6}$/.test(c)) { const step = await M.checkCode(await M.open(f.secret, env.PEPPER), c, f.last_step, now); if (!step || !(await run('UPDATE mfa SET last_step=? WHERE user_id=? AND last_step<?', step, me.id, step)).meta.changes) throw new Fail(400, 'That code didn\'t work. Wait for a new one and try again.'); }
          else if (on) { if (!(await run('UPDATE mfa_recovery SET used_at=? WHERE hash=? AND user_id=? AND used_at IS NULL', now, await sha(`${me.id}:${c}`), me.id)).meta.changes) throw new Fail(400, 'That code didn\'t work.'); } else bad('Enter the six numbers from your app.');
          if (!on) { codes = M.recoveryCodes(); await db.batch([q('UPDATE mfa SET enabled_at=? WHERE user_id=?', iso, me.id), q('DELETE FROM mfa_recovery WHERE user_id=?', me.id), ...await Promise.all(codes.map(async (x) => q('INSERT INTO mfa_recovery VALUES (?,?,NULL)', await sha(`${me.id}:${x}`), me.id)))]); }
          await db.batch([q('INSERT OR REPLACE INTO mfa_sessions VALUES (?,?,?)', sh, me.id, now), q('DELETE FROM mfa_sessions WHERE at<?', now - LIFE), q('DELETE FROM throttle WHERE k=?', k), audit(me.id, on ? 'mfa_pass' : 'mfa_enable', 'user', me.id)]); return json({ ok: true, codes });
        }
        return json({ error: on ? 'Enter your second sign-in code.' : 'Set up your second sign-in step.', mfa: on ? 'verify' : 'setup' }, 403);
      }
    }
    if (path === '/me') return json({ user: { name: me.name, email: me.email, role: me.role }, videoConsentVersion: VIDEO_CONSENT, videoReady: !!env.VIDEOS, checks: CHECKS, stop: STOP, pauses: PAUSES, stages: E.STAGES, deloads: E.DELOADS, schemes: Object.fromEntries(Object.keys(E.SCHEMES).map((k) => [k, E.scheme(k)])), mode: env.MODE || 'demo', consentVersion: CONSENT_VERSION, catalogue: { version: CATALOGUE_VERSION, exercises: EXERCISES, families: FAMILIES, equipment: EQUIPMENT, demands: DEMANDS }, transfer: { links: T.LINKS, hubs: T.HUBS, kinds: T.KINDS, evidence: T.EVIDENCE, sources: T.SOURCES, words: T.WORD, profiles: Object.fromEntries(EXERCISES.map((e) => [e.id, T.profile(e.id)])) }, library: R.RESOURCES.map((r) => ({ ...r, live: R.live(r), uses: EXERCISES.filter((e) => R.forExercise(e.id).includes(r.id)).map((e) => e.id) })), feel: { regions: R.REGIONS, sides: R.SIDES, notices: R.NOTICES, pause: R.PAUSE_ON }, options: { splits: Object.fromEntries(Object.entries(E.SPLITS).map(([k, v]) => [k, v.name])), goals: E.GOALS, experience: E.EXPERIENCE, reasons: E.REASONS } });

    const latest = async (cid) => {
      const [c, s, i, o] = await Promise.all([first('SELECT version, method, at FROM consents WHERE client_id=? ORDER BY at DESC, rowid DESC', cid), first('SELECT * FROM screenings WHERE client_id=? ORDER BY at DESC, rowid DESC', cid), first('SELECT data, at FROM intakes WHERE client_id=? ORDER BY at DESC, rowid DESC', cid), all('SELECT * FROM observations WHERE client_id=? ORDER BY at DESC, rowid DESC LIMIT 200', cid)]);
      const seen = new Set(); return { consent: c?.version === CONSENT_VERSION ? c : null, screening: s, intake: i && JSON.parse(i.data), intakeAt: i?.at, observations: o.filter((x) => !seen.has(x.exercise_id) && seen.add(x.exercise_id)) };
    };
    const liveLogs = async (cid) => { // each set carries where the lift sat in that day's order
      const [l, ps] = await Promise.all([all('SELECT * FROM logs WHERE client_id=? AND replaced_by IS NULL ORDER BY day DESC, exercise_id, set_no LIMIT 1500', cid), all("SELECT id, data FROM programs WHERE client_id=? AND status<>'draft'", cid)]), by = new Map(ps.map((p) => [p.id, JSON.parse(p.data).days]));
      return l.map((x) => ({ ...x, place: E.place(by.get(x.program_id)?.find((d) => d.key === x.day_key), x.exercise_id) })); };
    const vids = (cid) => all('SELECT id, exercise_id, type, size, note, feedback, expires, at FROM videos WHERE client_id=? AND expires>? ORDER BY at DESC LIMIT 30', cid, now);
    const vconsent = async (cid) => { const v = await first('SELECT version, agreed FROM video_consents WHERE client_id=? ORDER BY at DESC, rowid DESC', cid); return v?.agreed === 1 && v.version === VIDEO_CONSENT; };
    const vkey = (cid, v) => `${cid}/${v}`;
    const dropVideos = async (cid, where = '1=1', ...a) => { const l = await all(`SELECT id FROM videos WHERE client_id=? AND ${where}`, cid, ...a); if (l.length && env.VIDEOS) await env.VIDEOS.delete(l.map((v) => vkey(cid, v.id))); if (l.length) await run(`DELETE FROM videos WHERE client_id=? AND ${where}`, cid, ...a); return l.length; };
    const sendVideo = async (cid, vid) => { // same not-found answer whether it is missing, expired or someone else's
      const v = await first('SELECT type FROM videos WHERE id=? AND client_id=? AND expires>?', vid, cid, now), o = v && env.VIDEOS && await env.VIDEOS.get(vkey(cid, vid)); if (!o) gone();
      return new Response(o.body, { headers: { 'content-type': v.type, 'cache-control': 'private, no-store', 'x-content-type-options': 'nosniff', 'content-disposition': 'inline', 'content-security-policy': "default-src 'none'; sandbox" } }); };
    const reports = (cid) => all('SELECT id, exercise_id, region, side, notice, note, reply, seen_at, at FROM movement_reports WHERE client_id=? ORDER BY at DESC, rowid DESC LIMIT 60', cid);
    const rests = async (cid) => (await all('SELECT day FROM rest_days WHERE client_id=? ORDER BY day DESC LIMIT 60', cid)).map((x) => x.day);
    const isTired = async (cid) => { const r = await all("SELECT readiness FROM checkins WHERE client_id=? AND kind='ready' ORDER BY at DESC LIMIT 2", cid); return r.length === 2 && r.every((x) => x.readiness === 'rough'); };
    const planned = async (p, logs, cid, from) => E.week(p.data.days, [...new Map(logs.filter((l) => l.program_id === p.id).map((l) => [l.day, { day: l.day, key: l.day_key }])).values()], await rests(cid), from);
    const flags = (cid) => all('SELECT * FROM checkins WHERE client_id=? AND discomfort=1 AND resolved_at IS NULL ORDER BY at DESC', cid);

    // ---------- Client: every query is keyed to the signed-in user, never to an id from the request ----------
    if (me.role === 'client') {
      const prog = P(await first("SELECT * FROM programs WHERE client_id=? AND status='approved'", me.id));
      const okToTrain = async () => { const l = await latest(me.id); if (!l.consent) throw new Fail(409, 'Please read and accept the privacy notice first.'); const s = E.screeningState(l.screening, now); if (!s.ok) throw new Fail(409, 'Your coach needs to update your screening before you train.'); return l; };
      if (path === '/client' && method === 'GET') {
        const from = url.searchParams.get('today'), day = from && /^\d{4}-\d\d-\d\d$/.test(from) && Math.abs(Date.parse(from) - now) < 2 * 24 * HOUR ? from : iso.slice(0, 10); const l = await latest(me.id), s = E.screeningState(l.screening, now), open = await flags(me.id), logs = await liveLogs(me.id), show = prog && s.ok && l.consent, coach = await first('SELECT name FROM users WHERE id=?', me.coach_id);
        return json({ coach: coach?.name, week: show ? await planned(prog, logs, me.id, day) : [], rests: await rests(me.id), priority: l.intake?.priority || [], milestones: show ? E.milestones(prog.data.days, logs, { flagged: open.length > 0, tired: await isTired(me.id), now }) : [], reports: await reports(me.id), consent: l.consent, trainingOk: s.ok, paused: open.length > 0, prefs: l.intake?.prefs || {}, videoConsent: await vconsent(me.id), videos: await vids(me.id), plan: JSON.parse((await first("SELECT data FROM reviews WHERE client_id=? AND stage='w4' ORDER BY at DESC, rowid DESC", me.id))?.data || '{}').plan || null, deletionAsked: !!(await first('SELECT 1 x FROM deletion_requests WHERE client_id=? AND closed_at IS NULL', me.id)), program: show ? { id: prog.id, version: prog.version, days: prog.data.days, approved_at: prog.approved_at, note: prog.coach_note, change: prog.data.change || null } : null, logs: logs.map(({ client_id, replaced_by, ...r }) => r), checkins: await all('SELECT id, day, kind, readiness, discomfort, note, resolved_at, resolution FROM checkins WHERE client_id=? ORDER BY at DESC LIMIT 40', me.id), requests: await all('SELECT id, day_key, exercise_id, to_id, reason, status, at FROM requests WHERE client_id=? ORDER BY at DESC LIMIT 20', me.id) });
      }
      if (path === '/client/consent' && method === 'POST') { if (body.version !== CONSENT_VERSION || body.agree !== true) bad('Please read and accept the privacy notice.'); await db.batch([q('INSERT INTO consents VALUES (?,?,?,?,?)', id(), me.id, CONSENT_VERSION, 'client_online', iso), audit(me.id, 'consent', 'user', me.id)]); return json({ ok: true }); }
      if (path === '/client/export' && method === 'GET') { const l = await latest(me.id); await audit(me.id, 'export_own', 'user', me.id).run(); return json({ exported_at: iso, profile: { name: me.name, email: me.email }, ...l, programs: (await all("SELECT version,status,data,approved_at,coach_note FROM programs WHERE client_id=? AND status<>'draft'", me.id)).map((x) => ({ ...x, data: JSON.parse(x.data) })), logs: await all('SELECT * FROM logs WHERE client_id=?', me.id), checkins: await all('SELECT * FROM checkins WHERE client_id=?', me.id), reviews: (await all('SELECT stage,data,at FROM reviews WHERE client_id=? ORDER BY at', me.id)).map((x) => ({ ...x, data: JSON.parse(x.data) })), movement_reports: await all('SELECT * FROM movement_reports WHERE client_id=?', me.id), rest_days: await rests(me.id), videos: await vids(me.id) }); }
      if (path === '/client/prefs' && method === 'POST') { // a client can ask to leave something out. Only the coach can undo a discomfort or advice block.
        const l = await latest(me.id); if (!l.consent || !l.intake) throw new Fail(409, 'Your coach needs to record your goals first.'); const x = Object.hasOwn(byId, body.exercise_id) ? body.exercise_id : bad('Unknown exercise.'), old = l.intake.prefs?.[x];
        if (old?.level === 'avoid' && ['discomfort', 'advice'].includes(old.reason)) throw new Fail(409, 'Talk to your coach before changing this one.');
        const prefs = { ...(l.intake.prefs || {}), [x]: { level: one(body.level, E.PREFS, 'Preference'), reason: body.reason ? one(body.reason, Object.keys(E.REASONS), 'Reason') : null } };
        await db.batch([q('INSERT INTO intakes VALUES (?,?,?,?)', id(), me.id, JSON.stringify({ ...l.intake, prefs }), iso), audit(me.id, 'preference_client', 'user', me.id)]); return json({ ok: true, prefs });
      }
      if (path === '/client/video-consent' && method === 'POST') { const yes = body.agree === true; if (yes && body.version !== VIDEO_CONSENT) bad('Please read the video notice.'); await db.batch([q('INSERT INTO video_consents VALUES (?,?,?,?,?)', id(), me.id, VIDEO_CONSENT, yes ? 1 : 0, iso), audit(me.id, yes ? 'video_consent' : 'video_consent_withdrawn', 'user', me.id)]); return json({ ok: true, deleted: yes ? 0 : await dropVideos(me.id) }); }
      if (path === '/client/videos' && method === 'POST') {
        if (!env.VIDEOS) throw new Fail(503, 'Video isn\'t switched on yet.'); await okToTrain(); if (!(await vconsent(me.id))) throw new Fail(409, 'Please agree to the video notice first.'); await hit(`video:${me.id}`, 10, 24 * HOUR); await dropVideos(me.id, 'expires<=?', now);
        const x = url.searchParams.get('exercise'), type = (request.headers.get('content-type') || '').split(';')[0], len = Number(request.headers.get('content-length')); if (!prog?.data.days.some((d) => d.entries.some((e) => e.id === x))) bad('Choose an exercise from your program.'); if (!Object.hasOwn(VIDEO_TYPES, type)) bad('Use an MP4, MOV or WebM video.'); if (len > VIDEO_MAX) throw new Fail(413, 'Keep the video under 50 MB. One set is enough.');
        if ((await vids(me.id)).length >= 12) throw new Fail(409, 'You have 12 videos saved. Delete one first.');
        const buf = await request.arrayBuffer(); if (buf.byteLength > VIDEO_MAX) throw new Fail(413, 'Keep the video under 50 MB. One set is enough.'); const b = new Uint8Array(buf, 0, Math.min(12, buf.byteLength)), txt = String.fromCharCode(...b.slice(4, 8)); if (!(txt === 'ftyp' || (b[0] === 0x1a && b[1] === 0x45 && b[2] === 0xdf && b[3] === 0xa3))) bad('That file doesn\'t look like a video.');
        const vid = id(); await env.VIDEOS.put(vkey(me.id, vid), buf, { httpMetadata: { contentType: type } }); await db.batch([q('INSERT INTO videos VALUES (?,?,?,?,?,NULL,NULL,?,?)', vid, me.id, x, type, buf.byteLength, now + VIDEO_DAYS * 24 * HOUR, iso), audit(me.id, 'video_upload', 'video', vid)]); return json({ id: vid }, 201);
      }
      const cv = path.match(/^\/client\/videos\/([\w-]{36})(\/delete)?$/); if (cv && method === 'GET' && !cv[2]) return await sendVideo(me.id, cv[1]); if (cv && cv[2] && method === 'POST') { if (!(await dropVideos(me.id, 'id=?', cv[1]))) gone(); await audit(me.id, 'video_delete', 'video', cv[1]).run(); return json({ ok: true }); }
      if (path === '/client/delete-request' && method === 'POST') { if (!(await first('SELECT 1 x FROM deletion_requests WHERE client_id=? AND closed_at IS NULL', me.id))) await db.batch([q('INSERT INTO deletion_requests VALUES (?,?,?,NULL)', id(), me.id, iso), audit(me.id, 'deletion_request', 'user', me.id)]); return json({ ok: true }); }
      if (path === '/client/logs' && method === 'POST') {
        await okToTrain(); if (!prog || body.program_id !== prog.id) throw new Fail(409, 'Your program has changed. Reload to see the latest version.');
        const d = prog.data.days.find((x) => x.key === body.day_key), e = d?.entries.find((x) => x.id === body.exercise_id); if (!e) bad('That exercise isn\'t in this session.');
        if ((await flags(me.id)).length) throw new Fail(409, 'You reported discomfort. Your coach will check in before you log more training.');
        const ex = byId[e.id], day = date(body.day, 'Date'); if (Date.parse(day) > now + 14 * HOUR || Date.parse(day) < now - 60 * 24 * HOUR) bad('Choose a date in the last 60 days.');
        const set = int(body.set_no, 1, 8, 'Set'), reps = int(body.reps, 0, 600, e.unit === 'reps' ? 'Reps' : 'Time'), load = ['kg', 'assist'].includes(ex.unit) ? num(body.load, 0, 500, 'Weight', false) : null, rir = int(body.rir, 0, 10, 'Reps left', false), tech = one(body.technique ?? 'good', ['good', 'ok', 'off'], 'Form'), nid = id();
        const old = await first('SELECT id FROM logs WHERE client_id=? AND program_id=? AND day=? AND day_key=? AND exercise_id=? AND set_no=? AND replaced_by IS NULL', me.id, prog.id, day, d.key, e.id, set);
        await db.batch([...(old ? [q('UPDATE logs SET replaced_by=? WHERE id=? AND client_id=?', nid, old.id, me.id)] : []), q('INSERT INTO logs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,NULL,NULL,?)', nid, me.id, prog.id, d.key, day, e.id, set, reps, load, ex.unit, rir, tech, iso)]);
        return json({ id: nid, corrected: !!old });
      }
      if (path === '/client/checkin' && method === 'POST') {
        const l = await latest(me.id); if (!l.consent) throw new Fail(409, 'Please read and accept the privacy notice first.');
        const kind = one(body.kind, ['ready', 'finish', 'discomfort', 'missed'], 'Check-in'), dis = kind === 'discomfort';
        await db.batch([q('INSERT INTO checkins VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL,?)', id(), me.id, prog?.id ?? null, date(body.day, 'Date'), body.day_key ? one(body.day_key, ['A', 'B', 'C', 'D', 'E'], 'Day') : null, kind, kind === 'ready' ? one(body.readiness, ['good', 'tired', 'rough'], 'Readiness') : null, dis ? 1 : 0, str(body.note, 500, 'Note', false), iso), audit(me.id, `checkin_${kind}`, 'user', me.id)]); return json({ ok: true, paused: dis });
      }
      if (path === '/client/rest' && method === 'POST') { // moves the sequence. It never skips a session.
        if (!prog) throw new Fail(409, 'You don\'t have a program yet.'); const day = date(body.day, 'Date'), away = Date.parse(day) - now; if (away > 15 * 24 * HOUR || away < -2 * 24 * HOUR) bad('Choose a day in the next two weeks.');
        if (body.on === true && await first('SELECT 1 x FROM logs WHERE client_id=? AND day=? AND replaced_by IS NULL', me.id, day)) throw new Fail(409, 'You already trained that day.');
        await (body.on === true ? run('INSERT OR IGNORE INTO rest_days VALUES (?,?,?)', me.id, day, iso) : run('DELETE FROM rest_days WHERE client_id=? AND day=?', me.id, day)); return json({ ok: true });
      }
      if (path === '/client/feel' && method === 'POST') {
        const l = await latest(me.id); if (!l.consent) throw new Fail(409, 'Please read and accept the privacy notice first.'); await hit(`feel:${me.id}`, 40, 24 * HOUR);
        const x = body.exercise_id ? (Object.hasOwn(byId, body.exercise_id) ? body.exercise_id : bad('Unknown exercise.')) : null, region = one(body.region, Object.keys(R.REGIONS), 'Area'), side = one(body.side, Object.keys(R.SIDES), 'Side'), notice = one(body.notice, Object.keys(R.NOTICES), 'What you noticed'), note = str(body.note, 500, 'Note', false), stop = R.PAUSE_ON.includes(notice);
        const line = `${R.NOTICES[notice]}: ${R.REGIONS[region].toLowerCase()} (${R.SIDES[side].toLowerCase()})${x ? `, ${byId[x].name}` : ''}${note ? `. ${note}` : ''}`.slice(0, 500);
        await db.batch([q('INSERT INTO movement_reports VALUES (?,?,?,?,?,?,?,NULL,NULL,?)', id(), me.id, x, region, side, notice, note, iso), ...(stop ? [q("INSERT INTO checkins VALUES (?,?,?,?,NULL,'discomfort',NULL,1,?,NULL,NULL,?)", id(), me.id, prog?.id ?? null, iso.slice(0, 10), line, iso)] : []), audit(me.id, stop ? 'movement_report_stop' : 'movement_report', 'user', me.id)]); return json({ ok: true, paused: stop });
      }
      if (path === '/client/requests' && method === 'POST') {
        if (!prog || body.program_id !== prog.id) throw new Fail(409, 'Your program has changed. Reload to see the latest version.');
        const e = prog.data.days.find((x) => x.key === body.day_key)?.entries.find((x) => x.id === body.exercise_id); if (!e) bad('That exercise isn\'t in this session.');
        const to = body.to_id ? one(body.to_id, e.alts, 'Swap') : null; if (await first("SELECT id FROM requests WHERE client_id=? AND program_id=? AND day_key=? AND exercise_id=? AND status='open'", me.id, prog.id, body.day_key, e.id)) throw new Fail(409, 'You\'ve already asked about this one.');
        await run('INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?)', id(), me.id, prog.id, body.day_key, e.id, to, str(body.reason, 300, 'Reason', false), 'open', iso); return json({ ok: true });
      }
      gone();
    }

    // ---------- Coach: every client is loaded through coach_id ----------
    if (path === '/clients' && method === 'GET') return json({ clients: await all("SELECT u.id,u.name,u.email,u.status,u.synthetic,(SELECT COUNT(*) FROM checkins c WHERE c.client_id=u.id AND c.discomfort=1 AND c.resolved_at IS NULL) flags,(SELECT COUNT(*) FROM requests r WHERE r.client_id=u.id AND r.status='open') requests,(SELECT COUNT(*) FROM deletion_requests x WHERE x.client_id=u.id AND x.closed_at IS NULL) deletions,(SELECT COUNT(*) FROM movement_reports r WHERE r.client_id=u.id AND r.seen_at IS NULL) feels,(SELECT MAX(day) FROM logs l WHERE l.client_id=u.id) last_day,(SELECT version FROM programs p WHERE p.client_id=u.id AND p.status='approved') version FROM users u WHERE u.coach_id=? AND u.role='client' ORDER BY u.name", me.id) });
    if (path === '/clients' && method === 'POST') {
      const name = str(body.name, 80, 'Name'), email = str(body.email, 200, 'Email').toLowerCase(), demo = (env.MODE || 'demo') !== 'live'; if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) bad('Check the email address.');
      if (body.adult !== true) bad('Confirm that the client is 18 or older.');
      if (demo && !email.endsWith('@example.com')) bad('This is a demo. Use a made-up person with an @example.com address.');
      if (await first('SELECT id FROM users WHERE email=?', email)) throw new Fail(409, 'That email is already in use.');
      const cid = id(); await db.batch([q("INSERT INTO users VALUES (?,?,?,'client',?,'invited',?,NULL,NULL,?)", cid, email, name, me.id, demo ? 1 : 0, iso), audit(me.id, 'client_create', 'user', cid)]); return json({ id: cid }, 201);
    }
    const m = path.match(/^\/clients\/([\w-]{36})(?:\/(\w+)(?:\/([\w-]{36}))?)?$/); if (!m) gone();
    const c = await first("SELECT id,name,email,status,synthetic,created_at FROM users WHERE id=? AND coach_id=? AND role='client'", m[1], me.id); if (!c) gone();
    const act = m[2], sub = m[3], L = await latest(c.id), draft = P(await first("SELECT * FROM programs WHERE client_id=? AND status='draft'", c.id)), live = P(await first("SELECT * FROM programs WHERE client_id=? AND status='approved'", c.id));
    const needConsent = () => { if (!L.consent) throw new Fail(409, 'Record the client\'s privacy consent first.'); };
    const look = (v, data) => ({ ...v, info: [...(v.info || []), ...(live ? E.orderNotes(live.data, data) : [])] });
    const nextV = async () => ((await first('SELECT MAX(version) v FROM programs WHERE client_id=?', c.id)).v || 0) + 1;
    if (act === 'videos' && sub && method === 'GET') { await audit(me.id, 'video_view', 'video', sub).run(); return await sendVideo(c.id, sub); }
    if (!act && method === 'GET') {
      const logs = await liveLogs(c.id), fl = await flags(c.id); await audit(me.id, 'client_view', 'user', c.id).run();
      const ready = await all("SELECT readiness FROM checkins WHERE client_id=? AND kind='ready' ORDER BY at DESC LIMIT 2", c.id), opt = { flagged: fl.length > 0, now, tired: ready.length === 2 && ready.every((x) => x.readiness === 'rough') };
      Object.assign(opt, { places: live ? E.placesOf(live.data.days) : null, light: !!live?.data.deload }); const props = live ? [...new Map(live.data.days.flatMap((d) => d.entries).filter((e) => e.unit === 'reps').flatMap((e) => [[e.id, E.progression(e, logs, opt)], [e.id + '#back', E.backProgression(e, logs, opt)]]).filter((x) => x[1])).values()] : [];
      const reviews = (await all('SELECT id,stage,data,at FROM reviews WHERE client_id=? ORDER BY at DESC, rowid DESC', c.id)).map((x) => ({ ...x, data: JSON.parse(x.data) })), firstUp = await first("SELECT MIN(approved_at) a FROM programs WHERE client_id=?", c.id), items = live && draft ? E.diff(live.data, draft.data) : [];
      return json({ client: c, ...L, reviews, due: E.stagesDue(firstUp?.a, new Set(logs.map((l) => l.day)).size, reviews.map((x) => x.stage), now), reports: await reports(c.id), week: live ? await planned(live, logs, c.id, iso.slice(0, 10)) : [], milestones: live ? E.milestones(live.data.days, logs, { flagged: fl.length > 0, tired: opt.tired, now }) : [], changes: items, crowded: E.crowded(items), videoConsent: await vconsent(c.id), videos: await vids(c.id), deletion: await first('SELECT id, at FROM deletion_requests WHERE client_id=? AND closed_at IS NULL', c.id), screeningState: E.screeningState(L.screening, now), draft: draft && { ...draft, check: look(E.validate(draft.data, L.intake || {}, draft.overrides), draft.data) }, program: live, history: await all('SELECT id,version,status,rule,approved_at,coach_note FROM programs WHERE client_id=? ORDER BY version DESC', c.id), logs, checkins: await all('SELECT * FROM checkins WHERE client_id=? ORDER BY at DESC LIMIT 60', c.id), requests: await all('SELECT * FROM requests WHERE client_id=? ORDER BY at DESC LIMIT 30', c.id), proposals: props });
    }
    if (method !== 'POST' && method !== 'PUT') gone();
    if (act === 'invite') { if (c.status === 'disabled') throw new Fail(409, 'Turn the account back on first.'); const t = token(); await db.batch([q('UPDATE tokens SET used_at=? WHERE user_id=? AND used_at IS NULL', now, c.id), q('INSERT INTO tokens VALUES (?,?,?,?,NULL)', await sha(t), c.id, c.status === 'active' ? 'reset' : 'invite', now + 72 * HOUR), audit(me.id, 'invite', 'user', c.id)]); return json({ link: `${url.origin}/#set=${t}`, hours: 72 }); }
    if (act === 'status') { const on = body.enabled === true; const has = await first('SELECT pw_hash FROM users WHERE id=?', c.id); await db.batch([q('UPDATE users SET status=? WHERE id=?', on ? (has.pw_hash ? 'active' : 'invited') : 'disabled', c.id), q('DELETE FROM sessions WHERE user_id=?', c.id), ...(on ? [] : [q('UPDATE tokens SET used_at=? WHERE user_id=? AND used_at IS NULL', now, c.id)]), audit(me.id, on ? 'client_enable' : 'client_disable', 'user', c.id)]); return json({ ok: true }); }
    if (act === 'consent') { if (body.agree !== true || body.version !== CONSENT_VERSION) bad('Confirm that the client has read the notice and agreed.'); await db.batch([q('INSERT INTO consents VALUES (?,?,?,?,?)', id(), c.id, CONSENT_VERSION, 'in_person_recorded_by_coach', iso), audit(me.id, 'consent_recorded', 'user', c.id)]); return json({ ok: true }); }
    if (act === 'screening') {
      needConsent(); const st = one(body.status, ['clear', 'referral_needed', 'guidance_received', 'unresolved'], 'Result'), on = date(body.screened_on, 'Screening date'), rev = date(body.review_by, 'Review date'), g = str(body.guidance, 600, 'Guidance', st === 'guidance_received');
      if (body.official !== true) bad('Confirm that the full official APSS form was used.'); if (Date.parse(on) > now + 14 * HOUR) bad('The screening date is in the future.'); if (Date.parse(rev) <= Date.parse(on) || Date.parse(rev) > Date.parse(on) + 366 * 24 * HOUR) bad('Set the review date within 12 months of screening.');
      await db.batch([q('INSERT INTO screenings VALUES (?,?,?,?,?,?,?,?,?)', id(), c.id, 'APSS V2 (2019)', st, g, on, rev, me.id, iso), audit(me.id, `screening_${st}`, 'user', c.id)]); return json({ ok: true });
    }
    if (act === 'intake') {
      needConsent(); const prefs = {}, ids = Object.keys(byId); if (body.prefs && (typeof body.prefs !== 'object' || Object.keys(body.prefs).length > ids.length)) bad('Check the preferences.');
      for (const [k, v] of Object.entries(body.prefs || {})) { if (!byId[k] || !Object.hasOwn(byId, k)) bad('Unknown exercise.'); prefs[k] = { level: one(v?.level, E.PREFS, 'Preference'), reason: v?.reason ? one(v.reason, Object.keys(E.REASONS), 'Reason') : null }; }
      const data = { goals: many(body.goals, Object.keys(E.GOALS), 5, 'Goals'), success: str(body.success, 300, 'What success looks like', false), experience: body.experience ? one(body.experience, Object.keys(E.EXPERIENCE), 'Experience') : null, priority: many(body.priority, T.HUBS, 2, 'Priority lifts'), split: body.split ? one(body.split, Object.keys(E.SPLITS), 'Layout') : 'full', freq: int(body.freq, 2, 5, 'Days per week', false), days: many(body.days, ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], 7, 'Days'), minutes: int(body.minutes, 20, 90, 'Session length', false), place: body.place ? one(body.place, ['gym', 'home', 'both'], 'Place') : null, equipment: many(body.equipment, Object.keys(EQUIPMENT), 20, 'Equipment'), leaveOut: many(body.leaveOut, Object.keys(DEMANDS), 20, 'Leave out'), limits: str(body.limits, 400, 'Current limits', false), prefs };
      await db.batch([q('INSERT INTO intakes VALUES (?,?,?,?)', id(), c.id, JSON.stringify(data), iso), audit(me.id, 'intake_save', 'user', c.id)]); return json({ ok: true });
    }
    if (act === 'observations') {
      needConsent(); const s = E.screeningState(L.screening, now); if (!s.ok) throw new Fail(409, s.why); const ex = byId[body.exercise_id]; if (!ex) bad('Unknown exercise.');
      await db.batch([q('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', id(), c.id, ex.id, ['kg', 'assist'].includes(ex.unit) ? num(body.load, 0, 500, 'Weight', false) : null, int(body.reps, 0, 100, 'Reps', false), int(body.rir, 0, 10, 'Reps left', false), one(body.technique, ['good', 'ok', 'off'], 'Control'), body.tolerated === false ? 0 : 1, int(body.confidence, 1, 5, 'Confidence', false), str(body.limiter, 300, 'What limits this movement', false), me.id, iso), audit(me.id, 'observation', 'user', c.id)]); return json({ ok: true });
    }
    const gate = () => { needConsent(); const s = E.screeningState(L.screening, now); if (!s.ok) throw new Fail(409, s.why); if (!L.intake) throw new Fail(409, 'Complete the goals and preferences first.'); };
    const clean = (d) => { // rebuild from known fields only, so nothing unexpected reaches the client
      if (!Array.isArray(d?.days) || d.days.length > 5) bad('Check the program.');
      const data = { ...(draft?.data || {}), rule: E.RULE_VERSION, days: d.days.map((x, i) => { if (!Array.isArray(x?.entries) || x.entries.length > 12) bad('Check the program.'); const entries = x.entries.map((e) => { const ex = Object.hasOwn(byId, e?.id) ? byId[e.id] : bad('Unknown exercise.'), b = E.makeEntry(ex, E.normalise(L.intake), L.observations), t = e.target && e.target.load != null ? { load: num(e.target.load, 0, 500, 'Weight'), unit: ex.unit, from: ['baseline', 'log', 'coach'].includes(e.target.from) ? e.target.from : 'coach' } : null; return { ...b, sets: e.sets, lo: e.lo, hi: e.hi, rir: b.unit === 'reps' ? e.rir : null, rest: b.unit === 'min' ? 0 : e.rest, target: t, ...(draft?.data?.deload?.how === 'load' && e.eased === 0.9 && t ? { eased: 0.9 } : {}), cue: str(e.cue, 200, 'Cue', false), ...(e.pause ? { pause: { secs: e.pause.secs, where: PAUSES[ex.family] || '' } } : {}), ...(Array.isArray(e.blocks) ? { blocks: e.blocks.slice(0, 12).map((x) => ({ kind: x?.kind, reps: x?.reps, rir: x?.rir, load: x?.load == null || x.load === '' ? null : x.load, pause: x?.kind === 'back' && x?.pause === true })) } : {}) }; }); const day = { key: 'ABCDE'[i], name: `Day ${'ABCDE'[i]}`, focus: E.SPLITS[draft?.data?.split]?.focus?.[i] || null, entries }; day.prep = E.prep(day); day.minutes = E.dayMinutes(day); return day; }) };
      data.coverage = E.coverage(data.days); return data;
    };
    const saveDraft = async (data, note = null) => { const did = id(); await db.batch([q("DELETE FROM programs WHERE client_id=? AND status='draft'", c.id), q("INSERT INTO programs VALUES (?,?,?,'draft',?,?,?,'{}',1,?,NULL,NULL,?,?)", did, c.id, await nextV(), E.RULE_VERSION, JSON.stringify(data), note, me.id, iso, iso), audit(me.id, 'draft_create', 'program', did)]); return did; };
    if (act === 'generate') { gate(); if (draft && body.replace !== true) throw new Fail(409, 'There is already a draft. Confirm that you want to replace it.'); const g = E.generate(L.intake, L.observations); if (!g.days.every((d) => d.entries.some((e) => !['accessory', 'aerobic'].includes(byId[e.id].family)))) throw new Fail(422, 'No safe session fits these answers. Check the equipment, time and exercises to leave out.', { gaps: g.gaps }); return json({ id: await saveDraft(g) }, 201); }
    if (act === 'lighter') { gate(); if (!live) gone(); if (live.data.deload) throw new Fail(409, 'This is already a lighter week.'); if (draft && body.replace !== true) throw new Fail(409, 'There is already a draft. Confirm that you want to replace it.'); const d = E.deload(live.data, one(body.how, Object.keys(E.DELOADS), 'How to make it lighter')); if (!d) throw new Fail(422, 'That wouldn\'t make this program much lighter. Choose another way.'); return json({ id: await saveDraft(d, live.coach_note), before: d.deload.before, after: d.deload.after }, 201); }
    if (act === 'normal') { gate(); if (!live?.data.deload) gone(); if (draft && body.replace !== true) throw new Fail(409, 'There is already a draft. Confirm that you want to replace it.'); const last = (await all("SELECT data, coach_note FROM programs WHERE client_id=? AND status='archived' ORDER BY version DESC LIMIT 20", c.id)).map((x) => ({ ...x, data: JSON.parse(x.data) })).find((x) => !x.data.deload); if (!last) gone(); return json({ id: await saveDraft(last.data, last.coach_note) }, 201); }
    if (act === 'revise') { gate(); if (!live) gone(); if (draft && body.replace !== true) throw new Fail(409, 'There is already a draft. Confirm that you want to replace it.'); return json({ id: await saveDraft(live.data, live.coach_note) }, 201); }
    if (act === 'draft') {
      gate(); if (!draft) gone(); if (body.rev !== draft.rev) throw new Fail(409, 'This draft changed in another window. Reload to see the latest.');
      const data = clean(body.data), ov = {}; for (const [k, v] of Object.entries(body.overrides || {}).slice(0, 40)) if (/^[A-E]:[\w-]{1,40}$/.test(k) && typeof v === 'string' && v.trim().length >= 5) ov[k] = v.trim().slice(0, 200);
      const r = await run("UPDATE programs SET data=?, overrides=?, coach_note=?, rev=rev+1, updated_at=? WHERE id=? AND rev=? AND status='draft'", JSON.stringify(data), JSON.stringify(ov), str(body.coach_note, 600, 'Note', false), iso, draft.id, draft.rev); if (!r.meta.changes) throw new Fail(409, 'This draft changed in another window. Reload to see the latest.');
      const items = live ? E.diff(live.data, data) : []; return json({ rev: draft.rev + 1, check: look(E.validate(data, L.intake, ov), data), data, changes: items, crowded: E.crowded(items) });
    }
    if (act === 'approve') {
      gate(); if (!draft) gone(); if (body.rev !== draft.rev) throw new Fail(409, 'This draft changed in another window. Reload to see the latest.'); if (body.confirm !== true) bad('Confirm that you have reviewed the program.');
      const v = E.validate(draft.data, L.intake, draft.overrides); if (v.errors.length) throw new Fail(422, 'Fix these before approving.', v); if ((await flags(c.id)).length) throw new Fail(409, 'Resolve the discomfort report first.');
      const items = live ? E.diff(live.data, draft.data) : [], reason = items.length ? str(body.reason, 300, 'The reason for these changes') : null;
      const data = { ...draft.data, change: live ? { from: live.version, items: items.map((x) => x.text), reason, expect: str(body.expect, 200, 'What you expect to see', false), review_on: body.review_on ? date(body.review_on, 'Review date') : null, outcome: null } : null };
      const res = await db.batch([q("UPDATE programs SET status='archived', updated_at=? WHERE client_id=? AND status='approved' AND EXISTS (SELECT 1 FROM programs WHERE id=? AND rev=? AND status='draft')", iso, c.id, draft.id, draft.rev), q("UPDATE programs SET status='approved', data=?, approved_by=?, approved_at=?, updated_at=? WHERE id=? AND rev=? AND status='draft'", JSON.stringify(data), me.id, iso, iso, draft.id, draft.rev), q("UPDATE requests SET status='closed' WHERE client_id=? AND status='open'", c.id), audit(me.id, 'program_approve', 'program', draft.id)]);
      if (!res[1].meta.changes) throw new Fail(409, 'This draft changed in another window. Reload to see the latest.'); return json({ version: draft.version });
    }
    if (act === 'apply') { // turn reviewed progression suggestions into a new draft
      gate(); if (!live) gone(); if (draft && body.replace !== true) throw new Fail(409, 'There is already a draft. Confirm that you want to replace it.');
      const places = E.placesOf(live.data.days), light = !!live.data.deload, logs = await liveLogs(c.id), fl = await flags(c.id), pick = many(body.ids, Object.keys(byId).flatMap((k) => [k, k + '#back']), 60, 'Exercises'), data = structuredClone(live.data); let n = 0;
      for (const d of data.days) for (const e of d.entries) { if (e.blocks) { for (const [k, p] of [['work', E.progression(e, logs, { flagged: fl.length > 0, now, places, light })], ['back', E.backProgression(e, logs, { flagged: fl.length > 0, now, places, light })]]) if (p?.target && ['increase', 'reduce'].includes(p.action) && pick.includes(k === 'back' ? e.id + '#back' : e.id)) { e.blocks = e.blocks.map((b) => (b.kind === k ? { ...b, load: p.target.load } : b)); n++; } continue; } if (!pick.includes(e.id)) continue; const p = E.progression(e, logs, { flagged: fl.length > 0, now, places, light }); if (p.target && ['increase', 'reduce', 'ease'].includes(p.action)) { e.target = { ...p.target, from: 'log' }; if (p.action === 'ease' && e.sets > 1) e.sets--; n++; } }
      if (!n) bad('Nothing to change yet.'); return json({ id: await saveDraft(data, live.coach_note) }, 201);
    }
    if (act === 'outcome') { // closes the loop: what was expected, then what happened
      if (!live?.data.change || live.id !== body.program_id) gone(); const d = structuredClone(live.data); d.change.outcome = { result: one(body.result, ['helped', 'unclear', 'didnt'], 'Result'), note: str(body.note, 300, 'What you saw', false), at: iso };
      await db.batch([q("UPDATE programs SET data=? WHERE id=? AND client_id=? AND status='approved'", JSON.stringify(d), live.id, c.id), audit(me.id, 'change_outcome', 'program', live.id)]); return json({ ok: true });
    }
    if (act === 'resolve' && sub) { const r = await run('UPDATE checkins SET resolved_at=?, resolution=? WHERE id=? AND client_id=? AND resolved_at IS NULL', iso, str(body.resolution, 400, 'What was agreed'), sub, c.id); if (!r.meta.changes) gone(); await audit(me.id, 'flag_resolve', 'user', c.id).run(); return json({ ok: true }); }
    if (act === 'request' && sub) { const r = await run("UPDATE requests SET status=? WHERE id=? AND client_id=? AND status='open'", one(body.status, ['declined', 'closed'], 'Status'), sub, c.id); if (!r.meta.changes) gone(); return json({ ok: true }); }
    if (act === 'report' && sub) { const r = await run('UPDATE movement_reports SET seen_at=?, reply=? WHERE id=? AND client_id=?', iso, str(body.reply, 500, 'Reply', false), sub, c.id); if (!r.meta.changes) gone(); await audit(me.id, 'movement_report_seen', 'user', c.id).run(); return json({ ok: true }); }
    if (act === 'review') {
      needConsent(); const stage = one(body.stage, Object.keys(E.STAGES), 'Check-in'), d = { fit: str(body.fit, 500, 'What fits', false), technique: str(body.technique, 500, 'What you saw', false), recovery: body.recovery ? one(body.recovery, ['good', 'mixed', 'poor'], 'Recovery') : null, confidence: int(body.confidence, 1, 5, 'Confidence', false), next: str(body.next, 500, 'Next step'), plan: str(body.plan, 1000, 'Plan', false) };
      await db.batch([q('INSERT INTO reviews VALUES (?,?,?,?,?,?)', id(), c.id, stage, JSON.stringify(d), me.id, iso), audit(me.id, `review_${stage}`, 'user', c.id)]); return json({ ok: true });
    }
    if (act === 'feedback' && sub) { const r = await run('UPDATE videos SET feedback=? WHERE id=? AND client_id=?', str(body.feedback, 600, 'Feedback'), sub, c.id); if (!r.meta.changes) gone(); return json({ ok: true }); }
    if (act === 'close_deletion') { const r = await run('UPDATE deletion_requests SET closed_at=? WHERE client_id=? AND closed_at IS NULL', iso, c.id); if (!r.meta.changes) gone(); await audit(me.id, 'deletion_request_closed', 'user', c.id).run(); return json({ ok: true }); }
    if (act === 'erase') { if (!c.synthetic) throw new Fail(409, 'Real client records are kept for the retention period.'); if (body.confirm !== c.name) bad('Type the client\'s name to confirm.'); await dropVideos(c.id); await db.batch([...['movement_reports', 'rest_days', 'reviews', 'video_consents', 'videos', 'deletion_requests', 'logs', 'checkins', 'requests', 'programs', 'observations', 'intakes', 'screenings', 'consents'].map((t) => q(`DELETE FROM ${t} WHERE client_id=?`, c.id)), q('DELETE FROM sessions WHERE user_id=?', c.id), q('DELETE FROM tokens WHERE user_id=?', c.id), q('DELETE FROM users WHERE id=?', c.id), audit(me.id, 'client_erase', 'user', c.id)]); return json({ ok: true }); }
    gone();
  } catch (e) {
    if (e instanceof Fail) return json({ error: e.message, ...(e.extra || {}) }, e.status);
    if (/UNIQUE constraint/.test(String(e?.message))) return json({ error: 'That was already saved. Reload to see the latest.' }, 409);
    console.error('portal_error', path.replace(/[\w-]{36}/g, ':id'), String(e?.message || e).slice(0, 160)); return json({ error: 'Something went wrong. Please try again.' }, 500);
  }
}
