from pydantic import field_validator
from pydantic_settings import BaseSettings

MIN_JWT_SECRET_LENGTH = 32
_PLACEHOLDER_SECRETS = {
    "your_secret_key_here",
    "any_long_random_string",
    "changeme",
    "change_me",
    "secret",
    "dummy",
}


class Settings(BaseSettings):
    GROQ_API_KEY: str
    MONGODB_URL: str = "mongodb://localhost:27017"
    DB_NAME: str = "acadbot"
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Login throttling: only failed attempts count, within a sliding window.
    LOGIN_WINDOW_SECONDS: int = 60
    LOGIN_MAX_FAILS_PER_USER: int = 5   # per (client IP, username)
    LOGIN_MAX_FAILS_PER_IP: int = 20    # per client IP, across usernames

    @field_validator("JWT_SECRET")
    @classmethod
    def _jwt_secret_must_be_strong(cls, value: str) -> str:
        if value.strip().lower() in _PLACEHOLDER_SECRETS or len(value) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET is a placeholder or shorter than {MIN_JWT_SECRET_LENGTH} characters. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return value

    class Config:
        env_file = ".env"


settings = Settings()
