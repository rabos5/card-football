// Chat drawer. Messages arrive separately from game state (chat_history on
// connect, then chat per message). Rendered with textContent only.
import { send } from "./net.js";
import { ui } from "./store.js";
import { $, el, formatTime } from "./util.js";

function renderBubble(message) {
  const mine = ui.state && message.player_id === ui.state.you.id;
  const row = el("div", `chat ${mine ? "chat-end" : "chat-start"}`);
  const header = el("div", "chat-header text-xs opacity-70");
  header.append(document.createTextNode(`${mine ? "You" : message.name} `));
  header.append(el("time", "", formatTime(message.ts)));
  row.append(header, el("div", `chat-bubble text-sm break-words max-w-full ${mine ? "chat-bubble-primary" : ""}`, message.text));
  return row;
}

export function renderChat() {
  const list = $("chat-list");
  const stick = list.scrollTop + list.clientHeight >= list.scrollHeight - 30;
  list.replaceChildren(...ui.chat.map(renderBubble));
  if (stick || ui.chatOpen) list.scrollTop = list.scrollHeight;
  const badge = $("chat-badge");
  badge.textContent = ui.unread > 99 ? "99+" : String(ui.unread);
  badge.classList.toggle("hidden", ui.unread === 0 || ui.chatOpen);
}

export function setChatHistory(messages) {
  ui.chat = [...messages];
  renderChat();
}

export function addChatMessage(message) {
  if (ui.chat.some((m) => m.seq === message.seq)) return;
  ui.chat.push(message);
  if (ui.chat.length > 200) ui.chat.shift();
  const mine = ui.state && message.player_id === ui.state.you.id;
  if (!ui.chatOpen && !mine) ui.unread += 1;
  renderChat();
}

export function openChat(open) {
  ui.chatOpen = open;
  $("chat-panel").classList.toggle("hidden", !open);
  if (open) {
    ui.unread = 0;
    $("chat-input").focus();
  }
  renderChat();
}

export function bindChat() {
  $("chat-btn").onclick = () => openChat(!ui.chatOpen);
  $("chat-close").onclick = () => openChat(false);
  $("chat-form").onsubmit = (e) => {
    e.preventDefault();
    const text = $("chat-input").value.trim();
    if (!text) return;
    send({ type: "chat", text });
    $("chat-input").value = "";
  };
}

export function resetChat() {
  ui.chat = [];
  ui.unread = 0;
  openChat(false);
}
