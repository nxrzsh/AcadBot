// A small client for the AcadBot API. No page code in here, so it can be tested on its own.

export class ApiError extends Error {
  constructor(status, message, { retryAfter = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status; // 0 means the server could not be reached at all
    this.retryAfter = retryAfter;
  }
}

const GENERIC = {
  413: "That file or message is too large.",
  429: "Too many requests. Please wait a moment and try again.",
};

// Turns whatever the server sent back into one sentence a person can act on.
export function messageFromDetail(status, body) {
  const detail = body && typeof body === "object" ? body.detail : undefined;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.filter((part) => typeof part === "string" && part !== "body" && part !== "query") : [];
        const field = loc[loc.length - 1];
        return field ? `${field}: ${item.msg}` : String(item.msg);
      })
      .join("; ");
  }
  if (GENERIC[status]) return GENERIC[status];
  if (status >= 500) return "Something went wrong on the server. Please try again.";
  return `Request failed (${status}).`;
}

function withQuery(path, query) {
  if (!query) return path;
  const parts = Object.entries(query)
    .filter(([, value]) => value !== undefined && value !== null && value !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`);
  return parts.length ? `${path}?${parts.join("&")}` : path;
}

export function createApi({ fetchFn = (...args) => fetch(...args), getToken = () => null, onUnauthorized = () => {}, timeoutMs = 90000 } = {}) {
  async function request(method, path, { query, json, form, auth = true, headers: extra } = {}) {
    const headers = { ...extra }; // the lines below win over anything the caller passed
    const token = auth ? getToken() : null;
    if (token) headers.Authorization = `Bearer ${token}`;
    else delete headers.Authorization;
    let body;
    if (form !== undefined) {
      body = form; // the browser adds the multipart boundary itself
    } else if (json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(json);
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response;
    try {
      response = await fetchFn(withQuery(path, query), { method, headers, body, signal: controller.signal });
    } catch (error) {
      if (error && error.name === "AbortError") throw new ApiError(0, "The server took too long to answer. Please try again.");
      throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
    } finally {
      clearTimeout(timer);
    }

    if (response.status === 204) return null;
    const isJson = (response.headers.get("content-type") || "").includes("application/json");
    let data = null;
    if (isJson) {
      try {
        data = await response.json();
      } catch {
        data = null;
      }
    }

    if (!response.ok) {
      if (response.status === 401 && auth) {
        onUnauthorized();
        throw new ApiError(401, "Your session has ended. Please sign in again.");
      }
      const retryAfter = parseInt(response.headers.get("retry-after") || "", 10);
      throw new ApiError(response.status, messageFromDetail(response.status, data), { retryAfter: Number.isNaN(retryAfter) ? null : retryAfter });
    }
    if (!isJson || data === null) throw new ApiError(response.status, "The server sent an unexpected response.");
    return data;
  }

  return {
    get: (path, options) => request("GET", path, options),
    post: (path, json, options) => request("POST", path, { ...options, json }),
    patch: (path, json, options) => request("PATCH", path, { ...options, json }),
    put: (path, json, options) => request("PUT", path, { ...options, json }),
    delete: (path, options) => request("DELETE", path, options),
    upload: (method, path, form, options) => request(method, path, { ...options, form }),
  };
}
