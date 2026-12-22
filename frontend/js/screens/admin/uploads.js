// What has been uploaded, by whom, for which section and subject.
import { card, field, form, h, render } from "../../ui.js";
import { dateRangeProblem } from "../../validate.js";
import { uploadsList } from "../../uploads_list.js";

export async function show({ api, content, institute, toast }) {
  const [users, sections, levels, subjects] = await Promise.all([api.get("/api/admin/users"), api.get("/api/sections"), api.get("/api/levels"), api.get("/api/subjects")]);
  const levelName = new Map(levels.map((l) => [l.id, l.name]));
  const all = (label) => ({ value: "", label });

  const uploader = field({ id: "up-who", label: "Uploaded by", options: [all("Anyone"), ...users.filter((u) => u.role !== "student").map((u) => ({ value: u.id, label: `${u.name}${u.title ? ` (${u.title})` : ""}` }))] });
  const section = field({ id: "up-section", label: `${institute.term_label[0].toUpperCase()}${institute.term_label.slice(1)} and section`, options: [all("All"), ...sections.map((s) => ({ value: s.id, label: `${levelName.get(s.level_id)}, section ${s.name}` }))] });
  const subject = field({ id: "up-subject", label: "Subject", options: [all("All"), ...subjects.map((s) => ({ value: s.id, label: s.name }))] });
  const kind = field({ id: "up-kind", label: "Type", options: [all("Attendance and documents"), { value: "attendance", label: "Attendance only" }, { value: "document", label: "Documents only" }] });
  const since = field({ id: "up-since", label: "Uploaded from", type: "date" });
  const until = field({ id: "up-until", label: "Uploaded until", type: "date" });

  const list = uploadsList({ api, toast, path: "/api/admin/uploads", showUploader: true, emptyText: (filtered) => (filtered ? "No uploads match those filters." : "Nothing has been uploaded yet.") });

  const filters = form({
    submitLabel: "Show",
    children: [h("div", { class: "row" }, uploader.el, section.el, subject.el), h("div", { class: "row" }, kind.el, since.el, until.el)],
    async onSubmit() {
      const problem = dateRangeProblem(since.input.value, until.input.value);
      if (problem) throw new Error(problem);
      const params = new URLSearchParams();
      for (const [key, input] of [["uploader_id", uploader.input], ["section_id", section.input], ["subject_id", subject.input], ["kind", kind.input], ["since", since.input], ["until", until.input]]) {
        if (input.value) params.set(key, input.value);
      }
      await list.filter(params);
    },
  });

  render(content, h("h1", {}, "Uploads"), card(h("h2", {}, "Attendance and documents"), h("p", { class: "muted" }, "Newest first. Removing a document stops the assistant using it at once; the row stays here so there is a record."), filters, list.el));
  await list.reload();
}
