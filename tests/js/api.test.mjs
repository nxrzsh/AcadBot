import test from "node:test";
import assert from "node:assert/strict";

import { ApiError, createApi, messageFromDetail } from "../../frontend/js/api.js";

function fakeFetch(handler) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init });
    return handler(url, init);
  };
  fn.calls = calls;
  return fn;
}

const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

function make(handler, extra = {}) {
  const fetchFn = fakeFetch(handler);
  const events = [];
  const api = createApi({
    fetchFn,
    getToken: () => ("token" in extra ? extra.token : "tok123"),
    onUnauthorized: () => events.push("unauthorized"),
    ...extra,
  });
  return { api, fetchFn, events };
}

test("a GET sends the token and returns parsed JSON", async () => {
  const { api, fetchFn } = make(() => json({ ok: 1 }));
  assert.deepEqual(await api.get("/api/me"), { ok: 1 });
  assert.equal(fetchFn.calls[0].init.headers.Authorization, "Bearer tok123");
  assert.equal(fetchFn.calls[0].init.method, "GET");
});

test("no token means no Authorization header", async () => {
  const { api, fetchFn } = make(() => json({}), { token: null });
  await api.get("/api/institute");
  assert.equal("Authorization" in fetchFn.calls[0].init.headers, false);
});

test("query values are encoded and empty ones left out", async () => {
  const { api, fetchFn } = make(() => json([]));
  await api.get("/api/admin/students", { query: { q: "a b&c", limit: 20, section_id: null, level_id: undefined, x: "" } });
  assert.equal(fetchFn.calls[0].url, "/api/admin/students?q=a%20b%26c&limit=20");
});

test("a JSON body is sent with its content type", async () => {
  const { api, fetchFn } = make(() => json({ id: 1 }, 201));
  await api.post("/api/levels", { name: "Class 1" });
  const { init } = fetchFn.calls[0];
  assert.equal(init.headers["Content-Type"], "application/json");
  assert.equal(init.body, JSON.stringify({ name: "Class 1" }));
});

test("a form upload is sent as FormData without forcing a content type", async () => {
  const { api, fetchFn } = make(() => json({ ok: true }));
  const form = new FormData();
  form.append("a", "b");
  await api.upload("POST", "/api/attendance/preview", form);
  const { init } = fetchFn.calls[0];
  assert.equal(init.body, form);
  assert.equal("Content-Type" in init.headers, false);
});

test("204 gives null", async () => {
  const { api } = make(() => new Response(null, { status: 204 }));
  assert.equal(await api.delete("/api/levels/1"), null);
});

test("a 401 signs the person out and says why", async () => {
  const { api, events } = make(() => json({ detail: "Invalid token" }, 401));
  await assert.rejects(api.get("/api/me"), (e) => e instanceof ApiError && e.status === 401 && /sign in again/i.test(e.message));
  assert.deepEqual(events, ["unauthorized"]);
});

test("a 401 from the sign-in form is just a wrong password, not an expired session", async () => {
  const { api, events } = make(() => json({ detail: "Incorrect login ID or password" }, 401));
  await assert.rejects(api.post("/api/auth/login", {}, { auth: false }), (e) => e.message === "Incorrect login ID or password");
  assert.deepEqual(events, []);
});

test("the server's own message is shown", async () => {
  const { api } = make(() => json({ detail: "A level with that name already exists" }, 409));
  await assert.rejects(api.post("/api/levels", {}), (e) => e.status === 409 && e.message === "A level with that name already exists");
});

test("validation errors name the field", () => {
  const body = { detail: [{ loc: ["body", "name"], msg: "String should have at least 1 character" }, { loc: ["body", "admin", "password"], msg: "too short" }] };
  assert.equal(messageFromDetail(422, body), "name: String should have at least 1 character; password: too short");
});

test("odd or missing error bodies still give a readable message", () => {
  assert.match(messageFromDetail(500, null), /went wrong on the server/i);
  assert.match(messageFromDetail(413, {}), /too large/i);
  assert.match(messageFromDetail(404, { nope: 1 }), /404/);
  assert.equal(messageFromDetail(400, { detail: { weird: true } }), "Request failed (400).");
});

test("a rate limit says how long to wait", async () => {
  const { api } = make(() => json({ detail: "You are sending questions too quickly. Please wait a moment." }, 429, { "Retry-After": "12" }));
  await assert.rejects(api.post("/api/chat", { message: "x" }), (e) => e.status === 429 && e.retryAfter === 12);
});

test("an unreachable server is reported plainly", async () => {
  const { api } = make(() => { throw new TypeError("Failed to fetch"); });
  await assert.rejects(api.get("/api/me"), (e) => e.status === 0 && /cannot reach the server/i.test(e.message));
});

test("a request that takes too long is cut off with its own message", async () => {
  const { api } = make((_url, init) => new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })))), { timeoutMs: 20 });
  await assert.rejects(api.get("/api/me"), (e) => e.status === 0 && /took too long/i.test(e.message));
});

test("a success response that is not JSON is an error, not a crash", async () => {
  const { api } = make(() => new Response("<html>proxy page</html>", { status: 200, headers: { "content-type": "text/html" } }));
  await assert.rejects(api.get("/api/me"), (e) => e instanceof ApiError && /unexpected/i.test(e.message));
});

test("extra headers can be sent, and cannot replace the token or content type", async () => {
  const { api, fetchFn } = make(() => json({ ok: 1 }, 201));
  await api.post("/api/setup", { a: 1 }, { headers: { "X-Setup-Token": "abc", Authorization: "Bearer evil", "Content-Type": "text/plain" } });
  const { headers } = fetchFn.calls[0].init;
  assert.equal(headers["X-Setup-Token"], "abc");
  assert.equal(headers.Authorization, "Bearer tok123");
  assert.equal(headers["Content-Type"], "application/json");
});
