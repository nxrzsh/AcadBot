import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.crypto import SecretsKeyError, decrypt
from app.db import SessionLocal
from app.middleware import BodySizeLimit, SecurityHeaders
from app.models import AISettings
from app.chat_guard import ChatGuard
from app.rag.ingest import ingest_unfinished
from app.ratelimit import LoginThrottle, SignupThrottle
from app.routers import ai_settings, assignments, attendance, auth, chat, documents, imports, institute, levels, me, sections, setup, staff_signup, students, subjects, titles, unanswered, uploads, users


def make_login_throttle() -> LoginThrottle:
    return LoginThrottle(
        window=settings.LOGIN_WINDOW_SECONDS,
        max_per_user=settings.LOGIN_MAX_FAILS_PER_USER,
        max_per_ip=settings.LOGIN_MAX_FAILS_PER_IP,
    )


def make_signup_throttle() -> SignupThrottle:
    return SignupThrottle(
        window=settings.STAFF_SIGNUP_WINDOW_SECONDS,
        max_per_ip=settings.STAFF_SIGNUP_MAX_PER_IP_PER_HOUR,
    )


def make_chat_guard() -> ChatGuard:
    return ChatGuard(per_minute=settings.CHAT_MAX_PER_MINUTE)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # A stored AI key that cannot be decrypted would fail on the first student question.
    # Refuse to start instead, with the reason.
    async with SessionLocal() as session:
        row = await session.get(AISettings, 1)
    if row is not None and row.api_key_encrypted:
        try:
            decrypt(row.api_key_encrypted)
        except SecretsKeyError as exc:
            raise RuntimeError(f"An AI provider key is stored but cannot be read. {exc}") from exc
    # Documents a restart interrupted are read again in the background.
    app.state.ingest_task = asyncio.create_task(ingest_unfinished())
    yield
    app.state.ingest_task.cancel()


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(
    frontend_enabled: bool = settings.FRONTEND_ENABLED,
    cors_origins: str = settings.CORS_ORIGINS,
    max_request_bytes: int = settings.MAX_REQUEST_BYTES,
) -> FastAPI:
    app = FastAPI(
        title="AcadBot", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan
    )
    app.state.login_throttle = make_login_throttle()
    app.state.signup_throttle = make_signup_throttle()
    app.state.chat_guard = make_chat_guard()

    origins = [o.strip() for o in cors_origins.split(",") if o.strip()]
    # Tokens travel in the Authorization header, never in cookies, so credentials stay off.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(BodySizeLimit, max_bytes=max_request_bytes)
    app.add_middleware(SecurityHeaders)  # added last = outermost, so refusals and 404s carry the headers too

    @app.exception_handler(SecretsKeyError)
    async def secrets_key_error(request: Request, exc: SecretsKeyError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    for module in (auth, titles, setup, institute, users, ai_settings, levels, sections, subjects, staff_signup):
        app.include_router(module.router)
    app.include_router(assignments.router)
    app.include_router(assignments.me_router)
    app.include_router(imports.router)
    app.include_router(students.router)
    app.include_router(me.router)
    app.include_router(attendance.router)
    app.include_router(uploads.router)
    app.include_router(uploads.me_router)
    app.include_router(chat.router)
    app.include_router(documents.router)
    app.include_router(unanswered.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    if frontend_enabled:  # mounted last so it never shadows /api
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


app = create_app()
