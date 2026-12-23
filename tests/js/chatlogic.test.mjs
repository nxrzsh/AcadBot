import test from "node:test";
import assert from "node:assert/strict";

import { ApiError } from "../../frontend/js/api.js";
import { chatErrorText, firstName, mergeOlder, canSend, suggestionChips } from "../../frontend/js/chatlogic.js";

const msg = (seq) => ({ seq, role: seq % 2 ? "user" : "assistant", content: `m${seq}` });

test("older messages go in front, in order, without repeating any already shown", () => {
  const shown = [msg(5), msg(6)];
  assert.deepEqual(mergeOlder(shown, [msg(3), msg(4)]).map((m) => m.seq), [3, 4, 5, 6]);
  assert.deepEqual(mergeOlder(shown, [msg(4), msg(5)]).map((m) => m.seq), [4, 5, 6]);
  assert.deepEqual(mergeOlder([], [msg(1)]).map((m) => m.seq), [1]);
  assert.deepEqual(mergeOlder(shown, []).map((m) => m.seq), [5, 6]);
});

test("a rate limit says how long to wait", () => {
  const error = new ApiError(429, "You are sending questions too quickly. Please wait a moment.", { retryAfter: 12 });
  assert.equal(chatErrorText(error), "You are sending questions too quickly. Please wait 12 seconds, then send it again.");
  assert.equal(chatErrorText(new ApiError(429, "x", { retryAfter: 1 })), "You are sending questions too quickly. Please wait 1 second, then send it again.");
});

test("other failures use the server's plain message and say the question was kept", () => {
  assert.equal(chatErrorText(new ApiError(502, "The assistant could not answer right now. Please try again in a little while.")), "The assistant could not answer right now. Please try again in a little while. Your question is still in the box.");
  assert.equal(chatErrorText(new ApiError(0, "Cannot reach the server. Check your connection and try again.")), "Cannot reach the server. Check your connection and try again. Your question is still in the box.");
});

test("a rate limit without a wait time still reads well", () => {
  assert.equal(chatErrorText(new ApiError(429, "Too many requests.")), "You are sending questions too quickly. Please wait a moment, then send it again.");
});

test("an unexpected error object is not a crash", () => {
  assert.equal(chatErrorText(new Error("boom")), "boom Your question is still in the box.");
  assert.equal(chatErrorText(null), "Something went wrong. Your question is still in the box.");
});

test("greeting uses the first name only", () => {
  assert.equal(firstName("Asha Verma"), "Asha");
  assert.equal(firstName("  Meera  "), "Meera");
  assert.equal(firstName(""), "there");
  assert.equal(firstName(undefined), "there");
});

test("a question can be sent only when it has content, fits, and nothing is in flight", () => {
  assert.equal(canSend("hello", false), true);
  assert.equal(canSend("   ", false), false);
  assert.equal(canSend("", false), false);
  assert.equal(canSend("hello", true), false);
  assert.equal(canSend("x".repeat(2000), false), true);
  assert.equal(canSend("x".repeat(2001), false), false);
});

test("suggestion chips: the documents' questions come first and the usual ones fill the rest, four at most", () => {
  const usual = ["How is my attendance?", "Who teaches me?", "How many classes can I miss?"];
  assert.deepEqual(suggestionChips([], usual), usual);
  assert.deepEqual(suggestionChips(["When is the trip?", "Library hours?"], usual), ["When is the trip?", "Library hours?", "How is my attendance?", "Who teaches me?"]);
  assert.equal(suggestionChips(["a?", "b?", "c?", "d?", "e?"], usual).length, 4);
  assert.deepEqual(suggestionChips(["a?", "b?", "c?", "d?"], usual), ["a?", "b?", "c?", "d?"]);
});

test("suggestion chips: a repeated question appears once, and blanks or non-text are ignored", () => {
  const usual = ["How is my attendance?"];
  assert.deepEqual(suggestionChips(["How is my attendance?", "  ", null, 5, "Library hours?"], usual), ["How is my attendance?", "Library hours?"]);
  assert.deepEqual(suggestionChips(undefined, usual), usual);
});
