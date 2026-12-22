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

export function button(label, { variant = "", onclick, type = "button", small = false, ...rest } = {}) {
  const cls = ["btn", variant && `btn-${variant}`, small && "btn-small"].filter(Boolean).join(" ");
  return h("button", { class: cls, type, onclick, ...rest }, label);
}

export function notice(kind, text) {
  const role = kind === "error" || kind === "warn" ? "alert" : "status";
  return h("div", { class: `notice notice-${kind}`, role }, text);
}
