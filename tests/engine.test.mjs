import assert from "node:assert/strict";
import { test } from "node:test";
import * as engine from "../web/assets/engine.js";

const ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15];

/** 64 teams, each region alike, with the first place shared by two teams. */
function field(results = []) {
  const teams = [];
  const places = [];
  for (let p = 0; p < 64; p++) {
    const seed = ORDER[p % 16];
    teams.push({ name: `Team ${p}`, seed, rating: 25 - 1.7 * seed + (p < 16 ? 2 : 0) });
    places.push([teams.length - 1]);
  }
  teams.push({ name: "Opening", seed: 16, rating: -3 });
  places[1].push(64);
  return { teams, places, sigma: 11.5, results };
}

const world = engine.setUp(field(), { sims: 1500, rivals: 400 });
const legal = (b) => b.every((place, g) => engine.sides(b, g).includes(place));

test("each round has exactly as many winners as games", () => {
  [32, 16, 8, 4, 2, 1].forEach((games, round) => {
    const total = world.odds.reduce((sum, o) => sum + o[round], 0);
    assert.ok(Math.abs(total - games) < 1e-6);
  });
});

test("better teams go further", () => {
  assert.ok(world.odds[0][5] > world.odds[16][5]);
  assert.ok(world.odds[16][5] > world.odds[18][5]);
});

test("the public takes 1 seeds over 16s about 98% of the time", () => {
  const chance = engine.publicChances(field());
  assert.ok(chance[16][17] > 0.96 && chance[16][17] < 0.995);
});

test("games already played are settled, including the opening round", () => {
  const chance = engine.chances(field([[1, 64], [1, 0]]));
  assert.ok(chance[1][0] > 1 - 1e-9);
  assert.ok(chance[0][1] < 1e-9);
});

test("the highest-scoring bracket is legal and beats any other champion's", () => {
  const top = engine.mostPoints(world.odds);
  assert.ok(legal(top));
  for (const champion of [5, 16, 40]) {
    const other = engine.mostPoints(world.odds, champion);
    assert.ok(legal(other));
    assert.equal(other[62], champion);
    assert.ok(engine.averagePoints(other, world) <= engine.averagePoints(top, world) + 1e-9);
  }
});

test("average points agree with the simulated scores", () => {
  const b = engine.mostPoints(world.odds);
  const mean = world.outcomes.reduce((sum, o) => sum + engine.score(b, o), 0) / world.outcomes.length;
  assert.ok(Math.abs(mean - engine.averagePoints(b, world)) < 1e-6);
});

test("a typical rival wins an even share of pools", () => {
  const rivals = engine.simulate(engine.publicChances(field()), 300, 77);
  for (const people of [2, 10, 50]) {
    const mean = rivals.reduce((sum, r) => sum + engine.winChance(r, world, people), 0) / rivals.length;
    assert.ok(Math.abs(mean * people - 1) < 0.25, `${people}: ${mean * people}`);
  }
});

test("the pool bracket is legal and at least as good as the highest-scoring one", () => {
  for (const people of [5, 100]) {
    const best = engine.bestForPool(world, people);
    assert.ok(legal(best.bracket));
    assert.ok(best.win >= engine.winChance(engine.mostPoints(world.odds), world, people) - 1e-9);
    assert.ok(best.win > 1 / people);
  }
});

test("changing a pick clears the later ones it breaks", () => {
  const b = engine.mostPoints(world.odds, 0);
  const next = engine.pick(b, 0, 1);
  assert.equal(next[0], 1);
  assert.deepEqual([next[32], next[48], next[56], next[60], next[62]], Array(5).fill(null));
  assert.equal(next[1], b[1]);
  assert.equal(engine.pick(next, 0, 1)[0], null);
});

test("links carry a bracket and refuse one that can't happen", () => {
  const b = engine.mostPoints(world.odds);
  assert.deepEqual(engine.decode(engine.encode(b)), b);
  const partial = engine.pick(b, 0, 1);
  assert.deepEqual(engine.decode(engine.encode(partial)), partial);
  assert.equal(engine.decode("nope"), null);
  assert.equal(engine.decode("_".repeat(63)), null);
});

test("a different field has a different id", () => {
  const other = field();
  other.teams[3].name = "Somebody else";
  assert.equal(engine.fieldId(field()), engine.fieldId(field()));
  assert.notEqual(engine.fieldId(other), engine.fieldId(field()));
});
