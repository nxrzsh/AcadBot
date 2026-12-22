import test from "node:test";
import assert from "node:assert/strict";

import { matchRoute, parseHash } from "../../frontend/js/router.js";

test("hash parsing", () => {
  assert.deepEqual(parseHash("#/admin/people?x=1&y=a%20b"), { path: "/admin/people", query: { x: "1", y: "a b" } });
  assert.deepEqual(parseHash(""), { path: "/", query: {} });
  assert.deepEqual(parseHash("#"), { path: "/", query: {} });
  assert.deepEqual(parseHash("#/chat/"), { path: "/chat", query: {} });
});

const routes = [
  { pattern: "/", name: "home" },
  { pattern: "/admin/:section", name: "admin" },
  { pattern: "/admin/people/:id/edit", name: "edit" },
  { pattern: "/chat", name: "chat" },
];

test("routes match exactly and capture parameters", () => {
  assert.deepEqual(matchRoute(routes, "/"), { route: routes[0], params: {} });
  assert.deepEqual(matchRoute(routes, "/admin/institute"), { route: routes[1], params: { section: "institute" } });
  assert.deepEqual(matchRoute(routes, "/admin/people/7/edit").params, { id: "7" });
  assert.equal(matchRoute(routes, "/chat").route.name, "chat");
});

test("unknown paths and extra segments do not match", () => {
  assert.equal(matchRoute(routes, "/nope"), null);
  assert.equal(matchRoute(routes, "/chat/extra"), null);
  assert.equal(matchRoute(routes, "/admin"), null);
});

test("encoded characters in parameters are decoded, and bad encoding does not crash", () => {
  assert.equal(matchRoute(routes, "/admin/a%20b").params.section, "a b");
  assert.equal(matchRoute(routes, "/admin/%E0%A4%A").params.section, "%E0%A4%A");
});
