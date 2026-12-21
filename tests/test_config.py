import pytest
from pydantic import ValidationError

from config import Settings


def make(secret):
    return Settings(GROQ_API_KEY="k", JWT_SECRET=secret, _env_file=None)


@pytest.mark.parametrize("secret", ["", "short", "your_secret_key_here", "changeme", "a" * 31])
def test_weak_secret_is_rejected(secret):
    with pytest.raises(ValidationError) as exc:
        make(secret)
    assert "JWT_SECRET" in str(exc.value)
    assert "secrets.token_urlsafe" in str(exc.value)  # tells the user how to fix it


def test_strong_secret_is_accepted():
    assert make("a" * 32).JWT_SECRET == "a" * 32
