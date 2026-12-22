import { card, h, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { roleLabel } from "../format.js";

// Where people land until their own area exists.
export function show({ main, user }) {
  render(main, card(h("div", { class: "hero" }, pixelBot(), h("h1", {}, `Hello, ${user.name}`)), h("p", {}, `You are signed in as ${roleLabel(user.role)}.`)));
}
