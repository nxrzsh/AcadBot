// Checks that run in the browser before a form is sent, so people get an answer without waiting.
// The server checks everything again; these only save a round trip.

const MIN_BYTES = 8;
const MAX_BYTES = 72; // the server's limit: longer passwords would be silently cut short

export function newPasswordProblem(password, again) {
  const size = new TextEncoder().encode(password).length;
  if (size < MIN_BYTES) return `The password must be at least ${MIN_BYTES} characters.`;
  if (size > MAX_BYTES) return `The password is too long (${MAX_BYTES} bytes at most).`;
  if (password !== again) return "The two passwords do not match.";
  return null;
}

export function required(value, label) {
  return value === undefined || value === null || String(value).trim() === "" ? `${label} is required.` : null;
}

const LOGO_TYPES = ["image/png", "image/jpeg", "image/webp"];
const MAX_LOGO_BYTES = 1024 * 1024;

export function logoProblem(file) {
  if (!file) return "Choose an image file first.";
  if (file.size === 0) return "That file is empty.";
  if (!LOGO_TYPES.includes(file.type)) return "The logo must be a PNG, JPEG or WebP image.";
  if (file.size > MAX_LOGO_BYTES) return "The logo must be 1 MB or smaller.";
  return null;
}

export function aiFormProblem({ provider, model, apiKey, hasKey }) {
  if (!provider) return "Choose an AI provider.";
  if (!model || !model.trim()) return "Model is required.";
  if (!hasKey && (!apiKey || !apiKey.trim())) return "Enter the API key from your AI provider.";
  return null;
}
