import logging

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.config import settings
from app.crypto import decrypt
from app.deps import get_institute  # noqa: F401  (ensures deps import cleanly)
from app.llm.base import ProviderAuthError
from app.main import app
from app.models import AISettings, Role
from app.routers.ai_settings import get_active_provider, get_provider
from tests.helpers import auth, make_user

KEY = "sk-abcdef-1234"


@pytest.fixture(autouse=True)
def secrets_key(monkeypatch):
    monkeypatch.setattr(settings, "SECRETS_KEY", Fernet.generate_key().decode())


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", Role.admin, title="Principal")


def put(client, admin, **changes):
    body = {"provider": "groq", "model": "llama-3.1-8b-instant", "api_key": KEY, **changes}
    body = {k: v for k, v in body.items() if v is not None}
    return client.put("/api/admin/ai", headers=auth(admin), json=body)


class FakeProvider:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    async def complete(self, system, messages, max_tokens=600):
        self.calls.append((system, messages, max_tokens))
        if self.error:
            raise self.error
        return "OK"


@pytest.fixture
def fake_provider():
    fake = FakeProvider()
    app.dependency_overrides[get_active_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_active_provider, None)


async def test_providers_list_has_all_five(client, admin):
    body = (await client.get("/api/admin/ai/providers", headers=auth(admin))).json()
    assert {p["name"] for p in body} == {"openai", "gemini", "anthropic", "deepseek", "groq"}
    assert all(p["label"] and p["suggested_models"] for p in body)


async def test_source_none_when_nothing_configured(client, admin):
    body = (await client.get("/api/admin/ai", headers=auth(admin))).json()
    assert body == {"provider": None, "model": None, "key_last4": None, "source": "none"}


async def test_put_stores_encrypted_and_get_shows_only_last4(client, admin, session):
    response = await put(client, admin)
    assert response.status_code == 200
    assert response.json() == {"provider": "groq", "model": "llama-3.1-8b-instant", "key_last4": "1234", "source": "database"}
    assert KEY not in response.text
    assert KEY not in (await client.get("/api/admin/ai", headers=auth(admin))).text
    row = (await session.execute(select(AISettings))).scalar_one()
    assert KEY.encode() not in row.api_key_encrypted
    assert decrypt(row.api_key_encrypted) == KEY
    assert row.updated_by == admin.id


async def test_put_strips_whitespace_and_newline(client, admin, session):
    assert (await put(client, admin, api_key=f"  {KEY}\n")).status_code == 200
    row = (await session.execute(select(AISettings))).scalar_one()
    assert decrypt(row.api_key_encrypted) == KEY


@pytest.mark.parametrize("blank", ["", "   ", "\n"])
async def test_put_blank_key_422(client, admin, blank):
    assert (await put(client, admin, api_key=blank)).status_code == 422


@pytest.mark.parametrize("bad", [{"provider": "example"}, {"model": ""}, {"model": "   "}])
async def test_put_validation_422(client, admin, bad):
    assert (await put(client, admin, **bad)).status_code == 422


async def test_put_without_key_keeps_existing_key(client, admin, session):
    await put(client, admin)
    response = await put(client, admin, provider="openai", model="gpt-4o-mini", api_key=None)
    assert response.status_code == 200
    assert response.json()["provider"] == "openai"
    assert response.json()["key_last4"] == "1234"


async def test_put_without_key_and_nothing_stored_422(client, admin):
    assert (await put(client, admin, api_key=None)).status_code == 422


async def test_put_without_secrets_key_503_with_clear_message(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "SECRETS_KEY", "")
    response = await put(client, admin)
    assert response.status_code == 503
    assert "SECRETS_KEY" in response.json()["detail"]


async def test_database_wins_over_env(client, admin, session, monkeypatch):
    for name, value in (("LLM_PROVIDER", "openai"), ("LLM_API_KEY", "env-key-9999"), ("LLM_MODEL", "env-model")):
        monkeypatch.setattr(settings, name, value)
    env_view = (await client.get("/api/admin/ai", headers=auth(admin))).json()
    assert (env_view["source"], env_view["provider"], env_view["key_last4"]) == ("env", "openai", "9999")
    await put(client, admin)
    assert (await client.get("/api/admin/ai", headers=auth(admin))).json()["source"] == "database"
    provider = await get_provider(session)
    assert provider._model == "llama-3.1-8b-instant"
    assert provider._api_key == KEY


async def test_get_provider_none_when_unconfigured(session):
    assert await get_provider(session) is None


async def test_test_endpoint_ok(client, admin, fake_provider):
    response = await client.post("/api/admin/ai/test", headers=auth(admin))
    assert response.json() == {"ok": True}
    assert len(fake_provider.calls) == 1
    # Short, but with room for a model that thinks first: if it spends its whole answer length
    # thinking, the test reports a working model as broken and the admin cannot raise the limit.
    assert 128 <= fake_provider.calls[0][2] <= 512


async def test_test_endpoint_failure_reports_the_reason_without_the_key(client, admin, fake_provider):
    fake_provider.error = ProviderAuthError("The AI provider rejected the API key (HTTP 401)")
    body = (await client.post("/api/admin/ai/test", headers=auth(admin))).json()
    assert body["ok"] is False
    assert "401" in body["error"]
    assert KEY not in body["error"]


async def test_test_endpoint_with_no_provider(client, admin):
    body = (await client.post("/api/admin/ai/test", headers=auth(admin))).json()
    assert body == {"ok": False, "error": "No AI provider is configured yet."}


async def test_staff_and_student_get_403_everywhere(client, session):
    staff = await make_user(session, "s1", Role.staff, title="Lecturer")
    student = await make_user(session, "st1", Role.student)
    for user in (staff, student):
        h = auth(user)
        assert (await client.get("/api/admin/ai", headers=h)).status_code == 403
        assert (await client.get("/api/admin/ai/providers", headers=h)).status_code == 403
        assert (await client.put("/api/admin/ai", headers=h, json={"provider": "groq", "model": "m", "api_key": KEY})).status_code == 403
        assert (await client.post("/api/admin/ai/test", headers=h)).status_code == 403


async def test_key_never_reaches_the_logs(client, admin, fake_provider, caplog):
    caplog.set_level(logging.DEBUG)
    await put(client, admin)
    await client.get("/api/admin/ai", headers=auth(admin))
    await client.post("/api/admin/ai/test", headers=auth(admin))
    assert KEY not in caplog.text


async def test_startup_refuses_when_a_stored_key_cannot_be_decrypted(client, admin, monkeypatch):
    await put(client, admin)
    monkeypatch.setattr(settings, "SECRETS_KEY", "")
    with pytest.raises(RuntimeError) as exc:
        async with app.router.lifespan_context(app):
            pass
    assert "SECRETS_KEY" in str(exc.value)


async def test_startup_ok_when_nothing_stored_or_key_matches(client, admin):
    async with app.router.lifespan_context(app):
        pass
    await put(client, admin)
    async with app.router.lifespan_context(app):
        pass
