import { ROUND_NAMES, ROUND_START, decode, encode, fieldId, pick, sides } from "./engine.js";

const $ = (id) => document.getElementById(id);
const SAVED = "bracket";
const EMPTY = Array(63).fill(null);
const TOP = 16;

let data;
let field;
let odds;
let bracket = EMPTY;
let showAll = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const worker = new Worker("/assets/worker.js", { type: "module" });
const waiting = new Map();
let asked = 0;
worker.onmessage = ({ data: { id, answer } }) => {
  waiting.get(id)?.resolve(answer);
  waiting.delete(id);
};
worker.onerror = () => {
  for (const { reject } of waiting.values()) reject(new Error("worker"));
  waiting.clear();
  $("verdict").textContent = "The bracket couldn’t be worked out in this browser. Try reloading.";
};
const ask = (job, input) =>
  new Promise((resolve, reject) => {
    waiting.set(++asked, { resolve, reject });
    worker.postMessage({ id: asked, job, input });
  });

const teamsAt = (place) => data.places[place].map((t) => data.teams[t]);
const nameOf = (place) => teamsAt(place).map((t) => t.name).join(" or ");
const seedOf = (place) => teamsAt(place)[0].seed;
const percent = (p) => (p > 0 && p < 0.01 ? "<1%" : p > 0.99 && p < 1 ? ">99%" : `${Math.round(p * 100)}%`);
const people = () => Math.min(10000, Math.max(2, Math.round(Number($("people").value)) || 20));

function button(g, place) {
  if (place === null) return el("span", "team empty", "–");
  const node = el("button", "team");
  node.type = "button";
  const chosen = bracket[g] === place;
  node.setAttribute("aria-pressed", String(chosen));
  const round = ROUND_START.findLastIndex((start) => g >= start);
  node.append(el("span", "seed", String(seedOf(place))), el("span", "name", nameOf(place)));
  if (odds) node.append(el("span", "num", percent(odds[place][round])));
  node.addEventListener("click", () => {
    setBracket(pick(bracket, g, place));
    // Redrawing replaced the button, so put the focus back.
    document.querySelector(`[data-game="${g}"] [data-place="${place}"]`)?.focus();
  });
  node.dataset.place = place;
  return node;
}

function gameBox(g) {
  const box = el("div", "matchup");
  box.dataset.game = g;
  box.append(...sides(bracket, g).map((place) => button(g, place)));
  return box;
}

function column(title, from, count) {
  const col = el("div", "round");
  col.append(el("h4", "", title));
  const games = el("div", "round-games");
  for (let g = from; g < from + count; g++) games.append(gameBox(g));
  col.append(games);
  return col;
}

function renderBracket() {
  const scrolled = [...document.querySelectorAll(".rounds")].map((r) => r.scrollLeft);
  const regions = data.regions.map((name, r) => {
    const part = el("section", "region");
    const rounds = el("div", "rounds");
    rounds.tabIndex = 0;
    rounds.setAttribute("role", "group");
    rounds.setAttribute("aria-label", `${name} region`);
    for (let round = 0; round < 4; round++) {
      const count = 8 >> round;
      rounds.append(column(ROUND_NAMES[round], ROUND_START[round] + r * count, count));
    }
    part.append(el("h3", "", data.official ? `${name} region` : `Region ${r + 1}`), rounds);
    return part;
  });
  const last = el("section", "region");
  const rounds = el("div", "rounds");
  rounds.append(column("Final Four", 60, 2), column("Final", 62, 1));
  last.append(el("h3", "", "Final Four"), rounds);
  $("bracket").replaceChildren(last, ...regions);
  document.querySelectorAll(".rounds").forEach((r, i) => (r.scrollLeft = scrolled[i] ?? 0));
}

let judged = 0;
async function judge() {
  const turn = ++judged;
  const missing = bracket.filter((p) => p === null).length;
  if (missing) {
    $("verdict").textContent =
      missing === 63
        ? "Build a bracket with one tap, or pick winners yourself."
        : `${missing} ${missing === 1 ? "pick" : "picks"} to go before your chance can be worked out.`;
    return;
  }
  const size = people();
  const { win, points } = await ask("judge", { bracket, people: size });
  if (turn !== judged) return; // a newer pick is being worked out
  const fair = 1 / size;
  const times = win / fair;
  const compare = times >= 1.15 ? `${times.toFixed(1)} times an even share` : times > 0.85 ? "about an even share" : "less than an even share";
  const chance = win >= 0.1 ? `${Math.round(win * 100)}%` : `${(win * 100).toFixed(1)}%`;
  $("verdict").textContent =
    `${nameOf(bracket[62])} to win it all. In a pool of ${size.toLocaleString()} this finishes first ` +
    `${chance} of the time, ${compare}. It averages ${Math.round(points)} points.`;
}

function setBracket(next, save = true) {
  bracket = next;
  if (save) {
    try {
      localStorage.setItem(SAVED, JSON.stringify({ field, code: encode(bracket), people: people() }));
    } catch {
      /* private browsing: the bracket just isn't remembered */
    }
  }
  renderBracket();
  judge();
}

function renderOdds() {
  const ranked = odds.map((o, place) => ({ o, place })).sort((a, b) => b.o[5] - a.o[5] || b.o[3] - a.o[3] || b.o[1] - a.o[1]);
  $("odds").replaceChildren(
    ...(showAll ? ranked : ranked.slice(0, TOP)).map(({ o, place }) => {
      const tr = el("tr");
      tr.append(el("td", "", nameOf(place)), el("td", "num", String(seedOf(place))));
      for (const round of [1, 3, 4, 5]) tr.append(el("td", "num", percent(o[round])));
      return tr;
    }),
  );
  $("more").textContent = showAll ? `Show the top ${TOP}` : "Show all 64 places";
}

function saved() {
  const shared = /^#b=(\w+)\.([\w.-]{63})\.p(\d+)$/.exec(location.hash);
  let found = null;
  if (shared) found = { field: shared[1], code: shared[2], people: Number(shared[3]) };
  else {
    try {
      found = JSON.parse(localStorage.getItem(SAVED));
    } catch {
      found = null;
    }
  }
  if (!found) return null;
  if (found.people >= 2) $("people").value = found.people;
  if (found.field !== field) {
    $("notice").textContent = shared
      ? "That link was made for an earlier field of teams, so its picks no longer fit."
      : "The field has changed since your last visit, so your old picks no longer fit.";
    return null;
  }
  return decode(found.code);
}

async function working(button, job) {
  const text = button.textContent;
  button.disabled = true;
  button.textContent = "Working…";
  try {
    setBracket(await ask(job, { people: people() }));
    $("notice").textContent = "";
  } finally {
    button.disabled = false;
    button.textContent = text;
  }
}

async function start() {
  try {
    const res = await fetch("/api/bracket");
    if (!res.ok) throw new Error(String(res.status));
    data = await res.json();
  } catch {
    $("verdict").textContent = "The bracket couldn’t be loaded. Reload the page to try again.";
    return;
  }
  field = fieldId(data);
  $("updated").textContent = data.official
    ? `The official ${data.season} bracket${data.pairing_known ? "" : ". The Final Four pairings are still our guess"}.`
    : `Projected ${data.season} field. The real bracket comes out on Selection Sunday.`;
  bracket = saved() ?? EMPTY;
  renderBracket();
  $("verdict").textContent = "Playing the tournament 3,000 times…";
  odds = await ask("start", data);
  renderOdds();
  setBracket(bracket, false);

  $("best").addEventListener("click", (e) => working(e.currentTarget, "best"));
  $("likely").addEventListener("click", (e) => working(e.currentTarget, "likely"));
  $("clear").addEventListener("click", () => setBracket(EMPTY));
  $("people").addEventListener("change", () => {
    $("people").value = people();
    setBracket(bracket);
  });
  $("more").addEventListener("click", () => {
    showAll = !showAll;
    renderOdds();
  });
  $("link").addEventListener("click", async () => {
    const url = `${location.origin}/bracket#b=${field}.${encode(bracket)}.p${people()}`;
    try {
      await navigator.clipboard.writeText(url);
      $("link").textContent = "Copied";
    } catch {
      $("notice").textContent = url;
    }
    setTimeout(() => ($("link").textContent = "Copy link"), 2000);
  });
}

start();
