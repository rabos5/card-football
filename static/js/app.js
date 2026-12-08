// Family Card Table: wiring. Renders purely from the latest server state.
import { bindChat, addChatMessage, resetChat, setChatHistory } from "./chat.js";
import { initDnd, seatingRowDrag } from "./dnd.js";
import { connect, disconnect, loadSession, saveSession, send, setHandlers } from "./net.js";
import { layoutHand, render, renderSeatingList, renderItems, renderSeats, seatOrder } from "./render.js";
import { bindScoreboard, renderScoreboard, showScoreError } from "./scoreboard.js";
import { ui } from "./store.js";
import { $, stepBid } from "./util.js";

// ---------- screens ----------
function show(screen) {
  $("home").classList.toggle("hidden", screen !== "home");
  $("game").classList.toggle("hidden", screen !== "game");
  if (screen === "home") renderHome();
}

function renderHome() {
  const has = Boolean(ui.session);
  $("resume-box").classList.toggle("hidden", !has);
  if (has) $("resume-btn").textContent = `Resume your table (${ui.session.code})`;
}

function banner(text, ms) {
  const node = $("banner");
  node.textContent = text || "";
  node.classList.toggle("hidden", !text);
  if (text && ms) setTimeout(() => $("banner").textContent === text && banner(""), ms);
}

function goHome(message, { forget }) {
  disconnect();
  if (forget) saveSession(null);
  else saveSession({ ...ui.session, away: true });
  ui.state = null;
  ui.lastLogSeq = null;
  ui.selected = ui.selectedSlot = ui.localHand = ui.seatPreview = null;
  resetChat();
  banner("");
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  $("home-message").textContent = message || "";
  show("home");
}

// ---------- server events ----------
function renderAll() {
  render();
  if ($("score-dialog").open) renderScoreboard();
  // The Players dialog is host-only: close it once host has been handed over
  if (!ui.state.you.is_host) $("seating-dialog").close();
  else if ($("seating-dialog").open && !ui.drag) renderSeatingList(moveSeat, startSeatDrag);
}

setHandlers({
  state(state) {
    ui.state = state;
    ui.localHand = null; // the server's order is the truth
    ui.seatPreview = null;
    show("game");
    banner("");
    renderAll();
  },
  chatHistory: setChatHistory,
  chat: addChatMessage,
  error(message) {
    banner(message, 4000);
    render();
    // The banner is hidden behind an open dialog, so repeat it in there
    if ($("score-dialog").open) {
      showScoreError(message);
      renderScoreboard(); // puts a rejected value back
    }
  },
  gone: (message) => goHome(message, { forget: true }),
  status(connected) {
    const node = $("status");
    node.textContent = connected ? "Connected" : "Reconnecting…";
    node.className = `badge badge-sm ${connected ? "badge-success" : "badge-warning"}`;
    banner(connected ? "" : "Reconnecting…");
  },
});

// ---------- seating dialog ----------
function previewSeats(order) {
  ui.seatPreview = order;
  renderSeats();
  renderItems();
}

function moveSeat(id, delta) {
  const order = [...seatOrder()];
  const from = order.indexOf(id);
  const to = from + delta;
  if (to < 0 || to >= order.length) return;
  order.splice(to, 0, order.splice(from, 1)[0]);
  previewSeats(order);
  renderSeatingList(moveSeat, startSeatDrag);
  send({ type: "reorder_players", order });
}

function startSeatDrag(e, row) {
  seatingRowDrag(e, row, {
    onPreview: previewSeats,
    onCommit: (order) => send({ type: "reorder_players", order }),
  });
}

// ---------- home actions ----------
async function enter(path, name, errorId) {
  $(errorId).textContent = "";
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    const body = await response.json();
    if (!response.ok) {
      const error = new Error(body.error || "Something went wrong");
      error.status = response.status;
      throw error;
    }
    localStorage.setItem("cardName", name);
    saveSession(body);
    history.replaceState(null, "", `?code=${body.code}`);
    $("create-dialog").close();
    $("join-dialog").close();
    connect();
  } catch (err) {
    $(errorId).textContent = err.message;
    $("reclaim-btn").classList.toggle("hidden", !(errorId === "join-error" && err.status === 409));
  }
}

function bindHome() {
  const savedName = localStorage.getItem("cardName") || "";
  $("create-name").value = savedName;
  $("join-name").value = savedName;
  $("open-create").onclick = () => $("create-dialog").showModal();
  $("open-join").onclick = () => $("join-dialog").showModal();
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
  $("create-form").onsubmit = (e) => {
    e.preventDefault();
    enter("/api/rooms", $("create-name").value.trim(), "create-error");
  };
  $("join-form").onsubmit = (e) => {
    e.preventDefault();
    const code = $("join-code").value.trim().toUpperCase();
    enter(`/api/rooms/${encodeURIComponent(code)}/join`, $("join-name").value.trim(), "join-error");
  };
  $("reclaim-btn").onclick = () => {
    const code = $("join-code").value.trim().toUpperCase();
    enter(`/api/rooms/${encodeURIComponent(code)}/reclaim`, $("join-name").value.trim(), "join-error");
  };
  $("resume-btn").onclick = () => {
    saveSession({ ...ui.session, away: false });
    $("home-message").textContent = "";
    connect();
  };
  $("forget-btn").onclick = () => {
    saveSession(null);
    renderHome();
  };
}

// ---------- game actions ----------
function sortHand(by) {
  if (ui.sortBy === by) ui.sortDesc = !ui.sortDesc;
  else {
    ui.sortBy = by;
    ui.sortDesc = false;
  }
  send({ type: "sort_hand", by: ui.sortBy, descending: ui.sortDesc, ace_high: ui.aceHigh });
  render();
}

function playSelected(faceUp) {
  if (ui.selected) send({ type: "play", card: ui.selected, face_up: faceUp });
}

function bindGame() {
  $("copy-btn").onclick = () => {
    const link = `${location.origin}/?code=${ui.state.code}`;
    navigator.clipboard.writeText(link).then(() => banner("Link copied", 2000), () => banner(link, 6000));
  };
  $("home-btn").onclick = () => goHome("", { forget: false });
  $("draw-btn").onclick = () => send({ type: "draw" });
  $("play-up-btn").onclick = () => playSelected(true);
  $("play-down-btn").onclick = () => playSelected(false);
  $("pass-btn").onclick = () => ui.selected && send({ type: "pass_card", card: ui.selected, to: $("pass-select").value });
  $("take-btn").onclick = () => send({ type: "take", slot: ui.selectedSlot });
  $("flip-btn").onclick = () => send({ type: "flip", slot: ui.selectedSlot });
  $("collect-btn").onclick = () => send({ type: "collect_trick" });
  $("sort-suit").onclick = () => sortHand("suit");
  $("sort-rank").onclick = () => sortHand("rank");
  $("ace-toggle").onchange = (e) => {
    ui.aceHigh = e.target.checked;
    if (ui.sortBy) send({ type: "sort_hand", by: ui.sortBy, descending: ui.sortDesc, ace_high: ui.aceHigh });
  };
  $("facedown-toggle").onchange = (e) => (ui.faceDown = e.target.checked);
  $("log-btn").onclick = () => $("log-dialog").showModal();
  $("seating-btn").onclick = () => {
    renderSeatingList(moveSeat, startSeatDrag);
    $("seating-dialog").showModal();
  };
  // Dealer's tray
  $("shuffle-btn").onclick = () => send({ type: "shuffle_stack" });
  $("deal-btn").onclick = () => send({ type: "deal", per_player: ui.dealN });
  $("minus-btn").onclick = () => step(-1);
  $("plus-btn").onclick = () => step(1);
  $("tray-collect-btn").onclick = () => {
    const to = $("tray-collect-for").value;
    send(to && to !== ui.state.you.id ? { type: "collect_trick", to } : { type: "collect_trick" });
  };
  $("collect-all-btn").onclick = () => confirm("Collect every card back into one shuffled stack?") && send({ type: "collect_all" });
  // Bid: sent on stepper clicks, and when typing is finished (Enter or blur)
  const setBid = (bid) => {
    $("bid-input").value = bid;
    send({ type: "set_bid", bid });
  };
  $("bid-minus").onclick = () => setBid(stepBid($("bid-input").value, -1));
  $("bid-plus").onclick = () => setBid(stepBid($("bid-input").value, 1));
  $("bid-clear").onclick = () => setBid("");
  $("bid-input").onchange = (e) => setBid(e.target.value.trim());
  $("bid-input").onkeydown = (e) => {
    if (e.key === "Enter") e.target.blur();
  };
  // Select what's there on focus, so typing replaces the current bid
  $("bid-input").onfocus = (e) => e.target.select();
  bindChat();
  bindScoreboard();
  window.addEventListener("resize", layoutHand);
  document.addEventListener("keydown", onKey);
}

function step(delta) {
  const max = Math.max(ui.state.limits.max_per_player, 1);
  ui.dealN = Math.min(Math.max(ui.dealN + delta, 1), max);
  $("deal-n").textContent = String(ui.dealN);
}

// Enter plays the selected card face up; Escape deselects. Enter or Space on a
// focused card that is not the selected one selects it (normal button click).
function onKey(e) {
  if (!ui.state || ui.drag) return;
  const tag = e.target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
  if (document.querySelector("dialog[open]")) return;
  if (e.key === "Escape" && (ui.selected || ui.selectedSlot !== null)) {
    ui.selected = ui.selectedSlot = null;
    render();
  } else if (e.key === "Enter" && ui.selected) {
    const onOtherCard = e.target.dataset?.card && e.target.dataset.card !== ui.selected;
    const onButton = tag === "BUTTON" && !e.target.dataset?.card;
    if (onOtherCard || onButton) return;
    e.preventDefault();
    playSelected(true);
  }
}

// ---------- start ----------
function init() {
  initDnd({ render, layoutHand });
  bindHome();
  bindGame();
  const code = new URLSearchParams(location.search).get("code");
  if (code) $("join-code").value = code.toUpperCase();
  loadSession();
  const sameTable = ui.session && (!code || code.toUpperCase() === ui.session.code);
  if (sameTable && !ui.session.away) {
    show("game");
    connect();
  } else {
    show("home");
    if (code && !sameTable) $("join-dialog").showModal();
  }
}

init();
