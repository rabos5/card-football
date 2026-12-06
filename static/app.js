// Family Card Table frontend. Renders purely from the latest server "state".
// All player-supplied text goes through textContent, never innerHTML.
"use strict";

const SUIT_SYMBOL = { S: "♠", H: "♥", D: "♦", C: "♣" };
const SUIT_NAME = { S: "Spades", H: "Hearts", D: "Diamonds", C: "Clubs" };
const RANK_NAME = { A: "Ace", J: "Jack", Q: "Queen", K: "King" };
const RANK_ORDER = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];
const SUIT_ORDER = ["S", "H", "D", "C"];
const SESSION_KEY = "cardTableSession";

let session = null; // {code, player_id, token}
let socket = null;
let state = null;
let selectedCard = null;
let selectedSlot = null;
let backoff = 1000;
let pingTimer = null;
let reconnectTimer = null;

const $ = (id) => document.getElementById(id);

function el(tag, classes, text) {
  const node = document.createElement(tag);
  if (classes) node.className = classes;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ---------- cards ----------
function splitCard(id) {
  return { rank: id.slice(0, -1), suit: id.slice(-1) };
}

function cardLabel(id) {
  const { rank, suit } = splitCard(id);
  return `${RANK_NAME[rank] || rank} of ${SUIT_NAME[suit]}`;
}

const CARD_BASE =
  "flex flex-col items-center justify-center rounded-lg border-2 border-base-300 bg-white font-bold shadow transition-transform w-12 h-16 sm:w-14 sm:h-20 text-lg leading-tight";

function cardFace(id, selected) {
  const { rank, suit } = splitCard(id);
  const red = suit === "H" || suit === "D";
  const color = red ? "text-red-600" : "text-slate-900";
  const ring = selected ? " ring-4 ring-primary -translate-y-2" : "";
  const node = el("button", `${CARD_BASE} ${color}${ring}`);
  node.type = "button";
  node.setAttribute("aria-label", cardLabel(id));
  node.setAttribute("aria-pressed", String(Boolean(selected)));
  node.append(el("span", "", rank), el("span", "", SUIT_SYMBOL[suit]));
  return node;
}

function cardBack(selected, label) {
  const ring = selected ? " ring-4 ring-primary -translate-y-2" : "";
  const node = el(
    "button",
    `${CARD_BASE.replace("bg-white", "bg-primary")} text-primary-content${ring}`,
    "🂠",
  );
  node.type = "button";
  node.setAttribute("aria-label", label || "Face-down card");
  node.setAttribute("aria-pressed", String(Boolean(selected)));
  return node;
}

function sortedHand(hand) {
  const mode = $("sort-select").value;
  const copy = [...hand];
  const rankKey = (c) => RANK_ORDER.indexOf(splitCard(c).rank);
  const suitKey = (c) => SUIT_ORDER.indexOf(splitCard(c).suit);
  if (mode === "suit") copy.sort((a, b) => suitKey(a) - suitKey(b) || rankKey(a) - rankKey(b));
  if (mode === "rank") copy.sort((a, b) => rankKey(a) - rankKey(b) || suitKey(a) - suitKey(b));
  return copy;
}

// ---------- rendering ----------
function show(screen) {
  $("home").classList.toggle("hidden", screen !== "home");
  $("table").classList.toggle("hidden", screen !== "table");
}

function playerName(id) {
  const found = state.players.find((p) => p.id === id);
  return found ? found.name : "?";
}

function renderSeats() {
  const list = $("seats");
  list.replaceChildren();
  for (const p of state.players) {
    const chip = el("li", "bg-base-100 rounded-box shadow px-3 py-2 flex flex-wrap items-center gap-2 text-sm");
    chip.append(el("strong", "", p.name), el("span", "badge badge-neutral", `${p.hand_count} 🂠`));
    if (p.is_host) chip.append(el("span", "badge badge-primary", "host"));
    if (!p.connected) chip.append(el("span", "badge badge-warning", "disconnected"));
    if (state.you.is_host && p.id !== state.you.id) {
      const host = el("button", "btn btn-xs", "Make host");
      host.onclick = () => send({ type: "make_host", player_id: p.id });
      const kick = el("button", "btn btn-xs btn-error", "Remove");
      kick.onclick = () => confirm(`Remove ${p.name}?`) && send({ type: "kick", player_id: p.id });
      chip.append(host, kick);
    }
    list.append(chip);
  }
}

function renderTable() {
  const stack = $("stack");
  stack.replaceChildren();
  const back = cardBack(false, `Stack, ${state.stack_count} cards`);
  back.disabled = true;
  stack.append(back, el("span", "text-xs", `Stack: ${state.stack_count}`));

  const played = $("played");
  played.replaceChildren();
  for (const entry of state.table) {
    const selected = entry.slot === selectedSlot;
    const face = entry.card ? cardFace(entry.card, selected) : cardBack(selected);
    if (entry.card && !entry.face_up) face.classList.add("opacity-70");
    face.onclick = () => {
      selectedSlot = selected ? null : entry.slot;
      selectedCard = null;
      render();
    };
    const wrap = el("div", "flex flex-col items-center gap-1");
    wrap.append(face, el("span", "text-xs", playerName(entry.owner)));
    played.append(wrap);
  }
}

function renderHand() {
  const hand = $("hand");
  hand.replaceChildren();
  if (!state.you.hand.includes(selectedCard)) selectedCard = null;
  for (const id of sortedHand(state.you.hand)) {
    const node = cardFace(id, id === selectedCard);
    node.onclick = () => {
      selectedCard = id === selectedCard ? null : id;
      selectedSlot = null;
      render();
    };
    hand.append(node);
  }
  $("hand-count").textContent = String(state.you.hand.length);
}

function renderControls() {
  const entry = state.table.find((e) => e.slot === selectedSlot);
  if (!entry) selectedSlot = null;
  const mine = entry && entry.owner === state.you.id;
  $("draw-btn").disabled = state.stack_count === 0;
  $("play-up-btn").disabled = !selectedCard;
  $("play-down-btn").disabled = !selectedCard;
  $("take-btn").disabled = !entry || (!entry.face_up && !mine);
  $("flip-btn").disabled = !mine;

  const select = $("pass-select");
  const previous = select.value;
  select.replaceChildren();
  for (const p of state.players.filter((q) => q.id !== state.you.id)) {
    const option = el("option", "", p.name);
    option.value = p.id;
    select.append(option);
  }
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
  $("pass-btn").disabled = !selectedCard || select.options.length === 0;

  $("host-panel").classList.toggle("hidden", !state.you.is_host);
  const max = state.limits.max_per_player;
  const input = $("per-player");
  input.max = String(max);
  if (Number(input.value) > max) input.value = String(max);
}

function renderLog() {
  const log = $("log");
  log.replaceChildren();
  for (const line of [...state.log].reverse()) log.append(el("li", "", line.text));
}

function render() {
  if (!state) return;
  $("room-code").textContent = state.code;
  $("my-name").textContent = state.you.name;
  renderSeats();
  renderTable();
  renderHand();
  renderControls();
  renderLog();
}

function banner(text) {
  const node = $("banner");
  node.textContent = text || "";
  node.classList.toggle("hidden", !text);
}

function setStatus(connected) {
  const node = $("status");
  node.textContent = connected ? "Connected" : "Reconnecting…";
  node.className = `badge ${connected ? "badge-success" : "badge-warning"}`;
}

// ---------- networking ----------
function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function saveSession(value) {
  session = value;
  if (value) localStorage.setItem(SESSION_KEY, JSON.stringify(value));
  else localStorage.removeItem(SESSION_KEY);
}

function leaveToHome(message) {
  clearTimeout(reconnectTimer);
  clearInterval(pingTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
  }
  socket = null;
  state = null;
  saveSession(null);
  banner("");
  $("home-error").textContent = message || "";
  show("home");
}

function connect() {
  if (!session) return;
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const url = `${scheme}://${location.host}/ws/${session.code}?token=${encodeURIComponent(session.token)}`;
  socket = new WebSocket(url);
  socket.onopen = () => {
    backoff = 1000;
    banner("");
    setStatus(true);
    clearInterval(pingTimer);
    pingTimer = setInterval(() => send({ type: "ping" }), 25000);
  };
  socket.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "state") {
      state = msg.state;
      show("table");
      render();
    } else if (msg.type === "error") {
      banner(msg.message);
      setTimeout(() => banner(""), 4000);
    }
  };
  socket.onclose = (event) => {
    clearInterval(pingTimer);
    if (event.code === 4401) return leaveToHome("That table was not found. It may have ended.");
    if (event.code === 4403) return leaveToHome("You were removed from the table.");
    if (event.code === 4000) return; // replaced by a newer connection of ours
    setStatus(false);
    banner("Reconnecting…");
    reconnectTimer = setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, 15000);
  };
}

async function enterTable(path, name) {
  $("home-error").textContent = "";
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "Something went wrong");
    saveSession(body);
    history.replaceState(null, "", `?code=${body.code}`);
    connect();
  } catch (err) {
    $("home-error").textContent = err.message;
  }
}

// ---------- events ----------
function bind() {
  const name = () => $("name-input").value.trim();
  $("create-btn").onclick = () => enterTable("/api/rooms", name());
  $("join-btn").onclick = () => {
    const code = $("code-input").value.trim().toUpperCase();
    if (!code) return ($("home-error").textContent = "Enter a table code to join.");
    enterTable(`/api/rooms/${encodeURIComponent(code)}/join`, name());
  };
  $("home-form").onsubmit = (e) => e.preventDefault();
  $("copy-btn").onclick = () => {
    const link = `${location.origin}/?code=${state.code}`;
    navigator.clipboard.writeText(link).then(() => banner("Link copied"), () => banner(link));
    setTimeout(() => banner(""), 2500);
  };
  $("leave-btn").onclick = () => confirm("Leave this table?") && leaveToHome("");
  $("sort-select").onchange = render;
  $("draw-btn").onclick = () => send({ type: "draw" });
  $("play-up-btn").onclick = () => send({ type: "play", card: selectedCard, face_up: true });
  $("play-down-btn").onclick = () => send({ type: "play", card: selectedCard, face_up: false });
  $("take-btn").onclick = () => send({ type: "take", slot: selectedSlot });
  $("flip-btn").onclick = () => send({ type: "flip", slot: selectedSlot });
  $("pass-btn").onclick = () => send({ type: "pass_card", card: selectedCard, to: $("pass-select").value });
  $("deal-btn").onclick = () => send({ type: "deal", per_player: Number($("per-player").value) });
  $("collect-btn").onclick = () => send({ type: "collect" });
  $("shuffle-btn").onclick = () => send({ type: "shuffle_stack" });
  const step = (delta) => {
    const max = state ? state.limits.max_per_player : 52;
    const next = Number($("per-player").value) + delta;
    $("per-player").value = String(Math.min(Math.max(next, 1), max));
  };
  $("minus-btn").onclick = () => step(-1);
  $("plus-btn").onclick = () => step(1);
}

function init() {
  bind();
  const code = new URLSearchParams(location.search).get("code");
  if (code) $("code-input").value = code.toUpperCase();
  try {
    session = JSON.parse(localStorage.getItem(SESSION_KEY));
  } catch {
    session = null;
  }
  if (session && (!code || code.toUpperCase() === session.code)) connect();
  else show("home");
}

init();
