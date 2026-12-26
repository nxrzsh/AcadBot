from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crypto import SecretsKeyError, decrypt, encrypt
from app.db import get_session
from app.deps import require_roles
from app.llm.base import LLMProvider, ProviderError
from app.llm.registry import PROVIDERS, build_provider
from app.models import AISettings, Role, User

CONNECTION_TEST_TOKENS = 256

router = APIRouter(prefix="/api/admin/ai", tags=["ai"])
admin_only = require_roles(Role.admin)


class AIView(BaseModel):
    provider: str | None
    model: str | None
    key_last4: str | None
    source: Literal["database", "env", "none"]


class AIUpdate(BaseModel):
    provider: Literal["openai", "gemini", "anthropic", "deepseek", "groq"]
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    api_key: str | None = None  # omitted: keep the stored key

    @field_validator("api_key")
    @classmethod
    def _key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()  # pasted keys often carry a trailing newline
        if not value:
            raise ValueError("api_key cannot be blank")
        return value


async def get_provider(session: AsyncSession) -> LLMProvider | None:
    """The provider the app should use: the admin's saved choice, else the .env fallback, else none."""
    row = await session.get(AISettings, 1)
    if row is not None and row.api_key_encrypted:
        return build_provider(row.provider, decrypt(row.api_key_encrypted), row.model)
    if settings.LLM_PROVIDER and settings.LLM_API_KEY and settings.LLM_MODEL:
        return build_provider(settings.LLM_PROVIDER, settings.LLM_API_KEY, settings.LLM_MODEL)
    return None


async def get_active_provider(session: AsyncSession = Depends(get_session)) -> LLMProvider | None:
    return await get_provider(session)


async def _view(session: AsyncSession) -> AIView:
    row = await session.get(AISettings, 1)
    if row is not None:
        try:
            last4 = decrypt(row.api_key_encrypted)[-4:] if row.api_key_encrypted else None
        except SecretsKeyError:
            last4 = None  # still show provider and model so the admin can see what is wrong
        return AIView(provider=row.provider, model=row.model, key_last4=last4, source="database")
    if settings.LLM_PROVIDER:
        return AIView(
            provider=settings.LLM_PROVIDER,
            model=settings.LLM_MODEL or None,
            key_last4=settings.LLM_API_KEY[-4:] or None,
            source="env",
        )
    return AIView(provider=None, model=None, key_last4=None, source="none")


@router.get("/providers")
async def list_providers(_: User = Depends(admin_only)) -> list[dict]:
    return [
        {"name": p.name, "label": p.label, "suggested_models": list(p.suggested_models)}
        for p in PROVIDERS.values()
    ]


@router.get("", response_model=AIView)
async def read_settings(
    _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> AIView:
    return await _view(session)


@router.put("", response_model=AIView)
async def save_settings(
    body: AIUpdate,
    admin: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> AIView:
    row = await session.get(AISettings, 1)
    if body.api_key is None and (row is None or not row.api_key_encrypted):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="api_key is required")
    encrypted = encrypt(body.api_key) if body.api_key is not None else None  # may raise SecretsKeyError
    if row is None:
        row = AISettings(id=1, provider=body.provider, model=body.model, api_key_encrypted=encrypted)
        session.add(row)
    else:
        row.provider, row.model = body.provider, body.model
        if encrypted is not None:
            row.api_key_encrypted = encrypted
    row.updated_by = admin.id
    await session.commit()
    return await _view(session)


@router.post("/test")
async def test_connection(
    _: User = Depends(admin_only), provider: LLMProvider | None = Depends(get_active_provider)
) -> dict:
    if provider is None:
        return {"ok": False, "error": "No AI provider is configured yet."}
    try:
        # Room for a model that thinks before it answers: with a handful of tokens it spends them all
        # thinking, the provider returns no text, and a working model is reported as broken.
        await provider.complete(
            "Reply with the single word OK.", [{"role": "user", "content": "ping"}], max_tokens=CONNECTION_TEST_TOKENS
        )
    except ProviderError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True}
