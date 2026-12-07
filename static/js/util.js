export const $ = (id) => document.getElementById(id);

export function el(tag, classes, text) {
  const node = document.createElement(tag);
  if (classes) node.className = classes;
  if (text !== undefined) node.textContent = text; // never innerHTML
  return node;
}

export function colorFor(id) {
  let h = 0;
  for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return `hsl(${h} 60% 42%)`;
}

export function hashNumber(n) {
  return ((n * 2654435761) >>> 0) % 1000;
}

export function reducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// HH:MM in the viewer's local time; the date is added when it is not today.
export function formatTime(epochSeconds) {
  const d = new Date(epochSeconds * 1000);
  const hm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const now = new Date();
  const today = d.toDateString() === now.toDateString();
  return today ? hm : `${d.toLocaleDateString([], { month: "short", day: "numeric" })} ${hm}`;
}

// The bid stepper: none -> blind nil -> 0 -> 1 -> ... (typed text is also fine).
export function stepBid(current, delta) {
  const value = current.trim().toLowerCase();
  if (value === "") return delta > 0 ? "blind nil" : "";
  if (value === "blind nil") return delta > 0 ? "0" : "";
  if (/^\d+$/.test(value)) {
    const next = Number(value) + delta;
    return next < 0 ? "blind nil" : String(Math.min(next, 1000));
  }
  return delta > 0 ? "0" : "";
}
