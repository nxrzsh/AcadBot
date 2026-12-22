// The table of uploads (attendance and documents), shared by the admin overview and a teacher's own list.
import { documentStatus, uploadKind } from "./documents.js";
import { dateTime, describeRows, fileSize, shortDate } from "./format.js";
import { button, h } from "./ui.js";

function details(u, onRemove) {
  if (u.kind !== "document") return [describeRows(u), h("div", { class: "muted" }, `as of ${shortDate(u.as_of_date)}`)];
  const status = documentStatus(u);
  return [
    h("div", { class: `doc-status ${status.tone}` }, status.text),
    onRemove && !u.removed_at ? button("Remove", { variant: "quiet", small: true, onclick: () => onRemove(u) }) : null,
  ];
}

export function uploadsTable(items, { showUploader, onRemove }) {
  const heads = ["Uploaded", ...(showUploader ? ["By"] : []), "Type", "Section", "Subject", "File", "Details"];
  const rows = items.map((u) =>
    h(
      "tr",
      {},
      h("td", {}, dateTime(u.created_at)),
      showUploader ? h("td", {}, u.uploader_name, u.uploader_title ? h("div", { class: "muted" }, u.uploader_title) : null) : null,
      h("td", {}, uploadKind(u)),
      h("td", {}, u.section_label),
      h("td", {}, u.subject_label || "–"),
      h(
        "td",
        { class: "cell-file" },
        u.kind === "document" ? h("strong", {}, u.title) : null,
        u.kind === "document" ? h("br") : null,
        u.file_name,
        h("div", { class: "muted" }, `${u.file_format.toUpperCase()}, ${fileSize(u.file_size)}`),
      ),
      h("td", {}, details(u, onRemove)),
    ),
  );
  return h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, heads.map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows)));
}
