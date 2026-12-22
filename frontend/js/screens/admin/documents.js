// An administrator can upload a document for the whole institute or for any section.
import { targetsFor } from "../../documents.js";
import { documentsPanel } from "../../documents_panel.js";
import { h, render } from "../../ui.js";

export async function show({ api, content, toast }) {
  const [sections, levels, subjects, documents] = await Promise.all([api.get("/api/sections"), api.get("/api/levels"), api.get("/api/subjects"), api.get("/api/documents", { query: { limit: 1 } })]);
  const levelName = new Map(levels.map((l) => [l.id, l.name]));
  const targets = targetsFor({ sections: sections.map((s) => ({ id: s.id, level: levelName.get(s.level_id), name: s.name })), subjects, allowInstitute: true });
  render(
    content,
    h("h1", {}, "Documents"),
    documentsPanel({ api, toast, targets, maxBytes: documents.max_file_bytes }),
    h("p", { class: "muted" }, "Everything uploaded, by anyone, is listed under Uploads, where you can also remove a document. Questions the assistant could not answer are under Unanswered."),
  );
}
