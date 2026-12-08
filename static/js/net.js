// Session storage, WebSocket with exponential-backoff reconnect, ping.
import { ui } from "./store.js";

const KEY = "cardTableSession";
let socket = null;
let backoff = 1000;
let pingTimer = null;
let reconnectTimer = null;
let on = {};

export function setHandlers(handlers) {
  on = handlers;
}

export function loadSession() {
  try {
    ui.session = JSON.parse(localStorage.getItem(KEY));
  } catch {
    ui.session = null;
  }
  return ui.session;
}

export function saveSession(value) {
  ui.session = value;
  if (value) localStorage.setItem(KEY, JSON.stringify(value));
  else localStorage.removeItem(KEY);
}

export function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

export function disconnect() {
  clearTimeout(reconnectTimer);
  clearInterval(pingTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
  }
  socket = null;
}

export function connect() {
  disconnect();
  const { code, token } = ui.session;
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/ws/${code}?token=${encodeURIComponent(token)}`);
  socket = ws;
  ws.onopen = () => {
    backoff = 1000;
    on.status(true);
    pingTimer = setInterval(() => send({ type: "ping" }), 25000);
  };
  ws.onmessage = (event) => {
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch {
      return;
    }
    if (msg.type === "state") on.state(msg.state);
    else if (msg.type === "chat_history") on.chatHistory(msg.messages);
    else if (msg.type === "chat") on.chat(msg.message);
    else if (msg.type === "error") on.error(msg.message);
  };
  ws.onclose = (event) => {
    clearInterval(pingTimer);
    if (event.code === 4401) return on.gone("You are no longer at that table (it ended, you were removed, or your seat was taken over).");
    if (event.code === 4403) return on.gone("You were removed from the table.");
    on.status(false);
    reconnectTimer = setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, 15000);
  };
}
