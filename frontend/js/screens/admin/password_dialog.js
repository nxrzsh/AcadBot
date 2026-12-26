// The temporary-password pop-ups, shared by the staff and student lists.
import { handoverText } from "../../format.js";
import { button, formDialog, h, notice } from "../../ui.js";
import { makeTempPassword, tempPasswordProblem } from "../../validate.js";

export const newTempPassword = () => makeTempPassword(crypto.getRandomValues(new Uint8Array(12)));

// Shown after an account is created or its password reset. The server keeps only a scrambled copy of
// the password, so this is the one time it can be read: it stays open until the administrator closes it.
export function showHandover({ institute, person, password }) {
  const text = handoverText({
    instituteName: institute.name,
    siteUrl: `${location.origin}${location.pathname}`,
    loginId: person.login_id,
    password,
  });
  const dialog = h("dialog", { class: "dialog", "aria-labelledby": "dialog-title" });
  const box = h("textarea", { class: "textarea", id: "handover-text", name: "handover-text", readonly: true, rows: 8, "aria-label": "Message to send", onfocus: (event) => event.target.select() });
  box.value = text;
  const status = h("div", { "aria-live": "polite" });
  const close = () => {
    dialog.close();
    dialog.remove();
  };
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      status.replaceChildren(notice("ok", "Copied. Paste it into a message to them."));
    } catch {
      box.focus(); // clipboard is unavailable on some plain-http addresses; the text is selected for a manual copy
      status.replaceChildren(notice("info", "Press Ctrl+C (Cmd+C on a Mac) to copy the selected text."));
    }
  }
  dialog.append(
    h("h2", { id: "dialog-title" }, `Give this to ${person.name}`),
    h("p", { class: "muted" }, "This is the only time the temporary password is shown. It cannot be looked up later, only reset."),
    box,
    status,
    h("div", { class: "actions" }, button("Copy", { onclick: copy }), button("Done", { variant: "quiet", onclick: close })),
  );
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault(); // Esc closes it, like Done
    close();
  });
  document.body.append(dialog);
  dialog.showModal();
  box.select();
}

export function resetPasswordDialog({ api, toast, person, institute }) {
  formDialog({
    title: `Reset password for ${person.name}`,
    confirmLabel: "Reset password",
    fields: [{ id: "temporary_password", label: "Temporary password", value: newTempPassword(), maxlength: 72, required: true, hint: "They are signed out and must choose a new password at their next sign-in. You will get a message to send them." }],
    async onSubmit(v) {
      const problem = tempPasswordProblem(v.temporary_password);
      if (problem) throw new Error(problem);
      await api.post(`/api/admin/users/${person.id}/reset-password`, { temporary_password: v.temporary_password });
      toast("Password reset.");
      showHandover({ institute, person, password: v.temporary_password });
    },
  });
}
