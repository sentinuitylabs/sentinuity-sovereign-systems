import { DatabaseSync } from 'node:sqlite'; import { readFileSync } from 'node:fs'; import { app } from '../src/app.js'; import { sha } from '../src/auth.js'; import { codeAt } from '../src/mfa.js';
export const ORIGIN = 'https://portal.test';
export function makeEnv(mode = 'demo') {
  const raw = new DatabaseSync(':memory:'); raw.exec('PRAGMA foreign_keys=ON'); raw.exec(readFileSync(new URL('../migrations/0001_init.sql', import.meta.url), 'utf8')); raw.exec(readFileSync(new URL('../migrations/0002_pilot.sql', import.meta.url), 'utf8')); raw.exec(readFileSync(new URL('../migrations/0003_transfer.sql', import.meta.url), 'utf8'));
  const st = (sql, a = []) => ({ bind: (...b) => st(sql, b), first: async () => raw.prepare(sql).get(...num(a)) ?? null, all: async () => ({ results: raw.prepare(sql).all(...num(a)) }), run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...num(a)).changes) } }), sql });
  const num = (a) => a.map((x) => (x === undefined ? (() => { throw new Error('undefined bind'); })() : x));
  const files = new Map(); return { files, VIDEOS: { put: async (k, b) => { files.set(k, b); }, get: async (k) => (files.has(k) ? { body: files.get(k) } : null), delete: async (k) => { for (const x of [k].flat()) files.delete(x); } }, MODE: mode, PEPPER: 'test-only-pepper-test-only-pepper-0000', raw, DB: { prepare: (s) => st(s), batch: async (l) => { raw.exec('BEGIN'); try { const r = []; for (const x of l) r.push(await x.run()); raw.exec('COMMIT'); return r; } catch (e) { raw.exec('ROLLBACK'); throw e; } } } };
}
export function browser(env, ip = '10.0.0.1') {
  let cookie = ''; const f = async (method, path, body, h = {}) => { const r = await app(new Request(ORIGIN + '/api' + path, { method, headers: { ...(method === 'GET' ? {} : { origin: ORIGIN, 'content-type': 'application/json' }), 'cf-connecting-ip': ip, ...(cookie ? { cookie } : {}), ...h }, body: method === 'GET' ? undefined : JSON.stringify(body ?? {}) }), env); const s = r.headers.get('set-cookie'); if (s) cookie = s.split(';')[0]; return { status: r.status, headers: r.headers, body: await r.json() }; };
  const raw = async (method, path, body, type) => { const r = await app(new Request(ORIGIN + '/api' + path, { method, headers: { origin: ORIGIN, cookie, 'cf-connecting-ip': ip, ...(type ? { 'content-type': type, 'content-length': String(body.length) } : {}) }, body }), env); return { status: r.status, type: r.headers.get('content-type'), bytes: new Uint8Array(await r.arrayBuffer()) }; };
  return { raw, get: (p, h) => f('GET', p, null, h), post: (p, b, h) => f('POST', p, b, h), cookie: () => cookie, setCookie: (c) => { cookie = c; } };
}
export const PW = 'violet ladder autumn kettle';
export async function coach(env, email = 'coach@example.com', opts = {}) { const t = 'boot-' + email; env.raw.prepare("INSERT INTO users VALUES (?,?,?,'coach',NULL,'invited',0,NULL,NULL,'2026-01-01')").run(email, email, 'Coach'); env.raw.prepare('INSERT INTO tokens VALUES (?,?,?,?,NULL)').run(await sha(t), email, 'invite', Date.now() + 1e6); const b = browser(env); const r = await b.post('/accept', { token: t, password: PW }); if (r.status !== 200) throw new Error(JSON.stringify(r.body)); if (!opts.noMfa) { const m = (await b.post('/mfa/start')).body; b.secret = m.secret; b.codes = (await b.post('/mfa/verify', { code: await codeAt(m.secret, Math.floor(Date.now() / 3e4)) })).body.codes; } return b; }
export const today = () => new Date().toISOString().slice(0, 10); export const plus = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
export const GYM = ['machine', 'cable', 'dumbbell', 'bench', 'barbell', 'band', 'step', 'cardio'];
export const INTAKE = { goals: ['strength', 'function'], experience: 'returning', freq: 2, minutes: 35, place: 'gym', equipment: GYM, prefs: { 'back-squat': { level: 'avoid', reason: 'preference' }, 'assisted-pullup': { level: 'avoid', reason: 'preference' }, 'leg-press': { level: 'enjoy' }, 'machine-row': { level: 'enjoy' } }, leaveOut: [], days: ['Mon', 'Thu'] };
export const SCREEN = { status: 'clear', official: true, screened_on: today(), review_by: plus(300) };
export async function client(env, C, name = 'Test One', opts = {}) {
  const email = name.toLowerCase().replace(/\W/g, '') + '@example.com', id = (await C.post('/clients', { name, email, adult: true })).body.id; const V = (await C.get('/me')).body.consentVersion; const p = `/clients/${id}`;
  if (opts.stop === 'created') return { id, p, email };
  await C.post(p + '/consent', { agree: true, version: V }); await C.post(p + '/screening', { ...SCREEN, ...(opts.screen || {}) }); await C.post(p + '/intake', { ...INTAKE, ...(opts.intake || {}) });
  const link = (await C.post(p + '/invite')).body.link, b = browser(env, '10.0.0.' + (2 + Math.floor(Math.random() * 200))); await b.post('/accept', { token: link.split('=')[1], password: PW }); return { id, p, email, b, link };
}
export async function approve(C, k) { const g = await C.post(k.p + '/generate', { replace: true }); const d = (await C.get(k.p)).body.draft; const r = await C.post(k.p + '/approve', { rev: d.rev, confirm: true, reason: 'Planned test change' }); return { g, d, r }; }
