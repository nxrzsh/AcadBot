import { card, field, form, h, notice, render } from "../ui.js";
import { pixelBot } from "../pixelbot.js";
import { newPasswordProblem, required } from "../validate.js";

// Shown to anyone whose password was set by someone else (new accounts, resets) before anything else.
export function show({ api, session, user, main, reload }) {
  const current = field({ label: "Temporary password", id: "pw-current", type: "password", autocomplete: "current-password", required: true });
  const next = field({ label: "New password", id: "pw-new", type: "password", autocomplete: "new-password", required: true, hint: "At least 8 characters." });
  const again = field({ label: "New password again", id: "pw-again", type: "password", autocomplete: "new-password", required: true });
  const el = form({
    submitLabel: "Save new password",
    children: [current.el, next.el, again.el],
    async onSubmit() {
      const problem = required(current.input.value, "The temporary password") || newPasswordProblem(next.input.value, again.input.value);
      if (problem) throw new Error(problem);
      await api.post("/api/auth/change-password", { current_password: current.input.value, new_password: next.input.value });
      // Changing the password ends every sign-in, so sign in again with the new one.
      try {
        const token = await api.post("/api/auth/login", { login_id: user.login_id, password: next.input.value }, { auth: false });
        session.signIn(token.access_token, user.login_id);
      } catch {
        session.signOut();
        session.leaveNotice("Your password was changed. Please sign in with the new password.");
      }
      await reload();
    },
  });
  main.classList.add("page-narrow");
  render(
    main,
    card(
      h("div", { class: "hero" }, pixelBot(), h("h1", {}, "Choose your own password")),
      notice("info", "Your password was set by someone else. Please choose a new one that only you know."),
      el,
    ),
  );
  current.input.focus();
}
