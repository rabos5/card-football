import { el } from "./util.js";

export const SUIT_SYMBOL = { S: "♠", H: "♥", D: "♦", C: "♣" };
const SUIT_NAME = { S: "Spades", H: "Hearts", D: "Diamonds", C: "Clubs" };
const RANK_NAME = { A: "Ace", J: "Jack", Q: "Queen", K: "King" };

export function splitCard(id) {
  return { rank: id.slice(0, -1), suit: id.slice(-1) };
}

export function cardLabel(id) {
  const { rank, suit } = splitCard(id);
  return `${RANK_NAME[rank] || rank} of ${SUIT_NAME[suit]}`;
}

const SIZE = "w-11 h-[62px] sm:w-14 sm:h-20";
const BASE = `pcard relative shrink-0 rounded-lg border-2 border-base-300 shadow touch-none select-none ${SIZE}`;

// A face-up card. Rank and suit sit in the top-left so overlapped cards in a
// big hand still show what they are.
export function cardFace(id, { selected = false, small = false } = {}) {
  const { rank, suit } = splitCard(id);
  const color = suit === "H" || suit === "D" ? "text-red-600" : "text-slate-900";
  const node = el("button", `${BASE} bg-white ${color}${selected ? " pcard-selected" : ""}${small ? " scale-90" : ""}`);
  node.type = "button";
  node.dataset.card = id;
  node.setAttribute("aria-label", cardLabel(id));
  node.setAttribute("aria-pressed", String(selected));
  const corner = el("span", "absolute left-1 top-0.5 flex flex-col items-center leading-none font-bold text-sm sm:text-base");
  corner.append(el("span", "", rank), el("span", "", SUIT_SYMBOL[suit]));
  node.append(corner, el("span", "absolute inset-0 flex items-center justify-center text-2xl sm:text-3xl opacity-25", SUIT_SYMBOL[suit]));
  return node;
}

// A face-down card (the stack, other players' cards, hidden table cards).
export function cardBack({ label = "Face-down card", selected = false } = {}) {
  const node = el("button", `${BASE} card-back text-primary-content${selected ? " pcard-selected" : ""}`);
  node.type = "button";
  node.setAttribute("aria-label", label);
  node.setAttribute("aria-pressed", String(selected));
  return node;
}
