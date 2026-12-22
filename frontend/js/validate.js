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

export function tempPasswordProblem(password) {
  const size = new TextEncoder().encode(password).length;
  if (size < 8) return "The temporary password must be at least 8 characters.";
  if (size > 72) return "The temporary password must be at most 72 bytes.";
  return null;
}

// Letters and digits that cannot be mistaken for each other (no 0/O, 1/l/I), so it can be read out or copied by hand.
const TEMP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";

export function makeTempPassword(randomBytes) {
  let out = "";
  for (const byte of randomBytes) out += TEMP_ALPHABET[byte % TEMP_ALPHABET.length];
  return out;
}

const MAX_CSV_BYTES = 2 * 1024 * 1024;

export function csvFileProblem(file) {
  if (!file) return "Choose a CSV file first.";
  if (file.size === 0) return "That file is empty.";
  if (!/\.csv$/i.test(file.name)) return "Save the list as a CSV file (File, Save As, CSV) and choose that.";
  if (file.size > MAX_CSV_BYTES) return "The file must be 2 MB or smaller.";
  return null;
}

// Both ends are "YYYY-MM-DD" from a date input, or empty when left open. That format sorts as text.
export function dateRangeProblem(since, until) {
  if (since && until && since > until) return "The “from” date must not be after the “to” date.";
  return null;
}

export function attendanceFileProblem(file) {
  if (!file) return "Choose the attendance file first.";
  if (file.size === 0) return "That file is empty.";
  if (/\.xls$/i.test(file.name)) return "Use a CSV, Excel (.xlsx) or PDF file. For an old .xls file, open it in Excel and save it as .xlsx first.";
  if (!/\.(csv|xlsx|pdf)$/i.test(file.name)) return "Use a CSV, Excel (.xlsx) or PDF file.";
  if (file.size > MAX_CSV_BYTES) return "The file must be 2 MB or smaller.";
  return null;
}
