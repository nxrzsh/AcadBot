// Upload a document for the whole institute or for one section: choose, then upload. The file is
// read in the background; the list beside it shows when it is ready.
import { documentFileProblem, titleFromFile } from "./documents.js";
import { fileSize } from "./format.js";
import { card, field, form, h, notice } from "./ui.js";

// targets: [{ scope, section_id, subject_id, label }] from targetsFor(); maxBytes: the server's limit.
export function documentsPanel({ api, toast, targets, maxBytes, onSaved }) {
  const where = field({ id: "doc-where", label: "Who is this for?", options: targets.map((t, i) => ({ value: i, label: t.label })) });
  const title = field({ id: "doc-title", label: "Title (optional)", maxlength: 200, hint: "Shown to staff, and to students as the source of an answer. Defaults to the file name." });
  const fileInput = h("input", { type: "file", id: "doc-file", accept: ".pdf,.docx,.md,.txt", class: "input" });
  const result = h("div", { class: "result-box", "aria-live": "polite" });
  const limitText = maxBytes ? `, up to ${fileSize(maxBytes).replace(".0 ", " ")}` : "";

  fileInput.addEventListener("change", () => {
    result.replaceChildren();
    const chosen = fileInput.files[0];
    if (chosen && !title.input.value.trim()) title.input.placeholder = titleFromFile(chosen.name);
  });

  const uploadForm = form({
    submitLabel: "Upload the document",
    children: [
      where.el,
      title.el,
      h(
        "div",
        { class: "field" },
        h("label", { for: "doc-file" }, "Document"),
        fileInput,
        h("small", { class: "hint" }, `PDF, Word (.docx), Markdown or text${limitText}. Scanned pages with no text cannot be read. Uploading a file with the same name for the same place replaces the old one.`),
      ),
    ],
    async onSubmit() {
      const file = fileInput.files[0];
      const problem = documentFileProblem(file, maxBytes);
      if (problem) throw new Error(problem);
      const target = targets[Number(where.input.value)];
      const body = new FormData();
      body.append("file", file);
      body.append("scope", target.scope);
      if (target.section_id !== null) body.append("section_id", String(target.section_id));
      if (target.subject_id !== null) body.append("subject_id", String(target.subject_id));
      body.append("title", title.input.value.trim() || titleFromFile(file.name)); // what the box suggested is what is saved
      const saved = await api.upload("POST", "/api/documents", body);
      fileInput.value = "";
      title.input.value = "";
      title.input.placeholder = "";
      result.replaceChildren(notice("ok", `“${saved.title}” was uploaded and is being read. It will answer students' questions once it shows as ready below.`));
      toast("Document uploaded.");
      if (onSaved) await onSaved();
    },
  });

  return card(h("h2", {}, "Upload a document"), uploadForm, result);
}
