// Pointer-event drag and drop (works on touch; no HTML5 drag API).
// A tap never starts a drag: it takes ~6px of movement. Taps are handled by
// the normal click handlers, which ignore the click that follows a drag.
import { send } from "./net.js";
import { ui } from "./store.js";
import { $, reducedMotion } from "./util.js";

const THRESHOLD = 6;
let hooks = { render() {}, layoutHand() {}, renderSeatsAndItems() {} };

export function initDnd(h) {
  hooks = h;
}

export function makeDraggable(node, desc) {
  node.style.touchAction = "none";
  node.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    track(e, node, desc);
  });
}

function track(e, node, desc) {
  const start = { x: e.clientX, y: e.clientY };
  let dragging = false;
  const move = (ev) => {
    if (!dragging) {
      if (Math.hypot(ev.clientX - start.x, ev.clientY - start.y) < THRESHOLD) return;
      dragging = true;
      beginDrag(node, desc, ev);
    }
    updateDrag(ev);
  };
  const finish = (cancelled) => (ev) => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    window.removeEventListener("pointercancel", cancel);
    if (dragging) endDrag(ev, cancelled);
  };
  const up = finish(false);
  const cancel = finish(true);
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  window.addEventListener("pointercancel", cancel);
}

// ---------- drag lifecycle ----------
function validSeatNodes() {
  const me = ui.state.you;
  return [...$("seats").querySelectorAll('[data-drop="seat"]')].filter((s) => me.is_host || s.dataset.pid === me.id);
}

function beginDrag(node, desc, ev) {
  const rect = node.getBoundingClientRect();
  const ghost = node.cloneNode(true);
  ghost.classList.add("drag-ghost");
  ghost.classList.remove("pcard-selected");
  ghost.removeAttribute("id");
  ghost.style.width = `${rect.width}px`;
  ghost.style.height = `${rect.height}px`;
  ghost.style.margin = "0";
  document.body.append(ghost);
  const drag = { ...desc, node, ghost, rect, offset: { x: ev.clientX - rect.left, y: ev.clientY - rect.top }, placeholder: null, hover: null };
  ui.drag = drag;

  if (desc.kind === "hand") {
    node.dataset.dragging = "1";
    node.style.cssText += ";position:absolute;opacity:0;pointer-events:none";
    $("felt").classList.add("drop-ok");
    $("facedown-zone").classList.remove("hidden");
    $("facedown-zone").classList.add("drop-ok");
    $("hand").classList.add("drop-ok");
  } else if (desc.kind === "table" || desc.kind === "stack") {
    $("hand-zone").classList.add("drop-ok");
    node.style.opacity = "0.35";
  } else if (desc.kind === "trick") {
    validSeatNodes().forEach((s) => s.classList.add("drop-ok"));
  }
}

function targetAt(x, y) {
  const found = document.elementFromPoint(x, y)?.closest("[data-drop]");
  if (found) return found;
  // Table cards and the stack sit above the felt in the DOM, so fall back to
  // the felt's own box.
  const felt = $("felt").getBoundingClientRect();
  const inside = x >= felt.left && x <= felt.right && y >= felt.top && y <= felt.bottom;
  return inside ? $("felt") : null;
}

function isValidTarget(drag, target) {
  if (!target) return false;
  const kind = target.dataset.drop;
  if (drag.kind === "hand") return ["hand", "felt", "facedown"].includes(kind);
  if (drag.kind === "table" || drag.kind === "stack") return kind === "hand";
  if (drag.kind === "trick") {
    return kind === "seat" && (ui.state.you.is_host || target.dataset.pid === ui.state.you.id);
  }
  return false;
}

function updateDrag(ev) {
  const drag = ui.drag;
  drag.ghost.style.left = `${ev.clientX - drag.offset.x}px`;
  drag.ghost.style.top = `${ev.clientY - drag.offset.y}px`;
  const target = targetAt(ev.clientX, ev.clientY);
  const valid = isValidTarget(drag, target) ? target : null;
  if (drag.hover !== valid) {
    drag.hover?.classList.remove("drop-hover");
    valid?.classList.add("drop-hover");
    drag.hover = valid;
  }
  if (drag.kind === "hand") updatePlaceholder(ev, valid);
}

function handCards(drag) {
  return [...$("hand").children].filter((c) => c.dataset.card && c !== drag.node);
}

function updatePlaceholder(ev, valid) {
  const drag = ui.drag;
  const hand = $("hand");
  if (!valid || valid.dataset.drop !== "hand") {
    drag.placeholder?.remove();
    drag.placeholder = null;
    hooks.layoutHand();
    return;
  }
  const others = handCards(drag);
  const index = others.filter((c) => {
    const r = c.getBoundingClientRect();
    return r.left + r.width / 2 < ev.clientX;
  }).length;
  if (!drag.placeholder) {
    drag.placeholder = document.createElement("div");
    drag.placeholder.className = "hand-placeholder";
    drag.placeholder.style.width = `${drag.rect.width}px`;
    drag.placeholder.style.height = `${drag.rect.height}px`;
  }
  hand.insertBefore(drag.placeholder, others[index] || null);
  hooks.layoutHand();
}

function newHandOrder(drag) {
  const order = [];
  for (const child of $("hand").children) {
    if (child === drag.placeholder) order.push(drag.card);
    else if (child !== drag.node && child.dataset.card) order.push(child.dataset.card);
  }
  return order;
}

function endDrag(ev, cancelled) {
  const drag = ui.drag;
  const target = cancelled ? null : targetAt(ev.clientX, ev.clientY);
  const valid = isValidTarget(drag, target) ? target : null;
  let accepted = false;

  if (valid) {
    const zone = valid.dataset.drop;
    if (drag.kind === "hand" && zone === "hand" && drag.placeholder) {
      const order = newHandOrder(drag);
      if (order.length === ui.state.you.hand.length) {
        ui.localHand = order; // apply at once; the next server state is the truth
        send({ type: "reorder_hand", order });
        accepted = true;
      }
    } else if (drag.kind === "hand" && (zone === "felt" || zone === "facedown")) {
      send({ type: "play", card: drag.card, face_up: zone === "felt" ? !ui.faceDown : false });
      accepted = true;
    } else if (drag.kind === "table" && zone === "hand") {
      send({ type: "take", slot: drag.slot });
      accepted = true;
    } else if (drag.kind === "stack" && zone === "hand") {
      send({ type: "draw" });
      accepted = true;
    } else if (drag.kind === "trick" && zone === "seat") {
      const to = valid.dataset.pid;
      send(to === ui.state.you.id ? { type: "collect_trick" } : { type: "collect_trick", to });
      accepted = true;
    }
  }
  cleanupDrag(drag, accepted);
}

function cleanupDrag(drag, accepted) {
  const done = () => {
    drag.ghost.remove();
    drag.placeholder?.remove();
    drag.hover?.classList.remove("drop-hover");
    $("felt").classList.remove("drop-ok");
    $("facedown-zone").classList.remove("drop-ok");
    $("facedown-zone").classList.add("hidden");
    $("hand").classList.remove("drop-ok");
    $("hand-zone").classList.remove("drop-ok");
    document.querySelectorAll(".drop-ok, .drop-hover").forEach((n) => n.classList.remove("drop-ok", "drop-hover"));
    ui.drag = null;
    ui.justDragged = true;
    setTimeout(() => (ui.justDragged = false), 60);
    // Re-render from the latest state (also restores a snapped-back hand card)
    ui.pendingRender = false;
    hooks.render();
  };
  if (!accepted && !reducedMotion()) {
    // Invalid drop: snap the ghost back to where the card came from.
    drag.ghost.style.transition = "left 0.15s ease, top 0.15s ease";
    drag.ghost.style.left = `${drag.rect.left}px`;
    drag.ghost.style.top = `${drag.rect.top}px`;
    ui.drag = { ...drag, snapping: true };
    setTimeout(done, 160);
  } else {
    done();
  }
}

// ---------- Seating dialog: drag rows by their grip ----------
export function seatingRowDrag(e, row, { onPreview, onCommit }) {
  e.preventDefault();
  const list = $("seating-list");
  row.classList.add("opacity-60");
  const rows = () => [...list.children];
  const move = (ev) => {
    const others = rows().filter((r) => r !== row);
    const index = others.filter((r) => {
      const box = r.getBoundingClientRect();
      return box.top + box.height / 2 < ev.clientY;
    }).length;
    const before = others[index] || null;
    if (row.nextSibling !== before) {
      list.insertBefore(row, before);
      onPreview(rows().map((r) => r.dataset.pid));
    }
  };
  const up = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    window.removeEventListener("pointercancel", up);
    row.classList.remove("opacity-60");
    onCommit(rows().map((r) => r.dataset.pid));
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  window.addEventListener("pointercancel", up);
}
