// The student's home: a chat with the assistant, and beside it their class and attendance.
import { canSend, chatErrorText, firstName, MAX_QUESTION, mergeOlder, suggestionChips } from "../chatlogic.js";
import { attendanceStatus, barBlocks, dateTime, percent, plural, shortDate } from "../format.js";
import { sourceLines } from "../documents.js";
import { pixelBot } from "../pixelbot.js";
import { button, card, confirmDialog, h, notice, render } from "../ui.js";

const PAGE = 20;
const BAR_BLOCKS = 20;
const SUGGESTIONS = ["How is my attendance?", "Who teaches me?", "How many classes can I miss?"];

async function orNull(promise) {
  try {
    return await promise;
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
}

function bubble(role, text, createdAt, sources) {
  const iso = createdAt || new Date().toISOString();
  const lines = sourceLines(sources);
  const body = h(
    "div",
    { class: "msg-bubble" },
    h("div", { class: "msg-text" }, text),
    lines.length ? h("div", { class: "msg-sources" }, h("strong", {}, "Sources"), h("ul", {}, lines.map((line) => h("li", {}, line)))) : null,
    h("time", { class: "msg-time", datetime: iso }, dateTime(iso)),
  );
  return role === "user"
    ? h("div", { class: "msg msg-user" }, body)
    : h("div", { class: "msg msg-bot" }, h("div", { class: "msg-avatar" }, pixelBot()), body);
}

function typingIndicator() {
  return h(
    "div",
    { class: "msg msg-bot typing", role: "status" },
    h("div", { class: "msg-avatar" }, pixelBot()),
    h("div", { class: "msg-bubble" }, h("span", { class: "visually-hidden" }, "The assistant is typing"), h("span", { class: "dot" }), h("span", { class: "dot" }), h("span", { class: "dot" })),
  );
}

function attendanceItem(title, numbers, threshold) {
  const status = attendanceStatus(numbers, threshold);
  const filled = barBlocks(numbers.percentage, BAR_BLOCKS);
  const showNumbers = numbers.has_data !== false && numbers.classes_held > 0;
  return h(
    "div",
    { class: "att-item" },
    h("h3", {}, title),
    showNumbers
      ? h(
          "div",
          { class: "att-numbers" },
          h("span", {}, `${numbers.classes_attended} of ${plural(numbers.classes_held, "class", "classes")}`),
          h("strong", {}, percent(numbers.percentage)),
        )
      : null,
    showNumbers ? h("div", { class: `bar ${status.tone}`, "aria-hidden": "true" }, Array.from({ length: BAR_BLOCKS }, (_, i) => h("i", { class: i < filled ? "on" : "" }))) : null,
    h("p", { class: `att-status ${status.tone}` }, status.text),
    numbers.as_of_date ? h("small", { class: "muted" }, `Updated ${shortDate(numbers.as_of_date)}`) : null,
  );
}

function sidePanel(institute, section, attendance) {
  const classCard = section
    ? card(
        h("h2", {}, "Your class"),
        h("p", {}, `${section.level.name}, section ${section.section.name}`),
        section.subjects.length
          ? h(
              "ul",
              { class: "subject-list" },
              section.subjects.map((subject) =>
                h(
                  "li",
                  {},
                  h("strong", {}, subject.name + (subject.code ? ` (${subject.code})` : "")),
                  h("br"),
                  subject.teachers.length ? subject.teachers.map((t) => t.name + (t.title ? ` (${t.title})` : "")).join(", ") : "No teacher assigned yet",
                ),
              ),
            )
          : h("p", { class: "muted" }, "No subjects have been added to your class yet."),
      )
    : card(h("h2", {}, "Your class"), h("p", { class: "muted" }, `You have not been placed in a ${institute.term_label} yet. Please ask your office.`));

  const items = [];
  if (attendance.overall && attendance.overall.classes_held > 0) {
    items.push(attendanceItem("Overall", { has_data: true, ...attendance.overall }, attendance.threshold));
  }
  for (const subject of attendance.subjects) items.push(attendanceItem(subject.subject_name + (subject.subject_code ? ` (${subject.subject_code})` : ""), subject, attendance.threshold));
  const attendanceCard = card(
    h("h2", {}, "Your attendance"),
    h("p", { class: "muted" }, `Minimum required: ${attendance.threshold}%`),
    items.length ? items : h("p", { class: "muted" }, "Nothing to show yet."),
  );
  return h("aside", { class: "side", "aria-label": "Your class and attendance" }, classCard, attendanceCard);
}

// Questions the student's documents can answer. A bonus: if it cannot be loaded, the usual chips stay.
async function documentQuestions(api) {
  try {
    return (await api.get("/api/chat/suggestions")).questions;
  } catch {
    return [];
  }
}

export async function show({ api, institute, user, main, toast }) {
  const [section, attendance, history, fromDocuments] = await Promise.all([
    orNull(api.get("/api/me/section")),
    api.get("/api/me/attendance"),
    api.get("/api/chat/history", { query: { limit: PAGE } }),
    documentQuestions(api),
  ]);
  const chips = suggestionChips(fromDocuments, SUGGESTIONS);

  let shown = history.messages;
  let hasMore = history.has_more;
  let busy = false;

  const log = h("div", { class: "chat-log", role: "log", "aria-live": "polite", "aria-label": "Conversation", tabindex: "0" });
  const suggestions = h("div", { class: "suggestions" });
  const input = h("textarea", { class: "textarea", id: "chat-input", maxlength: MAX_QUESTION + 500, rows: 2, placeholder: "Ask about your classes, teachers, attendance or school rules" });
  const counter = h("span", { class: "counter" }, `0/${MAX_QUESTION}`);
  const send = button("Send", { type: "submit" });
  const clearButton = button("Clear chat", { variant: "quiet", small: true });

  function scrollToEnd() {
    log.scrollTop = log.scrollHeight;
  }

  function paint() {
    const nodes = [];
    if (hasMore) nodes.push(button("Show earlier messages", { variant: "quiet", small: true, class: "earlier", onclick: loadEarlier }));
    if (shown.length === 0) {
      nodes.push(bubble("assistant", `Hi ${firstName(user.name)}! I can tell you about your subjects, your teachers, your attendance and what is in your school's documents. What would you like to know?`));
    }
    for (const m of shown) nodes.push(bubble(m.role, m.content, m.created_at, m.sources));
    log.replaceChildren(...nodes);
    render(
      suggestions,
      ...(shown.length === 0 ? chips.map((text) => button(text, { variant: "quiet", small: true, onclick: () => ask(text) })) : []),
    );
    scrollToEnd();
  }

  async function loadEarlier(event) {
    const trigger = event.currentTarget;
    trigger.disabled = true;
    try {
      const older = await api.get("/api/chat/history", { query: { before: shown[0].seq, limit: PAGE } });
      const before = log.scrollHeight;
      shown = mergeOlder(shown, older.messages);
      hasMore = older.has_more;
      paint();
      log.scrollTop = log.scrollHeight - before; // stay where the reader was
    } catch (error) {
      trigger.disabled = false;
      toast(error.message, "error");
    }
  }

  function refreshControls() {
    input.disabled = busy;
    send.disabled = busy;
    clearButton.disabled = busy;
    const length = input.value.trim().length;
    counter.textContent = `${length}/${MAX_QUESTION}`;
    counter.classList.toggle("over", length > MAX_QUESTION);
  }

  async function ask(text) {
    if (!canSend(text, busy)) {
      if (text.trim().length > MAX_QUESTION) toast(`Please keep your question under ${MAX_QUESTION} characters.`, "error");
      return;
    }
    const question = text.trim();
    busy = true;
    input.value = "";
    refreshControls();
    suggestions.replaceChildren();
    log.querySelectorAll(".chat-problem").forEach((el) => el.remove());
    const mine = bubble("user", question);
    const typing = typingIndicator();
    log.append(mine, typing);
    scrollToEnd();
    try {
      const answer = await api.post("/api/chat", { message: question });
      const now = new Date().toISOString();
      shown = [...shown, { seq: answer.question_seq, role: "user", content: question, created_at: now }, { seq: answer.reply_seq, role: "assistant", content: answer.reply, sources: answer.sources, created_at: now }];
      typing.replaceWith(bubble("assistant", answer.reply, now, answer.sources));
    } catch (error) {
      typing.remove();
      mine.remove();
      input.value = question; // nothing was saved on the server, so the person can simply try again
      const problem = notice("error", chatErrorText(error));
      problem.classList.add("chat-problem");
      log.append(problem);
    } finally {
      busy = false;
      refreshControls();
      scrollToEnd();
      input.focus();
    }
  }

  async function clearChat() {
    const yes = await confirmDialog({
      title: "Clear this conversation?",
      body: "All your messages with the assistant will be deleted. This cannot be undone.",
      confirmLabel: "Clear it",
      danger: true,
    });
    if (!yes) return;
    try {
      await api.delete("/api/chat/history");
      shown = [];
      hasMore = false;
      paint();
      toast("Conversation cleared.");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  clearButton.addEventListener("click", clearChat);
  input.addEventListener("input", refreshControls);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      ask(input.value);
    }
  });

  const composer = h(
    "form",
    { class: "composer", novalidate: true, onsubmit: (event) => { event.preventDefault(); ask(input.value); } },
    h("label", { class: "visually-hidden", for: "chat-input" }, "Your question"),
    input,
    h("div", { class: "composer-row" }, counter, send),
  );

  const chatCard = card(h("div", { class: "chat-head" }, h("h2", {}, "Ask AcadBot"), clearButton), log, suggestions, composer);
  chatCard.classList.add("chat");
  render(main, h("div", { class: "chat-layout" }, chatCard, sidePanel(institute, section, attendance)));
  paint();
  refreshControls();
  input.focus();
}
