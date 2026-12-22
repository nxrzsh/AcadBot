// The administrator's console: a list of sections on the left, the chosen one on the right.
import { h, render } from "../../ui.js";

const SECTIONS = [
  { id: "institute", label: "Institute", load: () => import("./institute.js") },
  { id: "structure", label: "Classes & subjects", load: () => import("./structure.js") },
  { id: "students", label: "Students", load: () => import("./students.js") },
  { id: "staff", label: "Staff", load: () => import("./staff.js") },
  { id: "attendance", label: "Attendance", load: () => import("./attendance.js") },
  { id: "documents", label: "Documents", load: () => import("./documents.js") },
  { id: "uploads", label: "Uploads", load: () => import("./uploads.js") },
  { id: "unanswered", label: "Unanswered", load: () => import("./unanswered.js") },
  { id: "ai", label: "AI assistant", load: () => import("./ai.js") },
];

export async function show(ctx) {
  const section = SECTIONS.find((s) => s.id === ctx.params.section);
  if (!section) {
    ctx.go("/admin/institute");
    return;
  }
  const content = h("div", { class: "admin-content" });
  const nav = h(
    "nav",
    { class: "admin-nav", "aria-label": "Administration" },
    h("ul", {}, SECTIONS.map((s) => h("li", {}, h("a", { href: `#/admin/${s.id}`, "aria-current": s.id === section.id ? "page" : null }, s.label)))),
  );
  render(ctx.main, h("div", { class: "admin-layout" }, nav, content));
  const screen = await section.load();
  await screen.show({ ...ctx, content });
}
