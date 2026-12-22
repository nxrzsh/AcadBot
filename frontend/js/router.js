// Hash-based routing: the address looks like  /#/admin/people  so the server needs no special rules.

export function parseHash(hash) {
  const raw = (hash || "").replace(/^#/, "");
  const [pathPart, queryPart = ""] = raw.split("?");
  let path = pathPart || "/";
  if (path.length > 1) path = path.replace(/\/+$/, "") || "/";
  const query = {};
  for (const [key, value] of new URLSearchParams(queryPart)) query[key] = value;
  return { path, query };
}

function decode(part) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

export function matchRoute(routes, path) {
  const wanted = path.split("/").filter(Boolean);
  for (const route of routes) {
    const pattern = route.pattern.split("/").filter(Boolean);
    if (pattern.length !== wanted.length) continue;
    const params = {};
    const fits = pattern.every((segment, index) => {
      if (segment.startsWith(":")) {
        params[segment.slice(1)] = decode(wanted[index]);
        return true;
      }
      return segment === wanted[index];
    });
    if (fits) return { route, params };
  }
  return null;
}

export function navigate(path) {
  const target = `#${path}`;
  if (location.hash === target) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = target;
}

export function startRouter(onRoute) {
  const run = () => onRoute(parseHash(location.hash));
  window.addEventListener("hashchange", run);
  run();
}
