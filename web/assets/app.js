"use strict";

const $ = (id) => document.getElementById(id);
const TOP = 25;

let season = null;
let day = null;
let games = [];
let linesAvailable = true;
let showAll = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const percent = (p) => `${Math.round(p * 100)}%`;
const signed = (n) => (n === 0 ? "even" : n > 0 ? `+${n}` : `${n}`);
const longDate = (d) =>
  new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric", year: "numeric", timeZone: "UTC",
  });
const tipTime = (iso) =>
  new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", timeZoneName: "short" });
const easternToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });

const matches = (text, input) => text.toLowerCase().includes(input.value.trim().toLowerCase());
const final = (g) => g.home_score !== null;

function projection(g) {
  const home = g.margin >= 0;
  const by = Math.abs(g.margin).toFixed(1);
  const chance = home ? g.home_chance : 1 - g.home_chance;
  return `${home ? g.home : g.away} by ${by} (${chance > 0.99 ? "over 99%" : percent(chance)} to win)`;
}

function pickText(g) {
  const home = g.pick === "home";
  return `${home ? g.home : g.away} ${signed(home ? g.spread : -g.spread)}`;
}

function gameItem(g) {
  const item = el("li", "game");
  const top = el("p", "game-when");
  top.append(final(g) ? "Final" : tipTime(g.tip));
  if (g.neutral) top.append(" · neutral site");
  if (g.note) top.append(` · ${g.note}`);

  const teams = el("p", "game-teams");
  if (final(g)) {
    for (const [name, score, won] of [
      [g.away, g.away_score, g.away_score > g.home_score],
      [g.home, g.home_score, g.home_score > g.away_score],
    ]) {
      const line = el("span", won ? "score won" : "score");
      line.append(el("span", "", name), el("span", "num", String(score)));
      teams.append(line);
    }
  } else {
    teams.textContent = `${g.away} ${g.neutral ? "vs." : "at"} ${g.home}`;
  }

  const calls = el("dl", "calls");
  const add = (label, text, badge) => {
    const value = el("dd", "", text);
    if (badge) value.append(" ", el("span", `badge ${badge.kind}`, badge.text));
    calls.append(el("dt", "", label), value);
  };
  const right = final(g) && g.margin > 0 === g.home_score > g.away_score;
  add("Projection", projection(g), final(g) ? { kind: right ? "good" : "bad", text: right ? "Right" : "Wrong" } : null);
  if (g.pick) {
    const graded = { win: ["good", "Win"], loss: ["bad", "Loss"], push: ["", "Push"] }[g.result];
    add("Pick", `${pickText(g)} (${percent(g.cover_chance)} to cover, ${g.line_source})`,
      graded && { kind: graded[0], text: graded[1] });
  }
  item.append(top, teams, calls);
  return item;
}

const orders = {
  time: (a, b) => a.tip.localeCompare(b.tip),
  pick: (a, b) => (b.cover_chance ?? 0) - (a.cover_chance ?? 0),
  close: (a, b) => Math.abs(a.margin) - Math.abs(b.margin),
};

const shownGames = () =>
  games.filter((g) => matches(`${g.away} ${g.home}`, $("find"))).sort(orders[$("order").value]);

function renderGames() {
  const shown = shownGames();
  $("list").replaceChildren(...shown.map(gameItem));
  const picks = games.filter((g) => g.pick).length;
  const upcoming = games.some((g) => !final(g));
  let notice = `${games.length} ${games.length === 1 ? "game" : "games"}.`;
  if (!shown.length) notice = "No team by that name plays on this day.";
  else if (upcoming && !linesAvailable) notice += " Betting lines can’t be read right now, so there are projections but no picks.";
  else if (upcoming && !picks) notice += " No betting lines yet. They usually appear the day before.";
  $("notice").textContent = notice;
  $("copy").disabled = !shown.length;
}

async function showDay(next) {
  day = next;
  const at = season.dates.indexOf(day);
  $("prev").disabled = at <= 0;
  $("next").disabled = at === season.dates.length - 1;
  $("day-heading").textContent = longDate(day);
  $("notice").textContent = "Loading games…";
  $("list").replaceChildren();
  history.replaceState(null, "", `?date=${day}`);
  try {
    const res = await fetch(`/api/games/${next}`);
    if (!res.ok) throw new Error(String(res.status));
    const body = await res.json();
    if (day !== next) return; // another day was chosen meanwhile
    games = body.games;
    linesAvailable = body.lines_available;
    renderGames();
  } catch {
    if (day === next) $("notice").textContent = "The games couldn’t be loaded. Reload the page to try again.";
  }
}

function renderRecord() {
  const r = season.record;
  const label = `${season.season - 1}-${String(season.season).slice(2)}`;
  const last = `${season.season - 2}-${String(season.season - 1).slice(2)}`;
  const row = (name, a) => {
    const tr = el("tr");
    tr.append(
      el("td", "", name),
      el("td", "num", `${a.winners.toLocaleString()} of ${a.games.toLocaleString()} (${percent(a.winners / a.games)})`),
      el("td", "num", a.average_miss.toFixed(1)),
    );
    return tr;
  };
  $("record").replaceChildren(
    ...[
      [`${label} so far`, r.this_season],
      [`All of ${last}`, r.last_season],
      [`${season.season - 1} NCAA tournament`, r.last_tournament],
    ].filter(([, a]) => a.games).map(([name, a]) => row(name, a)),
  );
  const p = r.picks;
  const graded = p.wins + p.losses + p.pushes;
  $("picks-record").textContent = graded
    ? `Picks against the spread since ${longDate(p.since)}: ${p.wins} wins, ${p.losses} losses, ${p.pushes} pushes, ${p.units > 0 ? "+" : ""}${p.units} units at the usual price. Breaking even takes 52.4% wins.`
    : "No picks against the spread have been graded yet. The record starts with the first morning’s saved picks.";
}

function renderRatings() {
  const searching = $("find-rating").value.trim() !== "";
  const found = season.ratings.filter((t) => matches(t.team, $("find-rating")));
  const rows = searching || showAll ? found : found.slice(0, TOP);
  $("ratings").replaceChildren(
    ...rows.map((t) => {
      const tr = el("tr");
      tr.append(
        el("td", "num", String(t.rank)),
        el("td", "", t.team),
        el("td", "num", t.rating > 0 ? `+${t.rating.toFixed(1)}` : t.rating.toFixed(1)),
        el("td", "num", `${t.wins}-${t.losses}`),
      );
      return tr;
    }),
  );
  if (!rows.length) {
    const cell = el("td", "", "No team by that name.");
    cell.colSpan = 4;
    const tr = el("tr");
    tr.append(cell);
    $("ratings").append(tr);
  }
  $("more").hidden = searching;
  $("more").textContent = showAll ? `Show the top ${TOP}` : `Show all ${season.ratings.length} teams`;
}

async function copyPicks() {
  const lines = shownGames().map((g, i) =>
    `${i + 1}. ${g.pick ? `${pickText(g)} (${percent(g.cover_chance)})` : projection(g)}`);
  const text = `${longDate(day)}\n${lines.join("\n")}`;
  try {
    await navigator.clipboard.writeText(text);
    $("copy").textContent = "Copied";
  } catch {
    $("copy").textContent = "Copy failed";
  }
  setTimeout(() => ($("copy").textContent = "Copy picks"), 2000);
}

function startingDay() {
  const asked = new URLSearchParams(location.search).get("date");
  if (season.dates.includes(asked)) return asked;
  const today = easternToday();
  return season.dates.find((d) => d >= today) ?? season.dates.at(-1);
}

async function start() {
  try {
    const res = await fetch("/api/season");
    if (!res.ok) throw new Error(String(res.status));
    season = await res.json();
  } catch {
    $("day-heading").textContent = "The projections couldn’t be loaded";
    $("notice").textContent = "Reload the page to try again.";
    return;
  }
  $("updated").textContent = season.results_through
    ? `Includes results through ${longDate(season.results_through)}.`
    : "No games have been played yet this season.";
  $("ratings-hint").textContent =
    `Points better or worse than an average Division I team. Home court is worth ${season.home_edge} points.`;
  renderRecord();
  renderRatings();
  if (season.dates.length) showDay(startingDay());
  else {
    $("day-heading").textContent = "No games this week";
    $("notice").textContent = "Games come back when the next season starts in November.";
  }

  const step = (by) => showDay(season.dates[season.dates.indexOf(day) + by]);
  $("prev").addEventListener("click", () => step(-1));
  $("next").addEventListener("click", () => step(1));
  $("find").addEventListener("input", renderGames);
  $("order").addEventListener("change", renderGames);
  $("copy").addEventListener("click", copyPicks);
  $("find-rating").addEventListener("input", renderRatings);
  $("more").addEventListener("click", () => { showAll = !showAll; renderRatings(); });
}

start();
