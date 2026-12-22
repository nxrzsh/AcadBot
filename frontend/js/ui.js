// Tiny helpers for building the page. Every string goes in as text (never as markup), so a
// name like  <img onerror=...>  typed by anyone is shown literally and cannot run.

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else if (key === "value" || key === "checked" || key === "disabled" || key === "selected") el[key] = value;
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, String(value));
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const child of children.flat(Infinity)) {
    if (child === undefined || child === null || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export function render(root, ...nodes) {
  root.replaceChildren();
  append(root, nodes);
}

export function button(label, { variant = "", onclick, type = "button", small = false, class: extra = "", ...rest } = {}) {
  const cls = ["btn", variant && `btn-${variant}`, small && "btn-small", extra].filter(Boolean).join(" ");
  return h("button", { class: cls, type, onclick, ...rest }, label);
}

export function notice(kind, text) {
  const role = kind === "error" || kind === "warn" ? "alert" : "status";
  return h("div", { class: `notice notice-${kind}`, role }, text);
}

export function toast(container, text, kind = "ok") {
  const el = notice(kind, text);
  container.append(el);
  setTimeout(() => el.remove(), kind === "error" ? 9000 : 5000);
}

// A labelled form control. `options` makes it a drop-down; `list` attaches suggestions to a text box.
export function field({ label, id, type = "text", value = "", hint, required = false, autocomplete, options, list, multiline = false, maxlength, rows, accept, min, max, name }) {
  let input;
  if (options) {
    input = h("select", { class: "select", id, name: name || id }, options.map((o) => {
      const opt = typeof o === "string" ? { value: o, label: o } : o;
      return h("option", { value: opt.value, selected: String(opt.value) === String(value) }, opt.label);
    }));
  } else if (multiline) {
    input = h("textarea", { class: "textarea", id, name: name || id, maxlength, rows: rows || 5 });
    input.value = value;
  } else {
    input = h("input", { class: "input", id, name: name || id, type, value, autocomplete, list, maxlength, accept, min, max });
  }
  if (required) input.setAttribute("aria-required", "true");
  const hintId = hint ? `${id}-hint` : null;
  if (hintId) input.setAttribute("aria-describedby", hintId);
  const el = h("div", { class: "field" }, h("label", { for: id }, label, required ? " *" : ""), input, hint ? h("small", { class: "hint", id: hintId }, hint) : null);
  return { el, input };
}

export function checkbox({ label, id, checked = false, hint }) {
  const input = h("input", { type: "checkbox", id, checked });
  const el = h("div", { class: "field" }, h("label", { class: "checkbox", for: id }, input, h("span", {}, label)), hint ? h("small", { class: "hint" }, hint) : null);
  return { el, input };
}

// A form that cannot be submitted twice at once and shows whatever went wrong right beside the button.
export function form({ submitLabel, onSubmit, children = [], extraActions = [] }) {
  const problem = h("div", { "aria-live": "assertive" });
  const submit = button(submitLabel, { type: "submit" });
  const el = h(
    "form",
    {
      novalidate: true,
      async onsubmit(event) {
        event.preventDefault();
        if (submit.disabled) return;
        problem.replaceChildren();
        submit.disabled = true;
        submit.setAttribute("aria-busy", "true");
        try {
          await onSubmit();
        } catch (error) {
          problem.replaceChildren(notice("error", error.message || "Something went wrong."));
        } finally {
          submit.disabled = false;
          submit.removeAttribute("aria-busy");
        }
      },
    },
    children,
    problem,
    h("div", { class: "actions" }, submit, extraActions),
  );
  return el;
}

export function card(...children) {
  return h("section", { class: "card" }, children);
}

// Asks "are you sure?" in a modal box. Resolves true only if the person presses the confirm button.
export function confirmDialog({ title, body, confirmLabel = "Yes", cancelLabel = "Cancel", danger = false }) {
  return new Promise((resolve) => {
    const dialog = h("dialog", { class: "dialog", "aria-labelledby": "dialog-title" });
    const finish = (answer) => {
      dialog.close();
      dialog.remove();
      resolve(answer);
    };
    dialog.append(
      h("h2", { id: "dialog-title" }, title),
      h("div", { class: "dialog-body" }, body),
      h("div", { class: "actions" }, button(confirmLabel, { variant: danger ? "danger" : "", onclick: () => finish(true) }), button(cancelLabel, { variant: "quiet", onclick: () => finish(false) })),
    );
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault(); // Esc counts as "Cancel"
      finish(false);
    });
    document.body.append(dialog);
    dialog.showModal();
  });
}

// A small pop-up form. It stays open and shows the problem if `onSubmit` throws, and closes when it succeeds.
export function formDialog({ title, fields, confirmLabel = "Save", onSubmit }) {
  const dialog = h("dialog", { class: "dialog", "aria-labelledby": "dialog-title" });
  const close = () => {
    dialog.close();
    dialog.remove();
  };
  const built = fields.map((f) => field(f));
  const problem = h("div", { "aria-live": "assertive" });
  const submit = button(confirmLabel, { type: "submit" });
  const formEl = h(
    "form",
    {
      novalidate: true,
      async onsubmit(event) {
        event.preventDefault();
        if (submit.disabled) return;
        problem.replaceChildren();
        submit.disabled = true;
        try {
          await onSubmit(Object.fromEntries(fields.map((f, i) => [f.id, built[i].input.value])));
          close();
        } catch (error) {
          problem.replaceChildren(notice("error", error.message || "Something went wrong."));
        } finally {
          submit.disabled = false;
        }
      },
    },
    h("h2", { id: "dialog-title" }, title),
    built.map((b) => b.el),
    problem,
    h("div", { class: "actions" }, submit, button("Cancel", { variant: "quiet", onclick: close })),
  );
  dialog.append(formEl);
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    close();
  });
  document.body.append(dialog);
  dialog.showModal();
  built[0].input.focus();
}
