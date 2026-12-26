import { card, field, form, h, notice, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { newPasswordProblem, required } from "../validate.js";

// Teaching staff ask for an account here. Nothing works until the administrator approves the request.
export function show({ api, institute, main }) {
  main.classList.add("page-narrow");
  const back = h("p", {}, h("a", { href: "#/login" }, "Back to sign in"));

  if (!institute.staff_signup_enabled) {
    render(main, card(h("h1", {}, "Staff sign-up"), notice("info", `${institute.name} is not taking staff account requests. Ask your administrator to create your account.`), back));
    return;
  }

  const name = field({ label: "Your full name", id: "su-name", autocomplete: "name", required: true, maxlength: 200 });
  const title = field({ label: "Your title", id: "su-title", list: "su-title-options", maxlength: 60, required: true, hint: "Pick one or type your own, for example Lecturer or HOD." });
  const loginId = field({ label: "Login ID you would like", id: "su-login", autocomplete: "username", required: true, maxlength: 100, hint: "What you type to sign in, for example your employee number or email." });
  const pw = field({ label: "Password", id: "su-pw", type: "password", autocomplete: "new-password", required: true, hint: "At least 8 characters. You choose it now and it is not shown to the administrator." });
  const pw2 = field({ label: "Password again", id: "su-pw2", type: "password", autocomplete: "new-password", required: true });
  const titleList = h("datalist", { id: "su-title-options" });

  api
    .get("/api/titles", { query: { institute_type: institute.institute_type }, auth: false })
    .then((data) => titleList.replaceChildren(...data.titles.map((t) => h("option", { value: t }))))
    .catch(() => {}); // suggestions are a convenience; typing a title still works

  const el = form({
    submitLabel: "Send request",
    children: [name.el, title.el, loginId.el, pw.el, pw2.el, titleList],
    async onSubmit() {
      const problem =
        required(name.input.value, "Your name") || required(title.input.value, "Your title") ||
        required(loginId.input.value, "The login ID") || newPasswordProblem(pw.input.value, pw2.input.value);
      if (problem) throw new Error(problem);
      await api.post(
        "/api/staff-signup",
        { login_id: loginId.input.value.trim(), name: name.input.value.trim(), title: title.input.value.trim(), password: pw.input.value },
        { auth: false },
      );
      render(
        main,
        card(
          h("h1", {}, "Request sent"),
          notice("ok", "The administrator will look at your request. You can sign in with the login ID and password you just chose once they approve it."),
          back,
        ),
      );
    },
  });

  render(
    main,
    card(
      h("div", { class: "hero" }, pixelBot(), h("h1", {}, "Request a staff account")),
      h("p", { class: "muted" }, `The administrator of ${institute.name} approves each request before the account works.`),
      el,
      back,
    ),
  );
  name.input.focus();
}
