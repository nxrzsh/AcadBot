import { homeFor } from "../access.js";
import { matchRoute } from "../router.js";
import { card, h, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { roleLabel } from "../format.js";

// Sends people to their own area. Until an area exists, shows a plain greeting instead.
export function show({ main, user, go, routes }) {
  const target = homeFor(user.role);
  if (target !== "/" && matchRoute(routes, target)) {
    go(target);
    return;
  }
  render(main, card(h("div", { class: "hero" }, pixelBot(), h("h1", {}, `Hello, ${user.name}`)), h("p", {}, `You are signed in as ${roleLabel(user.role)}.`)));
}
