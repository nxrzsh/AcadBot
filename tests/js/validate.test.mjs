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

import { makeTempPassword, tempPasswordProblem } from "../../frontend/js/validate.js";

test("a temporary password needs 8 to 72 bytes", () => {
  assert.equal(tempPasswordProblem("abcd1234"), null);
  assert.equal(tempPasswordProblem("abcd123"), "The temporary password must be at least 8 characters.");
  assert.equal(tempPasswordProblem(""), "The temporary password must be at least 8 characters.");
  assert.equal(tempPasswordProblem("a".repeat(72)), null);
  assert.equal(tempPasswordProblem("a".repeat(73)), "The temporary password must be at most 72 bytes.");
  assert.equal(tempPasswordProblem("é".repeat(37)), "The temporary password must be at most 72 bytes."); // 74 bytes
});

test("a generated temporary password is 12 characters from an unambiguous alphabet and passes the rule", () => {
  const bytes = Uint8Array.from({ length: 12 }, (_, i) => i * 21);
  const a = makeTempPassword(bytes);
  assert.equal(a.length, 12);
  assert.match(a, /^[ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789]+$/);
  assert.equal(tempPasswordProblem(a), null);
  assert.equal(makeTempPassword(bytes), a); // same bytes, same result
  assert.notEqual(makeTempPassword(Uint8Array.from({ length: 12 }, (_, i) => i * 7 + 1)), a);
});

import { csvFileProblem } from "../../frontend/js/validate.js";

test("a student list must be a non-empty file of at most 2 MB", () => {
  assert.equal(csvFileProblem({ size: 500, name: "students.csv" }), null);
  assert.equal(csvFileProblem({ size: 2 * 1024 * 1024, name: "students.csv" }), null);
  assert.equal(csvFileProblem({ size: 2 * 1024 * 1024 + 1, name: "students.csv" }), "The file must be 2 MB or smaller.");
  assert.equal(csvFileProblem({ size: 0, name: "students.csv" }), "That file is empty.");
  assert.equal(csvFileProblem(null), "Choose a CSV file first.");
  assert.equal(csvFileProblem({ size: 500, name: "students.xlsx" }), "Save the list as a CSV file (File, Save As, CSV) and choose that.");
  assert.equal(csvFileProblem({ size: 500, name: "STUDENTS.CSV" }), null);
});

import { dateRangeProblem } from "../../frontend/js/validate.js";

test("a date range may leave either end open but may not run backwards", () => {
  assert.equal(dateRangeProblem("", ""), null);
  assert.equal(dateRangeProblem("2026-01-01", ""), null);
  assert.equal(dateRangeProblem("", "2026-01-01"), null);
  assert.equal(dateRangeProblem("2026-01-01", "2026-01-01"), null);
  assert.equal(dateRangeProblem("2026-01-01", "2026-02-01"), null);
  assert.equal(dateRangeProblem("2026-02-01", "2026-01-01"), "The “from” date must not be after the “to” date.");
});

import { attendanceFileProblem } from "../../frontend/js/validate.js";

test("an attendance file is a non-empty CSV, Excel or PDF file of at most 2 MB", () => {
  for (const name of ["a.csv", "a.xlsx", "a.pdf", "A.PDF", "Roll Call.Xlsx"]) assert.equal(attendanceFileProblem({ size: 10, name }), null, name);
  assert.equal(attendanceFileProblem(null), "Choose the attendance file first.");
  assert.equal(attendanceFileProblem({ size: 0, name: "a.csv" }), "That file is empty.");
  assert.equal(attendanceFileProblem({ size: 2 * 1024 * 1024 + 1, name: "a.csv" }), "The file must be 2 MB or smaller.");
  assert.equal(attendanceFileProblem({ size: 10, name: "a.xls" }), "Use a CSV, Excel (.xlsx) or PDF file. For an old .xls file, open it in Excel and save it as .xlsx first.");
  assert.equal(attendanceFileProblem({ size: 10, name: "a.docx" }), "Use a CSV, Excel (.xlsx) or PDF file.");
});
