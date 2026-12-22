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

import { aiFormProblem, logoProblem } from "../../frontend/js/validate.js";

test("a logo must be a PNG, JPEG or WebP of at most 1 MB", () => {
  assert.equal(logoProblem({ size: 1000, type: "image/png" }), null);
  assert.equal(logoProblem({ size: 1000, type: "image/jpeg" }), null);
  assert.equal(logoProblem({ size: 1000, type: "image/webp" }), null);
  assert.equal(logoProblem({ size: 1024 * 1024, type: "image/png" }), null);
  assert.equal(logoProblem({ size: 1024 * 1024 + 1, type: "image/png" }), "The logo must be 1 MB or smaller.");
  assert.equal(logoProblem({ size: 1000, type: "image/svg+xml" }), "The logo must be a PNG, JPEG or WebP image.");
  assert.equal(logoProblem({ size: 1000, type: "" }), "The logo must be a PNG, JPEG or WebP image.");
  assert.equal(logoProblem({ size: 0, type: "image/png" }), "That file is empty.");
  assert.equal(logoProblem(null), "Choose an image file first.");
});

test("the AI form needs a provider and model, and a key the first time", () => {
  assert.equal(aiFormProblem({ provider: "groq", model: "m", apiKey: "k", hasKey: false }), null);
  assert.equal(aiFormProblem({ provider: "groq", model: "m", apiKey: "", hasKey: true }), null); // keep the saved key
  assert.equal(aiFormProblem({ provider: "groq", model: "m", apiKey: "  ", hasKey: false }), "Enter the API key from your AI provider.");
  assert.equal(aiFormProblem({ provider: "groq", model: " ", apiKey: "k", hasKey: false }), "Model is required.");
  assert.equal(aiFormProblem({ provider: "", model: "m", apiKey: "k", hasKey: false }), "Choose an AI provider.");
});
