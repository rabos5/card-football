// Scoreboard dialog: everyone can view, only the scorekeeper can edit.
import { send } from "./net.js";
import { ui } from "./store.js";
import { $, el } from "./util.js";

const FIELDS = ["bid", "made", "score"];
const MADE_TEXT = { "": "", yes: "✓ made", no: "✗ missed" };
let builtShape = null; // what the table was last built for
let cells = []; // [{row, key, nodes}] for updating in place
let totalsFoot = null;

const canEdit = () => ui.state.scorekeeper_id === ui.state.you.id;

function setValue(row, key, field, value) {
  $("score-error").textContent = "";
  send({ type: "score_set", row, player: key, field, value });
}

function editor(row, column, field) {
  const label = `${column.name} ${field}`;
  let node;
  if (field === "made") {
    node = el("select", "select select-xs select-bordered w-24");
    for (const [value, text] of [["", "made?"], ["yes", MADE_TEXT.yes], ["no", MADE_TEXT.no]]) {
      const option = el("option", "", text);
      option.value = value;
      node.append(option);
    }
  } else {
    node = el("input", "input input-xs input-bordered w-24");
    node.placeholder = field;
    node.maxLength = field === "bid" ? 10 : 7;
    node.autocomplete = "off";
    if (field === "bid") node.setAttribute("list", "bid-options");
    node.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        e.target.blur();
      }
    };
  }
  node.setAttribute("aria-label", label);
  node.onchange = (e) => setValue(row, column.key, field, e.target.value);
  return node;
}

function headerRow(columns) {
  const tr = el("tr");
  tr.append(el("th", "", "Round"));
  for (const c of columns) tr.append(el("td", "font-bold text-center", c.name));
  return tr;
}

function build(board) {
  const edit = canEdit();
  cells = [];
  const head = el("thead");
  head.append(headerRow(board.columns));
  const body = el("tbody");
  board.rows.forEach((row, index) => {
    const tr = el("tr");
    const number = el("th", "align-top", String(index + 1));
    if (edit) {
      const remove = el("button", "btn btn-ghost btn-xs ml-1", "✕");
      remove.type = "button";
      remove.setAttribute("aria-label", `Delete round ${index + 1}`);
      remove.onclick = () => {
        if (confirm(`Delete round ${index + 1}?`)) send({ type: "score_delete_row", row: row.id });
      };
      number.append(remove);
    }
    tr.append(number);
    for (const column of board.columns) {
      const box = el("div", "flex flex-col items-center gap-1");
      const nodes = {};
      for (const field of FIELDS) {
        nodes[field] = edit ? editor(row.id, column, field) : el("span", field === "score" ? "font-bold" : "text-xs");
        box.append(nodes[field]);
      }
      cells.push({ row: row.id, key: column.key, nodes });
      const td = el("td", "align-top");
      td.append(box);
      tr.append(td);
    }
    body.append(tr);
  });
  const foot = el("tfoot");
  const totals = el("tr");
  totals.append(el("th", "", "Total"));
  for (const _ of board.columns) totals.append(el("td", "text-center text-base font-bold"));
  foot.append(totals);
  $("score-table").replaceChildren(head, body, foot);
  return foot;
}

// Update values without rebuilding, so typing isn't interrupted by new state.
function fill(board) {
  const edit = canEdit();
  const rows = new Map(board.rows.map((r) => [r.id, r]));
  for (const { row, key, nodes } of cells) {
    const cell = rows.get(row)?.cells[key] || { bid: "", made: "", score: "" };
    if (edit) {
      for (const field of FIELDS) {
        if (document.activeElement !== nodes[field]) nodes[field].value = cell[field];
      }
    } else {
      nodes.bid.textContent = cell.bid ? `Bid ${cell.bid}` : "";
      nodes.made.textContent = MADE_TEXT[cell.made];
      nodes.score.textContent = cell.score;
    }
  }
}

function updateTotals(board) {
  const row = totalsFoot.children[0];
  board.columns.forEach((c, i) => {
    const sum = board.rows.reduce((total, r) => total + Number(r.cells[c.key]?.score || 0), 0);
    row.children[i + 1].textContent = String(sum);
  });
}

function renderKeeperPicker() {
  const s = ui.state;
  $("score-keeper-name").textContent = s.players.find((p) => p.id === s.scorekeeper_id)?.name || "";
  $("score-keeper-pick").classList.toggle("hidden", !s.you.is_host);
  const select = $("score-keeper-select");
  if (document.activeElement === select) return;
  select.replaceChildren();
  for (const p of s.players) {
    const option = el("option", "", p.name);
    option.value = p.id;
    select.append(option);
  }
  select.value = s.scorekeeper_id;
}

export function renderScoreboard() {
  if (!ui.state) return;
  const board = ui.state.scoreboard;
  renderKeeperPicker();
  $("score-add").classList.toggle("hidden", !canEdit());
  $("score-clear").classList.toggle("hidden", !canEdit() || board.rows.length === 0);
  $("score-empty").classList.toggle("hidden", board.rows.length > 0);
  const shape = JSON.stringify([canEdit(), board.columns, board.rows.map((r) => r.id)]);
  if (shape !== builtShape) {
    totalsFoot = build(board);
    builtShape = shape;
  }
  fill(board);
  updateTotals(board);
}

export function showScoreError(message) {
  $("score-error").textContent = message;
}

export function bindScoreboard() {
  $("score-btn").onclick = () => {
    $("score-error").textContent = "";
    renderScoreboard();
    $("score-dialog").showModal();
  };
  $("score-add").onclick = () => send({ type: "score_add_row" });
  $("score-clear").onclick = () => {
    if (confirm("Clear every round from the scoreboard?")) send({ type: "score_clear" });
  };
  $("score-keeper-select").onchange = (e) => {
    send({ type: "set_scorekeeper", player_id: e.target.value });
    e.target.blur();
  };
}
