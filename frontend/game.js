/**
 * Glue between the room and the API.
 *
 * The browser asks for state, then draws it. It does not decide hunger,
 * happiness, energy, or mood. Day and night use the computer's local clock.
 * Decay uses the server clock, which arrives as server_time and is applied
 * before the JSON is built.
 */

import { applyMood, lineForMood, lineForNote, moodLabel, playBounce } from "./pet.js";
import { applyTimeOfDay, bindActions, bindSoon, renderHud, setStatus, showSpeech } from "./ui.js";

const POLL_MS = 2500;

let actionSerial = 0;
let pollSerial = 0;
let latest = null;

async function fetchState() {
  const seenAction = actionSerial;
  const serial = ++pollSerial;
  const response = await fetch("/api/state", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(String(response.status));
  }
  const body = await response.json();
  if (serial !== pollSerial || seenAction !== actionSerial) {
    return null;
  }
  return body;
}

async function postAction(action) {
  const serial = ++actionSerial;
  const response = await fetch("/api/action", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify({ action }),
  });
  if (!response.ok) {
    throw new Error(String(response.status));
  }
  const body = await response.json();
  if (serial !== actionSerial) {
    return null;
  }
  return body;
}

function paint(state) {
  if (!state) {
    return;
  }
  // state.server_time is the clock the rules used for decay. The window
  // uses this computer's clock instead, via applyTimeOfDay.
  const mood = applyMood(document.getElementById("pet"), state.mood);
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
    setStatus("");
  } catch {
    setStatus("Can't reach the game server. Is it still running?");
  }
}

async function onAction(action) {
  const sprite = document.querySelector(".pet-sprite");
  try {
    const state = await postAction(action);
    if (!state) {
      return;
    }
    paint(state);
    showSpeech(lineForNote(state.last_note));
    playBounce(sprite);
    setStatus("");
  } catch {
    setStatus("That action didn't go through. Try again in a moment.");
  }
}

async function onPetClick() {
  const sprite = document.querySelector(".pet-sprite");
  const mood = latest?.mood ?? "happy";
  playBounce(sprite);
  showSpeech(lineForMood(mood));
  try {
    const state = await postAction("pet");
    if (!state) {
      return;
    }
    paint(state);
    setStatus("");
  } catch {
    setStatus("That pat didn't go through. Try again in a moment.");
  }
}

applyTimeOfDay();
window.setInterval(() => applyTimeOfDay(), 30_000);
bindActions(onAction);
bindSoon();
document.getElementById("pet").addEventListener("click", onPetClick);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    refresh();
  }
});
refresh();
window.setInterval(refresh, POLL_MS);
