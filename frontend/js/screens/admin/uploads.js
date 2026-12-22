// What has been uploaded, by whom, for which section and subject.
import { button, card, field, form, h, render } from "../../ui.js";
import { pageInfo } from "../../paging.js";
import { dateRangeProblem } from "../../validate.js";
import { uploadsTable } from "../../uploads_view.js";

const PAGE_SIZE = 50;

export async function show({ api, content, institute }) {
  const [users, sections, levels, subjects] = await Promise.all([api.get("/api/admin/users"), api.get("/api/sections"), api.get("/api/levels"), api.get("/api/subjects")]);
  const levelName = new Map(levels.map((l) => [l.id, l.name]));
  const all = (label) => ({ value: "", label });

  const uploader = field({ id: "up-who", label: "Uploaded by", options: [all("Anyone"), ...users.filter((u) => u.role !== "student").map((u) => ({ value: u.id, label: `${u.name}${u.title ? ` (${u.title})` : ""}` }))] });
  const section = field({ id: "up-section", label: `${institute.term_label[0].toUpperCase()}${institute.term_label.slice(1)} and section`, options: [all("All"), ...sections.map((s) => ({ value: s.id, label: `${levelName.get(s.level_id)}, section ${s.name}` }))] });
  const subject = field({ id: "up-subject", label: "Subject", options: [all("All"), ...subjects.map((s) => ({ value: s.id, label: s.name }))] });
  const since = field({ id: "up-since", label: "Uploaded from", type: "date" });
  const until = field({ id: "up-until", label: "Uploaded until", type: "date" });

  const state = { offset: 0, params: new URLSearchParams() };
  const listBox = h("div", { class: "result-box", "aria-live": "polite" });

  async function load() {
    const params = new URLSearchParams(state.params);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.offset));
    const data = await api.get(`/api/admin/uploads?${params}`);
    const page = pageInfo({ total: data.total, offset: state.offset, limit: PAGE_SIZE });
    if (page.offset !== state.offset && data.items.length === 0 && data.total > 0) {
      state.offset = page.offset;
      return load();
    }
    listBox.replaceChildren(
      data.total === 0 ? h("p", { class: "muted" }, state.params.toString() ? "No uploads match those filters." : "Nothing has been uploaded yet.") : uploadsTable(data.items, { showUploader: true }),
      data.total === 0
        ? null
        : data.total > PAGE_SIZE
        ? h(
            "div",
            { class: "actions pager" },
            button("Previous", { variant: "quiet", small: true, disabled: !page.hasPrev, onclick: () => { state.offset = page.prevOffset; return load(); } }),
            h("span", { class: "muted" }, page.label),
            button("Next", { variant: "quiet", small: true, disabled: !page.hasNext, onclick: () => { state.offset = page.nextOffset; return load(); } }),
          )
        : h("p", { class: "muted" }, page.label),
    );
  }

  const filters = form({
    submitLabel: "Show",
    children: [h("div", { class: "row" }, uploader.el, section.el, subject.el), h("div", { class: "row" }, since.el, until.el)],
    async onSubmit() {
      const problem = dateRangeProblem(since.input.value, until.input.value);
      if (problem) throw new Error(problem);
      const params = new URLSearchParams();
      for (const [key, input] of [["uploader_id", uploader.input], ["section_id", section.input], ["subject_id", subject.input], ["since", since.input], ["until", until.input]]) {
        if (input.value) params.set(key, input.value);
      }
      state.params = params;
      state.offset = 0;
      await load();
    },
  });

  render(content, h("h1", {}, "Uploads"), card(h("h2", {}, "Attendance uploads"), h("p", { class: "muted" }, "Newest first. Documents will appear here once document uploads are available."), filters, listBox));
  await load();
}
