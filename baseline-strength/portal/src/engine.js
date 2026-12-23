// Deterministic programming rules. No AI, no randomness: the same answers always give the same draft.
// These are Baseline Strength's starting policies for a coach to review. They are not a clinical standard.
import { EXERCISES, FAMILIES, DEMANDS, byId } from './catalogue.js';
export const RULE_VERSION = 'bs-rules-1.0';
export const GOALS = { strength: 'General strength', muscle: 'Build muscle', composition: 'General fitness and body composition', function: 'Move well and feel confident', lift: 'A specific lift or sport' };
export const EXPERIENCE = { beginner: 'New to strength training', returning: 'Coming back after a break', some: 'Training regularly', experienced: 'Several years of training' };
export const PREFS = ['enjoy', 'willing', 'unsure', 'avoid'];
export const REASONS = { preference: 'Just prefer not to', confidence: 'Not confident yet', equipment: 'No equipment', fatigue: 'Too tiring', discomfort: 'Uncomfortable', advice: 'Told to avoid it' };
const isNew = (x) => x !== 'some' && x !== 'experienced';
const levelCap = (x) => (x === 'experienced' ? 3 : x === 'some' ? 2 : 1);
export const LIMITS = { sets: [1, 5], reps: [3, 20], secs: [10, 90], rest: [30, 300] };
export const weeklyCap = (x) => (isNew(x) ? 8 : 14);
export const minRir = (x) => (isNew(x) ? 3 : 1);

export function screeningState(s, now = Date.now()) {
  if (!s) return { ok: false, why: 'Pre-exercise screening has not been recorded.' };
  if (s.review_by && Date.parse(s.review_by) < now) return { ok: false, why: 'Screening is due for review.' };
  if (s.status === 'clear') return { ok: true };
  if (s.status === 'guidance_received') return s.guidance ? { ok: true, why: 'Follow the recorded guidance.' } : { ok: false, why: 'Record the guidance that was received.' };
  if (s.status === 'referral_needed') return { ok: false, why: 'Screening needs guidance from a health professional first.' };
  return { ok: false, why: 'Screening is unresolved.' };
}
// Hard blocks a coach cannot override, then soft ones they can with a reason.
export function exclusion(ex, intake) {
  if (!ex) return { hard: true, why: 'Unknown exercise' };
  const t = ex.tags.find((x) => (intake.leaveOut || []).includes(x));
  if (t) return { hard: true, why: `Leave out for now: ${DEMANDS[t].toLowerCase()}` };
  const have = new Set(intake.equipment || []);
  if (!ex.need.some((set) => set.every((q) => have.has(q)))) return { hard: true, why: 'Equipment not available' };
  const p = (intake.prefs || {})[ex.id];
  if (p?.level === 'avoid') return ['discomfort', 'advice'].includes(p.reason) ? { hard: true, why: 'Marked avoid because of discomfort or advice' } : { hard: false, why: 'Client asked to avoid this' };
  if (ex.level > levelCap(intake.experience)) return { hard: false, why: 'Above the current experience level' };
  return null;
}
export const eligible = (family, intake) => EXERCISES.filter((e) => e.family === family && !exclusion(e, intake));

export function dose(ex, intake) {
  const g = (intake.goals || [])[0], fresh = isNew(intake.experience), big = !['trunk', 'accessory', 'aerobic'].includes(ex.family);
  if (ex.family === 'aerobic') return { sets: 1, lo: 5, hi: 10, unit: 'min', rir: null, rest: 0 };
  if (ex.timed) return { sets: fresh ? 1 : 2, lo: 15, hi: 30, unit: 'sec', rir: null, rest: 45 };
  if (!big) return { sets: fresh ? 1 : 2, lo: ex.family === 'trunk' ? 8 : 10, hi: ex.family === 'trunk' ? 12 : 15, unit: 'reps', rir: fresh ? 3 : 2, rest: 60 };
  if ((g === 'strength' || g === 'lift') && intake.experience === 'experienced') return { sets: 3, lo: 5, hi: 8, unit: 'reps', rir: 2, rest: 180 };
  return { sets: fresh ? 2 : 3, lo: 8, hi: 12, unit: 'reps', rir: fresh ? 3 : 2, rest: 120 };
}
const loaded = (ex) => ex.unit === 'kg' || ex.unit === 'assist';
export const ramps = (ex) => (ex.family === 'trunk' || ex.family === 'accessory' || ex.family === 'aerobic' ? 0 : loaded(ex) ? (ex.level === 3 ? 3 : 1) : 0);
export const WARMUP_MIN = 5;
export function entryMinutes(e) {
  const ex = byId[e.id]; if (!ex) return 0;
  if (e.unit === 'min') return e.hi;
  const work = (e.unit === 'sec' ? e.hi : e.hi * 4) * (ex.side ? 2 : 1);
  return (e.sets * work + Math.max(0, e.sets - 1) * e.rest + ramps(ex) * 60) / 60 + 1.5; // 1.5 min to move and set up
}
export const dayMinutes = (d) => Math.round(WARMUP_MIN + d.entries.reduce((a, e) => a + entryMinutes(e), 0));

// Movement priorities per day. Earlier slots are kept when time is short.
const PLAN = {
  2: [['knee', 'hpull', 'hpush', 'trunk', 'hinge', 'accessory', 'vpush'], ['hinge', 'vpull', 'hpush', 'knee', 'trunk', 'accessory', 'hpull']],
  3: [['knee', 'hpull', 'hpush', 'trunk', 'accessory', 'hinge'], ['hinge', 'vpull', 'vpush', 'trunk', 'knee', 'accessory'], ['knee', 'hpull', 'hpush', 'hinge', 'trunk', 'accessory']],
  4: [['knee', 'hpull', 'hpush', 'trunk', 'accessory'], ['hinge', 'vpull', 'vpush', 'accessory', 'trunk'], ['knee', 'hpush', 'hpull', 'trunk', 'accessory'], ['hinge', 'vpull', 'hpush', 'accessory', 'trunk']]
};
const GOAL_NOTE = { strength: 'supports your strength goal', muscle: 'gives you useful work for building muscle', composition: 'adds to your overall training', function: 'carries over to everyday movement', lift: 'builds towards your chosen lift or sport' };
const FAM_NOTE = { knee: 'Trains your thighs and hips', hinge: 'Trains your hips and the back of your legs', hpull: 'Trains your upper back', vpull: 'Trains your back and arms', hpush: 'Trains your chest, shoulders and arms', vpush: 'Trains your shoulders', trunk: 'Builds control through your trunk', accessory: 'Adds direct work for a smaller area', aerobic: 'Adds easy conditioning' };

export function assumptions(intake, obs = []) {
  const a = [];
  if (!intake.goals?.length) a.push('No goal ranked: used general strength.');
  if (!intake.experience) a.push('Experience not given: treated as new to training.');
  if (!intake.minutes) a.push('Session length not given: used 30 minutes.');
  if (!intake.freq) a.push('Days per week not given: used 2.');
  if (!Object.keys(intake.prefs || {}).length) a.push('No exercise preferences recorded.');
  if (!obs.length) a.push('No baseline observed: no weights are suggested. Choose a load that can be completed cleanly with the reps in reserve shown.');
  return a;
}
export const normalise = (i = {}) => ({ ...i, goals: i.goals?.length ? i.goals : ['strength'], experience: i.experience || 'beginner', minutes: i.minutes || 30, freq: i.freq || 2, equipment: i.equipment || [], prefs: i.prefs || {}, leaveOut: i.leaveOut || [] });

export function makeEntry(ex, intake, obs = []) {
  const d = dose(ex, intake), o = obs.find((x) => x.exercise_id === ex.id && x.tolerated !== 0 && x.load != null), p = intake.prefs[ex.id]?.level;
  const why = [`${FAM_NOTE[ex.family]} and ${GOAL_NOTE[intake.goals[0]]}.`];
  if (p === 'enjoy') why.push('You said you enjoy it.');
  else if (ex.supported && isNew(intake.experience)) why.push('The support helps you focus on control.');
  return { id: ex.id, ...d, target: o ? { load: o.load, unit: ex.unit, from: 'baseline' } : null, why: why.join(' '), alts: eligible(ex.family, intake).filter((e) => e.id !== ex.id).slice(0, 3).map((e) => e.id) };
}
export function generate(rawIntake, obs = []) {
  const intake = normalise(rawIntake), fresh = isNew(intake.experience), used = {}, vol = {}, gaps = new Set(), cap = weeklyCap(intake.experience);
  const maxEx = intake.minutes <= 35 ? 4 : intake.minutes <= 45 ? 5 : fresh ? 6 : 7;
  const score = (e) => {
    const p = intake.prefs[e.id]?.level, o = obs.find((x) => x.exercise_id === e.id);
    return ({ enjoy: 4, willing: 2, unsure: -1 }[p] ?? 0.5) + (e.supported && fresh ? 1.5 : 0) + (loaded(e) ? 1 : 0) + (o ? (o.tolerated === 0 ? -6 : 1) : 0) - (used[e.id] || 0) * 2.5;
  };
  const days = PLAN[Math.min(4, Math.max(2, intake.freq))].map((slots, i) => {
    const day = { key: 'ABCD'[i], name: `Day ${'ABCD'[i]}`, entries: [] };
    for (const fam of slots) {
      if (day.entries.length >= maxEx) break;
      if (fam === 'vpush' && fresh && intake.minutes < 45) continue; // optional for newer clients in short sessions
      const pool = eligible(fam, intake).filter((e) => !day.entries.some((x) => x.id === e.id));
      if (!pool.length) { gaps.add(fam); continue; }
      const ex = pool.map((e, k) => [score(e), -k, e]).sort((a, b) => b[0] - a[0] || b[1] - a[1])[0][2];
      const e = makeEntry(ex, intake, obs);
      if ((vol[fam] || 0) + e.sets > cap) continue;
      if (dayMinutes({ entries: [...day.entries, e] }) > intake.minutes) { if (e.sets > 1 && dayMinutes({ entries: [...day.entries, { ...e, sets: e.sets - 1 }] }) <= intake.minutes) e.sets--; else continue; }
      day.entries.push(e); used[ex.id] = (used[ex.id] || 0) + 1; vol[fam] = (vol[fam] || 0) + e.sets;
    }
    if (intake.goals.includes('composition') && !day.entries.some((e) => byId[e.id].family === 'aerobic')) {
      const c = eligible('aerobic', intake).sort((a, b) => score(b) - score(a))[0];
      if (c) { const e = makeEntry(c, intake, obs), room = intake.minutes - dayMinutes(day); if (room >= 5) { e.hi = Math.min(10, room); day.entries.push(e); } }
    }
    day.prep = prep(day); day.minutes = dayMinutes(day); return day;
  });
  return { rule: RULE_VERSION, days, coverage: coverage(days), gaps: [...gaps].map((f) => `${FAMILIES[f]}: nothing suitable with the current equipment and choices.`), assumptions: assumptions(rawIntake, obs), notes: '', review_weeks: 4 };
}
export function prep(day) {
  const f = new Set(day.entries.map((e) => byId[e.id]?.family)), out = ['Walk or cycle easily for 3 minutes.'];
  if (f.has('knee') || f.has('hinge')) out.push('8 slow bodyweight hip hinges or sit to stands.');
  if (f.has('hpush') || f.has('vpush') || f.has('hpull') || f.has('vpull')) out.push('8 easy arm circles and wall push-ups.');
  if (day.entries.some((e) => ramps(byId[e.id] || {}) > 0)) out.push('Before each weighted exercise, do one light practice set.');
  return out;
}
export function coverage(days) { const c = {}; for (const d of days) for (const e of d.entries) { const f = byId[e.id]?.family; if (f && f !== 'aerobic') c[f] = (c[f] || 0) + e.sets; } return c; }

// Every save and every approval runs through this on the server.
export function validate(program, rawIntake, overrides = {}) {
  const intake = normalise(rawIntake), errors = [], warnings = [], ov = (k, m) => (overrides[k]?.trim() ? warnings : errors).push({ key: k, msg: m, overridable: true, overridden: !!overrides[k]?.trim() });
  const hard = (m) => errors.push({ msg: m, overridable: false });
  if (!Array.isArray(program?.days) || !program.days.length || program.days.length > 4) { hard('A program needs one to four days.'); return { errors, warnings }; }
  const int = (v, [a, b]) => Number.isInteger(v) && v >= a && v <= b;
  for (const d of program.days) {
    if (!Array.isArray(d.entries) || !d.entries.length) { hard(`${d.name}: add at least one exercise.`); continue; }
    if (d.entries.length > 10) hard(`${d.name}: too many exercises.`);
    const seen = new Set();
    for (const e of d.entries) {
      const ex = byId[e.id], n = ex?.name || 'Unknown exercise', x = exclusion(ex, intake);
      if (x) (x.hard ? hard(`${n}: ${x.why}.`) : ov(`${d.key}:${e.id}`, `${n}: ${x.why}.`));
      if (!ex) continue;
      if (seen.has(e.id)) hard(`${d.name}: ${n} appears twice.`); seen.add(e.id);
      const lim = e.unit === 'sec' ? LIMITS.secs : e.unit === 'min' ? [1, 30] : LIMITS.reps;
      if (!int(e.sets, LIMITS.sets) || !int(e.lo, lim) || !int(e.hi, lim) || e.lo > e.hi) hard(`${n}: sets or reps are outside the allowed range.`);
      if (e.unit === 'reps' && !(Number.isInteger(e.rir) && e.rir >= minRir(intake.experience) && e.rir <= 6)) hard(`${n}: keep at least ${minRir(intake.experience)} reps in reserve at this experience level.`);
      if (e.unit === 'reps' && isNew(intake.experience) && e.lo < 6) hard(`${n}: use 6 or more reps at this experience level.`);
      if (e.unit !== 'min' && !int(e.rest, LIMITS.rest)) hard(`${n}: rest must be 30 to 300 seconds.`);
      if (e.target && !(Number.isFinite(e.target.load) && e.target.load >= 0 && e.target.load <= 500)) hard(`${n}: check the weight.`);
    }
    const m = dayMinutes(d);
    if (m > intake.minutes * 1.25) hard(`${d.name}: about ${m} minutes, well over the ${intake.minutes} available.`);
    else if (m > intake.minutes) ov(`${d.key}:time`, `${d.name}: about ${m} minutes, over the ${intake.minutes} available.`);
  }
  for (const [f, s] of Object.entries(coverage(program.days))) if (s > weeklyCap(intake.experience)) hard(`${FAMILIES[f]}: ${s} sets a week is over the limit of ${weeklyCap(intake.experience)}.`);
  return { errors, warnings };
}

// Compares only the same exercise in the same unit. Returns a suggestion for the coach, never an automatic change.
export function progression(entry, logs, { flagged = false, now = Date.now(), step = 2.5 } = {}) {
  const ex = byId[entry.id], rows = logs.filter((l) => l.exercise_id === entry.id && l.unit === ex.unit), out = (action, why, target = null) => ({ id: entry.id, action, why, target, rule: RULE_VERSION });
  if (flagged || rows.some((l) => l.discomfort)) return out('review', 'Discomfort was reported. Talk to the client before they do this exercise again.');
  if (!rows.length) return out('wait', 'Nothing logged yet.');
  const by = {}; for (const l of rows) (by[l.day] ??= []).push(l);
  const days = Object.keys(by).sort().reverse(), last = by[days[0]], prev = by[days[1]];
  const lastLoad = last[0].load, bad = (s) => s.some((l) => l.technique === 'off') || s.some((l) => l.reps < entry.lo);
  if (now - Date.parse(days[0]) > 14 * 864e5) return out('ease', 'It has been more than two weeks. Repeat the last weight with one less set and see how it feels.', lastLoad == null ? null : { load: lastLoad, unit: ex.unit });
  const top = (s) => s.length >= entry.sets && s.every((l) => l.reps >= entry.hi && l.technique !== 'off' && (entry.rir == null || l.rir == null || l.rir >= Math.max(1, entry.rir - 1)));
  if (bad(last) && prev && bad(prev)) return out('reduce', 'Two sessions in a row were below the range or the technique slipped. Lower the weight or choose an easier option.', lastLoad ? { load: ex.unit === 'assist' ? lastLoad + step : Math.max(0, Math.round((lastLoad * 0.9) / step) * step), unit: ex.unit } : null);
  if (bad(last)) return out('hold', 'The last session was hard. Keep the weight, rest longer and try again.');
  if (top(last) && prev && top(prev) && prev[0].load === lastLoad) {
    if (ex.unit === 'kg') return out('increase', `Two solid sessions at the top of the range. Try a small increase of about ${step} kg.`, { load: lastLoad + step, unit: 'kg' });
    if (ex.unit === 'assist') return out('increase', `Two solid sessions. Try about ${step} kg less assistance.`, { load: Math.max(0, lastLoad - step), unit: 'assist' });
    return out('increase', 'Two solid sessions at the top of the range. Add a set within the weekly limit, or choose a slightly harder option.');
  }
  if (top(last)) return out('hold', 'Top of the range reached once. Repeat it before adding anything.');
  return out('build', 'Keep the weight and build reps within the range.');
}
