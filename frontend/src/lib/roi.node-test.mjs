import { test } from "node:test";
import assert from "node:assert/strict";
import { parseRoiParams, roiQuery, DEFAULTS } from "./roi.js";

test("restores values from the URL", () => {
  assert.deepEqual(parseRoiParams("?team=6&rate=38&tasks=60&mins=8&pct=50"), DEFAULTS);
  assert.deepEqual(parseRoiParams("team=12&rate=55&tasks=120&mins=15&pct=70"), { team: 12, rate: 55, volume: 120, minutes: 15, pct: 70 });
});

test("clamps to the slider limits", () => {
  const v = parseRoiParams("?team=999&pct=-5&rate=1&tasks=9999&mins=0");
  assert.deepEqual(v, { team: 50, rate: 20, volume: 500, minutes: 1, pct: 10 });
});

test("snaps to the slider step and ignores junk", () => {
  assert.equal(parseRoiParams("?pct=52").pct, 50);
  assert.equal(parseRoiParams("?tasks=63").volume, 65);
  assert.deepEqual(parseRoiParams("?team=abc&rate=&pct=NaN"), DEFAULTS);
  assert.deepEqual(parseRoiParams(""), DEFAULTS);
});

test("round-trips through the query string", () => {
  const v = { team: 3, rate: 90, volume: 200, minutes: 25, pct: 35 };
  assert.equal(roiQuery(v), "team=3&rate=90&tasks=200&mins=25&pct=35");
  assert.deepEqual(parseRoiParams(roiQuery(v)), v);
});
