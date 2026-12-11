/**
 * Glue between the room and the API.
 *
 * The browser asks for state, then draws it. It does not decide hunger,
 * happiness, energy, mood, coins, or xp. A mini-game can report how many
 * treats were caught. The server caps that number and decides the payout.
 */

import { bindChat } from "./chat.js";
import { applyMood, applyTrait, lineForMood, lineForNote, moodLabel, playBounce } from "./pet.js";
import {
  addItemRow,
  addNote,
  applyTimeOfDay,
  bindSoon,
  openPanel,
  panelIsOpen,
  renderHud,
  setStatus,
  showSpeech,
} from "./ui.js";

const POLL_MS = 2500;
const TREAT_COUNT = 6;
const PLAY_MS = 18000;

let actionSerial = 0;
let pollSerial = 0;
let latest = null;
let playing = false;
let openKind = null;

async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "That didn't work.";
    throw new Error(detail);
  }
  return data;
}

async function fetchState() {
  const seenAction = actionSerial;
  const serial = ++pollSerial;
  const response = await fetch("/api/state", { cache: "no-store" });
  const body = await readJson(response);
  if (serial !== pollSerial || seenAction !== actionSerial) {
    return null;
  }
  return body;
}

function describeChange(before, after) {
  if (!before) {
    return "";
  }
  const parts = [];
  const coins = after.coins - before.coins;
  const xp = after.xp - before.xp;
  if (coins > 0) {
    parts.push(`+${coins} coins`);
  } else if (coins < 0) {
    parts.push(`${coins} coins`);
  }
  if (xp > 0) {
    parts.push(`+${xp} xp`);
  }
  if (after.level > before.level) {
    parts.push(`Level ${after.level}`);
  }
  return parts.join(" · ");
}

function paint(state) {
  if (!state) {
    return;
  }
  const pet = document.getElementById("pet");
  const mood = applyMood(pet, state.mood);
  applyTrait(pet, state.tone);
  const label = moodLabel(mood);
  renderHud(state, label);
  const name = document.getElementById("pet-name").textContent;
  document
    .getElementById("pet")
    .setAttribute("aria-label", `${name} is ${label}. Click to give them a pat.`);
  latest = state;
}

async function refresh() {
  try {
    const state = await fetchState();
    paint(state);
  } catch {
    setStatus("Can't reach the game server. Is it still running?");
  }
}

async function send(url, payload, speech) {
  const before = latest;
  const serial = ++actionSerial;
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify(payload),
  });
  const state = await readJson(response);
  if (serial !== actionSerial) {
    return null;
  }
  paint(state);
  if (speech) {
    showSpeech(speech);
  } else if (state.last_note) {
    showSpeech(lineForNote(state.last_note, state.last_item_id));
  }
  const sprite = document.querySelector(".pet-sprite");
  if (sprite && url === "/api/action") {
    playBounce(sprite);
  }
  const change = describeChange(before, state);
  setStatus(change);
  return state;
}

function stanceWord(stance) {
  if (stance === "like") {
    return "Loves";
  }
  if (stance === "dislike") {
    return "Dislikes";
  }
  return "It's fine";
}

async function showInventory(kind) {
  openKind = kind || "all";
  const title = kind === "food" ? "Feed" : "Inventory";
  const body = openPanel(title);
  const items = (latest?.inventory ?? []).filter((item) => !kind || item.kind === kind);
  if (items.length === 0) {
    addNote(body, "Nothing in these pockets yet. The shop is just next door.");
    return;
  }
  for (const item of items) {
    const label = item.kind === "food" ? "Feed" : "Give";
    const action = item.kind === "food" ? "feed" : "gift";
    addItemRow(
      body,
      item.name,
      `${stanceWord(item.stance)} · ${item.quantity} held`,
      label,
      () => {
        send("/api/action", { action, item_id: item.id })
          .then(() => {
            if (panelIsOpen()) {
              showInventory(kind);
            }
          })
          .catch((error) => setStatus(error.message));
      },
      latest?.asleep,
    );
  }
}

async function showShop() {
  openKind = "shop";
  const response = await fetch("/api/shop", { cache: "no-store" });
  const items = await readJson(response);
  const body = openPanel("Shop");
  addNote(body, "Coins only. Nothing here costs real money.");
  for (const item of items) {
    const affordable = (latest?.coins ?? 0) >= item.price && !latest?.asleep;
    addItemRow(
      body,
      item.name,
      `${item.price} coins · ${stanceWord(item.stance)}`,
      "Buy",
      () => {
        send("/api/shop", { item_id: item.id })
          .then(() => {
            if (panelIsOpen() && openKind === "shop") {
              showShop();
            }
          })
          .catch((error) => setStatus(error.message));
      },
      !affordable,
    );
  }
}

function clearTreats(field) {
  for (const treat of field.querySelectorAll(".treat")) {
    treat.remove();
  }
}

function startCatchGame() {
  if (playing) {
    return;
  }
  if (latest?.asleep) {
    setStatus("Mochi is asleep.");
    return;
  }
  playing = true;
  const field = document.getElementById("play-field");
  const count = document.getElementById("play-count");
  const done = document.getElementById("play-done");
  clearTreats(field);
  field.hidden = false;
  let caught = 0;
  let finished = false;
  count.textContent = "Caught 0";

  function finish() {
    if (finished) {
      return;
    }
    finished = true;
    playing = false;
    clearTreats(field);
    field.hidden = true;
    send("/api/action", { action: "play", score: caught }).catch((error) => {
      setStatus(error.message);
    });
  }

  done.onclick = finish;
  for (let index = 0; index < TREAT_COUNT; index += 1) {
    window.setTimeout(() => {
      if (!playing) {
        return;
      }
      const button = document.createElement("button");
      button.type = "button";
      button.className = "treat";
      button.setAttribute("aria-label", "Catch treat");
      button.style.left = `${8 + index * 14}%`;
      button.addEventListener("click", () => {
        if (button.disabled) {
          return;
        }
        button.disabled = true;
        caught += 1;
        count.textContent = `Caught ${caught}`;
        button.remove();
      });
      field.append(button);
    }, 400 + index * 900);
  }
  window.setTimeout(finish, PLAY_MS);
}

async function onPet() {
  if (latest?.asleep) {
    setStatus("Mochi is asleep.");
    return;
  }
  const mood = latest?.mood ?? "happy";
  try {
    await send("/api/action", { action: "pet" }, lineForMood(mood));
  } catch (error) {
    setStatus(error.message);
  }
}

async function onSleep() {
  const action = latest?.asleep ? "wake" : "sleep";
  try {
    await send("/api/action", { action });
  } catch (error) {
    setStatus(error.message);
  }
}

applyTimeOfDay();
window.setInterval(() => applyTimeOfDay(), 30_000);
bindSoon();
bindChat();
document.getElementById("open-food").addEventListener("click", () => {
  showInventory("food").catch((error) => setStatus(error.message));
});
document.getElementById("open-play").addEventListener("click", startCatchGame);
document.getElementById("pet-button").addEventListener("click", onPet);
document.getElementById("pet").addEventListener("click", onPet);
document.getElementById("sleep-button").addEventListener("click", onSleep);
for (const button of document.querySelectorAll("[data-panel]")) {
  button.addEventListener("click", () => {
    const panel = button.getAttribute("data-panel");
    if (panel === "shop") {
      showShop().catch((error) => setStatus(error.message));
      return;
    }
    showInventory().catch((error) => setStatus(error.message));
  });
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    refresh();
  }
});
document.addEventListener("pet-refresh", () => {
  refresh();
});
refresh();
window.setInterval(refresh, POLL_MS);
