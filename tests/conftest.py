import os

# Must be set before any app module is imported (config.Settings() runs at import).
os.environ.setdefault(
    "DATABASE_URL",
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test",
    ),
)
os.environ.setdefault("SETUP_TOKEN", "test-setup-token-1234")
os.environ.setdefault("JWT_SECRET", "x" * 48)

import subprocess
import sys

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text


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
        await conn.execute(text("TRUNCATE ai_settings, users, institute RESTART IDENTITY CASCADE"))


@pytest_asyncio.fixture
async def client(session):
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session", autouse=True)
def _fast_bcrypt():
    """bcrypt at production cost makes the suite slow; tests do not need the cost."""
    from app.security import pwd_context

    pwd_context.update(bcrypt__rounds=4)


@pytest.fixture(autouse=True)
def _fresh_login_throttle():
    """Every test starts with an empty throttle; ASGI tests all share one client IP."""
    from app.main import app, make_login_throttle

    app.state.login_throttle = make_login_throttle()
