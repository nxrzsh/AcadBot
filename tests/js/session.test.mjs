import test from "node:test";
import assert from "node:assert/strict";

import { createSession } from "../../frontend/js/session.js";

function memoryStorage() {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)), removeItem: (k) => data.delete(k), data };
}

test("a new session has no token", () => {
  assert.equal(createSession(memoryStorage()).token(), null);
});

test("sign in stores the token and sign out removes it", () => {
  const storage = memoryStorage();
  const session = createSession(storage);
  session.signIn("abc");
  assert.equal(session.token(), "abc");
  assert.equal(createSession(storage).token(), "abc"); // survives a page reload
  session.signOut();
  assert.equal(session.token(), null);
  assert.equal(storage.data.size, 0);
});

test("a broken or blocked storage does not break the app", () => {
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }, removeItem() { throw new Error("blocked"); } };
  const session = createSession(broken);
  session.signIn("abc"); // kept in memory for this tab
  assert.equal(session.token(), "abc");
  session.signOut();
  assert.equal(session.token(), null);
});

test("a notice left for the next screen is shown once", () => {
  const session = createSession(memoryStorage());
  session.leaveNotice("Your session has ended.");
  assert.equal(session.takeNotice(), "Your session has ended.");
  assert.equal(session.takeNotice(), null);
});

test("the login ID is remembered with the token and forgotten on sign out", () => {
  const storage = memoryStorage();
  const session = createSession(storage);
  assert.equal(session.loginId(), null);
  session.signIn("abc", "S102");
  assert.equal(createSession(storage).loginId(), "S102");
  session.signOut();
  assert.equal(session.loginId(), null);
  assert.equal(storage.data.size, 0);
});

test("signing in without a login ID leaves none behind from an earlier sign in", () => {
  const session = createSession(memoryStorage());
  session.signIn("a", "S1");
  session.signIn("b");
  assert.equal(session.loginId(), null);
});
