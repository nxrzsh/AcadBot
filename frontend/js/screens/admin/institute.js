import { checkbox, card, field, form, h, render } from "../../ui.js";
import { logoProblem } from "../../validate.js";
import { required } from "../../validate.js";

const TYPES = [
  { value: "school", label: "School" },
  { value: "university", label: "University / college" },
  { value: "institute", label: "Training institute" },
];
const FONTS = [
  { value: "plain", label: "Plain: easy to read" },
  { value: "pixel", label: "Pixel: retro game style" },
];
const INFO_MAX = 4000;

export async function show({ api, content, toast, reload }) {
  const data = await api.get("/api/admin/institute");

  const name = field({ label: "Institute name", id: "inst-name", value: data.name, required: true, maxlength: 200 });
  const type = field({ label: "Type", id: "inst-type", options: TYPES, value: data.institute_type });
  const term = field({ label: "What you call a year or class group", id: "inst-term", value: data.term_label, list: "inst-term-list", maxlength: 40, required: true, hint: "Shown to students, for example class, semester or batch." });
  const threshold = field({ label: "Minimum attendance (%)", id: "inst-threshold", type: "number", value: String(data.attendance_threshold), min: 0, max: 100, required: true, hint: "Students are told whether they are above or below this." });
  const staffFont = field({ label: "Look for teachers and administrators", id: "inst-staff-font", options: FONTS, value: data.staff_font, hint: "Plain is easier on the eyes for long sessions and for older users." });
  const studentFont = field({ label: "Look for students", id: "inst-student-font", options: FONTS, value: data.student_font });
  const staffDocs = checkbox({ label: "Teaching staff may upload institute-wide documents", id: "inst-staff-docs", checked: data.staff_can_upload_institute_docs, hint: "You can switch it off at any time. Documents teachers already uploaded stay until you remove them under Uploads." });
  const staffSignup = checkbox({ label: "Teaching staff may ask for an account from the sign-in page", id: "inst-staff-signup", checked: data.staff_signup_enabled, hint: "Off by default. Each request waits under Staff until you approve it, and nothing works for them before that. Switch it off again once your staff have signed up." });
  const info = field({ label: "Information the assistant can share with students", id: "inst-info", value: data.info_text, multiline: true, rows: 8, maxlength: INFO_MAX, hint: `Timings, fees, rules, contacts. Students can see anything the assistant says, so do not put private details here. Up to ${INFO_MAX} characters.` });

  const profile = form({
    submitLabel: "Save changes",
    children: [name.el, h("div", { class: "row" }, type.el, term.el, threshold.el), h("div", { class: "row" }, staffFont.el, studentFont.el), staffDocs.el, staffSignup.el, info.el, h("datalist", { id: "inst-term-list" }, ["class", "semester", "year", "grade", "term", "batch"].map((v) => h("option", { value: v })))],
    async onSubmit() {
      const problem = required(name.input.value, "The institute name") || required(term.input.value, "The year or class word");
      if (problem) throw new Error(problem);
      const limit = Number(threshold.input.value);
      if (!Number.isInteger(limit) || limit < 0 || limit > 100) throw new Error("Minimum attendance must be a whole number from 0 to 100.");
      await api.patch("/api/admin/institute", {
        name: name.input.value.trim(),
        institute_type: type.input.value,
        term_label: term.input.value.trim(),
        attendance_threshold: limit,
        staff_can_upload_institute_docs: staffDocs.input.checked,
        staff_signup_enabled: staffSignup.input.checked,
        info_text: info.input.value,
        staff_font: staffFont.input.value,
        student_font: studentFont.input.value,
      });
      toast("Saved.");
      await reload(); // the header and page title use the name
    },
  });

  const logoInput = h("input", { type: "file", id: "inst-logo", accept: "image/png,image/jpeg,image/webp", class: "input" });
  const logoForm = form({
    submitLabel: "Upload logo",
    children: [
      data.has_logo ? h("img", { class: "logo-preview", src: `/api/institute/logo?v=${Date.now()}`, alt: "Current logo" }) : h("p", { class: "muted" }, "No logo yet."),
      h("div", { class: "field" }, h("label", { for: "inst-logo" }, "Logo image"), logoInput, h("small", { class: "hint" }, "PNG, JPEG or WebP, up to 1 MB. It is shown as it is, never pixelated.")),
    ],
    async onSubmit() {
      const file = logoInput.files[0];
      const problem = logoProblem(file);
      if (problem) throw new Error(problem);
      const body = new FormData();
      body.append("file", file);
      await api.upload("PUT", "/api/admin/institute/logo", body);
      toast("Logo updated.");
      await reload();
    },
  });

  render(content, h("h1", {}, "Institute"), card(h("h2", {}, "Details"), profile), card(h("h2", {}, "Logo"), logoForm));
}
