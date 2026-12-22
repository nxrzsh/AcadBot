// Who may see which screen. A pure function so the rules can be tested without a page.
// `access` is one of: "setup" (only before the institute exists), "anon" (before sign-in),
// "pending" (must change password), "student" | "staff" | "admin" (that role only),
// "any" (any signed-in person) or null (an address that does not exist).

export function decide({ institute, user, access }) {
  if (!institute) return access === "setup" ? { show: true } : { redirect: "/setup" };
  if (access === "setup") return { redirect: user ? "/" : "/login" };
  if (!user) return access === "anon" ? { show: true } : { redirect: "/login" };
  if (user.must_change_password) return access === "pending" ? { show: true } : { redirect: "/password" };
  if (access === "anon" || access === "pending" || access === null) return { redirect: "/" };
  if (access === "any" || access === user.role) return { show: true };
  return { redirect: "/" };
}

export function homeFor(role) {
  return { student: "/chat", staff: "/staff", admin: "/admin/institute", pending: "/password" }[role] || "/";
}
