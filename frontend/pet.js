/**
 * The pet's face and the fixed lines it can say.
 *
 * Lines are chosen here, on purpose. Phase 1 has no language model.
 * `last_note` from the server picks a line from this list. It is never
 * written into the page as HTML, and an unknown note falls back to a
 * generic line rather than being shown raw.
 */

const MOODS = ["happy", "sad", "sleepy", "hungry", "excited"];

const MOOD_LINES = {
  happy: [
    "Hehe, that tickles!",
    "I'm glad you're here.",
    "This rug is the best spot.",
  ],
  sad: ["Stay a little?", "A pat helps.", "The room feels quiet."],
  sleepy: ["Mmm... five more minutes.", "So cosy.", "Yawn."],
  hungry: ["My tummy is rumbling.", "Is it snack time?", "I could nibble something."],
  excited: ["Again! Again!", "This is the best!", "I could bounce forever!"],
};

const ACTION_LINES = {
  liked: "That's a favourite.",
  disliked: "Oh. Not my favourite.",
  neutral: "Thanks. That's nice.",
  full: "I'm stuffed!",
  play: "Wheee! Again!",
  pet: "Purr... right there.",
  sleep: "Mmm. So warm.",
  wake: "I'm up, I'm up.",
  rested: "That was a good nap.",
  bought: "Ooh, something new.",
};

const ITEM_LINES = {
  strawberry: "Strawberry! My favourite.",
  fish: "Fish? I'll manage a bite.",
  cake: "Cake. Sweet of you.",
  yarn_ball: "Yarn! I could chase this all day.",
  flower: "A flower. I'll keep it.",
  sock: "A sock. How thoughtful. I think.",
};

const MOOD_LABELS = {
  happy: "Happy",
  sad: "Sad",
  sleepy: "Sleepy",
  hungry: "Hungry",
  excited: "Excited",
};

let lineCursor = 0;

export function moodLabel(mood) {
  return MOOD_LABELS[mood] ?? "Happy";
}

export function safeMood(mood) {
  return MOODS.includes(mood) ? mood : "happy";
}

/** Next click line for this mood. The list loops, so it is not random. */
export function lineForMood(mood) {
  const lines = MOOD_LINES[safeMood(mood)];
  const line = lines[lineCursor % lines.length];
  lineCursor += 1;
  return line;
}

/** Fixed line for a rule tag. Known items can override it. Unknown ids do not. */
export function lineForNote(note, itemId) {
  const specific = itemId ? ITEM_LINES[itemId] : undefined;
  if (specific && (note === "liked" || note === "disliked" || note === "neutral")) {
    return specific;
  }
  return ACTION_LINES[note] ?? "Okay!";
}

const TRAIT_NAMES = ["playful", "shy", "curious", "affectionate", "grumpy"];

export function applyTrait(pet, tone) {
  const chosen = TRAIT_NAMES.includes(tone) ? tone : "playful";
  for (const name of TRAIT_NAMES) {
    pet.classList.toggle(`trait-${name}`, name === chosen);
  }
}

export function applyMood(pet, mood) {
  const safe = safeMood(mood);
  for (const name of MOODS) {
    pet.classList.toggle(`mood-${name}`, name === safe);
  }
  return safe;
}

export function playBounce(sprite) {
  sprite.classList.remove("is-bouncing");
  // Reading the layout forces the bounce animation to restart.
  void sprite.offsetWidth;
  sprite.classList.add("is-bouncing");

  function onEnd(event) {
    if (event.target !== sprite || event.animationName !== "bounce-react") {
      return;
    }
    sprite.classList.remove("is-bouncing");
    sprite.removeEventListener("animationend", onEnd);
  }

  sprite.addEventListener("animationend", onEnd);
}
