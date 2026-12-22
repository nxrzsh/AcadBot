import test from "node:test";
import assert from "node:assert/strict";

import { decide } from "../../frontend/js/access.js";

const student = { role: "student", must_change_password: false };
const admin = { role: "admin", must_change_password: false };
const staff = { role: "staff", must_change_password: false };
const routes = {
  "/setup": "setup", "/login": "anon", "/password": "pending",
  "/chat": "student", "/staff": "staff", "/admin/institute": "admin", "/": "any",
};
const go = (institute, user, path) => decide({ institute, user, path, access: routes[path] ?? null });

test("an unconfigured server only offers setup", () => {
  assert.deepEqual(go(null, null, "/setup"), { show: true });
  assert.deepEqual(go(null, null, "/login"), { redirect: "/setup" });
  assert.deepEqual(go(null, null, "/"), { redirect: "/setup" });
});

test("once configured, setup is gone for good", () => {
  assert.deepEqual(go({}, null, "/setup"), { redirect: "/login" });
  assert.deepEqual(go({}, admin, "/setup"), { redirect: "/" });
});

test("nobody signed in is sent to sign in", () => {
  assert.deepEqual(go({}, null, "/login"), { show: true });
  assert.deepEqual(go({}, null, "/chat"), { redirect: "/login" });
  assert.deepEqual(go({}, null, "/"), { redirect: "/login" });
});

test("a signed-in person has no business on the sign-in page", () => {
  assert.deepEqual(go({}, student, "/login"), { redirect: "/" });
});

test("a person who must change their password can see nothing else", () => {
  const pending = { ...student, must_change_password: true };
  assert.deepEqual(go({}, pending, "/chat"), { redirect: "/password" });
  assert.deepEqual(go({}, pending, "/"), { redirect: "/password" });
  assert.deepEqual(go({}, pending, "/password"), { show: true });
});

test("the password page is only for those who must change it", () => {
  assert.deepEqual(go({}, student, "/password"), { redirect: "/" });
});

test("each role sees only its own area", () => {
  assert.deepEqual(go({}, student, "/chat"), { show: true });
  assert.deepEqual(go({}, student, "/admin/institute"), { redirect: "/" });
  assert.deepEqual(go({}, student, "/staff"), { redirect: "/" });
  assert.deepEqual(go({}, staff, "/staff"), { show: true });
  assert.deepEqual(go({}, staff, "/admin/institute"), { redirect: "/" });
  assert.deepEqual(go({}, admin, "/admin/institute"), { show: true });
  assert.deepEqual(go({}, admin, "/chat"), { redirect: "/" });
});

test("an address that does not exist leads home", () => {
  assert.deepEqual(decide({ institute: {}, user: student, path: "/nope", access: null }), { redirect: "/" });
  assert.deepEqual(decide({ institute: {}, user: null, path: "/nope", access: null }), { redirect: "/login" });
});

import { homeFor } from "../../frontend/js/access.js";

test("each role has a home screen", () => {
  assert.equal(homeFor("student"), "/chat");
  assert.equal(homeFor("staff"), "/staff");
  assert.equal(homeFor("admin"), "/admin/institute");
  assert.equal(homeFor("pending"), "/password");
  assert.equal(homeFor("mystery"), "/");
});
