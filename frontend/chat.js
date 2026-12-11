/**
 * The chat panel. Replies are text from the server. They are not HTML.
 * The page sends the window's time of day and the player's words, nothing else.
 */

import { showSpeech, timePhase } from "./ui.js";

const LOG_LIMIT = 12;

function addBubble(log, kind, text) {
  const line = document.createElement("p");
  line.className = kind === "you" ? "bubble bubble-you" : "bubble bubble-mochi";
  line.textContent = text;
  log.append(line);
  while (log.children.length > LOG_LIMIT) {
    log.firstChild.remove();
  }
  log.scrollTop = log.scrollHeight;
}

function fillList(parent, lines, emptyText) {
  parent.replaceChildren();
  if (lines.length === 0) {
    const empty = document.createElement("p");
    empty.className = "item-meta";
    empty.textContent = emptyText;
    parent.append(empty);
    return;
  }
  for (const line of lines) {
    const item = document.createElement("p");
    item.className = "item-meta";
    item.textContent = line;
    parent.append(item);
  }
}

async function showMemory() {
  const response = await fetch("/api/memory", { cache: "no-store" });
  const data = await response.json();
  const facts = Array.isArray(data.facts) ? data.facts.map((fact) => fact.text) : [];
  fillList(
    document.getElementById("memory-list"),
    facts.filter((line) => typeof line === "string"),
    "Mochi has not kept a memory yet.",
  );
  const state = await fetch("/api/state", { cache: "no-store" }).then((res) => res.json());
  const traits = state.traits || {};
  const lines = ["playful", "shy", "curious", "affectionate", "grumpy"].map(
    (name) => `${name} ${traits[name] ?? 0}`,
  );
  fillList(document.getElementById("trait-list"), lines, "");
  const note = document.getElementById("trait-note");
  note.textContent = state.trait_note ? `Last change: ${state.trait_note}` : "No trait change yet.";
}

async function forget() {
  const response = await fetch("/api/memory", { method: "DELETE" });
  if (!response.ok) {
    throw new Error("Mochi could not forget just then.");
  }
  await showMemory();
}

async function loadSample() {
  const response = await fetch("/api/demo", { method: "POST" });
  if (!response.ok) {
    throw new Error("The sample day did not load.");
  }
  document.dispatchEvent(new Event("pet-refresh"));
  await showMemory();
}

export function bindChat() {
  const dialog = document.getElementById("chat-dialog");
  const log = document.getElementById("chat-log");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const voice = document.getElementById("chat-voice");
  const opener = document.getElementById("open-chat");

  opener.addEventListener("click", () => {
    if (typeof dialog.showModal === "function" && !dialog.open) {
      dialog.showModal();
    }
    input.focus();
    showMemory().catch(() => {});
  });
  document.getElementById("chat-close").addEventListener("click", () => {
    dialog.close();
  });
  document.getElementById("memory-clear").addEventListener("click", () => {
    forget().catch((error) => addBubble(log, "mochi", error.message));
  });
  document.getElementById("load-demo").addEventListener("click", () => {
    loadSample().catch((error) => addBubble(log, "mochi", error.message));
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message) {
      return;
    }
    input.value = "";
    addBubble(log, "you", message);
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ message, time_of_day: timePhase(new Date()) }),
      });
      const data = await response.json().catch(() => ({}));
      const reply =
        typeof data.reply === "string"
          ? data.reply
          : typeof data.detail === "string"
            ? data.detail
            : "I lost that sentence. Try again in a moment.";
      if (typeof data.provider === "string") {
        voice.textContent = `Voice: ${data.provider}`;
      }
      addBubble(log, "mochi", reply);
      showSpeech(reply);
      await showMemory();
    } catch {
      const reply = "I lost that sentence. Try again in a moment.";
      addBubble(log, "mochi", reply);
      showSpeech(reply);
    } finally {
      button.disabled = false;
    }
  });
}
