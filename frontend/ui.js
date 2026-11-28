/**
 * Paint the HUD, the clock, and the "coming soon" notes.
 *
 * Dynamic text goes through textContent. Meter widths are numbers we clamp
 * before they touch the DOM.
 */

const PHASE_LABEL = {
  day: "Daylight",
  evening: "Evening light",
  night: "Night time",
};

const SOON = {
  inventory: {
    title: "Inventory",
    copy: "Mochi's pockets are empty for now. Items and treats arrive in a later phase.",
  },
  shop: {
    title: "Shop",
    copy: "The shop shutters are up. Spending coins on toys and food is part of phase 2.",
  },
  activities: {
    title: "Activities",
    copy: "Walks and mini-games are still being sketched. The four buttons below are the whole game today.",
  },
  chat: {
    title: "Chat",
    copy: "Chat is quiet on purpose. In phase 3 a free language model may speak the mood, but the rules will still decide it.",
  },
};

let speechTimer = 0;

export function timePhase(date) {
  const hour = date.getHours();
  if (hour >= 20 || hour < 6) {
    return "night";
  }
  if (hour >= 17) {
    return "evening";
  }
  return "day";
}

export function applyTimeOfDay(date = new Date()) {
  const phase = timePhase(date);
  document.body.classList.remove("time-day", "time-evening", "time-night");
  document.body.classList.add(`time-${phase}`);
  document.getElementById("time-label").textContent = PHASE_LABEL[phase];
  const hours = String(date.getHours()).padStart(2, "0");
  const minutes = String(date.getMinutes()).padStart(2, "0");
  document.getElementById("clock").textContent = `${hours}:${minutes}`;
  return phase;
}

function clampPercent(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return 0;
  }
  return Math.max(0, Math.min(100, Math.round(number)));
}

function setMeter(name, value) {
  const shown = clampPercent(value);
  const fill = document.getElementById(`${name}-fill`);
  const number = document.getElementById(`${name}-value`);
  const meter = document.getElementById(`${name}-meter`);
  fill.style.width = `${shown}%`;
  number.textContent = String(shown);
  meter.setAttribute("aria-valuenow", String(shown));
  meter.setAttribute("aria-valuetext", `${shown} out of 100`);
}

export function renderHud(state, label) {
  document.getElementById("pet-name").textContent = state.name;
  document.getElementById("level").textContent = String(state.level);
  document.getElementById("xp-into").textContent = String(state.xp_into_level);
  document.getElementById("xp-per").textContent = String(state.xp_per_level);
  document.getElementById("coins").textContent = String(state.coins);
  document.getElementById("mood").textContent = label;
  setMeter("hunger", state.hunger);
  setMeter("happiness", state.happiness);
  setMeter("energy", state.energy);
}

export function showSpeech(text) {
  const bubble = document.getElementById("speech");
  window.clearTimeout(speechTimer);
  bubble.hidden = false;
  bubble.textContent = text;
  speechTimer = window.setTimeout(() => {
    bubble.hidden = true;
    bubble.textContent = "";
  }, 4500);
}

export function setStatus(text) {
  document.getElementById("status").textContent = text;
}

export function bindActions(onAction) {
  for (const button of document.querySelectorAll("[data-action]")) {
    button.addEventListener("click", () => {
      onAction(button.getAttribute("data-action"));
    });
  }
}

export function bindSoon() {
  const dialog = document.getElementById("soon-dialog");
  for (const button of document.querySelectorAll("[data-soon]")) {
    button.addEventListener("click", () => {
      const key = button.getAttribute("data-soon");
      const note = SOON[key];
      if (!note) {
        return;
      }
      document.getElementById("soon-title").textContent = note.title;
      document.getElementById("soon-copy").textContent = note.copy;
      if (typeof dialog.showModal === "function" && !dialog.open) {
        dialog.showModal();
      }
    });
  }
  document.getElementById("soon-close").addEventListener("click", () => {
    dialog.close();
  });
}
