// Exercise catalogue. `need` is a list of equipment sets: any one complete set makes the exercise available.
// `tags` describe what a movement asks for, so a coach can leave a demand out without naming a condition.
// level: 1 suits most beginners, 2 needs some control first, 3 experienced only.
import { DETAILS } from './details.js';
export const CATALOGUE_VERSION = '2026-12-27.1';
export const FAMILIES = {
  knee: 'Legs: knee bend', hinge: 'Legs: hips and back of leg', hpull: 'Pull: rows', vpull: 'Pull: from above',
  hpush: 'Push: chest level', vpush: 'Push: overhead', trunk: 'Trunk', accessory: 'Arms, shoulders and lower leg', aerobic: 'Easy cardio'
};
export const EQUIPMENT = { machine: 'Weight machines', cable: 'Cable station', dumbbell: 'Dumbbells', bench: 'Bench', barbell: 'Barbell and rack', band: 'Resistance bands', step: 'Step or stairs', cardio: 'Bike or cross trainer', pullbar: 'Pull-up bar', ssb: 'Safety squat bar' };
export const DEMANDS = { overhead: 'Arms overhead', deepknee: 'Deep knee bend', hinge: 'Loaded hip hinge', floor: 'Getting to the floor', wrist: 'Weight on the hands', grip: 'Hard gripping', flexion: 'Curling the trunk', balance: 'Balance on one leg', unsupported: 'Holding the trunk unsupported' };
const X = (id, name, family, need, level, unit, tags, cue, o = {}) => ({ id, name, family, need, level, unit, tags, cue, supported: !!o.s, timed: !!o.t, side: !!o.side, area: o.a || null, muscles: DETAILS[id][0], setup: DETAILS[id][1], error: DETAILS[id][2] });
const M = [['machine']], C = [['cable']], D = [['dumbbell']], DB = [['dumbbell', 'bench']], N = [[]];
export const EXERCISES = [
  X('sit-to-stand', 'Sit to stand', 'knee', N, 1, 'bodyweight', [], 'Stand tall, then lower slowly until you touch the seat.', { s: 1 }),
  X('goblet-box-squat', 'Goblet box squat', 'knee', D, 1, 'kg', ['deepknee'], 'Hold the weight close and sit back to the box with control.'),
  X('leg-press', 'Leg press', 'knee', M, 1, 'kg', ['deepknee'], 'Lower only as far as your hips stay on the pad.', { s: 1 }),
  X('hack-squat', 'Hack squat', 'knee', M, 2, 'kg', ['deepknee'], 'Keep your back on the pad and use a depth you control.', { s: 1 }),
  X('split-squat', 'Split squat, hand supported', 'knee', N, 1, 'bodyweight', ['deepknee', 'balance'], 'Hold something steady and move straight down and up.', { side: 1 }),
  X('step-up', 'Step-up', 'knee', [['step']], 1, 'bodyweight', ['balance'], 'Put your whole foot on the step and stand up slowly.', { side: 1 }),
  X('back-squat', 'Barbell back squat', 'knee', [['barbell']], 3, 'kg', ['deepknee', 'unsupported'], 'Brace first, then sit between your hips.'),
  X('safety-squat', 'Safety bar squat', 'knee', [['barbell', 'ssb']], 3, 'kg', ['deepknee', 'unsupported'], 'Hold the handles lightly, brace, then sit between your hips.'),
  X('bridge', 'Glute bridge', 'hinge', N, 1, 'bodyweight', ['floor'], 'Press through your heels and pause at the top.', { s: 1 }),
  X('hip-thrust', 'Hip thrust', 'hinge', [['bench'], ['machine']], 1, 'kg', [], 'Finish with your ribs down and hips level.', { s: 1 }),
  X('pull-through', 'Cable pull-through', 'hinge', C, 1, 'kg', ['hinge'], 'Send your hips back, then stand tall.'),
  X('db-rdl', 'Dumbbell Romanian deadlift', 'hinge', D, 2, 'kg', ['hinge', 'grip', 'unsupported'], 'Slide the weights down your thighs and stop when your hips stop moving back.'),
  X('leg-curl', 'Hamstring curl machine', 'hinge', M, 1, 'kg', [], 'Curl smoothly and take longer on the way back.', { s: 1, a: 'hamstrings' }),
  X('band-hinge', 'Band hip hinge', 'hinge', [['band']], 1, 'band', ['hinge'], 'Push your hips back towards the wall behind you.'),
  X('deadlift', 'Barbell deadlift', 'hinge', [['barbell']], 3, 'kg', ['hinge', 'grip', 'unsupported'], 'Brace, push the floor away and keep the bar close.'),
  X('back-extension', 'Back extension, hips on pad', 'hinge', M, 1, 'bodyweight', ['hinge', 'unsupported'], 'Bend at your hips and stop when your body is in line.'),
  X('machine-row', 'Chest-supported machine row', 'hpull', M, 1, 'kg', [], 'Keep your chest on the pad and pull your elbows back.', { s: 1 }),
  X('incline-db-row', 'Incline bench dumbbell row', 'hpull', DB, 1, 'kg', ['grip'], 'Let the bench hold you and row without shrugging.', { s: 1 }),
  X('cable-row', 'Seated cable row', 'hpull', C, 1, 'kg', [], 'Sit tall and finish the pull without leaning back.'),
  X('one-arm-row', 'Supported one-arm row', 'hpull', D, 1, 'kg', ['grip'], 'Support yourself with your free hand and pull towards your hip.', { s: 1, side: 1 }),
  X('band-row', 'Band row', 'hpull', [['band']], 1, 'band', [], 'Pull your elbows back and pause for a second.'),
  X('bent-row', 'Barbell bent-over row', 'hpull', [['barbell']], 3, 'kg', ['hinge', 'grip', 'unsupported'], 'Hold your hinge still while the bar moves.'),
  X('pulldown-neutral', 'Lat pulldown, neutral grip', 'vpull', [['cable'], ['machine']], 1, 'kg', ['overhead'], 'Pull your elbows down towards your ribs.', { s: 1 }),
  X('pulldown-wide', 'Lat pulldown, overhand grip', 'vpull', [['cable'], ['machine']], 1, 'kg', ['overhead'], 'Use a comfortable width and avoid swinging.', { s: 1 }),
  X('pulldown-under', 'Lat pulldown, underhand grip', 'vpull', [['cable'], ['machine']], 1, 'kg', ['overhead'], 'Keep your wrists straight and lower the weight slowly.', { s: 1 }),
  X('assisted-pullup', 'Assisted pull-up', 'vpull', M, 2, 'assist', ['overhead', 'grip'], 'Use enough help to keep every rep smooth.', { s: 1 }),
  X('pull-up', 'Pull-up', 'vpull', [['pullbar']], 3, 'bodyweight', ['overhead', 'grip'], 'Start from straight arms and pull your chest towards the bar.'),
  X('band-pulldown', 'Band pulldown', 'vpull', [['band']], 1, 'band', ['overhead'], 'Fix the band up high and pull down to chest level.'),
  X('chest-press', 'Machine chest press', 'hpush', M, 1, 'kg', [], 'Set the handles at mid-chest and press without shrugging.', { s: 1 }),
  X('db-press', 'Dumbbell bench press', 'hpush', DB, 1, 'kg', ['grip'], 'Lower until your upper arms feel comfortable, then press.', { s: 1 }),
  X('floor-press', 'Dumbbell floor press', 'hpush', D, 1, 'kg', ['floor', 'grip'], 'Let your upper arms touch the floor lightly each rep.', { s: 1 }),
  X('wall-pushup', 'Wall push-up', 'hpush', N, 1, 'bodyweight', [], 'Move your body as one piece.', {}),
  X('incline-pushup', 'Incline push-up', 'hpush', [['bench'], ['step']], 1, 'bodyweight', ['wrist'], 'Hands on something solid. Use a lower surface as it gets easier.'),
  X('bench-press', 'Barbell bench press', 'hpush', [['barbell', 'bench']], 3, 'kg', ['grip'], 'Set your shoulders, lower with control and use a spotter or safety arms.', { s: 1 }),
  X('close-grip-bench', 'Close-grip bench press', 'hpush', [['barbell', 'bench']], 3, 'kg', ['grip'], 'Hands about shoulder width. Use a spotter or safety arms.', { s: 1 }),
  X('incline-press', 'Incline dumbbell press', 'hpush', DB, 2, 'kg', ['grip'], 'Use a low incline and lower with control.', { s: 1 }),
  X('machine-shoulder', 'Machine shoulder press', 'vpush', M, 1, 'kg', ['overhead'], 'Press only through the range that feels smooth.', { s: 1 }),
  X('db-shoulder', 'Seated dumbbell shoulder press', 'vpush', DB, 2, 'kg', ['overhead', 'grip'], 'Sit supported and keep your ribs down.', { s: 1 }),
  X('overhead-press', 'Barbell overhead press', 'vpush', [['barbell']], 3, 'kg', ['overhead', 'grip', 'unsupported'], 'Squeeze your legs, keep your ribs down and press close to your face.'),
  X('band-press', 'Half-kneeling band press', 'vpush', [['band']], 1, 'band', ['overhead', 'floor'], 'Press up and slightly forward.', { side: 1 }),
  X('dead-bug', 'Dead bug', 'trunk', N, 1, 'bodyweight', ['floor'], 'Keep your lower back steady while your arms and legs move.', { s: 1 }),
  X('bird-dog', 'Bird dog', 'trunk', N, 1, 'bodyweight', ['floor', 'wrist'], 'Reach long and keep your hips level.'),
  X('side-plank', 'Side plank, knees down', 'trunk', N, 1, 'time', ['floor'], 'Make a straight line from shoulder to knee and keep breathing.', { t: 1, side: 1 }),
  X('incline-plank', 'Incline plank', 'trunk', N, 1, 'time', ['wrist'], 'Hands on something solid, body in one line, keep breathing.', { t: 1 }),
  X('pallof', 'Pallof press', 'trunk', [['cable'], ['band']], 1, 'kg', [], 'Press out and don\'t let the cable turn you.', { side: 1 }),
  X('cable-crunch', 'Cable crunch', 'trunk', C, 2, 'kg', ['flexion', 'floor'], 'Curl your ribs towards your hips.'),
  X('reverse-crunch', 'Reverse crunch', 'trunk', N, 2, 'bodyweight', ['flexion', 'floor'], 'Lift your hips a little and lower slowly.'),
  X('suitcase-carry', 'Suitcase carry', 'trunk', D, 1, 'time', ['grip'], 'Walk tall and don\'t lean towards the weight.', { t: 1, side: 1 }),
  X('cable-curl', 'Cable curl', 'accessory', C, 1, 'kg', [], 'Keep your elbows by your sides.', { a: 'biceps' }),
  X('db-curl', 'Dumbbell curl', 'accessory', D, 1, 'kg', ['grip'], 'Lift without swinging and lower slowly.', { a: 'biceps' }),
  X('pressdown', 'Triceps pressdown', 'accessory', C, 1, 'kg', [], 'Straighten your arms fully and keep your elbows still.', { a: 'triceps' }),
  X('overhead-triceps', 'Overhead triceps extension', 'accessory', [['cable'], ['dumbbell']], 1, 'kg', ['overhead'], 'Keep your elbows still and straighten your arms.', { a: 'triceps' }),
  X('pec-deck', 'Pec deck', 'accessory', M, 1, 'kg', [], 'Bring your arms together smoothly and stop where your shoulders feel comfortable.', { s: 1, a: 'chest' }),
  X('wrist-curl', 'Wrist curl', 'accessory', D, 1, 'kg', ['grip'], 'Rest your forearms on something and move only your wrists.', { s: 1, a: 'forearms' }),
  X('tib-raise', 'Toe raise against a wall', 'accessory', N, 1, 'bodyweight', [], 'Lean on a wall and lift your toes towards your shins.', { s: 1, a: 'lower leg' }),
  X('lateral-raise', 'Lateral raise', 'accessory', D, 1, 'kg', [], 'Raise to about shoulder height with light weights.', { a: 'shoulders' }),
  X('reverse-fly', 'Reverse fly machine', 'accessory', M, 1, 'kg', [], 'Open your arms wide without shrugging.', { s: 1, a: 'shoulders' }),
  X('calf-raise', 'Calf raise', 'accessory', N, 1, 'bodyweight', [], 'Pause at the top and lower all the way.', { a: 'lower leg' }),
  X('band-pull-apart', 'Band pull-apart', 'accessory', [['band']], 1, 'band', [], 'Keep your arms long and shoulders down.', { a: 'shoulders' }),
  X('walk', 'Easy walk', 'aerobic', N, 1, 'time', [], 'Go at a pace where you could hold a conversation.', { t: 1 }),
  X('cycle', 'Easy cycle', 'aerobic', [['cardio']], 1, 'time', [], 'Go at a pace where you could hold a conversation.', { t: 1, s: 1 })
];
export const byId = Object.fromEntries(EXERCISES.map((e) => [e.id, e]));
