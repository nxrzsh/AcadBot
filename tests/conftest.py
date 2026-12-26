import os

import pytest

# The suite truncates tables and downgrades the schema, so it must only ever touch a database
# that is clearly a test database. An exported DATABASE_URL is deliberately ignored.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test"
)
_database_name = TEST_DATABASE_URL.rsplit("/", 1)[-1].split("?")[0]
if not _database_name.endswith("_test"):
    pytest.exit(
        f"Refusing to run: the test database is named {_database_name!r}. "
        "Its name must end with '_test' because the tests wipe it.",
        returncode=2,
    )

# Must be set before any app module is imported (config.Settings() runs at import).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("SETUP_TOKEN", "test-setup-token-1234")
os.environ.setdefault("JWT_SECRET", "x" * 48)

import subprocess
import sys

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text


@pytest.fixture(autouse=True)
def _model_free_embeddings():
    """Document search uses the hashing stand-in in every test, so no model is ever loaded."""
    from app.rag.embedder import HashingEmbedder, set_embedder

    set_embedder(HashingEmbedder())
    yield
    set_embedder(None)


@pytest.fixture(autouse=True)
def _no_provider_when_documents_are_read(monkeypatch):
    """Reading a document asks the AI provider for suggested questions. In tests it never finds
    one, even if a key is set in the environment; a test that wants one installs its own."""
    from app.rag import suggest

    async def none():
        return None

    monkeypatch.setattr(suggest, "_current_provider", none)


@pytest.fixture(scope="session")
def migrated_db():
    """Rebuild the test schema from the migrations, once per run."""
    for args in (["downgrade", "base"], ["upgrade", "head"]):
        subprocess.run([sys.executable, "-m", "alembic", *args], check=True)


@pytest_asyncio.fixture
async def session(migrated_db):
    from app.db import SessionLocal, engine

    async with SessionLocal() as s:
        yield s
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_settings, users, institute, levels, sections, subjects, staff_signups "
                "RESTART IDENTITY CASCADE"
            )
        )


@pytest_asyncio.fixture
async def client(session):
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session", autouse=True)
def _fast_bcrypt():
    """bcrypt at production cost makes the suite slow; tests do not need the cost."""
    import app.security
    from app.security import pwd_context

    pwd_context.update(bcrypt__rounds=4)
    app.security.TEMPORARY_PASSWORD_ROUNDS = 4


@pytest.fixture(autouse=True)
def _fresh_login_throttle():
    """Every test starts with an empty throttle; ASGI tests all share one client IP."""
    from app.main import app, make_login_throttle

    app.state.login_throttle = make_login_throttle()


@pytest.fixture(autouse=True)
def _fresh_signup_throttle():
    from app.main import app, make_signup_throttle

    app.state.signup_throttle = make_signup_throttle()


@pytest.fixture(autouse=True)
def _fresh_chat_guard():
    from app.main import app, make_chat_guard

    app.state.chat_guard = make_chat_guard()


@pytest.fixture
def provider():
    """Installs a FakeProvider as the app's AI provider for the test, and removes it afterwards."""
    from app.main import app
    from app.routers.ai_settings import get_active_provider
    from tests.helpers import FakeProvider

    fake = FakeProvider()
    app.dependency_overrides[get_active_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_active_provider, None)
