// The teacher's console: upload attendance for the sections they teach, and see their own uploads.
import { button, card, h, render } from "../ui.js";
import { attendancePanel } from "../attendance_panel.js";
import { pageInfo } from "../paging.js";
import { uploadsTable } from "../uploads_view.js";

const PAGE_SIZE = 50;

export async function show({ api, main, toast }) {
  const assignments = await api.get("/api/me/assignments");
  const listBox = h("div", { class: "result-box", "aria-live": "polite" });
  const state = { offset: 0 };

  async function loadUploads() {
    const data = await api.get(`/api/me/uploads?limit=${PAGE_SIZE}&offset=${state.offset}`);
    const page = pageInfo({ total: data.total, offset: state.offset, limit: PAGE_SIZE });
    if (page.offset !== state.offset && data.items.length === 0 && data.total > 0) {
      state.offset = page.offset;
      return loadUploads();
    }
    render(
      listBox,
      data.total === 0 ? h("p", { class: "muted" }, "You have not uploaded anything yet.") : uploadsTable(data.items, { showUploader: false }),
      data.total > PAGE_SIZE
        ? h(
            "div",
            { class: "actions pager" },
            button("Previous", { variant: "quiet", small: true, disabled: !page.hasPrev, onclick: () => { state.offset = page.prevOffset; return loadUploads(); } }),
            h("span", { class: "muted" }, page.label),
            button("Next", { variant: "quiet", small: true, disabled: !page.hasNext, onclick: () => { state.offset = page.nextOffset; return loadUploads(); } }),
          )
        : null,
    );
  }

  const targets = assignments.map((a) => ({ section_id: a.section_id, subject_id: a.subject_id, label: `${a.level_name}, section ${a.section_name} · ${a.subject_name}` }));
  const upload = targets.length
    ? attendancePanel({ api, toast, targets, onSaved: () => { state.offset = 0; return loadUploads(); } })
    : card(h("h2", {}, "Upload attendance"), h("p", { class: "muted" }, "You are not assigned to any section and subject yet. Ask your administrator to assign you, then you can upload attendance here."));

  render(main, h("div", { class: "page-staff" }, h("h1", {}, "Attendance"), upload, card(h("h2", {}, "Your uploads"), listBox)));
  await loadUploads();
}
