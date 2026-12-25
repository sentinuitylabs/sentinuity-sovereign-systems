// Baseline Transfer Framework. Relationships are described in words. There are no transfer percentages, because nobody can honestly give one.
import { EXERCISES, FAMILIES, EQUIPMENT, byId } from './catalogue.js';
export const KINDS = {
  direct: { name: 'Close practice', text: 'A similar movement, so some of the skill is shared.' },
  muscle: { name: 'Supporting muscle', text: 'Builds muscles the lift uses.' },
  stability: { name: 'Shared control', text: 'Practises a position or brace the lift needs.' },
  uncertain: { name: 'Uncertain', text: 'Worth doing for its own reasons. Any carryover is unclear.' }
};
export const EVIDENCE = { research: 'Research', anatomy: 'Muscles in common', coach: 'Coaching judgement' };
export const SOURCES = {
  specific: ['Haugen and others, 2023: strength gains were larger in the type of lift people trained', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC10426227/'],
  triceps: ['Maeo and others, 2022: triceps grew more with the arm overhead, in 21 adults', 'https://pubmed.ncbi.nlm.nih.gov/35819335/']
};
// [supporting exercise, lift it may support, kind, reason, evidence, source]
const L = [
  ['db-shoulder', 'overhead-press', 'direct', 'The same overhead push, with a seat to steady you.', 'research', 'specific'],
  ['machine-shoulder', 'overhead-press', 'direct', 'The same overhead push on a fixed path.', 'research', 'specific'],
  ['overhead-triceps', 'overhead-press', 'muscle', 'Trains the triceps with your arms overhead, where they finish the press.', 'research', 'triceps'],
  ['close-grip-bench', 'overhead-press', 'muscle', 'Loads the triceps and front of the shoulders heavily.', 'anatomy'],
  ['lateral-raise', 'overhead-press', 'muscle', 'Adds shoulder work with little fatigue elsewhere.', 'anatomy'],
  ['reverse-fly', 'overhead-press', 'uncertain', 'Trains the back of the shoulders, which pressing leaves out.', 'coach'],
  ['incline-plank', 'overhead-press', 'stability', 'Practises keeping your ribs and hips in line.', 'coach'],
  ['close-grip-bench', 'bench-press', 'direct', 'Nearly the same lift, with more work for the triceps.', 'research', 'specific'],
  ['db-press', 'bench-press', 'direct', 'The same push, with each arm working by itself.', 'research', 'specific'],
  ['chest-press', 'bench-press', 'muscle', 'Trains the same muscles on a steady path.', 'anatomy'],
  ['pressdown', 'bench-press', 'muscle', 'Trains the triceps, which finish the press.', 'anatomy'],
  ['pec-deck', 'bench-press', 'muscle', 'Trains the chest without tiring the triceps.', 'anatomy'],
  ['machine-row', 'bench-press', 'uncertain', 'Balances the week with upper-back work.', 'coach'],
  ['db-press', 'incline-press', 'direct', 'The same dumbbell control on a flat bench.', 'research', 'specific'],
  ['db-shoulder', 'incline-press', 'muscle', 'Trains the front of the shoulders, which work harder on an incline.', 'anatomy'],
  ['pressdown', 'incline-press', 'muscle', 'Trains the triceps, which finish the press.', 'anatomy'],
  ['pec-deck', 'incline-press', 'muscle', 'Trains the chest without tiring the triceps.', 'anatomy'],
  ['reverse-fly', 'incline-press', 'uncertain', 'Trains the back of the shoulders, which pressing leaves out.', 'coach'],
  ['goblet-box-squat', 'back-squat', 'direct', 'The same knee and hip bend at a lighter load.', 'coach'],
  ['safety-squat', 'back-squat', 'direct', 'Nearly the same lift, with handles in front.', 'research', 'specific'],
  ['hack-squat', 'back-squat', 'muscle', 'Trains the thighs hard with your back supported.', 'anatomy'],
  ['leg-press', 'back-squat', 'muscle', 'Trains the thighs and hips without holding a bar.', 'anatomy'],
  ['back-extension', 'back-squat', 'stability', 'Trains the back and hips that hold your trunk up.', 'coach'],
  ['dead-bug', 'back-squat', 'stability', 'Practises keeping your trunk steady while your legs move.', 'coach'],
  ['back-squat', 'safety-squat', 'direct', 'Nearly the same lift with a straight bar.', 'research', 'specific'],
  ['hack-squat', 'safety-squat', 'muscle', 'Trains the thighs hard with your back supported.', 'anatomy'],
  ['machine-row', 'safety-squat', 'stability', 'Trains the upper back that holds you upright.', 'coach'],
  ['back-extension', 'safety-squat', 'stability', 'Trains the back and hips that hold your trunk up.', 'coach'],
  ['split-squat', 'safety-squat', 'muscle', 'Trains the thighs and hips one leg at a time.', 'anatomy'],
  ['db-rdl', 'deadlift', 'direct', 'The same hip hinge without the floor start.', 'coach'],
  ['leg-curl', 'deadlift', 'muscle', 'Trains the hamstrings by bending the knee.', 'anatomy'],
  ['hip-thrust', 'deadlift', 'muscle', 'Trains the hips with little load on the back.', 'anatomy'],
  ['machine-row', 'deadlift', 'muscle', 'Trains the upper back that keeps the bar close.', 'anatomy'],
  ['suitcase-carry', 'deadlift', 'stability', 'Practises grip and a steady trunk under load.', 'coach'],
  ['leg-press', 'deadlift', 'uncertain', 'Trains the thighs, which help off the floor.', 'coach'],
  ['machine-row', 'bent-row', 'muscle', 'Trains the same pull without holding a hinge.', 'anatomy'],
  ['one-arm-row', 'bent-row', 'direct', 'The same pull with a hand for support.', 'coach'],
  ['db-rdl', 'bent-row', 'stability', 'Practises the hinge you hold while rowing.', 'coach'],
  ['db-curl', 'bent-row', 'muscle', 'Trains the front of the arms, which help you pull.', 'anatomy'],
  ['reverse-fly', 'bent-row', 'muscle', 'Trains the back of the shoulders.', 'anatomy'],
  ['assisted-pullup', 'pull-up', 'direct', 'The same movement with some help.', 'coach'],
  ['pulldown-neutral', 'pull-up', 'muscle', 'Trains the same muscles with a weight you choose.', 'anatomy'],
  ['db-curl', 'pull-up', 'muscle', 'Trains the front of the arms, which help you pull.', 'anatomy'],
  ['suitcase-carry', 'pull-up', 'uncertain', 'Trains your grip in a different way.', 'coach'],
  ['pull-up', 'pulldown-wide', 'direct', 'The same pull, moving your body instead of the bar.', 'coach'],
  ['cable-row', 'pulldown-wide', 'muscle', 'Trains the back from another angle.', 'anatomy'],
  ['cable-curl', 'pulldown-wide', 'muscle', 'Trains the front of the arms, which help you pull.', 'anatomy'],
  ['reverse-fly', 'pulldown-wide', 'uncertain', 'Trains the back of the shoulders.', 'coach'],
  ['leg-press', 'hack-squat', 'direct', 'A similar supported leg push.', 'coach'],
  ['split-squat', 'hack-squat', 'muscle', 'Trains the thighs one leg at a time.', 'anatomy'],
  ['leg-curl', 'hack-squat', 'uncertain', 'Trains the back of the legs, which the hack squat leaves out.', 'coach'],
  ['calf-raise', 'hack-squat', 'uncertain', 'Trains the lower legs, which it leaves out.', 'coach'],
  ['hack-squat', 'leg-press', 'direct', 'A similar supported leg push.', 'coach'],
  ['sit-to-stand', 'leg-press', 'direct', 'The same push through your feet, using your own weight.', 'coach'],
  ['leg-curl', 'leg-press', 'uncertain', 'Trains the back of the legs, which the leg press works less.', 'coach'],
  ['hip-thrust', 'leg-press', 'muscle', 'Trains the hips.', 'anatomy']
];
export const LINKS = L.map(([from, to, kind, why, evidence, source]) => ({ from, to, kind, why, evidence, source: source || null }));
export const HUBS = [...new Set(LINKS.map((l) => l.to))];
export const supports = (id) => LINKS.filter((l) => l.to === id), supportedBy = (id) => LINKS.filter((l) => l.from === id);
// What an exercise asks for. Low, medium or high, as a starting guide for a coach.
const BACK = { deadlift: 2, 'bent-row': 2, 'back-squat': 2, 'safety-squat': 2, 'db-rdl': 2, 'pull-through': 1, 'band-hinge': 1, 'goblet-box-squat': 1, 'overhead-press': 1, 'back-extension': 1, 'cable-row': 1, 'suitcase-carry': 1 };
const COST = { deadlift: 3, 'back-squat': 3, 'safety-squat': 3, 'bent-row': 3, 'hack-squat': 3, 'leg-press': 2, 'bench-press': 2, 'close-grip-bench': 2, 'incline-press': 2, 'overhead-press': 2, 'db-rdl': 2, 'split-squat': 2, 'pull-up': 2, 'hip-thrust': 2, 'db-press': 2, 'chest-press': 2 };
export const WORD = ['None', 'Low', 'Medium', 'High'];
export const lowBack = (id) => BACK[id] || 0;
export function profile(id) {
  const e = byId[id], [first, ...rest] = e.muscles.split(', ');
  return { primary: first, secondary: rest.join(', ') || null, pattern: FAMILIES[e.family], technique: e.level, brace: e.tags.includes('unsupported') ? 3 : e.supported ? 1 : e.family === 'aerobic' ? 0 : 2, back: BACK[id] ? BACK[id] + 1 : e.family === 'aerobic' ? 0 : 1, recovery: COST[id] || 1, equipment: e.need.map((s) => s.map((k) => EQUIPMENT[k]).join(' and ') || 'None').join(', or '), harder: EXERCISES.filter((x) => x.family === e.family && x.level === e.level + 1).slice(0, 3).map((x) => x.id), easier: EXERCISES.filter((x) => x.family === e.family && x.level === e.level - 1).slice(0, 3).map((x) => x.id) };
}
