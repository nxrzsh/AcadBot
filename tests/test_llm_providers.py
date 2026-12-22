import json

import httpx
import pytest

from app.llm.base import ProviderAuthError, ProviderError, ProviderRateLimited
from app.llm.registry import PROVIDERS, build_provider

KEY = "sk-secret-key-1234567890"
MESSAGES = [{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}, {"role": "user", "content": "bye"}]


def mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def openai_reply(text="answer"):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": text}}]})


def anthropic_reply():
    return httpx.Response(
        200, json={"content": [{"type": "text", "text": "an"}, {"type": "text", "text": "swer"}]}
    )


@pytest.mark.parametrize(
    "name,url,token_param",
    [
        ("openai", "https://api.openai.com/v1/chat/completions", "max_completion_tokens"),
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "max_tokens"),
        ("deepseek", "https://api.deepseek.com/chat/completions", "max_tokens"),
        ("groq", "https://api.groq.com/openai/v1/chat/completions", "max_tokens"),
    ],
)
async def test_openai_compatible_request_shape(name, url, token_param):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return openai_reply()

    provider = build_provider(name, KEY, "some-model", client=mock_client(handler))
    assert await provider.complete("be brief", MESSAGES, max_tokens=123) == "answer"
    assert seen["url"] == url
    assert seen["auth"] == f"Bearer {KEY}"
    assert seen["body"]["model"] == "some-model"
    assert seen["body"]["messages"] == [{"role": "system", "content": "be brief"}, *MESSAGES]
    assert seen["body"][token_param] == 123


async def test_anthropic_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return anthropic_reply()

    provider = build_provider("anthropic", KEY, "some-model", client=mock_client(handler))
    assert await provider.complete("be brief", MESSAGES, max_tokens=77) == "answer"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == KEY
    assert seen["headers"]["anthropic-version"] == "2023-06-01"
    assert seen["body"] == {"model": "some-model", "max_tokens": 77, "system": "be brief", "messages": MESSAGES}


@pytest.mark.parametrize("name", list(PROVIDERS))
@pytest.mark.parametrize(
    "status,error",
    [(401, ProviderAuthError), (403, ProviderAuthError), (429, ProviderRateLimited), (500, ProviderError), (400, ProviderError)],
)
async def test_http_errors_map_to_typed_errors_without_leaking_the_key(name, status, error):
    def handler(request):
        return httpx.Response(status, text=f"Incorrect API key provided: {KEY}")

    provider = build_provider(name, KEY, "m", client=mock_client(handler))
    with pytest.raises(error) as exc:
        await provider.complete("s", MESSAGES)
    assert type(exc.value) is error
    assert KEY not in str(exc.value)
    assert str(status) in str(exc.value)


@pytest.mark.parametrize("name", list(PROVIDERS))
async def test_network_failure_is_a_provider_error(name):
    def handler(request):
        raise httpx.ConnectTimeout(f"timed out talking with key {KEY}", request=request)

    provider = build_provider(name, KEY, "m", client=mock_client(handler))
    with pytest.raises(ProviderError) as exc:
        await provider.complete("s", MESSAGES)
    assert KEY not in str(exc.value)


@pytest.mark.parametrize("name", list(PROVIDERS))
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"content": []}),
    ],
)
async def test_malformed_response_is_a_provider_error(name, response):
    provider = build_provider(name, KEY, "m", client=mock_client(lambda request: response))
    with pytest.raises(ProviderError):
        await provider.complete("s", MESSAGES)


def test_registry_has_five_providers_with_fixed_urls():
    assert set(PROVIDERS) == {"openai", "gemini", "anthropic", "deepseek", "groq"}
    assert PROVIDERS["anthropic"].kind == "anthropic"
    assert PROVIDERS["gemini"].base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert all(spec.suggested_models for spec in PROVIDERS.values())
    assert all(spec.base_url.startswith("https://") for spec in PROVIDERS.values())


def test_unknown_provider_is_a_value_error():
    with pytest.raises(ValueError):
        build_provider("example", KEY, "m")
