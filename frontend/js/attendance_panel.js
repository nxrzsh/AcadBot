// Upload attendance for one section and subject: choose, check (nothing saved), then confirm.
// Shared by the teacher's console and the administrator's console.
import { attendancePreviewText, plural, shortDate } from "./format.js";
import { button, card, field, form, h, notice } from "./ui.js";
import { attendanceFileProblem } from "./validate.js";

// targets: [{ section_id, subject_id, label }]
export function attendancePanel({ api, toast, targets, onSaved }) {
  const target = field({ id: "att-target", label: "Section and subject", options: targets.map((t, i) => ({ value: i, label: t.label })) });
  const fileInput = h("input", { type: "file", id: "att-file", accept: ".csv,.xlsx,.pdf", class: "input" });
  const asOf = field({ id: "att-asof", label: "Attendance counted up to (optional)", type: "date", hint: "Leave empty to use today's date." });
  const result = h("div", { class: "result-box", "aria-live": "polite" });
  let checked = null; // { file, digest, chosen, asOf } of the last preview with something to save

  const chosen = () => targets[Number(target.input.value)];
  const formData = (file) => {
    const body = new FormData();
    body.append("file", file);
    body.append("section_id", String(chosen().section_id));
    body.append("subject_id", String(chosen().subject_id));
    if (asOf.input.value) body.append("as_of", asOf.input.value);
    return body;
  };
  const forget = () => {
    checked = null;
    result.replaceChildren();
  };
  for (const el of [target.input, fileInput, asOf.input]) el.addEventListener("change", forget);

  function showPreview(p, file) {
    checked = null;
    const parts = [
      h("p", {}, h("strong", {}, `${p.section_label}, ${p.subject_label}`), ` · counted up to ${shortDate(p.as_of)} · read as ${p.format.toUpperCase()} · ${plural(p.total_rows, "row", "rows")} found`),
      notice(p.accepted ? "ok" : "error", attendancePreviewText(p)),
    ];
    if (p.error_count) {
      parts.push(
        h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Row"), h("th", { scope: "col" }, "Why it is skipped"))), h("tbody", {}, p.errors.map((e) => h("tr", {}, h("td", {}, String(e.row)), h("td", {}, e.message)))))),
      );
      if (p.errors.length < p.error_count) parts.push(h("p", { class: "muted" }, `Showing the first ${p.errors.length} of ${p.error_count}.`));
    }
    if (p.accepted) {
      checked = { file, digest: p.file_sha256, target: chosen(), asOf: asOf.input.value };
      parts.push(h("div", { class: "actions" }, button(`Save for ${plural(p.accepted, "student", "students")}`, { onclick: save })));
    }
    result.replaceChildren(...parts);
  }

  async function save(event) {
    if (!checked) return;
    const trigger = event.currentTarget;
    trigger.disabled = true;
    const body = new FormData();
    body.append("file", checked.file);
    body.append("file_sha256", checked.digest);
    body.append("section_id", String(checked.target.section_id));
    body.append("subject_id", String(checked.target.subject_id));
    if (checked.asOf) body.append("as_of", checked.asOf);
    try {
      const done = await api.upload("POST", "/api/attendance/confirm", body);
      checked = null;
      fileInput.value = "";
      result.replaceChildren(notice("ok", `Saved for ${plural(done.saved, "student", "students")}${done.replaced ? `, ${done.replaced} replaced earlier numbers` : ""}${done.skipped ? `, ${done.skipped} skipped` : ""}.`));
      toast("Attendance saved.");
      if (onSaved) await onSaved();
    } catch (error) {
      trigger.disabled = false;
      result.replaceChildren(notice("error", error.message));
    }
  }

  const checkForm = form({
    submitLabel: "Check the file",
    children: [
      target.el,
      h("div", { class: "field" }, h("label", { for: "att-file" }, "Attendance file"), fileInput, h("small", { class: "hint" }, "CSV, Excel (.xlsx) or PDF, up to 2 MB. One row per student with the classes held and attended. Checking only reads the file; nothing is saved until you confirm.")),
      asOf.el,
    ],
    async onSubmit() {
      const file = fileInput.files[0];
      const problem = attendanceFileProblem(file);
      if (problem) throw new Error(problem);
      result.replaceChildren(h("p", { class: "loading" }, "Reading the file"));
      try {
        showPreview(await api.upload("POST", "/api/attendance/preview", formData(file)), file);
      } catch (error) {
        result.replaceChildren();
        throw error;
      }
    },
  });

  return card(h("h2", {}, "Upload attendance"), checkForm, result);
}
