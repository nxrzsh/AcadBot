import { card, field, form, h, notice, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { newPasswordProblem, required } from "../validate.js";

const TYPES = [
  { value: "school", label: "School" },
  { value: "university", label: "University / college" },
  { value: "institute", label: "Training institute" },
];

// The first-run screen: creates the institute and its first administrator.
export function show({ api, session, main, reload }) {
  const token = field({ label: "Setup token", id: "setup-token", type: "password", autocomplete: "off", required: true, hint: "Set as SETUP_TOKEN in the server's .env file. It proves you run this server." });
  const name = field({ label: "Institute name", id: "setup-name", required: true, maxlength: 200 });
  const type = field({ label: "What kind of institute is it?", id: "setup-type", options: TYPES, value: "school" });
  const term = field({ label: "What do you call a year or class group?", id: "setup-term", list: "term-suggestions", maxlength: 40, hint: "For example class, semester, year, batch. Leave empty to use the usual word for your institute type (required for a training institute)." });
  const threshold = field({ label: "Minimum attendance (%)", id: "setup-threshold", type: "number", value: "75", min: 0, max: 100, required: true });
  const adminName = field({ label: "Your name", id: "setup-admin-name", autocomplete: "name", required: true, maxlength: 200 });
  const adminTitle = field({ label: "Your title", id: "setup-admin-title", list: "title-suggestions", maxlength: 60, hint: "Shown beside your name. Pick one or type your own, such as Principal or HOD." });
  const adminId = field({ label: "Your login ID", id: "setup-admin-id", autocomplete: "username", required: true, maxlength: 100 });
  const pw = field({ label: "Password", id: "setup-pw", type: "password", autocomplete: "new-password", required: true, hint: "At least 8 characters." });
  const pw2 = field({ label: "Password again", id: "setup-pw2", type: "password", autocomplete: "new-password", required: true });

  const termList = h("datalist", { id: "term-suggestions" }, ["class", "semester", "year", "grade", "term", "batch"].map((v) => h("option", { value: v })));
  const titleList = h("datalist", { id: "title-suggestions" });

  async function loadTitles() {
    try {
      const data = await api.get("/api/titles", { query: { institute_type: type.input.value }, auth: false });
      titleList.replaceChildren(...data.titles.map((t) => h("option", { value: t })));
    } catch {
      titleList.replaceChildren(); // suggestions are a convenience; typing a title still works
    }
  }
  type.input.addEventListener("change", loadTitles);
  loadTitles();

  const el = form({
    submitLabel: "Create my institute",
    children: [token.el, name.el, type.el, term.el, threshold.el, h("h2", {}, "The administrator"), adminName.el, adminTitle.el, adminId.el, pw.el, pw2.el, termList, titleList],
    async onSubmit() {
      const problem =
        required(token.input.value, "The setup token") || required(name.input.value, "The institute name") ||
        required(adminName.input.value, "Your name") || required(adminId.input.value, "Your login ID") ||
        newPasswordProblem(pw.input.value, pw2.input.value);
      if (problem) throw new Error(problem);
      const body = {
        institute_name: name.input.value.trim(),
        institute_type: type.input.value,
        term_label: term.input.value.trim() || null,
        attendance_threshold: Number(threshold.input.value),
        admin: {
          login_id: adminId.input.value.trim(),
          name: adminName.input.value.trim(),
          title: adminTitle.input.value.trim() || null,
          password: pw.input.value,
        },
      };
      const result = await api.post("/api/setup", body, { auth: false, headers: { "X-Setup-Token": token.input.value } });
      session.signIn(result.access_token);
      await reload();
    },
  });
  main.classList.add("page-narrow");
  render(
    main,
    card(
      h("div", { class: "hero" }, pixelBot(), h("h1", {}, "Welcome to AcadBot")),
      notice("info", "This server has no institute yet. Fill in the details below to set it up. This screen closes for good once you finish."),
      el,
    ),
  );
  token.input.focus();
}
