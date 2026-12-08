// Renders the whole UI from ui.state. Nothing here keeps game state.
import { cardBack, cardFace } from "./cards.js";
import { makeDraggable } from "./dnd.js";
import { send } from "./net.js";
import { ui } from "./store.js";
import { $, colorFor, el, formatTime, hashNumber, reducedMotion } from "./util.js";

const CENTER = { x: 50, y: 47 };

// ---------- helpers ----------
export function seatOrder() {
  const actual = ui.state.players.map((p) => p.id);
  const preview = ui.seatPreview;
  const usable = preview && preview.length === actual.length && preview.every((id) => actual.includes(id));
  return usable ? preview : actual;
}

function playerById(id) {
  return ui.state.players.find((p) => p.id === id);
}

function handOrder() {
  const hand = ui.state.you.hand;
  const local = ui.localHand;
  if (local && local.length === hand.length && local.every((c) => hand.includes(c))) return local;
  return hand;
}

// Seat positions: the viewer is at the bottom and play runs clockwise on
// screen (bottom, left, top, right). Angle = 90deg + i * 360 / n, y down.
export function seatPositions() {
  const order = seatOrder();
  const n = order.length;
  const mine = Math.max(order.indexOf(ui.state.you.id), 0);
  const positions = {};
  order.forEach((id, index) => {
    const rel = (index - mine + n) % n;
    const angle = ((90 + (rel * 360) / n) * Math.PI) / 180;
    positions[id] = { x: 50 + 43 * Math.cos(angle), y: 50 + 41 * Math.sin(angle) };
  });
  return positions;
}

function place(node, x, y, extra = "") {
  node.style.left = `${x}%`;
  node.style.top = `${y}%`;
  node.style.transform = `translate(-50%, -50%) ${extra}`;
}

// ---------- seats ----------
function seatNode(p, pos) {
  const isNext = ui.state.next_player_id === p.id;
  const canHighlight = ui.state.you.is_host;
  const wrap = el("div", "absolute z-20 pointer-events-auto");
  wrap.dataset.pid = p.id;
  wrap.dataset.drop = "seat";
  place(wrap, pos.x, pos.y);

  const plate = el(canHighlight ? "button" : "div", `flex flex-col items-center gap-0.5 rounded-xl bg-base-100/95 px-1.5 py-1 text-xs shadow-md w-[76px] sm:w-[104px]${isNext ? " seat-next" : ""}`);
  if (canHighlight) {
    plate.type = "button";
    plate.setAttribute("aria-label", `Highlight ${p.name} to deal first`);
    plate.onclick = () => send({ type: "set_next_player", player_id: p.id });
  }
  const top = el("div", "flex items-center gap-1 max-w-full");
  const avatar = el("span", "inline-flex h-5 w-5 sm:h-6 sm:w-6 shrink-0 items-center justify-center rounded-full text-white font-bold", p.name.slice(0, 1).toUpperCase());
  avatar.style.background = colorFor(p.id);
  const name = el("span", "truncate font-semibold", p.name);
  const dot = el("span", `h-2 w-2 shrink-0 rounded-full ${p.connected ? "bg-green-500" : "bg-yellow-400"}`);
  dot.title = p.connected ? "connected" : "disconnected";
  dot.setAttribute("role", "img");
  dot.setAttribute("aria-label", p.connected ? "connected" : "disconnected");
  top.append(avatar);
  if (p.is_host) top.append(el("span", "", "👑"));
  top.append(name, dot);

  const fan = el("div", "flex items-center h-5");
  const shown = Math.min(p.hand_count, 7);
  for (let i = 0; i < shown; i++) {
    const c = el("span", "card-back inline-block h-5 w-3.5 rounded-sm border");
    if (i > 0) c.style.marginLeft = "-8px";
    fan.append(c);
  }
  fan.append(el("span", "badge badge-neutral badge-xs ml-1", `×${p.hand_count}`));
  fan.setAttribute("aria-label", `${p.hand_count} cards in hand`);

  plate.append(top, fan);
  if (p.bid) plate.append(el("span", "badge badge-warning badge-sm max-w-full whitespace-nowrap font-bold", `Bid: ${p.bid}`));
  wrap.append(plate);

  if (p.won_tricks > 0) {
    const pile = el("div", "absolute -right-5 -top-3 flex flex-col items-center");
    pile.append(el("span", "card-back inline-block h-6 w-4 rounded-sm border shadow"), el("span", "badge badge-accent badge-xs", `×${p.won_tricks}`));
    pile.title = `${p.won_tricks} tricks won (${p.won_cards} cards)`;
    pile.setAttribute("aria-label", `${p.won_tricks} tricks won`);
    wrap.append(pile);
  }
  return wrap;
}

export function renderSeats() {
  const seats = $("seats");
  seats.replaceChildren();
  const positions = seatPositions();
  const byId = new Map(ui.state.players.map((p) => [p.id, p]));
  for (const id of seatOrder()) seats.append(seatNode(byId.get(id), positions[id]));
}

// ---------- the draw stack (beside the table, not on it) ----------
export function renderStack() {
  const side = $("stack-side");
  side.replaceChildren();
  const count = ui.state.stack_count;
  if (count > 0) {
    const stack = cardBack({ label: `Stack, ${count} cards. Activate to draw.` });
    stack.style.boxShadow = "2px 2px 0 #fff8, 4px 4px 0 #fff6";
    stack.onclick = () => !ui.justDragged && send({ type: "draw" });
    makeDraggable(stack, { kind: "stack" });
    side.append(stack);
  } else {
    side.append(el("div", "hand-placeholder h-[62px] w-11 sm:h-20 sm:w-14"));
  }
  side.append(el("span", "text-xs font-semibold", `Stack: ${count}`));
}

// ---------- centre of the table ----------
export function renderItems() {
  const items = $("items");
  items.replaceChildren();
  const positions = seatPositions();

  // Played cards, toward their owner's side, rotated a little (stable per slot)
  ui.state.table.forEach((entry, index) => {
    const owner = positions[entry.owner] || CENTER;
    const x = CENTER.x + 0.36 * (owner.x - CENTER.x) + ((hashNumber(entry.slot * 7) % 9) - 4) * 0.5;
    const y = CENTER.y + 0.36 * (owner.y - CENTER.y) + ((hashNumber(entry.slot * 13) % 9) - 4) * 0.5;
    const angle = (hashNumber(entry.slot) % 25) - 12;
    const selected = entry.slot === ui.selectedSlot;
    const ownerName = playerById(entry.owner)?.name || "?";
    const face = entry.card
      ? cardFace(entry.card, { selected })
      : cardBack({ selected, label: `Face-down card played by ${ownerName}` });
    if (entry.card && !entry.face_up) face.classList.add("opacity-60");
    face.onclick = () => {
      if (ui.justDragged) return;
      ui.selectedSlot = selected ? null : entry.slot;
      ui.selected = null;
      render();
    };
    const wrap = el("div", "absolute");
    wrap.style.zIndex = String(15 + index);
    place(wrap, x, y, `rotate(${angle}deg)`);
    wrap.append(face);
    if (entry.card) makeDraggable(face, { kind: "table", slot: entry.slot });
    items.append(wrap);
  });

  // The trick handle: drag it onto a seat to collect the whole trick
  if (ui.state.table.length > 0) {
    const handle = el("button", "btn btn-xs btn-neutral absolute z-30 touch-none cursor-grab");
    handle.type = "button";
    handle.textContent = `⠿ Trick (${ui.state.table.length})`;
    handle.setAttribute("aria-label", `Trick, ${ui.state.table.length} cards. Drag onto a player to give them the trick.`);
    place(handle, 50, CENTER.y);
    makeDraggable(handle, { kind: "trick" });
    items.append(handle);
  }
}

// ---------- hand ----------
export function layoutHand() {
  const hand = $("hand");
  const flow = [...hand.children].filter((c) => !c.dataset.dragging);
  const n = flow.length;
  if (n === 0) return;
  const cardWidth = flow[0].offsetWidth;
  const width = hand.clientWidth;
  const gap = 6;
  const overlap = n > 1 && n * cardWidth + (n - 1) * gap > width;
  const margin = overlap ? (width - cardWidth) / (n - 1) - cardWidth : gap;
  flow.forEach((child, i) => (child.style.marginLeft = i === 0 ? "0" : `${margin}px`));
}

function moveInHand(card, delta) {
  const order = [...handOrder()];
  const from = order.indexOf(card);
  const to = from + delta;
  if (from < 0 || to < 0 || to >= order.length) return;
  order.splice(to, 0, order.splice(from, 1)[0]);
  ui.localHand = order;
  send({ type: "reorder_hand", order });
  render();
  $("hand").querySelector(`[data-card="${card}"]`)?.focus();
}

export function renderHand() {
  const hand = $("hand");
  const focused = document.activeElement?.dataset?.card;
  hand.replaceChildren();
  if (!ui.state.you.hand.includes(ui.selected)) ui.selected = null;
  for (const id of handOrder()) {
    const node = cardFace(id, { selected: id === ui.selected });
    node.onclick = () => {
      if (ui.justDragged) return;
      ui.selected = ui.selected === id ? null : id;
      ui.selectedSlot = null;
      render();
      $("hand").querySelector(`[data-card="${id}"]`)?.focus();
    };
    node.onkeydown = (e) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        moveInHand(id, e.key === "ArrowLeft" ? -1 : 1);
      }
    };
    makeDraggable(node, { kind: "hand", card: id });
    hand.append(node);
  }
  layoutHand();
  if (focused) hand.querySelector(`[data-card="${focused}"]`)?.focus();
  $("hand-count").textContent = String(ui.state.you.hand.length);
}

// ---------- controls ----------
function fillPlayerSelect(select, { includeMe }) {
  const previous = select.value;
  select.replaceChildren();
  for (const p of ui.state.players) {
    if (!includeMe && p.id === ui.state.you.id) continue;
    const option = el("option", "", includeMe && p.id === ui.state.you.id ? `${p.name} (me)` : p.name);
    option.value = p.id;
    select.append(option);
  }
  const valid = [...select.options].some((o) => o.value === previous);
  select.value = valid ? previous : includeMe ? ui.state.you.id : select.options[0]?.value;
}

export function renderControls() {
  const s = ui.state;
  const slot = s.table.find((e) => e.slot === ui.selectedSlot);
  if (!slot) ui.selectedSlot = null;
  const mine = slot && slot.owner === s.you.id;
  const show = (id, on) => $(id).classList.toggle("hidden", !on);

  show("collect-btn", s.table.length > 0);
  $("draw-btn").disabled = s.stack_count === 0;
  show("play-up-btn", Boolean(ui.selected));
  show("play-down-btn", Boolean(ui.selected));
  fillPlayerSelect($("pass-select"), { includeMe: false });
  const canPass = Boolean(ui.selected) && $("pass-select").options.length > 0;
  show("pass-select", canPass);
  show("pass-btn", canPass);
  show("take-btn", Boolean(slot) && (slot.face_up || mine));
  show("flip-btn", Boolean(mine));

  $("sort-suit").textContent = `Sort: Suit${ui.sortBy === "suit" ? (ui.sortDesc ? " ▼" : " ▲") : ""}`;
  $("sort-rank").textContent = `Sort: Rank${ui.sortBy === "rank" ? (ui.sortDesc ? " ▼" : " ▲") : ""}`;
  $("sort-suit").classList.toggle("btn-active", ui.sortBy === "suit");
  $("sort-rank").classList.toggle("btn-active", ui.sortBy === "rank");

  show("tray", s.you.is_host);
  show("seating-btn", s.you.is_host);
  const max = s.limits.max_per_player;
  ui.dealN = Math.max(1, Math.min(ui.dealN || 1, Math.max(max, 1)));
  $("deal-n").textContent = String(ui.dealN);
  $("deal-btn").disabled = max < 1;
  fillPlayerSelect($("tray-collect-for"), { includeMe: true });
  $("tray-collect-btn").disabled = s.table.length === 0;
}

let shownBid = ""; // the server bid at the last render

export function renderBid() {
  const input = $("bid-input");
  const bid = playerById(ui.state.you.id)?.bid || "";
  // Don't overwrite what the player is typing, unless their bid itself changed
  // (e.g. the host collected all, which clears every bid).
  if (document.activeElement !== input || bid !== shownBid) input.value = bid;
  shownBid = bid;
}

export function renderHeader() {
  $("room-code").textContent = ui.state.code;
}

export function renderLog() {
  const list = $("log-list");
  list.replaceChildren();
  for (const line of [...ui.state.log].reverse()) {
    const row = el("li", "flex gap-2");
    row.append(el("time", "shrink-0 text-xs leading-5 opacity-70", formatTime(line.ts)), el("span", "", line.text));
    list.append(row);
  }
}

export function renderSeatingList(onMove, onDragStart) {
  const list = $("seating-list");
  list.replaceChildren();
  const order = seatOrder();
  order.forEach((id, index) => {
    const p = playerById(id);
    const row = el("li", "flex flex-wrap items-center gap-2 rounded-box bg-base-200 p-2");
    row.dataset.pid = id;
    const grip = el("span", "grip cursor-grab touch-none select-none px-1", "⠿");
    grip.setAttribute("aria-hidden", "true");
    grip.onpointerdown = (e) => onDragStart(e, row);
    const up = el("button", "btn btn-xs", "↑");
    up.setAttribute("aria-label", `Move ${p.name} earlier`);
    up.disabled = index === 0;
    up.onclick = () => onMove(id, -1);
    const down = el("button", "btn btn-xs", "↓");
    down.setAttribute("aria-label", `Move ${p.name} later`);
    down.disabled = index === order.length - 1;
    down.onclick = () => onMove(id, 1);
    row.append(grip, el("span", "w-5 text-xs opacity-60", String(index + 1)), el("span", "flex-1 min-w-20 truncate", p.name), up, down);
    if (id !== ui.state.you.id) {
      const actions = el("span", "flex gap-2 ml-auto");
      const promote = el("button", "btn btn-xs", "Make host");
      promote.setAttribute("aria-label", `Make ${p.name} the host`);
      promote.onclick = () => {
        if (confirm(`Make ${p.name} the host? You will no longer have the dealer controls.`)) {
          send({ type: "make_host", player_id: id });
        }
      };
      const remove = el("button", "btn btn-xs btn-error", "Remove");
      remove.setAttribute("aria-label", `Remove ${p.name} from the table`);
      remove.onclick = () => {
        if (confirm(`Remove ${p.name} from the table? Their cards and won tricks go back into the stack.`)) {
          send({ type: "kick", player_id: id });
        }
      };
      actions.append(promote, remove);
      row.append(actions);
    }
    list.append(row);
  });
}

// ---------- optional deal animation (cosmetic only) ----------
let lastDealAnimationKey = null;

function animateDeal(perPlayer) {
  if (reducedMotion()) return;
  const order = ui.state.players.map((p) => p.id);
  const start = Math.max(order.indexOf(ui.state.next_player_id), 0);
  const rotation = [...order.slice(start), ...order.slice(0, start)];
  const from = $("stack-side").firstChild?.getBoundingClientRect();
  if (!from) return;
  const total = perPlayer * rotation.length;
  const step = Math.min(80, 2500 / total);
  for (let k = 0; k < total; k++) {
    const seat = $("seats").querySelector(`[data-pid="${rotation[k % rotation.length]}"]`);
    if (!seat) continue;
    const to = seat.getBoundingClientRect();
    const flyer = el("span", "card-back fixed z-[90] pointer-events-none h-8 w-6 rounded border");
    flyer.setAttribute("aria-hidden", "true");
    flyer.style.left = `${from.left + from.width / 2 - 12}px`;
    flyer.style.top = `${from.top + from.height / 2 - 16}px`;
    flyer.style.opacity = "0";
    document.body.append(flyer);
    const dx = to.left + to.width / 2 - (from.left + from.width / 2);
    const dy = to.top + to.height / 2 - (from.top + from.height / 2);
    const anim = flyer.animate(
      [
        { transform: "translate(0,0)", opacity: 1 },
        { transform: `translate(${dx}px, ${dy}px)`, opacity: 1 },
      ],
      { duration: 280, delay: k * step, easing: "ease-out", fill: "both" },
    );
    anim.onfinish = () => flyer.remove();
    anim.oncancel = () => flyer.remove();
  }
}

function maybeAnimateDeal() {
  const log = ui.state.log;
  const newest = log.length ? log[log.length - 1].seq : 0;
  if (ui.lastLogSeq !== null && newest > ui.lastLogSeq) {
    const dealt = log.filter((l) => l.seq > ui.lastLogSeq).map((l) => /dealt (\d+) cards each/.exec(l.text)).filter(Boolean).pop();
    if (dealt && lastDealAnimationKey !== newest) {
      lastDealAnimationKey = newest;
      animateDeal(Number(dealt[1]));
    }
  }
  ui.lastLogSeq = newest;
}

// ---------- everything ----------
export function render() {
  if (!ui.state) return;
  if (ui.drag) {
    ui.pendingRender = true; // applied as soon as the drag ends
    return;
  }
  renderHeader();
  renderSeats();
  renderStack();
  renderItems();
  renderHand();
  renderControls();
  renderBid();
  renderLog();
  maybeAnimateDeal();
}


