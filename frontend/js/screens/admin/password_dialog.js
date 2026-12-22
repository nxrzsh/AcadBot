// The "reset password" pop-up, shared by the staff and student lists.
import { formDialog } from "../../ui.js";
import { makeTempPassword, tempPasswordProblem } from "../../validate.js";

export const newTempPassword = () => makeTempPassword(crypto.getRandomValues(new Uint8Array(12)));

export function resetPasswordDialog({ api, toast, person }) {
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
