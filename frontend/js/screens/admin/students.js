// Student list import (preview, then confirm), and the list of students with delete.
import { button, card, field, form, formDialog, h, notice, render } from "../../ui.js";
import { plural } from "../../format.js";
import { pageInfo } from "../../paging.js";
import { csvFileProblem } from "../../validate.js";
import { resetPasswordDialog } from "./password_dialog.js";

const PAGE_SIZE = 50;

export async function show({ api, content, toast, institute }) {
  const term = institute.term_label;
  const state = { q: "", sectionId: "", offset: 0 };

  // ---- Import -------------------------------------------------------------------------------
  const fileInput = h("input", { type: "file", id: "csv-file", accept: ".csv,text/csv", class: "input" });
  const previewBox = h("div", { class: "result-box", "aria-live": "polite" });
  let previewed = null; // { file, digest } of the last clean preview

  function showPreview(result, file) {
    previewed = null;
    const lines = [
      h("p", {}, `${plural(result.total_rows, "row", "rows")} in the file: `, h("strong", {}, `${plural(result.to_create, "new student", "new students")}`), `, ${plural(result.to_update, "existing student", "existing students")} updated.`),
    ];
    if (result.levels_to_create || result.sections_to_create) {
      lines.push(h("p", {}, `This will also create ${plural(result.levels_to_create, term, `${term}s`)} and ${plural(result.sections_to_create, "section", "sections")}.`));
    }
    if (result.error_count) {
      const shown = result.errors.length;
      lines.push(
        notice("error", `${plural(result.error_count, "row has", "rows have")} a problem. Nothing was imported. Fix the file and check it again.`),
        h(
          "div",
          { class: "table-wrap" },
          h("table", { class: "data" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Row"), h("th", { scope: "col" }, "Problem"))), h("tbody", {}, result.errors.map((e) => h("tr", {}, h("td", {}, String(e.row)), h("td", {}, e.message))))),
        ),
      );
      if (shown < result.error_count) lines.push(h("p", { class: "muted" }, `Showing the first ${shown} of ${result.error_count} problems.`));
    } else if (result.total_rows === 0) {
      lines.push(notice("error", "The file has no student rows."));
    } else {
      previewed = { file, digest: result.file_sha256 };
      lines.push(
        notice("ok", "No problems found. Nothing has been saved yet."),
        h("div", { class: "actions" }, button(`Import ${plural(result.total_rows, "student", "students")}`, { onclick: confirmImport })),
      );
    }
    previewBox.replaceChildren(...lines);
  }

  async function confirmImport(event) {
    if (!previewed) return;
    const trigger = event.currentTarget;
    trigger.disabled = true;
    try {
      const body = new FormData();
      body.append("file", previewed.file);
      body.append("file_sha256", previewed.digest);
      const done = await api.upload("POST", "/api/admin/imports/confirm", body);
      previewed = null;
      fileInput.value = "";
      previewBox.replaceChildren(notice("ok", `Imported: ${plural(done.created, "student", "students")} created, ${done.updated} updated.`));
      toast("Student list imported.");
      await refreshSectionOptions();
      await loadStudents();
    } catch (error) {
      trigger.disabled = false;
      previewBox.replaceChildren(notice("error", error.message));
    }
  }

  const importForm = form({
    submitLabel: "Check the file",
    children: [h("div", { class: "field" }, h("label", { for: "csv-file" }, "Student list (CSV)"), fileInput, h("small", { class: "hint" }, "Up to 2 MB and 5000 rows. Checking only reads the file; nothing is saved until you confirm."))],
    async onSubmit() {
      const file = fileInput.files[0];
      const problem = csvFileProblem(file);
      if (problem) throw new Error(problem);
      previewBox.replaceChildren(h("p", { class: "loading" }, "Checking the file"));
      const body = new FormData();
      body.append("file", file);
      try {
        showPreview(await api.upload("POST", "/api/admin/imports/preview", body), file);
      } catch (error) {
        previewBox.replaceChildren();
        throw error;
      }
    },
  });
  fileInput.addEventListener("change", () => {
    previewed = null;
    previewBox.replaceChildren();
  });

  const format = card(
    h("h2", {}, "Import students"),
    h("p", {}, "One row per student. The first row must name the columns:"),
    h("p", { class: "code" }, "student_id, name, level, section, password"),
    h("ul", { class: "subject-list" }, [
      h("li", {}, `level is the ${term}, for example “${term === "semester" ? "Semester 1" : "Class 1"}”. A ${term} or section that does not exist yet is created.`),
      h("li", {}, "password is the temporary password you hand to the student. They must change it the first time they sign in. It can be left blank for a student who already has an account."),
      h("li", {}, "A student_id that already exists is updated (name and section), so you can re-import a corrected list."),
    ]),
    importForm,
    previewBox,
  );

  // ---- List ---------------------------------------------------------------------------------
  const listBox = h("div");
  const search = field({ id: "stu-q", label: "Search by name or ID", maxlength: 100 });
  const sectionFilter = field({ id: "stu-section", label: `${term[0].toUpperCase()}${term.slice(1)} and section`, options: [{ value: "", label: "All" }] });

  // An import can create new classes and sections, so the filter is rebuilt from the server after it.
  async function refreshSectionOptions() {
    const [levels, sections] = await Promise.all([api.get("/api/levels"), api.get("/api/sections")]);
    const levelName = new Map(levels.map((l) => [l.id, l.name]));
    const chosen = sectionFilter.input.value;
    render(
      sectionFilter.input,
      h("option", { value: "" }, "All"),
      ...sections.map((s) => h("option", { value: String(s.id), selected: String(s.id) === chosen }, `${levelName.get(s.level_id)}, section ${s.name}`)),
    );
  }
  const filterForm = form({
    submitLabel: "Search",
    children: [h("div", { class: "row" }, search.el, sectionFilter.el)],
    async onSubmit() {
      state.q = search.input.value.trim();
      state.sectionId = sectionFilter.input.value;
      state.offset = 0;
      await loadStudents();
    },
  });

  function deleteStudent(student) {
    formDialog({
      title: `Delete ${student.name}?`,
      confirmLabel: "Delete permanently",
      fields: [{ id: "typed", label: `Type ${student.login_id} to confirm`, maxlength: 100, required: true, hint: "This deletes their account, their attendance and their chat history. It cannot be undone." }],
      async onSubmit({ typed }) {
        if (typed.trim().toLowerCase() !== student.login_id.trim().toLowerCase()) throw new Error("That does not match the student's ID.");
        await api.delete(`/api/admin/students/${student.id}?confirm=${encodeURIComponent(typed.trim())}`);
        toast("Student deleted.");
        await loadStudents();
      },
    });
  }

  async function loadStudents() {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(state.offset) });
    if (state.q) params.set("q", state.q);
    if (state.sectionId) params.set("section_id", state.sectionId);
    const data = await api.get(`/api/admin/students?${params}`);
    const page = pageInfo({ total: data.total, offset: state.offset, limit: PAGE_SIZE });
    if (page.offset !== state.offset && data.items.length === 0 && data.total > 0) {
      state.offset = page.offset; // the last page emptied out after a delete; show the one before it
      return loadStudents();
    }
    const rows = data.items.map((s) =>
      h(
        "tr",
        {},
        h("td", {}, s.login_id),
        h("td", {}, s.name),
        h("td", {}, s.level_name),
        h("td", {}, s.section_name),
        h("td", {}, h("span", { class: s.is_active ? "badge" : "badge badge-off" }, s.is_active ? "Active" : "Turned off")),
        h(
          "td",
          {},
          h(
            "div",
            { class: "actions" },
            button("Reset password", { variant: "quiet", small: true, "aria-label": `Reset password for ${s.name}`, onclick: () => resetPasswordDialog({ api, toast, person: s, institute }) }),
            button("Delete", { variant: "danger", small: true, "aria-label": `Delete ${s.name}`, onclick: () => deleteStudent(s) }),
          ),
        ),
      ),
    );
    render(
      listBox,
      data.total === 0
        ? h("p", { class: "muted" }, state.q || state.sectionId ? "No students match that search." : "No students yet. Import a list above.")
        : h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, ["Student ID", "Name", term[0].toUpperCase() + term.slice(1), "Section", "Status", "Actions"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows))),
      h(
        "div",
        { class: "actions pager" },
        button("Previous", { variant: "quiet", small: true, onclick: () => { state.offset = page.prevOffset; return loadStudents(); }, disabled: !page.hasPrev }),
        h("span", { class: "muted", "aria-live": "polite" }, page.label),
        button("Next", { variant: "quiet", small: true, onclick: () => { state.offset = page.nextOffset; return loadStudents(); }, disabled: !page.hasNext }),
      ),
    );
  }

  render(content, h("h1", {}, "Students"), format, card(h("h2", {}, "All students"), filterForm, listBox));
  await Promise.all([refreshSectionOptions(), loadStudents()]);
}
