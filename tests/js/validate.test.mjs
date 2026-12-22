import test from "node:test";
import assert from "node:assert/strict";

import { newPasswordProblem, required } from "../../frontend/js/validate.js";

test("a password must be 8 to 72 bytes, as the server requires", () => {
  assert.equal(newPasswordProblem("abcdefg", "abcdefg"), "The password must be at least 8 characters.");
  assert.equal(newPasswordProblem("abcdefgh", "abcdefgh"), null);
  assert.equal(newPasswordProblem("a".repeat(72), "a".repeat(72)), null);
  assert.equal(newPasswordProblem("a".repeat(73), "a".repeat(73)), "The password is too long (72 bytes at most).");
});

test("length is counted in bytes, so a few accented or non-Latin characters add up", () => {
  assert.equal(newPasswordProblem("é".repeat(37), "é".repeat(37)), "The password is too long (72 bytes at most).");
  assert.equal(newPasswordProblem("é".repeat(36), "é".repeat(36)), null);
  assert.equal(newPasswordProblem("नमस्ते1", "नमस्ते1"), null);
});

test("the two entries must match", () => {
  assert.equal(newPasswordProblem("abcdefgh", "abcdefgi"), "The two passwords do not match.");
});

test("required values are trimmed before they are checked", () => {
  assert.equal(required("  ", "Name"), "Name is required.");
  assert.equal(required("", "Name"), "Name is required.");
  assert.equal(required(" Asha ", "Name"), null);
  assert.equal(required(undefined, "Name"), "Name is required.");
});
