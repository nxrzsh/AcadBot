import { button, card, field, form, h, notice, render } from "../../ui.js";
import { aiFormProblem } from "../../validate.js";

const SOURCE = {
  database: "Saved here in the admin console.",
  env: "Taken from the server's .env file. Saving here replaces it.",
  none: "No AI provider is set up yet, so students cannot chat.",
};

export async function show({ api, content, toast }) {
  const [current, providers] = await Promise.all([api.get("/api/admin/ai"), api.get("/api/admin/ai/providers")]);
  const hasKey = Boolean(current.key_last4);

  const provider = field({
    label: "AI provider",
    id: "ai-provider",
    options: [{ value: "", label: "Choose…" }, ...providers.map((p) => ({ value: p.name, label: p.label }))],
    value: current.provider || "",
    required: true,
  });
  const model = field({ label: "Model", id: "ai-model", value: current.model || "", list: "ai-models", required: true, maxlength: 100, hint: "Pick a suggestion or type any model name your provider accepts. Model names change over time." });
  const key = field({
    label: "API key",
    id: "ai-key",
    type: "password",
    autocomplete: "off",
    required: !hasKey,
    hint: hasKey ? `A key ending in ${current.key_last4} is saved. Leave this empty to keep it. The key is never shown again.` : "Paste the key from your AI provider. It is stored encrypted and never shown again.",
  });
  const models = h("datalist", { id: "ai-models" });
  const showModels = () => {
    const match = providers.find((p) => p.name === provider.input.value);
    models.replaceChildren(...(match ? match.suggested_models.map((m) => h("option", { value: m })) : []));
  };
  provider.input.addEventListener("change", showModels);
  showModels();

  const result = h("div", { "aria-live": "polite" });
  const test = button("Test the connection", {
    variant: "quiet",
    async onclick(event) {
      const trigger = event.currentTarget;
      trigger.disabled = true;
      result.replaceChildren(h("p", { class: "loading" }, "Asking the provider"));
      try {
        const outcome = await api.post("/api/admin/ai/test", {});
        result.replaceChildren(outcome.ok ? notice("ok", "The provider answered. Students can chat.") : notice("error", outcome.error || "The provider did not answer."));
      } catch (error) {
        result.replaceChildren(notice("error", error.message));
      } finally {
        trigger.disabled = false;
      }
    },
  });

  const settings = form({
    submitLabel: "Save",
    extraActions: [test],
    children: [provider.el, model.el, key.el, models],
    async onSubmit() {
      const typed = key.input.value.trim();
      const problem = aiFormProblem({ provider: provider.input.value, model: model.input.value, apiKey: typed, hasKey });
      if (problem) throw new Error(problem);
      const body = { provider: provider.input.value, model: model.input.value.trim() };
      if (typed) body.api_key = typed;
      await api.put("/api/admin/ai", body);
      toast("AI settings saved. Use “Test the connection” to check them.");
      await show({ api, content, toast });
    },
  });

  render(
    content,
    h("h1", {}, "AI assistant"),
    card(
      h("p", {}, SOURCE[current.source]),
      notice("info", "To answer, the assistant sends the student's question, their class and subjects, and their own attendance numbers to the provider you choose here. Student names and login IDs are never sent."),
      settings,
      result,
    ),
  );
}
