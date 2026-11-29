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
  });
  document.getElementById("chat-close").addEventListener("click", () => {
    dialog.close();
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
    } catch {
      const reply = "I lost that sentence. Try again in a moment.";
      addBubble(log, "mochi", reply);
      showSpeech(reply);
    } finally {
      button.disabled = false;
    }
  });
}
