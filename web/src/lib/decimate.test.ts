import { test } from "node:test";
import assert from "node:assert/strict";
import { decimatePath } from "./decimate.ts";

test("returns the input unchanged when under the limit", () => {
  const x = [1, 2, 3];
  const y = [4, 5, 6];
  const z = [7, 8, 9];
  assert.deepEqual(decimatePath(x, y, z, 10), { x, y, z });
});

test("stride decimates and keeps the final point", () => {
  const n = 101;
  const x = Array.from({ length: n }, (_, i) => i);
  const y = Array.from({ length: n }, (_, i) => i * 2);
  const z = Array.from({ length: n }, (_, i) => i * 3);
  const out = decimatePath(x, y, z, 20);
  assert.ok(out.x.length <= 22, `expected <= 22 points, got ${out.x.length}`);
  assert.equal(out.x[out.x.length - 1], 100);
  assert.equal(out.y[out.y.length - 1], 200);
  assert.equal(out.z[out.z.length - 1], 300);
  assert.equal(out.x[0], 0);
});

test("decimation keeps point count under the target", () => {
  const x = Array.from({ length: 1000 }, (_, i) => i);
  const y = x.map((v) => v + 1);
  const z = x.map((v) => v + 2);
  const out = decimatePath(x, y, z, 30);
  assert.ok(out.x.length <= 31, `expected <= 31 points, got ${out.x.length}`);
});

test("degenerate maxPoints falls back to the input", () => {
  const x = [1, 2];
  const y = [3, 4];
  const z = [5, 6];
  assert.deepEqual(decimatePath(x, y, z, 0), { x, y, z });
});
