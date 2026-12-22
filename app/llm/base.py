from typing import Any, Protocol

import httpx

TIMEOUT_SECONDS = 30


class ProviderError(Exception):
    """The provider could not answer. Messages never contain the API key or the response body."""


class ProviderAuthError(ProviderError):
    """The provider rejected the API key."""


class ProviderRateLimited(ProviderError):
    """The provider asked us to slow down."""


class LLMProvider(Protocol):
    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 600) -> str: ...


async def post_json(
    client: httpx.AsyncClient | None, url: str, headers: dict[str, str], payload: dict
) -> Any:
    """POST JSON and return the parsed body, turning every failure into a ProviderError.

    Error text carries the status code only: provider error bodies often echo the key back.
    """
    try:
        if client is None:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as own:
                response = await own.post(url, headers=headers, json=payload)
        else:
            response = await client.post(url, headers=headers, json=payload)
    except httpx.HTTPError:
        raise ProviderError("Could not reach the AI provider (network error or timeout)") from None

    if response.status_code in (401, 403):
        raise ProviderAuthError(f"The AI provider rejected the API key (HTTP {response.status_code})")
    if response.status_code == 429:
        raise ProviderRateLimited("The AI provider is rate limiting requests (HTTP 429)")
    if response.status_code >= 400:
        raise ProviderError(f"The AI provider returned an error (HTTP {response.status_code})")
    try:
        return response.json()
    except ValueError:
        raise ProviderError("The AI provider sent a response that is not JSON") from None
