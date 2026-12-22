// Levels (classes, semesters...), their sections, and the list of subjects.
import { button, card, confirmDialog, field, form, formDialog, h, render } from "../../ui.js";
import { required } from "../../validate.js";

export async function show({ api, content, toast, institute }) {
  const load = () => Promise.all([api.get("/api/levels"), api.get("/api/sections"), api.get("/api/subjects")]);

  // Runs a change, tells the person how it went, then redraws from fresh data.
  async function change(work, done) {
    try {
      await work();
      if (done) toast(done);
    } catch (error) {
      toast(error.message, "error");
    }
    paint(...(await load()));
  }

  async function removeWithConfirm(what, name, work) {
    const yes = await confirmDialog({ title: `Delete ${what}?`, body: `“${name}” will be deleted. This cannot be undone.`, confirmLabel: "Delete", danger: true });
    if (yes) await change(work, `${what[0].toUpperCase()}${what.slice(1)} deleted.`);
  }

  function rename(what, current, send) {
    formDialog({
      title: `Rename ${what}`,
      fields: [{ id: "name", label: "Name", value: current, maxlength: 100, required: true }],
      confirmLabel: "Rename",
      async onSubmit({ name }) {
        const problem = required(name, "The name");
        if (problem) throw new Error(problem);
        await send(name.trim());
        toast("Renamed.");
        paint(...(await load()));
      },
    });
  }

  function addForm(label, submitLabel, onAdd) {
    const name = field({ label, id: `add-${Math.random().toString(36).slice(2, 8)}`, maxlength: 100 });
    return form({
      submitLabel,
      children: [name.el],
      async onSubmit() {
        const problem = required(name.input.value, "The name");
        if (problem) throw new Error(problem);
        await onAdd(name.input.value.trim());
        name.input.value = "";
        toast("Added.");
        paint(...(await load()));
      },
    });
  }

  function levelBlock(level, sections) {
    return h(
      "div",
      { class: "att-item" },
      h("h3", {}, level.name),
      sections.length
        ? h(
            "ul",
            { class: "subject-list" },
            sections.map((s) =>
              h(
                "li",
                {},
                h("strong", {}, `Section ${s.name}`),
                ` · ${s.student_count} ${s.student_count === 1 ? "student" : "students"} `,
                button("Rename", { variant: "quiet", small: true, "aria-label": `Rename section ${s.name} of ${level.name}`, onclick: () => rename("section", s.name, (name) => api.patch(`/api/sections/${s.id}`, { name })) }),
                " ",
                button("Delete", { variant: "danger", small: true, "aria-label": `Delete section ${s.name} of ${level.name}`, onclick: () => removeWithConfirm("section", `${level.name}, section ${s.name}`, () => api.delete(`/api/sections/${s.id}`)) }),
              ),
            ),
          )
        : h("p", { class: "muted" }, "No sections yet."),
      addForm("New section name", "Add section", (name) => api.post("/api/sections", { level_id: level.id, name })),
      h(
        "div",
        { class: "actions" },
        button("Rename this " + institute.term_label, { variant: "quiet", small: true, onclick: () => rename(institute.term_label, level.name, (name) => api.patch(`/api/levels/${level.id}`, { name })) }),
        button("Delete this " + institute.term_label, { variant: "danger", small: true, onclick: () => removeWithConfirm(institute.term_label, level.name, () => api.delete(`/api/levels/${level.id}`)) }),
      ),
    );
  }

  function subjectRow(subject) {
    return h(
      "tr",
      {},
      h("td", {}, subject.name),
      h("td", {}, subject.code || ""),
      h(
        "td",
        {},
        button("Edit", {
          variant: "quiet",
          small: true,
          "aria-label": `Edit ${subject.name}`,
          onclick: () =>
            formDialog({
              title: "Edit subject",
              fields: [
                { id: "name", label: "Name", value: subject.name, maxlength: 100, required: true },
                { id: "code", label: "Code (optional)", value: subject.code || "", maxlength: 30 },
              ],
              async onSubmit({ name, code }) {
                const problem = required(name, "The name");
                if (problem) throw new Error(problem);
                await api.patch(`/api/subjects/${subject.id}`, { name: name.trim(), code: code.trim() || null });
                toast("Saved.");
                paint(...(await load()));
              },
            }),
        }),
        " ",
        button("Delete", { variant: "danger", small: true, "aria-label": `Delete ${subject.name}`, onclick: () => removeWithConfirm("subject", subject.name, () => api.delete(`/api/subjects/${subject.id}`)) }),
      ),
    );
  }

  function subjectForm() {
    const name = field({ label: "Subject name", id: "new-subject-name", maxlength: 100, required: true });
    const code = field({ label: "Code (optional)", id: "new-subject-code", maxlength: 30 });
    return form({
      submitLabel: "Add subject",
      children: [h("div", { class: "row" }, name.el, code.el)],
      async onSubmit() {
        const problem = required(name.input.value, "The subject name");
        if (problem) throw new Error(problem);
        await api.post("/api/subjects", { name: name.input.value.trim(), code: code.input.value.trim() || null });
        toast("Subject added.");
        paint(...(await load()));
      },
    });
  }

  function paint(levels, sections, subjects) {
    const byLevel = (id) => sections.filter((s) => s.level_id === id);
    render(
      content,
      h("h1", {}, "Classes and subjects"),
      card(
        h("h2", {}, `Your ${institute.term_label}s and their sections`),
        h("p", { class: "muted" }, "Students are placed in a section. Teachers are assigned to a section and a subject."),
        levels.length ? levels.map((l) => levelBlock(l, byLevel(l.id))) : h("p", { class: "muted" }, `No ${institute.term_label}s yet. Add the first one below, or import your student list and they are created for you.`),
        h("h3", {}, `Add a ${institute.term_label}`),
        addForm(`Name, for example “${institute.term_label === "semester" ? "Semester 1" : "Class 1"}”`, `Add ${institute.term_label}`, (name) => api.post("/api/levels", { name })),
      ),
      card(
        h("h2", {}, "Subjects"),
        subjects.length
          ? h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Name"), h("th", { scope: "col" }, "Code"), h("th", { scope: "col" }, "Actions"))), h("tbody", {}, subjects.map(subjectRow))))
          : h("p", { class: "muted" }, "No subjects yet."),
        subjectForm(),
      ),
    );
  }

  paint(...(await load()));
}
