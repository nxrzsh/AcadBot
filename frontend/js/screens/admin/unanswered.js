// What the assistant could not answer, across the whole institute.
import { unansweredPanel } from "../../unanswered_view.js";
import { h, render } from "../../ui.js";

export async function show({ api, content, toast }) {
  const [sections, levels] = await Promise.all([api.get("/api/sections"), api.get("/api/levels")]);
  const levelName = new Map(levels.map((l) => [l.id, l.name]));
  const panel = unansweredPanel({ api, toast, sections: sections.map((s) => ({ id: s.id, label: `${levelName.get(s.level_id)}, section ${s.name}` })) });
  render(content, h("h1", {}, "Unanswered"), panel.el, h("p", { class: "muted" }, "Questions from small sections are shown here without a section, so nobody can tell who asked."));
  await panel.load();
}
