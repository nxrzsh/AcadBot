import httpx

from app.llm.base import ProviderError, post_json

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class AnthropicProvider:
    def __init__(self, api_key: str, model: str, client: httpx.AsyncClient | None = None):
        self._api_key = api_key
        self._model = model
        self._client = client

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 600) -> str:
        payload = {
            "model": self._model,
            "max_tokens": max_tokens,  # required by this API
            "system": system,
            "messages": messages,
        }
        headers = {"x-api-key": self._api_key, "anthropic-version": API_VERSION}
        data = await post_json(self._client, API_URL, headers, payload)
        try:
            blocks = [b["text"] for b in data["content"] if b.get("type") == "text"]
        except (KeyError, TypeError):
            raise ProviderError("The AI provider sent a response in an unexpected shape") from None
        if not blocks:
            raise ProviderError("The AI provider sent a response with no text")
        return "".join(blocks)
