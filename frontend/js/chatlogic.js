// The parts of the chat that do not need a page.
import { ApiError } from "./api.js";

export const MAX_QUESTION = 2000; // the server's limit

export function mergeOlder(shown, older) {
  const have = new Set(shown.map((m) => m.seq));
  return [...older.filter((m) => !have.has(m.seq)), ...shown];
}

export function chatErrorText(error) {
  if (error instanceof ApiError && error.status === 429) {
    const wait = error.retryAfter
      ? `Please wait ${error.retryAfter} ${error.retryAfter === 1 ? "second" : "seconds"}`
      : "Please wait a moment";
    return `You are sending questions too quickly. ${wait}, then send it again.`;
  }
  const text = error && error.message ? error.message : "Something went wrong.";
  return `${text} Your question is still in the box.`;
}

export function firstName(name) {
  return (name || "").trim().split(/\s+/)[0] || "there";
}

export const MAX_CHIPS = 4;

// What to offer in an empty chat: questions the student's documents can answer first, then the
// usual ones, no repeats, four at most. Anything that is not a non-blank string is ignored.
export function suggestionChips(fromDocuments, usual) {
  const chips = [];
  for (const text of [...(fromDocuments || []), ...usual]) {
    if (typeof text !== "string" || !text.trim() || chips.includes(text)) continue;
    chips.push(text);
  }
  return chips.slice(0, MAX_CHIPS);
}

export function canSend(text, busy) {
  const trimmed = text.trim();
  return !busy && trimmed.length > 0 && trimmed.length <= MAX_QUESTION;
}
