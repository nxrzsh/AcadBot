// A paged list of uploads that stays up to date: it reloads itself while a document is still being
// read, and lets a document be removed. Used by the teacher's page and the administrator's overview.
import { hasUnfinished } from "./documents.js";
import { pageInfo } from "./paging.js";
import { button, confirmDialog, h, render } from "./ui.js";
import { uploadsTable } from "./uploads_view.js";

const PAGE_SIZE = 50;
const REFRESH_MS = 2500;

// path: "/api/me/uploads" or "/api/admin/uploads". emptyText(filtered) gives the sentence for no rows.
export function uploadsList({ api, toast, path, showUploader, emptyText }) {
  const el = h("div", { class: "result-box", "aria-live": "polite" });
  const state = { offset: 0, params: new URLSearchParams(), timer: null };

  async function load() {
    clearTimeout(state.timer);
    const params = new URLSearchParams(state.params);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.offset));
    const data = await api.get(`${path}?${params}`);
    const page = pageInfo({ total: data.total, offset: state.offset, limit: PAGE_SIZE });
    if (page.offset !== state.offset && data.items.length === 0 && data.total > 0) {
      state.offset = page.offset;
      return load();
    }
    const go = (offset) => () => {
      state.offset = offset;
      return load();
    };
    render(
      el,
      data.total === 0 ? h("p", { class: "muted" }, emptyText(state.params.toString() !== "")) : uploadsTable(data.items, { showUploader, onRemove: remove }),
      data.total > PAGE_SIZE
        ? h(
            "div",
            { class: "actions pager" },
            button("Previous", { variant: "quiet", small: true, disabled: !page.hasPrev, onclick: go(page.prevOffset) }),
            h("span", { class: "muted" }, page.label),
            button("Next", { variant: "quiet", small: true, disabled: !page.hasNext, onclick: go(page.nextOffset) }),
          )
        : data.total > 0
        ? h("p", { class: "muted" }, page.label)
        : null,
    );
    if (hasUnfinished(data.items)) {
      state.timer = setTimeout(() => {
        if (el.isConnected) load().catch(() => {}); // a failed refresh just stops; the next click shows the error
      }, REFRESH_MS);
    }
  }

  async function remove(doc) {
    const yes = await confirmDialog({
      title: "Remove this document?",
      body: `“${doc.title}” will no longer be used to answer students. This cannot be undone.`,
      confirmLabel: "Remove it",
      danger: true,
    });
    if (!yes) return;
    try {
      await api.delete(`/api/documents/${doc.id}`);
      toast("Document removed.");
      await load();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  return {
    el,
    reload: load,
    // Show the first page for these filters.
    filter(params) {
      state.params = params;
      state.offset = 0;
      return load();
    },
    firstPage() {
      state.offset = 0;
      return load();
    },
  };
}
