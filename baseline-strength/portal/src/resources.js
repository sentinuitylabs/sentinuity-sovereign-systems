// Movement Preparation Library. One resource can serve several exercises. A video goes live only with a file, a reviewer and a review date.
import { byId } from './catalogue.js';
export const RESOURCES = [
  { id: 'warm-general', title: 'A simple general warm-up', about: 'Easy movement to feel warmer and looser.', family: ['knee', 'hinge', 'hpush', 'vpush', 'hpull', 'vpull'] },
  { id: 'shoulder-prep', title: 'Shoulder movement preparation', about: 'Comfortable arm movement before pressing and pulling.', family: ['hpush', 'vpush', 'vpull'], ids: ['pec-deck', 'lateral-raise', 'overhead-triceps'] },
  { id: 'squat-stance', title: 'Finding your squat stance and depth', about: 'Foot width, toe angle and a depth you can control.', family: ['knee'] },
  { id: 'hinge-basics', title: 'Learning to hinge', about: 'Moving from the hips with a steady trunk.', family: ['hinge'], ids: ['bent-row'] },
  { id: 'grip-options', title: 'Grip options', about: 'Different ways to hold a bar, handle or dumbbell.', family: ['hpull', 'vpull'], ids: ['deadlift', 'bench-press', 'wrist-curl', 'suitcase-carry'] },
  { id: 'machine-setup', title: 'Setting up a machine', about: 'Seat, pads and a comfortable range.', ids: ['leg-press', 'hack-squat', 'chest-press', 'machine-row', 'machine-shoulder', 'pec-deck', 'leg-curl', 'reverse-fly'] },
  { id: 'rolling', title: 'Foam rolling, if you like it', about: 'Optional. It can loosen you up for a short time.', family: ['knee', 'hinge'] },
  { id: 'brace', title: 'Bracing and breathing', about: 'Holding your trunk steady under load.', ids: ['back-squat', 'safety-squat', 'deadlift', 'overhead-press', 'bent-row', 'dead-bug'] }
].map((r) => ({ family: [], ids: [], status: 'soon', url: null, reviewed_by: null, reviewed_on: null, ...r }));
export const live = (r) => r.status === 'ready' && !!r.url && !!r.reviewed_by && !!r.reviewed_on;
export const forExercise = (id) => RESOURCES.filter((r) => r.ids.includes(id) || r.family.includes(byId[id].family)).map((r) => r.id);
// Movement check-in. These are things a person noticed. They are not a diagnosis and never trigger a stretch or exercise by themselves.
export const REGIONS = { neck: 'Neck', shoulder: 'Shoulder', elbow: 'Elbow', wrist: 'Wrist or hand', chest: 'Chest', upperback: 'Upper back', abdomen: 'Stomach', lowerback: 'Lower back', hip: 'Hip', knee: 'Knee', ankle: 'Ankle or foot' };
export const SIDES = { left: 'Left', right: 'Right', both: 'Both, or the middle' };
export const NOTICES = { stable: 'Felt steady', confident: 'Felt more confident', uneven: 'One side felt different', range: 'Couldn\'t move as far', stiff: 'Felt stiff', weak: 'Unusual weakness', tingling: 'Numbness or tingling', pain: 'Pain or discomfort' };
export const PAUSE_ON = ['weak', 'tingling', 'pain'];
