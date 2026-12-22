// The parts of the document screens that do not need a page: what a file must look like, what
// each status means in words, and where a person may upload. The server checks everything again.
import { plural } from "./format.js";

const MB = 1024 * 1024;

export function documentFileProblem(file, maxBytes) {
  if (!file) return "Choose the document first.";
  if (file.size === 0) return "That file is empty.";
  if (/\.doc$/i.test(file.name)) return "Old .doc files cannot be read. Open it in Word and save it as .docx first.";
  if (!/\.(pdf|docx|md|txt)$/i.test(file.name)) return "Use a PDF, Word (.docx), Markdown or text file.";
  if (maxBytes && file.size > maxBytes) return `The file must be ${Math.floor(maxBytes / MB)} MB or smaller.`;
  return null;
}

// A readable title to offer, taken from the file name.
export function titleFromFile(name) {
  const stem = name.includes(".") ? name.slice(0, name.lastIndexOf(".")) : name;
  return stem.includes(" ") ? stem : stem.replace(/[_-]+/g, " ").trim();
}

// One sentence and a tone (wait, good, bad, none) for a document's state.
export function documentStatus(doc) {
  if (doc.removed_at) {
    if (doc.removed_reason === "replaced") return { tone: "none", text: "Replaced by a newer upload." };
    return { tone: "none", text: doc.removed_by_name ? `Removed by ${doc.removed_by_name}.` : "Removed." };
  }
  if (doc.status === "ready") {
    const parts = [];
    if (doc.page_count) parts.push(plural(doc.page_count, "page", "pages"));
    parts.push(plural(doc.chunk_count, "passage", "passages"));
    return { tone: "good", text: `Ready: ${parts.join(", ")}.` };
  }
  if (doc.status === "failed") return { tone: "bad", text: doc.error ? `Could not be read. ${doc.error}` : "Could not be read." };
  return { tone: "wait", text: "Being read. This usually takes a few seconds." };
}

export function hasUnfinished(items) {
  return items.some((d) => !d.removed_at && d.status !== "ready" && d.status !== "failed");
}

// Where this person may put a document. Either their own assignments (staff) or every section (admin).
// Each target is { scope, section_id, subject_id, label }.
export function targetsFor({ assignments, sections, subjects = [], allowInstitute }) {
  const targets = allowInstitute ? [{ scope: "institute", section_id: null, subject_id: null, label: "Whole institute" }] : [];
  const place = (section_id, label, subjectList) => {
    targets.push({ scope: "section", section_id, subject_id: null, label: `${label} (any subject)` });
    for (const s of subjectList) targets.push({ scope: "section", section_id, subject_id: s.id, label: `${label} · ${s.name}` });
  };
  if (assignments) {
    const order = [];
    const bySection = new Map();
    for (const a of assignments) {
      if (!bySection.has(a.section_id)) {
        bySection.set(a.section_id, { label: `${a.level_name}, section ${a.section_name}`, subjects: [] });
        order.push(a.section_id);
      }
      bySection.get(a.section_id).subjects.push({ id: a.subject_id, name: a.subject_name });
    }
    for (const id of order) place(id, bySection.get(id).label, bySection.get(id).subjects);
  } else {
    for (const s of sections || []) place(s.id, `${s.level}, section ${s.name}`, subjects);
  }
  return targets;
}

// Lines for the sources shown under an answer.
export function sourceLines(sources) {
  return (sources || []).map((s) => `[${s.n}] ${s.title}${s.page ? `, page ${s.page}` : ""}`);
}

export function uploadKind(item) {
  return { document: "Document", attendance: "Attendance" }[item.kind] || "Upload";
}
