// Plays the tournament out thousands of times. No page code here, so tests can run it.
//
// The bracket has 64 places. A place holds one team, or two that meet in the opening round for it.
// A filled-in bracket is 63 winning places in playing order: 32 first-round games, then 16, 8, 4,
// 2 and 1. Places 2g and 2g+1 meet in first-round game g, and games 2g and 2g+1 feed game 32+g.

export const POINTS = [1, 2, 4, 8, 16, 32];
export const ROUND_NAMES = ["Round of 64", "Round of 32", "Sweet 16", "Elite 8", "Final Four", "Final"];
const ROUND_SIZES = [32, 16, 8, 4, 2, 1];

/** The round of each of the 63 games. */
export const ROUND_OF = ROUND_SIZES.flatMap((n, round) => Array(n).fill(round));
/** The first game of each round. */
export const ROUND_START = [0, 32, 48, 56, 60, 62];

/** How strong the public takes each seed to be, in points. Matches how often each seed is picked
 *  in the first round of national bracket contests: about 98% for a 1, 95% for a 2, 50% for an 8. */
const SEED_STRENGTH = [0, 13, 10.5, 9, 7.5, 5, 4, 3, 1.5, 1.5, 0.2, -0.5, -1.4, -4.9, -6.5, -7.5, -9.6];

/** A repeatable random number source, so the same bracket always gets the same answer. */
export function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function normalCdf(x) {
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const tail =
    0.3989422804014327 * Math.exp((-x * x) / 2) *
    t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return x >= 0 ? 1 - tail : tail;
}

const table = (teams, sigma, strength) =>
  teams.map((a) => teams.map((b) => normalCdf((strength(a) - strength(b)) / sigma)));

/** Chance that each place beats each other place, from the chances between teams. */
function byPlace(places, teamChance) {
  const shares = places.map(([a, b]) =>
    b === undefined ? [[a, 1]] : [[a, teamChance[a][b]], [b, teamChance[b][a]]]);
  return shares.map((one) =>
    Float64Array.from(shares, (two) => {
      let total = 0;
      for (const [a, x] of one) for (const [b, y] of two) total += x * y * teamChance[a][b];
      return total;
    }));
}

/** Games already played are settled: the winner always wins. */
export function chances({ teams, places, sigma, results }) {
  const teamChance = table(teams, sigma, (t) => t.rating);
  for (const [winner, loser] of results) {
    teamChance[winner][loser] = 1;
    teamChance[loser][winner] = 0;
  }
  return byPlace(places, teamChance);
}

/** How often the public would pick each place over each other one: by seed, nudged by quality. */
export function publicChances({ teams, places }) {
  const mean = teams.reduce((sum, t) => sum + t.rating, 0) / teams.length;
  return byPlace(
    places,
    table(teams, 11, (t) => 0.8 * SEED_STRENGTH[t.seed] + 0.2 * (t.rating - mean)),
  );
}

/** The two sides of a game in a bracket. A side is null where the pick before it is missing. */
export const sides = (bracket, g) =>
  g < 32 ? [2 * g, 2 * g + 1] : [bracket[2 * (g - 32)], bracket[2 * (g - 32) + 1]];

function play(chance, rand) {
  const winners = new Uint8Array(63);
  for (let g = 0; g < 63; g++) {
    const [a, b] = sides(winners, g);
    winners[g] = rand() < chance[a][b] ? a : b;
  }
  return winners;
}

export function simulate(chance, count, seed) {
  const rand = random(seed);
  return Array.from({ length: count }, () => play(chance, rand));
}

export function score(bracket, winners) {
  let total = 0;
  for (let g = 0; g < 63; g++) if (bracket[g] === winners[g]) total += POINTS[ROUND_OF[g]];
  return total;
}

/** Each place's chance to win in each round: odds[place][round]. */
export function advanceOdds(sims) {
  const odds = Array.from({ length: 64 }, () => Array(6).fill(0));
  for (const winners of sims) for (let g = 0; g < 63; g++) odds[winners[g]][ROUND_OF[g]] += 1 / sims.length;
  return odds;
}

const nextGame = (g) => (g === 62 ? null : 32 + (g >> 1));
const gameIn = (place, round) => ROUND_START[round] + (place >> (round + 1));

/** The bracket that scores the most points on average, with `champion` winning it all. */
export function mostPoints(odds, champion) {
  // best[place][round]: the most points from the games up to the one `place` wins in that round.
  const top = Array(63).fill(null); // the best winner of each game, and its points
  const best = odds.map(() => []);
  for (let round = 0; round < 6; round++) {
    for (let place = 0; place < 64; place++) {
      const before = round ? best[place][round - 1] + top[gameIn(place, round - 1) ^ 1].points : 0;
      best[place][round] = before + POINTS[round] * odds[place][round];
    }
    for (let place = 0; place < 64; place++) {
      const g = gameIn(place, round);
      if (!top[g] || best[place][round] > top[g].points) top[g] = { place, points: best[place][round] };
    }
  }
  const bracket = Array(63).fill(null);
  const choose = (place, round) => {
    const g = gameIn(place, round);
    bracket[g] = place;
    if (!round) return;
    const own = gameIn(place, round - 1);
    choose(place, round - 1);
    choose(top[own ^ 1].place, round - 1);
  };
  choose(champion ?? top[62].place, 5);
  return bracket;
}

/** Everything needed to price brackets for a pool, worked out once per bracket and pool size. */
export function setUp(data, { sims = 3000, rivals = 1000, seed = 1 } = {}) {
  const outcomes = simulate(chances(data), sims, seed);
  const field = simulate(publicChances(data), rivals, seed + 1);
  // For every way the tournament can go, how many rival brackets reach each score.
  const below = outcomes.map((winners) => {
    const counts = new Float32Array(194);
    for (const rival of field) counts[score(rival, winners) + 1]++;
    for (let i = 1; i < 194; i++) counts[i] += counts[i - 1];
    return counts; // below[s] = rivals with fewer than s points
  });
  return { outcomes, below, rivals, odds: advanceOdds(outcomes) };
}

/** The chance that a bracket finishes first in a pool of `people`, splitting ties. */
export function winChance(bracket, { outcomes, below, rivals }, people) {
  const others = people - 1;
  let total = 0;
  for (let i = 0; i < outcomes.length; i++) {
    const points = score(bracket, outcomes[i]);
    const worse = below[i][points] / rivals;
    const notBetter = below[i][points + 1] / rivals;
    const tied = notBetter - worse;
    // The average of 1/(1 + number tied) when nobody is better.
    total += tied < 1e-9
      ? worse ** others
      : (notBetter ** people - worse ** people) / (people * tied);
  }
  return total / outcomes.length;
}

/** Points on average, against how the tournament can go. */
export const averagePoints = (bracket, { odds }) =>
  bracket.reduce((sum, place, g) => sum + (place === null ? 0 : POINTS[ROUND_OF[g]] * odds[place][ROUND_OF[g]]), 0);

/** Picks a side of game g, or takes the pick back, and clears later picks that no longer hold. */
export function pick(bracket, g, place) {
  const next = [...bracket];
  const old = next[g];
  next[g] = old === place ? null : place;
  for (let h = nextGame(g); old !== null && h !== null && next[h] === old; h = nextGame(h)) next[h] = null;
  return next;
}

/** Looks for the bracket most likely to win the pool: starts from the likeliest champions, then
 *  switches one pick at a time for as long as that helps. */
export function bestForPool(world, people) {
  const { odds } = world;
  const starts = odds
    .map((o, place) => ({ place, title: o[5] }))
    .sort((a, b) => b.title - a.title)
    .slice(0, 8)
    .map(({ place }) => mostPoints(odds, place))
    .map((bracket) => ({ bracket, win: winChance(bracket, world, people) }))
    .sort((a, b) => b.win - a.win)
    .slice(0, 2);

  let best = starts[0];
  for (const start of starts) {
    let current = start;
    for (let pass = 0, improved = true; improved && pass < 3; pass++) {
      improved = false;
      // Later games matter most, so settle them first.
      for (let g = 62; g >= 0; g--) {
        const old = current.bracket[g];
        const other = sides(current.bracket, g).find((p) => p !== old);
        if (odds[other][ROUND_OF[g]] < 0.02) continue;
        const bracket = [...current.bracket];
        for (let h = g; h !== null && bracket[h] === old; h = nextGame(h)) bracket[h] = other;
        const win = winChance(bracket, world, people);
        if (win > current.win * 1.002) {
          current = { bracket, win };
          improved = true;
        }
      }
    }
    if (current.win > best.win) best = current;
  }
  return best;
}

const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

/** A bracket as 63 letters, with "." for a missing pick. */
export const encode = (bracket) => bracket.map((p) => (p === null ? "." : LETTERS[p])).join("");

/** Reads `encode` back, or null when the letters aren't a bracket that could happen. */
export function decode(code) {
  if (code.length !== 63) return null;
  const bracket = [...code].map((c) => (c === "." ? null : LETTERS.indexOf(c)));
  const valid = bracket.every((place, g) => place === null || sides(bracket, g).includes(place));
  return valid ? bracket : null;
}

/** Tells one field of teams from another, so saved picks aren't put on different teams. */
export function fieldId({ teams, places }) {
  let hash = 2166136261;
  for (const c of places.map((p) => p.map((t) => teams[t].name).join("/")).join("|")) {
    hash = Math.imul(hash ^ c.codePointAt(0), 16777619) >>> 0;
  }
  return hash.toString(36);
}
