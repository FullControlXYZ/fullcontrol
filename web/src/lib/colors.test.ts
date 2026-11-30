import { test } from "node:test";
import assert from "node:assert/strict";
import { rampColor } from "./colors.ts";

test("endpoints of the ramp", () => {
  const low = rampColor(0);
  const high = rampColor(1);
  assert.equal(low.length, 3);
  assert.equal(high.length, 3);
  // Low end is sky-blue (high blue), high end is orange (high red).
  assert.ok(low[2] > low[0], "low end should be blue-ish");
  assert.ok(high[0] > high[2], "high end should be red/orange");
});

test("clamped inputs behave like endpoints", () => {
  assert.deepEqual(rampColor(-1), rampColor(0));
  assert.deepEqual(rampColor(2), rampColor(1));
});

test("midpoints interpolate between adjacent stops", () => {
  // t=0.25 is between the sky and emerald stops; the red channel should sit
  // between the two stops' red values.
  const mid = rampColor(0.25);
  const low = rampColor(0);
  const midStop = rampColor(0.5);
  assert.ok(mid[0] >= Math.min(low[0], midStop[0]) && mid[0] <= Math.max(low[0], midStop[0]));
  assert.ok(mid[1] >= Math.min(low[1], midStop[1]) && mid[1] <= Math.max(low[1], midStop[1]));
  assert.ok(mid[2] >= Math.min(low[2], midStop[2]) && mid[2] <= Math.max(low[2], midStop[2]));
});
