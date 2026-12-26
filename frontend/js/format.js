// Turning numbers and dates from the server into text. Nothing here calculates attendance:
// the server does that; these functions only choose the words.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DASH = "–";

export function percent(value) {
  return value === null || value === undefined ? DASH : `${Number(value).toFixed(1)}%`;
}

export function plural(count, one, many) {
  return `${count} ${count === 1 ? one : many}`;
}

export function fileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function shortDate(isoDate) {
  if (!isoDate) return DASH;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate);
  if (!match) return String(isoDate);
  return `${Number(match[3])} ${MONTHS[Number(match[2]) - 1]} ${match[1]}`;
}

export function dateTime(iso, timeZone) {
  if (!iso) return DASH;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso);
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", { timeZone, day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
      .formatToParts(date)
      .map((part) => [part.type, part.value]),
  );
  return `${Number(parts.day)} ${MONTHS[Number(parts.month) - 1]} ${parts.year}, ${parts.hour}:${parts.minute}`;
}

const ROLES = { admin: "Administrator", staff: "Teaching staff", student: "Student" };
export function roleLabel(role) {
  return ROLES[role] || role;
}

export function barBlocks(percentage, total) {
  if (percentage === null || percentage === undefined) return 0;
  return Math.max(0, Math.min(total, Math.round((percentage / 100) * total)));
}

// One sentence about where a subject stands, from numbers the server already calculated.
export function attendanceStatus(subject, threshold) {
  if (!subject.has_data) return { tone: "none", text: "No attendance has been uploaded yet." };
  if (subject.classes_held === 0) return { tone: "none", text: "No classes have been held yet." };
  if (subject.meets_threshold) {
    const spare = subject.classes_can_miss;
    let text = `At or above ${threshold}%.`;
    if (spare === 0) text += " You cannot miss any more classes.";
    else if (typeof spare === "number") text += ` You can still miss ${spare} more ${spare === 1 ? "class" : "classes"}.`;
    return { tone: "good", text };
  }
  const needed = subject.classes_needed;
  if (needed === null || needed === undefined) return { tone: "bad", text: `Below ${threshold}%, and it can no longer be reached this term.` };
  const run = needed === 1 ? "the next class" : `the next ${needed} classes in a row`;
  return { tone: "bad", text: `Below ${threshold}%. Attend ${run} to reach it.` };
}

export function describeRows({ rows_accepted: accepted, rows_skipped: skipped }) {
  const base = plural(accepted, "row", "rows");
  return skipped ? `${base}, ${skipped} skipped` : base;
}

export function attendancePreviewText({ accepted, skipped, replacing }) {
  const saved = accepted ? `${plural(accepted, "student", "students")} will be saved.` : "Nothing can be saved.";
  const skippedText = skipped ? ` ${plural(skipped, "row", "rows")} will be skipped.` : "";
  const replacingText = replacing ? ` ${replacing} will replace numbers uploaded earlier.` : "";
  return saved + skippedText + replacingText;
}

// The message an administrator pastes to a new or reset account holder. Shown once, because the
// server keeps only a scrambled copy of the password and cannot show it again.
export function handoverText({ instituteName, siteUrl, loginId, password }) {
  return [
    `${instituteName}: your AcadBot account`,
    `Sign in at: ${siteUrl}`,
    `Login ID: ${loginId}`,
    `Temporary password: ${password}`,
    "You will be asked to choose your own password the first time you sign in.",
  ].join("\n");
}

// The line under the "assign a teacher" tick-lists: one assignment per section and subject pair.
export function assignmentSummary(sections, subjects) {
  if (sections < 1 || subjects < 1) return "Tick at least one section and one subject.";
  const total = sections * subjects;
  return `${plural(sections, "section", "sections")} × ${plural(subjects, "subject", "subjects")} = ${plural(total, "assignment", "assignments")}.`;
}
