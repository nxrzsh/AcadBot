import httpx

from app.llm.base import ProviderError, post_json


class OpenAICompatProvider:
    """Chat completions as spoken by OpenAI, Gemini (compat endpoint), DeepSeek and Groq."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
        token_param: str = "max_tokens",
    ):
        self._url = f"{base_url}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._client = client
        self._token_param = token_param

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 600) -> str:
        payload = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, *messages],
            self._token_param: max_tokens,
        }
        data = await post_json(
            self._client, self._url, {"Authorization": f"Bearer {self._api_key}"}, payload
        )
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError("The AI provider sent a response in an unexpected shape") from None
