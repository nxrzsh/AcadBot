// Who is signed in. The token lives in sessionStorage, so closing the tab signs the person out.
const KEY = "acadbot.token";

export function createSession(storage = globalThis.sessionStorage) {
  let memory = null; // used when the browser blocks storage
  let notice = null;
  return {
    token() {
      try {
        const stored = storage.getItem(KEY);
        if (stored !== null) return stored;
      } catch {
        // storage unavailable: fall back to memory
      }
      return memory;
    },
    signIn(token) {
      memory = token;
      try {
        storage.setItem(KEY, token);
      } catch {
        // kept in memory for this tab only
      }
    },
    signOut() {
      memory = null;
      try {
        storage.removeItem(KEY);
      } catch {
        // nothing to remove
      }
    },
    leaveNotice(text) {
      notice = text;
    },
    takeNotice() {
      const text = notice;
      notice = null;
      return text;
    },
  };
}
