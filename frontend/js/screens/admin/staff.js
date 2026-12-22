// Staff and administrator accounts, and which section and subject each teacher is assigned to.
import { button, card, confirmDialog, field, form, formDialog, h, render } from "../../ui.js";
import { makeTempPassword, required, tempPasswordProblem } from "../../validate.js";

const ROLES = [
  { value: "staff", label: "Teaching staff" },
  { value: "admin", label: "Administrator" },
];
const ROLE_LABEL = { staff: "Teaching staff", admin: "Administrator" };

const newTempPassword = () => makeTempPassword(crypto.getRandomValues(new Uint8Array(12)));

export async function show({ api, content, toast, institute, user }) {
  const titles = (await api.get(`/api/titles?institute_type=${encodeURIComponent(institute.institute_type)}`)).titles;
  const load = () => Promise.all([api.get("/api/admin/users"), api.get("/api/assignments"), api.get("/api/sections"), api.get("/api/levels"), api.get("/api/subjects")]);
  const redraw = async () => paint(...(await load()));

  async function change(work, done) {
    try {
      await work();
      if (done) toast(done);
    } catch (error) {
      toast(error.message, "error");
    }
    await redraw();
  }

  const titleField = (value) => ({ id: "title", label: "Title", value, list: "title-options", maxlength: 100, required: true, hint: "Pick one or type your own, for example Principal or HOD." });

  function addPerson() {
    formDialog({
      title: "Add a staff member",
      confirmLabel: "Create account",
      fields: [
        { id: "login_id", label: "Login ID", maxlength: 100, required: true, hint: "What they type to sign in, for example an employee number or email." },
        { id: "name", label: "Full name", maxlength: 200, required: true },
        { id: "role", label: "Account type", options: ROLES, value: "staff", hint: "Administrators can manage everything on this page. Both can upload attendance for their own sections." },
        titleField(titles[0] || ""),
        { id: "password", label: "Temporary password", value: newTempPassword(), maxlength: 72, required: true, hint: "Give this to them. They must choose their own password the first time they sign in." },
      ],
      async onSubmit(v) {
        const problem = required(v.login_id, "The login ID") || required(v.name, "The name") || required(v.title, "The title") || tempPasswordProblem(v.password);
        if (problem) throw new Error(problem);
        await api.post("/api/admin/users", { login_id: v.login_id.trim(), name: v.name.trim(), role: v.role, title: v.title.trim(), password: v.password });
        toast("Account created. Pass the temporary password on to them.");
        await redraw();
      },
    });
  }

  function editPerson(person) {
    formDialog({
      title: `Edit ${person.name}`,
      fields: [
        { id: "name", label: "Full name", value: person.name, maxlength: 200, required: true },
        { id: "role", label: "Account type", options: ROLES, value: person.role },
        titleField(person.title || ""),
      ],
      async onSubmit(v) {
        const problem = required(v.name, "The name") || required(v.title, "The title");
        if (problem) throw new Error(problem);
        await api.patch(`/api/admin/users/${person.id}`, { name: v.name.trim(), role: v.role, title: v.title.trim() });
        toast("Saved.");
        await redraw();
      },
    });
  }

  function resetPassword(person) {
    formDialog({
      title: `Reset password for ${person.name}`,
      confirmLabel: "Reset password",
      fields: [{ id: "temporary_password", label: "Temporary password", value: newTempPassword(), maxlength: 72, required: true, hint: "They are signed out and must choose a new password at their next sign-in." }],
      async onSubmit(v) {
        const problem = tempPasswordProblem(v.temporary_password);
        if (problem) throw new Error(problem);
        await api.post(`/api/admin/users/${person.id}/reset-password`, { temporary_password: v.temporary_password });
        toast("Password reset. Pass the temporary password on to them.");
      },
    });
  }

  async function setActive(person, active) {
    if (!active) {
      const yes = await confirmDialog({ title: `Turn off ${person.name}'s account?`, body: "They will no longer be able to sign in. Their uploads are kept. You can turn the account back on at any time.", confirmLabel: "Turn off", danger: true });
      if (!yes) return;
    }
    await change(() => api.patch(`/api/admin/users/${person.id}`, { is_active: active }), active ? "Account turned on." : "Account turned off.");
  }

  function peopleTable(people) {
    const rows = people.map((p) =>
      h(
        "tr",
        {},
        h("td", {}, p.name, p.id === user.id ? h("span", { class: "badge" }, "you") : null),
        h("td", {}, p.login_id),
        h("td", {}, p.title || ""),
        h("td", {}, ROLE_LABEL[p.role] || p.role),
        h("td", {}, h("span", { class: p.is_active ? "badge" : "badge badge-off" }, p.is_active ? "Active" : "Turned off")),
        h(
          "td",
          {},
          h(
            "div",
            { class: "actions" },
            button("Edit", { variant: "quiet", small: true, "aria-label": `Edit ${p.name}`, onclick: () => editPerson(p) }),
            button("Reset password", { variant: "quiet", small: true, "aria-label": `Reset password for ${p.name}`, onclick: () => resetPassword(p) }),
            p.is_active
              ? button("Turn off", { variant: "danger", small: true, "aria-label": `Turn off ${p.name}`, onclick: () => setActive(p, false) })
              : button("Turn on", { variant: "quiet", small: true, "aria-label": `Turn on ${p.name}`, onclick: () => setActive(p, true) }),
          ),
        ),
      ),
    );
    return h(
      "div",
      { class: "table-wrap" },
      h("table", { class: "data" }, h("thead", {}, h("tr", {}, ["Name", "Login ID", "Title", "Type", "Status", "Actions"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows)),
    );
  }

  function assignmentCard(people, assignments, sections, levels, subjects) {
    const teachers = people.filter((p) => p.role === "staff" && p.is_active);
    const levelName = new Map(levels.map((l) => [l.id, l.name]));
    const staffSel = field({ id: "as-staff", label: "Teacher", options: [{ value: "", label: "Choose…" }, ...teachers.map((p) => ({ value: p.id, label: `${p.name} (${p.title || "staff"})` }))] });
    const sectionSel = field({ id: "as-section", label: `${institute.term_label[0].toUpperCase()}${institute.term_label.slice(1)} and section`, options: [{ value: "", label: "Choose…" }, ...sections.map((s) => ({ value: s.id, label: `${levelName.get(s.level_id)}, section ${s.name}` }))] });
    const subjectSel = field({ id: "as-subject", label: "Subject", options: [{ value: "", label: "Choose…" }, ...subjects.map((s) => ({ value: s.id, label: s.name }))] });
    const addForm = form({
      submitLabel: "Assign",
      children: [h("div", { class: "row" }, staffSel.el, sectionSel.el, subjectSel.el)],
      async onSubmit() {
        if (!staffSel.input.value || !sectionSel.input.value || !subjectSel.input.value) throw new Error("Choose a teacher, a section and a subject.");
        await api.post("/api/assignments", { staff_id: Number(staffSel.input.value), section_id: Number(sectionSel.input.value), subject_id: Number(subjectSel.input.value) });
        toast("Assigned.");
        await redraw();
      },
    });
    const table = assignments.length
      ? h(
          "div",
          { class: "table-wrap" },
          h(
            "table",
            { class: "data" },
            h("thead", {}, h("tr", {}, ["Teacher", institute.term_label[0].toUpperCase() + institute.term_label.slice(1), "Section", "Subject", "Actions"].map((t) => h("th", { scope: "col" }, t)))),
            h(
              "tbody",
              {},
              assignments.map((a) =>
                h(
                  "tr",
                  {},
                  h("td", {}, `${a.staff_name}${a.staff_title ? ` (${a.staff_title})` : ""}`),
                  h("td", {}, a.level_name),
                  h("td", {}, a.section_name),
                  h("td", {}, a.subject_name),
                  h(
                    "td",
                    {},
                    button("Remove", {
                      variant: "danger",
                      small: true,
                      "aria-label": `Remove ${a.staff_name} from ${a.subject_name}, ${a.level_name} section ${a.section_name}`,
                      async onclick() {
                        const yes = await confirmDialog({ title: "Remove this assignment?", body: `${a.staff_name} will no longer teach ${a.subject_name} to ${a.level_name}, section ${a.section_name}, and can no longer upload attendance for it.`, confirmLabel: "Remove", danger: true });
                        if (yes) await change(() => api.delete(`/api/assignments/${a.id}`), "Assignment removed.");
                      },
                    }),
                  ),
                ),
              ),
            ),
          ),
        )
      : h("p", { class: "muted" }, "No assignments yet. A teacher can only upload attendance for the sections and subjects assigned here, and students see them as that subject's teacher.");
    const needs = !teachers.length ? h("p", { class: "muted" }, "Add an active teaching staff account first.") : !sections.length || !subjects.length ? h("p", { class: "muted" }, "Create sections and subjects first, under Classes & subjects.") : null;
    return card(h("h2", {}, "Teaching assignments"), table, needs || addForm);
  }

  function paint(users, assignments, sections, levels, subjects) {
    const people = users.filter((u) => u.role !== "student");
    render(
      content,
      h("h1", {}, "Staff"),
      h("datalist", { id: "title-options" }, titles.map((t) => h("option", { value: t }))),
      card(h("h2", {}, "Accounts"), people.length ? peopleTable(people) : h("p", { class: "muted" }, "No staff yet."), button("Add a staff member", { onclick: addPerson })),
      assignmentCard(people, assignments, sections, levels, subjects),
    );
  }

  await redraw();
}
