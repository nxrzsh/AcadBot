// An administrator can upload attendance for any section and subject.
import { attendancePanel } from "../../attendance_panel.js";
import { h, render } from "../../ui.js";

export async function show({ api, content, toast }) {
  const [sections, levels, subjects] = await Promise.all([api.get("/api/sections"), api.get("/api/levels"), api.get("/api/subjects")]);
  const levelName = new Map(levels.map((l) => [l.id, l.name]));
  const targets = sections.flatMap((s) => subjects.map((sub) => ({ section_id: s.id, subject_id: sub.id, label: `${levelName.get(s.level_id)}, section ${s.name} · ${sub.name}` })));
  render(
    content,
    h("h1", {}, "Attendance"),
    targets.length ? attendancePanel({ api, toast, targets }) : h("p", { class: "muted" }, "Create at least one section and one subject first, under Classes & subjects."),
    h("p", { class: "muted" }, "Everything uploaded, by anyone, is listed under Uploads."),
  );
}
