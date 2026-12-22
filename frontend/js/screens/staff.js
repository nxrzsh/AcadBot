// The teacher's console: upload attendance and documents for the sections they teach, see their own
// uploads, and see the questions the assistant could not answer for those sections.
import { attendancePanel } from "../attendance_panel.js";
import { targetsFor } from "../documents.js";
import { documentsPanel } from "../documents_panel.js";
import { unansweredPanel } from "../unanswered_view.js";
import { uploadsList } from "../uploads_list.js";
import { card, h, render } from "../ui.js";

export async function show({ api, institute, main, toast }) {
  const [assignments, documents] = await Promise.all([api.get("/api/me/assignments"), api.get("/api/documents", { query: { limit: 1 } })]);
  const uploads = uploadsList({ api, toast, path: "/api/me/uploads", showUploader: false, emptyText: () => "You have not uploaded anything yet." });
  const unanswered = unansweredPanel({ api, toast });

  const attendanceTargets = assignments.map((a) => ({ section_id: a.section_id, subject_id: a.subject_id, label: `${a.level_name}, section ${a.section_name} · ${a.subject_name}` }));
  const attendance = attendanceTargets.length
    ? attendancePanel({ api, toast, targets: attendanceTargets, onSaved: uploads.firstPage })
    : card(h("h2", {}, "Upload attendance"), h("p", { class: "muted" }, "You are not assigned to any section and subject yet. Ask your administrator to assign you, then you can upload attendance here."));

  const documentTargets = targetsFor({ assignments, allowInstitute: institute.staff_can_upload_institute_docs });
  const documentCard = documentTargets.length
    ? documentsPanel({ api, toast, targets: documentTargets, maxBytes: documents.max_file_bytes, onSaved: uploads.firstPage })
    : card(h("h2", {}, "Upload a document"), h("p", { class: "muted" }, "You are not assigned to any section yet, and institute-wide uploads are switched off for teaching staff. Ask your administrator to assign you."));

  render(
    main,
    h("div", { class: "page-staff" }, h("h1", {}, "Teaching"), attendance, documentCard, card(h("h2", {}, "Your uploads"), uploads.el), unanswered.el),
  );
  await Promise.all([uploads.firstPage(), unanswered.load()]);
}
