import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings

GOOD_TOKEN = "s" * 16


def make(secret="a" * 48, setup_token=GOOD_TOKEN, **extra):
    return Settings(
        DATABASE_URL="postgresql+asyncpg://u:p@localhost/db",
        SETUP_TOKEN=setup_token,
        JWT_SECRET=secret,
        _env_file=None,
        **extra,
    )


@pytest.mark.parametrize("secret", ["", "short", "your_secret_key_here", "changeme", "a" * 31])
def test_weak_jwt_secret_rejected(secret):
    with pytest.raises(ValidationError) as exc:
        make(secret=secret)
    assert "JWT_SECRET" in str(exc.value)
    assert "32" in str(exc.value)
    assert "secrets.token_urlsafe" in str(exc.value)


def test_strong_jwt_secret_accepted():
    assert make(secret="a" * 32).JWT_SECRET == "a" * 32


def test_setup_token_too_short_rejected():
    with pytest.raises(ValidationError) as exc:
        make(setup_token="x" * 15)
    assert "SETUP_TOKEN" in str(exc.value)


def test_cors_origins_default():
    assert make().CORS_ORIGINS == "http://localhost:8000"


def test_health_endpoint():
    from app.main import app

    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_document_search_defaults_come_from_the_evaluation():
    # 0.6 keeps 95% of the answerable questions in evaluation/ and drops every off-topic passage.
    # Change it only after re-running `python -m evaluation.run --real` and reading the sweep.
    settings = make()
    assert (settings.RAG_MIN_SIMILARITY, settings.RAG_TOP_PASSAGES) == (0.6, 5)
