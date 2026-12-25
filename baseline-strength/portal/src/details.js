// Plain-language detail for each movement: [main areas, set-up, common error].
export const DETAILS = {
  'sit-to-stand': ['Thighs, hips', 'A steady chair against a wall. Feet under your knees.', 'Dropping onto the seat.'],
  'goblet-box-squat': ['Thighs, hips', 'Box or bench behind you. Hold one dumbbell at your chest.', 'Relaxing on the box and rocking up.'],
  'leg-press': ['Thighs, hips', 'Set the seat so your hips stay on the pad. Feet about hip width.', 'Going so deep that your hips roll up.'],
  'hack-squat': ['Thighs, hips', 'Shoulders under the pads, feet slightly forward. Check the safety stops.', 'Bouncing out of the bottom.'],
  'split-squat': ['Thighs, hips', 'Long step, one hand on something steady.', 'Pushing off the back foot.'],
  'step-up': ['Thighs, hips', 'A stable step no higher than your knee.', 'Jumping up from the lower foot.'],
  'back-squat': ['Thighs, hips, trunk', 'Rack with safety bars set just below your lowest point.', 'Losing your brace on the way down.'],
  bridge: ['Hips, back of legs', 'Lie on your back, feet flat, knees bent.', 'Arching your lower back at the top.'],
  'hip-thrust': ['Hips, back of legs', 'Upper back on a stable bench, or use the machine. Pad the weight.', 'Pushing the ribs up instead of the hips.'],
  'pull-through': ['Hips, back of legs', 'Low cable and rope. Face away and step forward.', 'Squatting instead of sending the hips back.'],
  'db-rdl': ['Hips, back of legs', 'Dumbbells at your thighs, knees soft.', 'Reaching for the floor after your hips stop moving.'],
  'leg-curl': ['Back of legs', 'Line your knee up with the machine\'s pivot.', 'Letting the weight drop.'],
  'band-hinge': ['Hips, back of legs', 'Band fixed low behind you, or under your feet.', 'Bending the knees more than the hips.'],
  deadlift: ['Hips, back, legs', 'Bar over mid-foot, plates at standard height.', 'Jerking the bar before you are braced.'],
  'machine-row': ['Upper back, arms', 'Set the pad so you can just reach the handles.', 'Lifting your chest off the pad.'],
  'incline-db-row': ['Upper back, arms', 'Bench at a low incline, chest supported.', 'Shrugging towards your ears.'],
  'cable-row': ['Upper back, arms', 'Feet braced, knees soft, sit tall.', 'Swinging your trunk to move the weight.'],
  'one-arm-row': ['Upper back, arms', 'One hand on a bench or a solid chair.', 'Twisting to finish the rep.'],
  'band-row': ['Upper back, arms', 'Band fixed at chest height.', 'Letting the band snap back.'],
  'bent-row': ['Upper back, hips, arms', 'Hinge to a position you can hold for the whole set.', 'Standing up as the set gets hard.'],
  'pulldown-neutral': ['Back, arms', 'Thigh pad snug. Palms facing each other.', 'Leaning back to move more weight.'],
  'pulldown-wide': ['Back, arms', 'Thigh pad snug. Hands a little wider than your shoulders.', 'Pulling behind your neck.'],
  'pulldown-under': ['Back, arms', 'Thigh pad snug. Palms facing you, about shoulder width.', 'Curling with the wrists.'],
  'assisted-pullup': ['Back, arms', 'Choose the help before you step on.', 'Dropping into the bottom.'],
  'band-pulldown': ['Back, arms', 'Band fixed securely above head height.', 'Bending the elbows without moving the shoulders.'],
  'chest-press': ['Chest, shoulders, arms', 'Handles level with mid-chest.', 'Letting your shoulders roll forward.'],
  'db-press': ['Chest, shoulders, arms', 'Flat bench. Bring the dumbbells up from your knees.', 'Dropping into the bottom.'],
  'floor-press': ['Chest, arms', 'Lie on the floor with knees bent.', 'Bouncing your arms off the floor.'],
  'wall-pushup': ['Chest, shoulders, arms', 'Hands on the wall at chest height.', 'Letting the hips sag.'],
  'incline-pushup': ['Chest, shoulders, arms', 'Hands on a surface that can\'t slide.', 'Leading with the head.'],
  'bench-press': ['Chest, shoulders, arms', 'Safety arms set, or a spotter. Eyes under the bar.', 'Bouncing the bar off your chest.'],
  'machine-shoulder': ['Shoulders, arms', 'Seat height so the handles start near your chin.', 'Arching away from the pad.'],
  'db-shoulder': ['Shoulders, arms', 'Seat upright with back support.', 'Flaring the ribs to finish.'],
  'band-press': ['Shoulders, arms', 'One knee down, band under it or fixed low.', 'Leaning away from the band.'],
  'dead-bug': ['Trunk', 'Lie on your back, knees above your hips.', 'Moving too fast to stay steady.'],
  'bird-dog': ['Trunk, hips', 'Hands and knees on a mat.', 'Twisting the hips open.'],
  'side-plank': ['Side of trunk', 'Forearm on a mat, knees bent.', 'Letting the hips drop.'],
  'incline-plank': ['Trunk', 'Hands on a bench or a solid counter.', 'Holding your breath.'],
  pallof: ['Trunk', 'Cable or band at chest height, stand side on.', 'Turning towards the anchor.'],
  'cable-crunch': ['Front of trunk', 'Kneel below a high cable with a rope.', 'Pulling with your arms.'],
  'reverse-crunch': ['Front of trunk', 'Lie on your back, knees bent.', 'Swinging the legs.'],
  'cable-curl': ['Front of arms', 'Low cable, stand tall.', 'Swinging the elbows forward.'],
  'db-curl': ['Front of arms', 'Stand or sit tall.', 'Leaning back to finish.'],
  pressdown: ['Back of arms', 'High cable, elbows by your sides.', 'Leaning your body over the bar.'],
  'lateral-raise': ['Shoulders', 'Light dumbbells, soft elbows.', 'Shrugging to lift.'],
  'reverse-fly': ['Back of shoulders', 'Chest on the pad, handles level with your shoulders.', 'Using momentum.'],
  'calf-raise': ['Lower legs', 'Balls of your feet on the floor or a step, hand on support.', 'Short, bouncy reps.'],
  'band-pull-apart': ['Back of shoulders', 'Hold the band at chest height.', 'Shrugging as you pull.'],
  walk: ['Heart and lungs', 'Any safe, flat route.', 'Starting too fast.'],
  cycle: ['Heart and lungs', 'Seat height so your knee stays slightly bent.', 'Starting too fast.']
};
// Optional preparation for each movement family. Never compulsory, never to fatigue.
export const PREP = {
  knee: ['Rock your knees forward over your toes, 8 each side', 'Bodyweight squats or supported lunges, 8 easy reps'],
  hinge: ['Hip hinges with no weight, 8 reps', 'Light back extensions or hamstring curls, 8 to 10 easy reps'],
  hpush: ['Light rows, reverse flies or pulldowns, 10 easy reps', 'Light pressdowns, 10 easy reps'],
  vpush: ['Light rows or band pull-aparts, 10 easy reps', 'Arm circles through a comfortable range, 8 each way'],
  hpull: ['Arm swings and light band rows, 10 easy reps'], vpull: ['Light pulldowns or band pulldowns, 10 easy reps'], accessory: ['One very light set of the same exercise']
};
// What a coach looks at. These describe the movement. They don't identify weak muscles or injuries.
export const CHECKS = {
  knee: ['Is the stance comfortable and repeatable?', 'Is the depth one they can control?', 'Is the way down as controlled as the way up?'],
  hinge: ['Do the hips move back before the knees bend more?', 'Does the weight stay close?', 'Is the trunk position the same on the last rep?'],
  hpull: ['Does the trunk stay still?', 'Is the elbow path the same each rep?', 'Is there any swing to start the weight?'],
  vpull: ['Is the grip comfortable?', 'Do the elbows lead the pull?', 'Is the return controlled?'],
  hpush: ['Is the set-up the same before each set?', 'Is the bar or handle path consistent?', 'Is the bottom position controlled?'],
  vpush: ['Is the range comfortable?', 'Do the ribs stay down?', 'Is the path close to the head?'],
  trunk: ['Can they keep breathing?', 'Does the position hold to the last rep?'], accessory: ['Is the weight light enough to avoid swinging?'], aerobic: ['Could they hold a conversation?']
};
export const PAUSES = { knee: 'at the bottom', hpush: 'with the weight just above or lightly on the chest', hpull: 'with the elbows back', vpull: 'with the elbows down', hinge: 'just off the floor' };
export const STOP = 'Stop if you feel sharp or spreading pain, dizziness, chest pain or unusual breathlessness.';
