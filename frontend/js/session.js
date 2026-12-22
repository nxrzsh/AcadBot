// Who is signed in. The token lives in sessionStorage, so closing the tab signs the person out.
const KEY = "acadbot.token";
const ID_KEY = "acadbot.login";

export function createSession(storage = globalThis.sessionStorage) {
  let memory = null; // used when the browser blocks storage
  let memoryId = null;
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
    // The login ID is kept so the "choose a new password" screen can sign the person back in.
    loginId() {
      try {
        const stored = storage.getItem(ID_KEY);
        if (stored !== null) return stored;
      } catch {
        // storage unavailable: fall back to memory
      }
      return memoryId;
    },
    signIn(token, loginId = null) {
      memory = token;
      memoryId = loginId;
      try {
        storage.setItem(KEY, token);
        if (loginId === null) storage.removeItem(ID_KEY);
        else storage.setItem(ID_KEY, loginId);
      } catch {
        // kept in memory for this tab only
      }
    },
    signOut() {
      memory = null;
      memoryId = null;
      try {
        storage.removeItem(KEY);
        storage.removeItem(ID_KEY);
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
