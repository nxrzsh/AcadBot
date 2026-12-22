import { ApiError, createApi } from "./api.js";
import { createSession } from "./session.js";
import { buildShell } from "./shell.js";
import { h, render, button, notice } from "./ui.js";
import { pixelBot } from "./pixelbot.js";

const session = createSession();
const api = createApi({
  getToken: () => session.token(),
  onUnauthorized: () => {
    session.signOut();
    session.leaveNotice("Your session has ended. Please sign in again.");
  },
});

const app = document.getElementById("app");

async function loadInstitute() {
  try {
    return await api.get("/api/institute", { auth: false });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null; // not set up yet
    throw error;
  }
}

function applyInstitute(institute) {
  document.title = institute ? `${institute.name} · AcadBot` : "AcadBot";
  const icon = document.getElementById("favicon");
  if (icon && institute && institute.has_logo) icon.setAttribute("href", "/api/institute/logo");
}

async function start() {
  render(app, h("p", { class: "loading page" }, "Loading"));
  let institute;
  try {
    institute = await loadInstitute();
  } catch (error) {
    render(app, h("div", { class: "page page-narrow" }, notice("error", error.message), button("Try again", { onclick: start })));
    return;
  }
  applyInstitute(institute);
  const shell = buildShell({ institute, user: null, onSignOut: () => {} });
  render(
    shell.main,
    h(
      "section",
      { class: "card" },
      h("div", { class: "hero" }, pixelBot(), h("h1", {}, institute ? institute.name : "Welcome to AcadBot")),
      h("p", {}, institute ? "Sign-in is coming up next." : "This institute has not been set up yet."),
    ),
  );
  render(app, shell.root);
}

start();
