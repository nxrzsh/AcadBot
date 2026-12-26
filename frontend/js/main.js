import { ApiError, createApi } from "./api.js";
import { decide } from "./access.js";
import { fontFor } from "./font.js";
import { matchRoute, navigate, parseHash, startRouter } from "./router.js";
import { createSession } from "./session.js";
import { buildShell } from "./shell.js";
import { button, h, notice, render, toast } from "./ui.js";

const session = createSession();
const app = document.getElementById("app");

// Screens are loaded on demand, so the first page only downloads what it shows.
const ROUTES = [
  { pattern: "/", access: "any", load: () => import("./screens/home.js") },
  { pattern: "/setup", access: "setup", load: () => import("./screens/setup.js") },
  { pattern: "/login", access: "anon", load: () => import("./screens/login.js") },
  { pattern: "/signup", access: "anon", load: () => import("./screens/signup.js") },
  { pattern: "/password", access: "pending", load: () => import("./screens/password.js") },
  { pattern: "/chat", access: "student", load: () => import("./screens/chat.js") },
  { pattern: "/staff", access: "staff", load: () => import("./screens/staff.js") },
  { pattern: "/admin/:section", access: "admin", load: () => import("./screens/admin/index.js") },
];

const api = createApi({
  getToken: () => session.token(),
  onUnauthorized: () => {
    session.signOut();
    session.leaveNotice("Your session has ended. Please sign in again.");
    start();
  },
});

const state = { institute: null, user: null, shell: null, current: null };

async function loadInstitute() {
  try {
    return await api.get("/api/institute", { auth: false });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null; // not set up yet
    throw error;
  }
}

async function loadUser() {
  if (!session.token()) return null;
  try {
    return await api.get("/api/me");
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null; // onUnauthorized already signed out
    if (error instanceof ApiError && error.status === 403 && error.message === "must_change_password") {
      // The server hides everything else until the password is changed, so all we know is the login ID.
      const loginId = session.loginId() || "";
      return { login_id: loginId, name: loginId, title: "Password change needed", role: "pending", must_change_password: true };
    }
    throw error;
  }
}

function applyFont() {
  document.documentElement.dataset.font = fontFor({ institute: state.institute, user: state.user });
}

function applyInstitute(institute) {
  document.title = institute ? `${institute.name} · AcadBot` : "AcadBot";
  const icon = document.getElementById("favicon");
  if (icon) icon.setAttribute("href", institute && institute.has_logo ? "/api/institute/logo" : "data:,");
}

function signOut() {
  session.signOut();
  start();
}

function context() {
  return {
    api,
    session,
    institute: state.institute,
    user: state.user,
    main: state.shell.main,
    toast: (text, kind) => toast(state.shell.toasts, text, kind),
    reload: start,
    go: navigate,
    routes: ROUTES,
  };
}

async function show(route, params, query) {
  const main = state.shell.main;
  main.className = "page";
  render(main, h("p", { class: "loading" }, "Loading"));
  try {
    const screen = await route.load();
    main.className = "page";
    render(main);
    await screen.show({ ...context(), params, query });
    if (!main.contains(document.activeElement)) main.focus({ preventScroll: true }); // keep a field the screen focused itself
  } catch (error) {
    render(main, notice("error", error.message || "This page could not be shown."), button("Try again", { onclick: () => show(route, params, query) }));
  }
}

function onRoute({ path, query }) {
  if (!state.shell) return;
  const hit = matchRoute(ROUTES, path);
  const verdict = decide({ institute: state.institute, user: state.user, access: hit ? hit.route.access : null });
  if (verdict.redirect) {
    if (verdict.redirect !== path) navigate(verdict.redirect);
    else render(state.shell.main, notice("error", "This page is not available."));
    return;
  }
  show(hit.route, hit.params, query);
}

let routing = false;

async function start() {
  render(app, h("p", { class: "loading page" }, "Loading"));
  try {
    state.institute = await loadInstitute();
    state.user = state.institute ? await loadUser() : null;
  } catch (error) {
    render(app, h("div", { class: "page page-narrow" }, notice("error", error.message), button("Try again", { onclick: start })));
    return;
  }
  applyInstitute(state.institute);
  applyFont();
  state.shell = buildShell({ institute: state.institute, user: state.user, onSignOut: signOut });
  render(app, state.shell.root);
  if (!routing) {
    routing = true;
    startRouter(onRoute);
  } else {
    onRoute(parseHash(location.hash));
  }
}

start();
