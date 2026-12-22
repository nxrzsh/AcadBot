// The table of attendance uploads, shared by the admin overview and a teacher's own list.
import { dateTime, describeRows, fileSize, shortDate } from "./format.js";
import { h } from "./ui.js";

export function uploadsTable(items, { showUploader }) {
  const heads = ["Uploaded", ...(showUploader ? ["By"] : []), "Section", "Subject", "File", "Rows"];
  const rows = items.map((u) =>
    h(
      "tr",
      {},
      h("td", {}, dateTime(u.created_at)),
      showUploader ? h("td", {}, u.uploader_name, u.uploader_title ? h("div", { class: "muted" }, u.uploader_title) : null) : null,
      h("td", {}, u.section_label),
      h("td", {}, u.subject_label),
      h("td", { class: "cell-file" }, u.file_name, h("div", { class: "muted" }, `${u.file_format.toUpperCase()}, ${fileSize(u.file_size)}`)),
      h("td", {}, describeRows(u), h("div", { class: "muted" }, `as of ${shortDate(u.as_of_date)}`)),
    ),
  );
  return h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, heads.map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows)));
}
