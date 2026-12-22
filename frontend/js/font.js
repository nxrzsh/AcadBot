// Which look the page uses for the person looking at it. The administrator chooses one for each
// side; until we know who is looking (setup, sign-in, forced password change) the plain font is used.

const KNOWN = ["plain", "pixel"];

export function fontFor({ institute, user }) {
  if (!institute || !user) return "plain";
  const chosen = user.role === "student" ? institute.student_font : user.role === "staff" || user.role === "admin" ? institute.staff_font : "plain";
  return KNOWN.includes(chosen) ? chosen : "plain";
}
