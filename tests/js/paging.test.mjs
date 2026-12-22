import assert from "node:assert/strict";
import test from "node:test";

import { pageInfo } from "../../frontend/js/paging.js";

test("an empty result says so and has no neighbours", () => {
  const p = pageInfo({ total: 0, offset: 0, limit: 50 });
  assert.equal(p.label, "No results");
  assert.equal(p.hasPrev, false);
  assert.equal(p.hasNext, false);
});

test("the first page of several", () => {
  const p = pageInfo({ total: 120, offset: 0, limit: 50 });
  assert.equal(p.label, "1–50 of 120");
  assert.equal(p.hasPrev, false);
  assert.equal(p.hasNext, true);
  assert.equal(p.nextOffset, 50);
});

test("a middle page knows both neighbours", () => {
  const p = pageInfo({ total: 120, offset: 50, limit: 50 });
  assert.equal(p.label, "51–100 of 120");
  assert.equal(p.prevOffset, 0);
  assert.equal(p.nextOffset, 100);
  assert.equal(p.hasPrev && p.hasNext, true);
});

test("the last page is cut at the total, and one result reads naturally", () => {
  const last = pageInfo({ total: 120, offset: 100, limit: 50 });
  assert.equal(last.label, "101–120 of 120");
  assert.equal(last.hasNext, false);
  assert.equal(pageInfo({ total: 1, offset: 0, limit: 50 }).label, "1 of 1");
});

test("an offset past the end (rows were deleted meanwhile) steps back to the last page", () => {
  const p = pageInfo({ total: 60, offset: 100, limit: 50 });
  assert.equal(p.offset, 50);
  assert.equal(p.label, "51–60 of 60");
});

test("the previous page never starts before zero", () => {
  assert.equal(pageInfo({ total: 80, offset: 30, limit: 50 }).prevOffset, 0);
});
