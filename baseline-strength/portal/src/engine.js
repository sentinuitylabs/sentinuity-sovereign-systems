// Deterministic programming rules. No AI, no randomness: the same answers always give the same draft.
// These are Baseline Strength's starting policies for a coach to review. They are not a clinical standard.
import { EXERCISES, FAMILIES, DEMANDS, EQUIPMENT, byId } from './catalogue.js';
import { PREP, PAUSES } from './details.js';
import { supports, lowBack, profile } from './transfer.js';
export const RULE_VERSION = 'bs-rules-1.3';
export const GOALS = { strength: 'General strength', muscle: 'Build muscle', composition: 'General fitness and body composition', function: 'Move well and feel confident', lift: 'A specific lift or sport' };
export const EXPERIENCE = { beginner: 'New to strength training', returning: 'Coming back after a break', some: 'Training regularly', experienced: 'Several years of training' };
export const PREFS = ['enjoy', 'develop', 'willing', 'unsure', 'avoid'];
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
// Optional set schemes for trained clients. `ramp` sets lead up to the work and don't count as working sets.
export const SCHEMES = { '10-8-6-4-2': [10, 8, 6, 4, 2], '10-7-5-3-1': [10, 7, 5, 3, 1], '5-3-1': [5, 3, 1], 'reverse': [4, 6, 8], 'backoff': [5] };
export const canScheme = (ex, intake) => !!ex && ex.unit === 'kg' && !['trunk', 'accessory', 'aerobic'].includes(ex.family) && !isNew(intake.experience);
export function scheme(name) {
  const s = SCHEMES[name]; if (!s) return null; if (name === 'backoff') return [{ kind: 'ramp', reps: 8, rir: 5 }, { kind: 'ramp', reps: 5, rir: 5 }, { kind: 'work', reps: 5, rir: 2 }, { kind: 'back', reps: 8, rir: 3 }, { kind: 'back', reps: 8, rir: 3 }];
  if (name === 'reverse') return [{ kind: 'ramp', reps: 5, rir: 5 }, ...s.map((n) => ({ kind: 'work', reps: n, rir: 2 }))];
  return s.map((n, i) => ({ kind: i < s.length - 2 ? 'ramp' : 'work', reps: n, rir: n === 1 ? 3 : i < s.length - 2 ? 4 : 2 }));
}
export const workSets = (e) => (e.blocks ? e.blocks.filter((b) => b.kind !== 'ramp').length : e.sets);
export function entryMinutes(e) {
  const ex = byId[e.id]; if (!ex) return 0;
  if (e.unit === 'min') return e.hi;
  if (e.blocks) return (e.blocks.reduce((a, b) => a + b.reps * (4 + (e.pause?.secs || 0)) + (b.kind === 'ramp' ? 75 : e.rest), 0)) / 60 + 1.5;
  const work = (e.unit === 'sec' ? e.hi : e.hi * (4 + (e.pause?.secs || 0))) * (ex.side ? 2 : 1);
  return (e.sets * work + Math.max(0, e.sets - 1) * e.rest + ramps(ex) * 60) / 60 + 1.5; // 1.5 min to move and set up
}
export const dayMinutes = (d) => Math.round(WARMUP_MIN + d.entries.reduce((a, e) => a + entryMinutes(e), 0));

// Movement priorities per day. Earlier slots are kept when time is short.
const PLAN = {
  2: [['knee', 'hpull', 'hpush', 'trunk', 'hinge', 'accessory', 'vpush'], ['hinge', 'vpull', 'hpush', 'knee', 'trunk', 'accessory', 'hpull']],
  3: [['knee', 'hpull', 'hpush', 'trunk', 'accessory', 'hinge'], ['hinge', 'vpull', 'vpush', 'trunk', 'knee', 'accessory'], ['knee', 'hpull', 'hpush', 'hinge', 'trunk', 'accessory']],
  4: [['knee', 'hpull', 'hpush', 'trunk', 'accessory'], ['hinge', 'vpull', 'vpush', 'accessory', 'trunk'], ['knee', 'hpush', 'hpull', 'trunk', 'accessory'], ['hinge', 'vpull', 'hpush', 'accessory', 'trunk']]
};
// Named layouts. A slot can ask for an area, such as accessory:triceps.
export const SPLITS = {
  full: { name: 'Full body', freq: [2, 3, 4], focus: null },
  upperlower: { name: 'Upper and lower', freq: [4], focus: ['Upper, pressing first', 'Lower, knee bend first', 'Upper, overhead first', 'Lower, hips first'], days: [['hpush', 'hpull', 'accessory:triceps', 'vpull', 'accessory:shoulders'], ['knee', 'hinge', 'trunk', 'accessory:lower leg'], ['vpush', 'vpull', 'accessory:shoulders', 'hpull', 'accessory:biceps'], ['hinge', 'knee', 'trunk', 'accessory:lower leg']] },
  five: { name: 'Five shorter sessions', freq: [5], focus: ['Chest and triceps', 'Back and biceps', 'Legs', 'Shoulders and trunk', 'Priorities, if recovered'], days: [['hpush', 'hpush', 'accessory:triceps', 'accessory:chest'], ['hpull', 'vpull', 'accessory:biceps', 'accessory:forearms'], ['knee', 'hinge', 'accessory:lower leg', 'trunk'], ['vpush', 'accessory:shoulders', 'trunk', 'accessory:triceps'], ['hinge', 'hpull', 'accessory:shoulders', 'trunk']] }
};
export function layout(intake) { // what the answers allow, and why it changed if it did
  let f = intake.freq, note = null; if (f > 4 && isNew(intake.experience)) { f = 4; note = 'Five sessions suits people who already train regularly. Used four.'; }
  let k = f === 5 ? 'five' : intake.split || 'full'; if (!SPLITS[k].freq.includes(f)) { note ??= `${SPLITS[k].name} needs ${SPLITS[k].freq.join(' or ')} sessions a week. Used full body.`; k = 'full'; } return { key: k, freq: f, note, days: SPLITS[k].days || PLAN[Math.min(4, Math.max(2, f))] };
}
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
export const normalise = (i = {}) => ({ ...i, goals: i.goals?.length ? i.goals : ['strength'], experience: i.experience || 'beginner', minutes: i.minutes || 30, freq: i.freq || 2, equipment: i.equipment || [], prefs: i.prefs || {}, leaveOut: i.leaveOut || [], priority: i.priority || [], split: i.split || 'full' });

export function makeEntry(ex, intake, obs = []) {
  const d = dose(ex, intake), o = obs.find((x) => x.exercise_id === ex.id && x.tolerated !== 0 && x.load != null), p = intake.prefs[ex.id]?.level;
  const why = [`${FAM_NOTE[ex.family]} and ${GOAL_NOTE[intake.goals[0]]}.`];
  const link = intake.priority.flatMap((t) => supports(t)).find((l) => l.from === ex.id && l.kind !== 'uncertain');
  if (intake.priority.includes(ex.id)) why.push('It is one of your priority lifts.'); else if (link) why.push(`It may support your ${byId[link.to].name.toLowerCase()}: ${link.why.charAt(0).toLowerCase()}${link.why.slice(1)}`);
  if (p === 'develop') why.push('You want to get better at it, so start easy and build.');
  if (p === 'enjoy') why.push('You said you enjoy it.');
  else if (ex.supported && isNew(intake.experience)) why.push('The support helps you focus on control.');
  return { id: ex.id, ...d, target: o ? { load: o.load, unit: ex.unit, from: 'baseline' } : null, why: why.join(' '), ...((l) => ({ alts: l.map((e) => e.id), altWhy: Object.fromEntries(l.map((e) => [e.id, swapWhy(ex, e)])) }))(eligible(ex.family, intake).filter((e) => e.id !== ex.id && (e.area || '') === (ex.area || '')).slice(0, 3)), cost: tradeoff(ex) };
}
// The price of each choice, so a benefit is never shown alone.
export function tradeoff(ex) {
  const p = profile(ex.id), a = []; if (lowBack(ex.id) === 2) a.push('asks a lot of your lower back'); if (p.technique === 3) a.push('takes practice to learn'); if (p.recovery === 3) a.push('needs more recovery'); if (ex.supported && ex.family !== 'accessory' && ex.family !== 'aerobic') a.push('gives you less practice at balancing the weight yourself');
  if (ex.area) a.push('works one small area'); const s = a.slice(0, 2).join(' and '); return s ? s.charAt(0).toUpperCase() + s.slice(1) + '.' : null;
}
// Why an alternative suits, in terms of the movement. Never a claim that one lift equals another.
export function swapWhy(from, to) {
  const a = [`Trains the same pattern: ${FAMILIES[to.family].toLowerCase()}.`], eq = (x) => x.need[0].map((k) => EQUIPMENT[k].toLowerCase()).join(' and ') || 'no equipment';
  if (to.supported && !from.supported) a.push('Gives you more support, so you can focus on control.'); if (!to.supported && from.supported) a.push('Gives you less support, so start lighter.');
  if (eq(to) !== eq(from)) a.push(`Uses ${eq(to)}.`); if (to.level < from.level) a.push('Takes less practice to learn.'); const drop = from.tags.filter((t) => !to.tags.includes(t)); if (drop.length) a.push(`Doesn't need: ${drop.map((t) => DEMANDS[t].toLowerCase()).join(', ')}.`);
  a.push('The weight will be different, so find it again from the start.'); return a.join(' ');
}
export function generate(rawIntake, obs = []) {
  const intake = normalise(rawIntake), fresh = isNew(intake.experience), used = {}, vol = {}, gaps = new Set(), cap = weeklyCap(intake.experience);
  const maxEx = intake.minutes <= 35 ? 4 : intake.minutes <= 45 ? 5 : fresh ? 6 : 7;
  const lay = layout(intake), helps = new Set(intake.priority.flatMap((t) => supports(t).filter((l) => l.kind !== 'uncertain').map((l) => l.from)));
  const score = (e, back = 0) => {
    const p = intake.prefs[e.id]?.level, o = obs.find((x) => x.exercise_id === e.id);
    return (intake.priority.includes(e.id) ? 6 : helps.has(e.id) ? 1.5 : 0) - (lowBack(e.id) === 2 && back >= 2 ? 6 : 0) + ({ enjoy: 4, develop: 3, willing: 2, unsure: -1 }[p] ?? 0.5) + (e.supported && fresh ? 1.5 : 0) + (loaded(e) ? 1 : 0) + (o ? (o.tolerated === 0 ? -6 : 1) : 0) - (used[e.id] || 0) * 2.5 - (fam(e) ? 3 : 0);
  };
  const fam = (e) => !!e.area && e.family !== 'accessory'; // a curl supports a hip hinge. It doesn't replace one while another option suits.
  const days = lay.days.map((slots, i) => {
    const day = { key: 'ABCDE'[i], name: `Day ${'ABCDE'[i]}`, focus: SPLITS[lay.key].focus?.[i] || null, entries: [] };
    for (const slot of slots) {
      const [fam, area] = slot.split(':');
      if (day.entries.length >= maxEx) break;
      if (fam === 'vpush' && fresh && intake.minutes < 45) continue; // optional for newer clients in short sessions
      const pool = eligible(fam, intake).filter((e) => !day.entries.some((x) => x.id === e.id) && (!area || e.area === area));
      if (!pool.length) { if (!area) gaps.add(fam); continue; }
      const ex = pool.map((e, k) => [score(e, day.entries.reduce((a, x) => a + lowBack(x.id), 0)), -k, e]).sort((a, b) => b[0] - a[0] || b[1] - a[1])[0][2];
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
  return { rule: RULE_VERSION, split: lay.key, days, coverage: coverage(days), gaps: [...gaps].map((f) => `${FAMILIES[f]}: nothing suitable with the current equipment and choices.`), assumptions: [...assumptions(rawIntake, obs), ...(lay.note ? [lay.note] : [])], notes: '', review_weeks: 4 };
}
export function prep(day) {
  const f = [...new Set(day.entries.map((e) => byId[e.id]?.family))], out = ['Walk or cycle easily for 3 minutes.'];
  for (const k of f) if (PREP[k] && k !== 'accessory') { const t = PREP[k][0]; if (!out.includes(`Optional: ${t}.`) && out.length < 4) out.push(`Optional: ${t}.`); }
  if (day.entries.some((e) => e.blocks || ramps(byId[e.id] || {}) > 0)) out.push('Before each weighted exercise, do one or more lighter practice sets.');
  return out;
}
export function coverage(days) { const c = {}; for (const d of days) for (const e of d.entries) { const f = byId[e.id]?.family; if (f && f !== 'aerobic') c[f] = (c[f] || 0) + workSets(e); } return c; }

// Every save and every approval runs through this on the server.
export function validate(program, rawIntake, overrides = {}) {
  const intake = normalise(rawIntake), errors = [], warnings = [], ov = (k, m) => (overrides[k]?.trim() ? warnings : errors).push({ key: k, msg: m, overridable: true, overridden: !!overrides[k]?.trim() });
  const hard = (m) => errors.push({ msg: m, overridable: false });
  if (!Array.isArray(program?.days) || !program.days.length || program.days.length > 5) { hard('A program needs one to five days.'); return { errors, warnings }; }
  const int = (v, [a, b]) => Number.isInteger(v) && v >= a && v <= b;
  if (program.days.length === 5 && isNew(intake.experience)) hard('Five sessions a week is for clients who already train regularly.');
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
      if (e.pause) { const mx = isNew(intake.experience) ? 3 : 5; if (e.unit !== 'reps' || !PAUSES[ex.family] || !int(e.pause.secs, [1, mx])) hard(`${n}: a pause must be 1 to ${mx} seconds on a main lift.`); if (ex.id === 'deadlift' && intake.experience !== 'experienced') hard(`${n}: pauses off the floor are for experienced lifters.`); }
      if (e.blocks) {
        const bl = e.blocks, exp = intake.experience === 'experienced', w = bl.filter((b) => b.kind !== 'ramp');
        if (!canScheme(ex, intake)) { hard(`${n}: pyramids and back-off sets are for trained clients on weighted main lifts.`); continue; }
        if (bl.length > 8 || !w.length || w.length > 6 || bl.some((b) => !['ramp', 'work', 'back'].includes(b.kind) || !int(b.reps, [1, 15]) || !int(b.rir, [0, 8]) || (b.load != null && !(Number.isFinite(b.load) && b.load >= 0 && b.load <= 500)))) { hard(`${n}: check the set scheme.`); continue; }
        if (!exp && bl.some((b) => b.reps < 4)) hard(`${n}: sets under 4 reps are for experienced lifters.`);
        if (bl.some((b) => b.kind !== 'ramp' && b.rir < (b.reps <= 3 ? 2 : 1))) hard(`${n}: keep at least 2 reps in reserve on sets of 3 or fewer, and 1 on the rest. This isn't a maximum test.`);
        const top = Math.max(...bl.filter((b) => b.kind === 'work').map((b) => b.load ?? 0)); if (top && bl.some((b) => b.kind !== 'work' && b.load != null && b.load >= top)) hard(`${n}: ramp and back-off sets must be lighter than the top set.`);
        if (!int(e.rest, [120, 300])) hard(`${n}: rest 120 to 300 seconds between these sets.`); continue;
      }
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
  if (program.deload && stress(program.days) > program.deload.before * 0.85) hard('This is marked as a lighter week, but it isn\'t lighter. Swapping to machines doesn\'t lower the work by itself. Take off sets, weight or effort.');
  for (const [f, s] of Object.entries(coverage(program.days))) if (s > weeklyCap(intake.experience)) hard(`${FAMILIES[f]}: ${s} sets a week is over the limit of ${weeklyCap(intake.experience)}.`);
  return { errors, warnings, info: insights(program.days.filter((d) => Array.isArray(d.entries)), intake) };
}

// Compares only the same exercise in the same unit. Returns a suggestion for the coach, never an automatic change.
export function progression(entry, logs, { flagged = false, now = Date.now(), step = 2.5, tired = false, places = null, light = false } = {}) {
  if (entry.blocks) { // top sets and back-off sets progress separately
    const part = (kind) => { const ix = entry.blocks.map((b, i) => (b.kind === kind ? i + 1 : 0)).filter(Boolean); if (!ix.length) return null; const b = entry.blocks[ix[0] - 1]; const p = progression({ ...entry, blocks: null, sets: ix.length, lo: Math.min(...ix.map((i) => entry.blocks[i - 1].reps)), hi: Math.min(...ix.map((i) => entry.blocks[i - 1].reps)), rir: b.rir }, logs.filter((l) => l.exercise_id !== entry.id || ix.includes(l.set_no)), { flagged, now, step, tired, places, light }); return p && { ...p, part: kind }; };
    return part('work');
  }
  const ex = byId[entry.id], all = logs.filter((l) => l.exercise_id === entry.id && l.unit === ex.unit), out = (action, why, target = null) => ({ id: entry.id, action, why, target, rule: RULE_VERSION });
  let rows = all; const here = places?.[entry.id];
  if (flagged || rows.some((l) => l.discomfort)) return out('review', 'Discomfort was reported. Talk to the client before they do this exercise again.');
  if (!rows.length) return out('wait', 'Nothing logged yet.');
  if (light) return out('hold', 'This is a lighter week. Keep it easy and don\'t add anything.');
  if (here?.length) { // a lift done first and the same lift done third are two different records
    const same = all.filter((l) => l.place == null || here.includes(l.place)), old = all.find((l) => l.place != null && !here.includes(l.place));
    if (!same.length) return out('fresh', `This lift is now ${NTH[here[0]]} in the session. It was ${NTH[old.place]}. Earlier numbers don't compare, so start lighter and set a new baseline.`);
    const last = [...same].sort((a, b) => (a.day < b.day ? 1 : -1)).find((l) => l.place != null); rows = last ? same.filter((l) => l.place == null || l.place === last.place) : same;
  }
  if (tired) return out('ease', 'Recovery has been low in the last two check-ins. Take one set off this week, then review.', null);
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
// The separate suggestion for back-off sets, when an entry has them.
export const backProgression = (entry, logs, o) => { if (!entry.blocks?.some((b) => b.kind === 'back')) return null; const p = progression({ ...entry, blocks: entry.blocks.map((b) => ({ ...b, kind: b.kind === 'back' ? 'work' : 'ramp' })) }, logs, o); return p && { ...p, part: 'back' }; };

// What changed between two versions, in words the client can read. Used for the change record on approval.
export function diff(a, b) {
  const out = [], key = (d) => new Map(d.entries.map((e) => [e.id, e])), nm = (i) => byId[i]?.name || i;
  for (const d of b.days) {
    const o = a.days.find((x) => x.key === d.key); if (!o) { out.push({ day: d.key, what: 'day', text: `${d.name} added` }); continue; }
    const A = key(o), B = key(d), add = [...B.keys()].filter((i) => !A.has(i)), rem = [...A.keys()].filter((i) => !B.has(i));
    for (const i of add) { const k = rem.findIndex((r) => byId[r]?.family === byId[i].family); if (k >= 0) out.push({ day: d.key, id: i, what: 'exercise', text: `${nm(rem.splice(k, 1)[0])} changed to ${nm(i)}` }); else out.push({ day: d.key, id: i, what: 'exercise', text: `${nm(i)} added` }); }
    for (const i of rem) out.push({ day: d.key, id: i, what: 'exercise', text: `${nm(i)} removed` });
    for (const [i, e] of B) { const p = A.get(i); if (!p) continue; const t = (what, text) => out.push({ day: d.key, id: i, what, text: `${nm(i)}: ${text}` });
      if ((p.target?.load ?? null) !== (e.target?.load ?? null)) t('load', `${p.target?.load ?? 'no'} to ${e.target?.load ?? 'no'} kg suggested`);
      if (p.sets !== e.sets && !e.blocks) t('sets', `${p.sets} to ${e.sets} sets`); if ((p.lo !== e.lo || p.hi !== e.hi) && !e.blocks) t('reps', `${p.lo}-${p.hi} to ${e.lo}-${e.hi}`); if (p.rir !== e.rir && !e.blocks) t('effort', `${p.rir} to ${e.rir} reps left`); if (p.rest !== e.rest) t('recovery', `rest ${p.rest} to ${e.rest} seconds`);
      const w = place(o, i), v = place(d, i); if (w && v && w !== v) t('order', `now ${NTH[v]} among the main lifts, was ${NTH[w]}`);
      if ((p.pause?.secs || 0) !== (e.pause?.secs || 0)) t('variant', e.pause ? `${e.pause.secs} second pause added` : 'pause removed'); if (JSON.stringify(p.blocks || null) !== JSON.stringify(e.blocks || null)) t('scheme', 'set plan changed'); }
  }
  for (const d of a.days) if (!b.days.some((x) => x.key === d.key)) out.push({ day: d.key, what: 'day', text: `${d.name} removed` });
  return out;
}
// More than one change to the same exercise makes it hard to know what helped.
export const crowded = (items) => [...new Set(items.filter((x) => x.id && items.filter((y) => y.id === x.id && y.day === x.day).length > 1).map((x) => byId[x.id]?.name))];
export const STAGES = { day0: 'Day 0: start', s1: 'After session 1', s2: 'After session 2', w1: 'Week 1: early feedback', w2: 'Week 2: compare sessions', w3: 'Week 3: fatigue and recovery', w4: 'Week 4: progress and next steps' };
export function stagesDue(approvedAt, sessions, done, now = Date.now()) { if (!approvedAt) return []; const days = (now - Date.parse(approvedAt)) / 864e5, due = ['day0']; if (sessions >= 1) due.push('s1'); if (sessions >= 2) due.push('s2'); [7, 14, 21, 28].forEach((n, i) => { if (days >= n) due.push('w' + (i + 1)); }); return due.filter((x) => !done.includes(x)); }

// Where a lift sits among the day's main lifts. Order changes how tired someone is, so it changes what the numbers mean.
export const NTH = [null, 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth'];
const mains = (d) => d.entries.filter((e) => byId[e.id] && !['trunk', 'accessory', 'aerobic'].includes(byId[e.id].family));
export const place = (d, id) => { const n = d ? mains(d).findIndex((e) => e.id === id) : -1; return n < 0 ? null : n + 1; };
export const placesOf = (days) => { const o = {}; for (const d of days) for (const e of mains(d)) { const p = place(d, e.id); (o[e.id] ??= []).includes(p) || o[e.id].push(p); } return o; };
export const orderNotes = (a, b) => b.days.flatMap((d) => { const o = a.days.find((x) => x.key === d.key); return o ? mains(d).filter((e) => { const w = place(o, e.id), v = place(d, e.id); return w && v > w; }).map((e) => `${byId[e.id].name} moves later in ${d.name}.${e.target ? ' Its suggested weight came from doing it earlier, so lower it or clear it.' : ''} It will start a new set of numbers.`) : []; });
// A rough guide to planned work: hard sets, reps and closeness to the limit. It isn't a measure of fatigue.
export function stress(days) {
  const one = (sets, reps, rir) => sets * reps * (10 - (rir ?? 4)) / 10; let n = 0;
  for (const e of days.flatMap((d) => d.entries)) { if (e.unit === 'min') continue; if (e.blocks) for (const b of e.blocks) { if (b.kind !== 'ramp') n += one(1, b.reps, b.rir); } else n += one(e.sets, e.unit === 'sec' ? e.hi / 3 : (e.lo + e.hi) / 2, e.rir) * (e.eased || 1); }
  return Math.round(n * 10) / 10;
}
export const DELOADS = { sets: 'Fewer sets', effort: 'Stop further from the limit', load: 'Lighter weights', short: 'Shorter sessions' };
export function deload(data, how) {
  const d = structuredClone(data), before = stress(data.days); if (!Object.hasOwn(DELOADS, how)) return null;
  for (const day of d.days) {
    if (how === 'short') { const keep = day.entries.filter((e) => !['accessory', 'aerobic'].includes(byId[e.id].family)); day.entries = keep.length > 2 ? keep.slice(0, Math.max(2, Math.ceil(keep.length * 0.7))) : keep.length ? keep : day.entries; }
    for (const e of day.entries) {
      if (e.unit === 'min') continue; const up = (n) => { if (e.blocks) e.blocks = e.blocks.map((b) => ({ ...b, rir: Math.min(8, b.rir + n) })); else if (e.rir != null) e.rir = Math.min(6, e.rir + n); };
      if (how === 'sets') { if (e.blocks) { const w = e.blocks.filter((b) => b.kind !== 'ramp'), k = new Set(w.slice(0, Math.max(1, Math.floor(w.length * 0.6)))); e.blocks = e.blocks.filter((b) => b.kind === 'ramp' || k.has(b)); } else e.sets = Math.max(1, Math.floor(e.sets * 0.67)); }
      if (how === 'effort') up(2);
      if (how === 'load') { const cut = (x) => Math.round(x * 0.9 / 2.5) * 2.5; up(1); if (e.target?.load && byId[e.id].unit === 'kg') { e.target = { ...e.target, load: cut(e.target.load), from: 'coach' }; if (!e.blocks) e.eased = 0.9; } if (e.blocks) e.blocks = e.blocks.map((b) => (b.load ? { ...b, load: cut(b.load) } : b)); }
    }
    day.prep = prep(day); day.minutes = dayMinutes(day);
  }
  d.coverage = coverage(d.days); const after = stress(d.days); d.deload = { how, before, after }; return after <= before * 0.85 ? d : null;
}

// Things worth thinking about. These never block a save: a coach may have a good reason.
const backLoad = (d) => d.entries.reduce((a, e) => a + (byId[e.id] ? lowBack(e.id) : 0), 0);
export const clash = (a, b) => backLoad(a) >= 2 && backLoad(b) >= 2;
export function insights(days, rawIntake) {
  const intake = normalise(rawIntake), out = [], nm = (i) => byId[i].name, used = new Set(days.flatMap((d) => d.entries.map((e) => e.id)));
  const swap = (id) => eligible(byId[id].family, intake).filter((x) => lowBack(x.id) < 2 && x.id !== id && x.unit === byId[id].unit).sort((x, y) => (lowBack(x.id) - lowBack(y.id)) || (y.level - x.level))[0];
  for (const d of days) { const hot = d.entries.filter((e) => lowBack(e.id) === 2); if (hot.length > 1) { const last = hot.at(-1).id, s = swap(last); out.push(`${d.name}: ${hot.map((e) => nm(e.id)).join(' and ')} both ask a lot of the lower back.${s ? ` ${nm(s.id)} would do a similar job in place of ${nm(last)}.` : ''}`); } }
  days.forEach((d, i) => { const n = days[(i + 1) % days.length]; if (days.length > 1 && n !== d && clash(d, n) && (i + 1 < days.length || days.length > 2)) out.push(`${d.name} and ${n.name} both work the lower back hard. The week planner keeps a rest day between them.`); });
  for (const t of intake.priority) { if (!byId[t]) continue; if (!used.has(t)) out.push(`${nm(t)} is a priority but isn't in this program.`); const s = supports(t); if (s.length && !s.some((l) => used.has(l.from))) { const e = s.find((l) => byId[l.from] && !exclusion(byId[l.from], intake)); if (e) out.push(`Nothing here supports ${nm(t)} yet. ${nm(e.from)} is one option.`); } }
  return out;
}
// The order of sessions stays the same. The dates move around rest days.
const addDay = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);
export function week(days, trained, rests, from, count = 10) { // trained: [{ day, key }]
  const run = days.length <= 3 ? 1 : days.length === 4 ? 2 : 3, seen = new Map(trained.map((t) => [t.day, t.key])), off = new Set(rests), last = [...seen.keys()].filter((d) => d <= from).sort().at(-1);
  let i = last ? (days.findIndex((d) => d.key === seen.get(last)) + 1) % days.length : 0, streak = 0, prev = null, out = []; const by = (k) => days.find((d) => d.key === k);
  for (let b = 1; b <= run && seen.has(addDay(from, -b)); b++) streak++; prev = seen.has(addDay(from, -1)) ? by(seen.get(addDay(from, -1))) : null;
  for (let n = 0; n < count; n++) {
    const day = addDay(from, n), next = days[i];
    if (seen.has(day)) { out.push({ day, key: seen.get(day), state: 'done' }); streak++; prev = by(seen.get(day)); continue; }
    if (off.has(day)) { out.push({ day, key: null, state: 'rest', chosen: true }); streak = 0; prev = null; continue; }
    if (streak >= run || (prev && clash(prev, next))) { out.push({ day, key: null, state: 'rest', why: prev && clash(prev, next) ? 'back' : 'run' }); streak = 0; prev = null; continue; }
    out.push({ day, key: next.key, state: 'plan' }); streak++; prev = next; i = (i + 1) % days.length;
  }
  return out;
}
// Progress that isn't only weight. Every line comes from logged sets.
export function milestones(days, logs, { flagged = false, tired = false, now = Date.now() } = {}) {
  const out = [], seen = new Set();
  for (const e of days.flatMap((d) => d.entries)) {
    const x = byId[e.id]; if (seen.has(e.id) || e.unit !== 'reps') continue; seen.add(e.id);
    const by = {}; for (const l of logs) if (l.exercise_id === e.id && l.unit === x.unit) (by[l.day] ??= []).push(l); const ds = Object.keys(by).sort().reverse(); if (!ds.length) continue;
    const [a, b] = [by[ds[0]], by[ds[1]]], clean = (s) => s.every((l) => l.technique !== 'off'), inRange = (s) => s.every((l) => l.reps >= e.lo), top = (s) => Math.max(...s.map((l) => l.load ?? 0));
    const got = []; if (a && b && clean(a) && clean(b)) got.push('Good form two sessions in a row'); if (a && b && top(a) === top(b) && inRange(a) && inRange(b)) got.push('Repeated the same work'); if (a && b && top(a) === top(b) && a.reduce((n, l) => n + l.reps, 0) > b.reduce((n, l) => n + l.reps, 0)) got.push('More good reps at the same weight'); if (x.unit === 'kg' && a && b && top(a) > top(b) && clean(a)) got.push('A little more weight with good form');
    const help = supports(e.id).filter((l) => logs.some((y) => y.exercise_id === l.from && now - Date.parse(y.day) < 14 * 864e5)), checks = [['Form held for two sessions', !!b && clean(a) && clean(b)], ['The same weight done twice', !!b && top(a) === top(b) && inRange(a) && inRange(b)], ['Recovering well, with no discomfort', !flagged && !tired]]; if (supports(e.id).length) checks.push(['Supporting work done in the last two weeks', help.length > 0]);
    out.push({ id: e.id, earned: got, checks, ready: checks.every((c) => c[1]) });
  }
  return out;
}
