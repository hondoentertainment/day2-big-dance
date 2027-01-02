// Runs the slow sums away from the page so that it never freezes.
import { averagePoints, bestForPool, mostPoints, setUp, winChance } from "./engine.js";

let world;

const jobs = {
  start: (data) => {
    world = setUp(data);
    return world.odds;
  },
  best: ({ people }) => bestForPool(world, people).bracket,
  likely: () => mostPoints(world.odds),
  judge: ({ bracket, people }) => ({
    win: winChance(bracket, world, people),
    points: averagePoints(bracket, world),
  }),
};

self.onmessage = ({ data: { id, job, input } }) => {
  self.postMessage({ id, answer: jobs[job](input) });
};
