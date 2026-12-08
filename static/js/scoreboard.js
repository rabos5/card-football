// Scoreboard dialog: everyone can view, only the scorekeeper can edit.
import { send } from "./net.js";
import { ui } from "./store.js";
import { $, el } from "./util.js";

// The three mini columns under each player. "score" is what they got that round;
// the totals row adds the rounds up.
const FIELDS = ["bid", "made", "score"];
const HEADINGS = { bid: "Bid", made: "Made", score: "Score" };
const edge = (field) => (field === "bid" ? " border-l border-base-300" : "");
let builtShape = null; // what the table was last built for
let cells = []; // [{row, key, nodes}] for updating in place
let totals = []; // [{key, node}] in the totals row

const canEdit = () => ui.state.scorekeeper_id === ui.state.you.id;

function setValue(row, key, field, value) {
  $("score-error").textContent = "";
  send({ type: "score_set", row, player: key, field, value });
}

function editor(row, column, field) {
  const node = el("input", field === "made" ? "checkbox checkbox-sm" : "input input-xs input-bordered w-16 text-center");
  if (field === "made") {
    node.type = "checkbox";
    node.onchange = (e) => setValue(row, column.key, field, e.target.checked ? "yes" : "no");
  } else {
    node.maxLength = field === "bid" ? 10 : 7;
    node.autocomplete = "off";
    if (field === "bid") node.setAttribute("list", "bid-options");
    node.onchange = (e) => setValue(row, column.key, field, e.target.value);
    node.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        e.target.blur();
      }
    };
  }
  node.setAttribute("aria-label", `${column.name} ${HEADINGS[field]}`);
  return node;
}

function header(columns) {
  const head = el("thead");
  const names = el("tr");
  const round = el("th", "", "Round");
  round.rowSpan = 2;
  names.append(round);
  const headings = el("tr");
  for (const column of columns) {
    const name = el("td", "border-l border-base-300 text-center font-bold", column.name);
    name.colSpan = FIELDS.length;
    names.append(name);
    for (const field of FIELDS) headings.append(el("td", `text-center${edge(field)}`, HEADINGS[field]));
  }
  head.append(names, headings);
  return head;
}

function footer(columns) {
  const foot = el("tfoot");
  const tr = el("tr");
  tr.append(el("th", "text-sm", "Total"));
  totals = columns.map(({ key }) => {
    const node = el("td", "border-l border-base-300 text-center text-base font-bold text-base-content");
    node.colSpan = FIELDS.length;
    tr.append(node);
    return { key, node };
  });
  foot.append(tr);
  return foot;
}

function build(board) {
  const edit = canEdit();
  cells = [];
  const body = el("tbody");
  board.rows.forEach((row, index) => {
    const tr = el("tr");
    const number = el("th", "whitespace-nowrap", String(index + 1));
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
      const nodes = {};
      for (const field of FIELDS) {
        nodes[field] = edit ? editor(row.id, column, field) : el("span", field === "score" ? "font-bold" : "");
        const td = el("td", `text-center${edge(field)}`);
        td.append(nodes[field]);
        tr.append(td);
      }
      cells.push({ row: row.id, key: column.key, nodes });
    }
    body.append(tr);
  });
  $("score-table").replaceChildren(header(board.columns), body, footer(board.columns));
}

// Update values without rebuilding, so typing isn't interrupted by new state.
function fill(board) {
  const edit = canEdit();
  const rows = new Map(board.rows.map((r) => [r.id, r]));
  for (const { row, key, nodes } of cells) {
    const cell = rows.get(row)?.cells[key] || { bid: "", made: "", score: "" };
    if (edit) {
      nodes.made.checked = cell.made === "yes";
      for (const field of ["bid", "score"]) {
        if (document.activeElement !== nodes[field]) nodes[field].value = cell[field];
      }
    } else {
      nodes.bid.textContent = cell.bid;
      nodes.made.textContent = cell.made === "yes" ? "✓" : "—";
      nodes.score.textContent = cell.score;
    }
  }
  for (const { key, node } of totals) {
    node.textContent = String(board.rows.reduce((sum, r) => sum + Number(r.cells[key]?.score || 0), 0));
  }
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
  $("score-table").classList.toggle("hidden", board.rows.length === 0);
  const shape = JSON.stringify([canEdit(), board.columns, board.rows.map((r) => r.id)]);
  if (shape !== builtShape) {
    build(board);
    builtShape = shape;
  }
  fill(board);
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
