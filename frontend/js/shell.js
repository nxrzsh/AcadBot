// The frame around every screen: header with the institute's name and logo, who is signed in, footer.
import { h, button } from "./ui.js";
import { roleLabel } from "./format.js";

export function buildShell({ institute, user, onSignOut }) {
  const brand = h(
    "div",
    { class: "brand" },
    institute && institute.has_logo ? h("img", { class: "brand-logo", src: "/api/institute/logo", alt: "" }) : null,
    h("span", { class: "brand-name" }, institute ? institute.name : "AcadBot"),
  );
  const who = user
    ? h(
        "div",
        { class: "who" },
        h("div", { class: "who-text" }, user.name, h("span", { class: "who-title" }, user.title || roleLabel(user.role))),
        button("Sign out", { variant: "quiet", small: true, onclick: onSignOut }),
      )
    : null;
  const main = h("main", { id: "main", class: "page", tabindex: "-1" });
  const toasts = h("div", { class: "toasts", "aria-live": "polite" });
  const root = h(
    "div",
    { class: "app" },
    h(
      "a",
      {
        class: "skip-link",
        href: "#main",
        // The address bar's # part is the router's, so move focus by hand instead of following the link.
        onclick: (event) => {
          event.preventDefault();
          main.focus();
        },
      },
      "Skip to content",
    ),
    h("header", { class: "app-header" }, brand, who),
    main,
    h("footer", { class: "app-footer" }, "Powered by AcadBot"),
    toasts,
  );
  return { root, main, toasts };
}
