import { card, field, form, h, notice, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { required } from "../validate.js";

export function show({ api, session, institute, main, reload }) {
  const loginId = field({ label: "Login ID", id: "login-id", autocomplete: "username", required: true });
  const password = field({ label: "Password", id: "login-password", type: "password", autocomplete: "current-password", required: true });
  const left = session.takeNotice();
  const el = form({
    submitLabel: "Sign in",
    children: [loginId.el, password.el],
    async onSubmit() {
      const problem = required(loginId.input.value, "Login ID") || required(password.input.value, "Password");
      if (problem) throw new Error(problem);
      const token = await api.post("/api/auth/login", { login_id: loginId.input.value.trim(), password: password.input.value }, { auth: false });
      session.signIn(token.access_token, loginId.input.value.trim());
      await reload();
    },
  });
  main.classList.add("page-narrow");
  render(
    main,
    card(
      h("div", { class: "hero" }, pixelBot(), h("h1", {}, "Sign in")),
      left ? notice("info", left) : null,
      h("p", { class: "muted" }, `Use the login ID and password from ${institute.name}.`),
      el,
      institute.staff_signup_enabled ? h("p", { class: "muted" }, "Teaching staff without an account? ", h("a", { href: "#/signup" }, "Request one")) : null,
    ),
  );
  loginId.input.focus();
}
