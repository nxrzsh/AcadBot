import test from "node:test";
import assert from "node:assert/strict";

import { documentFileProblem, documentStatus, hasUnfinished, sourceLines, targetsFor, titleFromFile, uploadKind } from "../../frontend/js/documents.js";

const MB = 1024 * 1024;
const file = (name, size = 1000) => ({ name, size });

test("a document file must exist, be non-empty, be a supported type and fit the limit", () => {
  assert.equal(documentFileProblem(undefined, 4 * MB), "Choose the document first.");
  assert.equal(documentFileProblem(file("a.pdf", 0), 4 * MB), "That file is empty.");
  assert.equal(documentFileProblem(file("a.pdf"), 4 * MB), null);
  for (const name of ["a.DOCX", "notes.md", "rules.txt", "x.y.pdf"]) assert.equal(documentFileProblem(file(name), 4 * MB), null, name);
  assert.match(documentFileProblem(file("old.doc"), 4 * MB), /save it as .docx/i);
  assert.match(documentFileProblem(file("slides.pptx"), 4 * MB), /PDF, Word \(.docx\), Markdown or text/);
  assert.match(documentFileProblem(file("noextension"), 4 * MB), /PDF, Word/);
  assert.equal(documentFileProblem(file("big.pdf", 4 * MB + 1), 4 * MB), "The file must be 4 MB or smaller.");
  assert.equal(documentFileProblem(file("ok.pdf", 4 * MB), 4 * MB), null);
});

test("with no limit known the size is left to the server", () => {
  assert.equal(documentFileProblem(file("big.pdf", 99 * MB), undefined), null);
});

test("a title is suggested from the file name", () => {
  assert.equal(titleFromFile("hostel_rules-2026.pdf"), "hostel rules 2026");
  assert.equal(titleFromFile("Fee.Notice.v2.docx"), "Fee.Notice.v2");
  assert.equal(titleFromFile("README"), "README");
});

test("the status of a document is one sentence with a tone", () => {
  assert.deepEqual(documentStatus({ status: "processing" }), { tone: "wait", text: "Being read. This usually takes a few seconds." });
  assert.deepEqual(documentStatus({ status: "ready", page_count: 3, chunk_count: 7 }), { tone: "good", text: "Ready: 3 pages, 7 passages." });
  assert.equal(documentStatus({ status: "ready", page_count: 1, chunk_count: 1 }).text, "Ready: 1 page, 1 passage.");
  assert.equal(documentStatus({ status: "ready", page_count: null, chunk_count: 2 }).text, "Ready: 2 passages.");
  assert.deepEqual(documentStatus({ status: "failed", error: "This PDF is scanned." }), { tone: "bad", text: "Could not be read. This PDF is scanned." });
  assert.equal(documentStatus({ status: "failed", error: null }).text, "Could not be read.");
  assert.equal(documentStatus({ status: "something-new" }).tone, "wait");
});

test("a removed document says so, and who did it", () => {
  const removed = documentStatus({ status: "ready", removed_at: "2026-12-10T10:00:00Z", removed_by_name: "Head", removed_reason: "removed" });
  assert.deepEqual(removed, { tone: "none", text: "Removed by Head." });
  assert.equal(documentStatus({ status: "ready", removed_at: "x", removed_by_name: null, removed_reason: "replaced" }).text, "Replaced by a newer upload.");
  assert.equal(documentStatus({ status: "ready", removed_at: "x", removed_by_name: null, removed_reason: "removed" }).text, "Removed.");
});

test("the list is refreshed while any document is still being read", () => {
  assert.equal(hasUnfinished([{ status: "ready" }, { status: "processing" }]), true);
  assert.equal(hasUnfinished([{ status: "ready" }, { status: "failed" }]), false);
  assert.equal(hasUnfinished([]), false);
  assert.equal(hasUnfinished([{ status: "processing", removed_at: "x" }]), false);
});

test("a person may upload to the whole institute only when allowed, and to their sections and subjects", () => {
  const assignments = [
    { section_id: 1, subject_id: 10, level_name: "Class 10", section_name: "A", subject_name: "Maths" },
    { section_id: 1, subject_id: 11, level_name: "Class 10", section_name: "A", subject_name: "Physics" },
    { section_id: 2, subject_id: 10, level_name: "Class 10", section_name: "B", subject_name: "Maths" },
  ];
  const staff = targetsFor({ assignments, allowInstitute: false });
  assert.deepEqual(staff.map((t) => t.label), ["Class 10, section A (any subject)", "Class 10, section A · Maths", "Class 10, section A · Physics", "Class 10, section B (any subject)", "Class 10, section B · Maths"]);
  assert.deepEqual(staff[0], { scope: "section", section_id: 1, subject_id: null, label: "Class 10, section A (any subject)" });
  const withInstitute = targetsFor({ assignments, allowInstitute: true });
  assert.deepEqual(withInstitute[0], { scope: "institute", section_id: null, subject_id: null, label: "Whole institute" });
  assert.equal(withInstitute.length, 6);
  assert.deepEqual(targetsFor({ assignments: [], allowInstitute: false }), []);
  assert.equal(targetsFor({ assignments: [], allowInstitute: true }).length, 1);
});

test("an admin picks any section, optionally with a subject", () => {
  const sections = [{ id: 1, level: "Class 10", name: "A" }, { id: 2, level: "Class 10", name: "B" }];
  const subjects = [{ id: 10, name: "Maths" }];
  const all = targetsFor({ sections, subjects, allowInstitute: true });
  assert.deepEqual(all.map((t) => t.label), ["Whole institute", "Class 10, section A (any subject)", "Class 10, section A · Maths", "Class 10, section B (any subject)", "Class 10, section B · Maths"]);
});

test("sources under an answer name the document and the page", () => {
  assert.deepEqual(sourceLines([]), []);
  assert.deepEqual(sourceLines(undefined), []);
  assert.deepEqual(sourceLines([{ n: 1, title: "Library rules", page: 2 }, { n: 2, title: "Fee notice", page: null }]), ["[1] Library rules, page 2", "[2] Fee notice"]);
});

test("an upload row is a document or attendance", () => {
  assert.equal(uploadKind({ kind: "document" }), "Document");
  assert.equal(uploadKind({ kind: "attendance" }), "Attendance");
  assert.equal(uploadKind({}), "Upload");
});
