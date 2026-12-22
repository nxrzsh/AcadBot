import assert from "node:assert/strict";
import test from "node:test";

import { fontFor } from "../../frontend/js/font.js";

const institute = { staff_font: "plain", student_font: "pixel" };

test("students get the student font, staff and administrators the staff font", () => {
  assert.equal(fontFor({ institute, user: { role: "student" } }), "pixel");
  assert.equal(fontFor({ institute, user: { role: "staff" } }), "plain");
  assert.equal(fontFor({ institute, user: { role: "admin" } }), "plain");
});

test("each side follows its own setting", () => {
  const flipped = { staff_font: "pixel", student_font: "plain" };
  assert.equal(fontFor({ institute: flipped, user: { role: "student" } }), "plain");
  assert.equal(fontFor({ institute: flipped, user: { role: "staff" } }), "pixel");
  assert.equal(fontFor({ institute: flipped, user: { role: "admin" } }), "pixel");
});

test("before anyone is known (setup, sign-in, forced password change) the easy-to-read font is used", () => {
  assert.equal(fontFor({ institute, user: null }), "plain");
  assert.equal(fontFor({ institute: null, user: null }), "plain");
  assert.equal(fontFor({ institute, user: { role: "pending" } }), "plain");
  assert.equal(fontFor({ institute: { staff_font: "pixel", student_font: "pixel" }, user: { role: "pending" } }), "plain");
});

test("a missing or unknown setting falls back to the easy-to-read font", () => {
  assert.equal(fontFor({ institute: {}, user: { role: "student" } }), "plain");
  assert.equal(fontFor({ institute: { student_font: "comic" }, user: { role: "student" } }), "plain");
});
