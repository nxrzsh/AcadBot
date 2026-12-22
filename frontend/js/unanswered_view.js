// Questions the assistant could not answer, so staff can see what documents or answers are missing.
import { pageInfo } from "./paging.js";
import { shortDate } from "./format.js";
import { button, card, field, h, notice, render } from "./ui.js";

const PAGE_SIZE = 50;

// sections: [{ id, label }] to filter by (admin), or undefined for no filter.
export function unansweredPanel({ api, toast, sections }) {
  const list = h("div", { class: "result-box", "aria-live": "polite" });
  const state = { offset: 0, section: "" };
  const filter = sections
    ? field({ id: "unans-section", label: "Show", options: [{ value: "", label: "All questions" }, ...sections.map((s) => ({ value: s.id, label: s.label }))] })
    : null;
  if (filter) {
    filter.input.addEventListener("change", () => {
      state.section = filter.input.value;
      state.offset = 0;
      load();
    });
  }

  async function load() {
    const query = { limit: PAGE_SIZE, offset: state.offset };
    if (state.section) query.section_id = state.section;
    const data = await api.get("/api/unanswered", { query });
    const page = pageInfo({ total: data.total, offset: state.offset, limit: PAGE_SIZE });
    if (page.offset !== state.offset && data.items.length === 0 && data.total > 0) {
      state.offset = page.offset;
      return load();
    }
    const go = (offset) => () => {
      state.offset = offset;
      return load();
    };
    const rows = data.items.map((q) =>
      h(
        "tr",
        {},
        h("td", { class: "cell-question" }, q.question),
        h("td", {}, String(q.times_asked)),
        h("td", {}, q.section_label || "Not shown"),
        h("td", {}, shortDate(q.asked_on)),
        h("td", {}, button("Dismiss", { variant: "quiet", small: true, onclick: () => dismiss(q) })),
      ),
    );
    render(
      list,
      data.total === 0
        ? h("p", { class: "muted" }, "No unanswered questions. When a student asks something the assistant cannot answer from your documents, it will appear here.")
        : h("div", { class: "table-wrap" }, h("table", { class: "data" }, h("thead", {}, h("tr", {}, ["Question", "Times asked", "Section", "Last asked", ""].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows))),
      data.total > PAGE_SIZE
        ? h(
            "div",
            { class: "actions pager" },
            button("Previous", { variant: "quiet", small: true, disabled: !page.hasPrev, onclick: go(page.prevOffset) }),
            h("span", { class: "muted" }, page.label),
            button("Next", { variant: "quiet", small: true, disabled: !page.hasNext, onclick: go(page.nextOffset) }),
          )
        : null,
    );
  }

  async function dismiss(q) {
    try {
      await api.delete(`/api/unanswered/${q.id}`);
      toast("Question dismissed.");
      await load();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  const el = card(
    h("h2", {}, "Unanswered questions"),
    notice("info", "Nobody's name is recorded with these questions. Their own words can still point to a person, so please keep this list to staff. Add a document or tell students the answer, then dismiss the question."),
    filter ? filter.el : null,
    list,
  );
  return { el, load };
}
