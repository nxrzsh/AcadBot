from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_LENGTH = 32
MIN_SETUP_TOKEN_LENGTH = 16
_PLACEHOLDER_SECRETS = {
    "your_secret_key_here",
    "any_long_random_string",
    "changeme",
    "change_me",
    "secret",
    "dummy",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    DATABASE_URL: str
    # Protects the first-run setup screen. Anyone who can reach the server before
    # setup is complete could otherwise claim the institute.
    SETUP_TOKEN: str
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Encrypts the AI provider key stored in the database (a Fernet key).
    SECRETS_KEY: str = ""

    # Optional first-start AI provider; the admin console value wins once saved.
    LLM_PROVIDER: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""

    # Largest request body the API accepts (bytes). Uploads are checked again per endpoint.
    MAX_REQUEST_BYTES: int = 5 * 1024 * 1024

    FRONTEND_ENABLED: bool = True
    CORS_ORIGINS: str = "http://localhost:8000"

    # Login throttling: only failed attempts count, within a sliding window.
    LOGIN_WINDOW_SECONDS: int = 60
    LOGIN_MAX_FAILS_PER_USER: int = 5   # per (client IP, login id)
    LOGIN_MAX_FAILS_PER_IP: int = 20    # per client IP, across login ids

    # Staff account requests (only when the admin has turned sign-up on). The page is public, so
    # each address may ask a few times an hour, and the admin's waiting list has a ceiling.
    # 0 turns either limit off.
    STAFF_SIGNUP_WINDOW_SECONDS: int = 3600
    STAFF_SIGNUP_MAX_PER_IP_PER_HOUR: int = 5
    STAFF_SIGNUP_MAX_PENDING: int = 100

    # Every chat message costs money at the AI provider. 0 turns the limit off.
    CHAT_MAX_PER_MINUTE: int = 10       # per student

    # Where the document-search model is kept. The Docker image already contains it (/models);
    # without Docker the first start downloads it (about 64 MB) into this folder.
    EMBED_CACHE_DIR: str = ""

    # Document search. A passage is used only if its similarity to the question is at least
    # RAG_MIN_SIMILARITY (0 to 1, higher is stricter); at most RAG_TOP_PASSAGES go to the AI.
    # 0.6 was chosen from evaluation/ (see the README): it drops every off-topic passage and keeps
    # 95% of questions that have an answer. It is a coarse filter: whether the documents really
    # answer the question is left to the AI, which says so with [NO_ANSWER].
    RAG_MIN_SIMILARITY: float = 0.6
    RAG_TOP_PASSAGES: int = 5

    # Suggested questions: once a document has been read, the AI provider writes up to this many
    # questions the document can answer, with the answers (one provider call per document, at the
    # institute's cost). 0 turns it off; more than 4 counts as 4.
    SUGGESTIONS_PER_DOCUMENT: int = 4

    # A student's question this similar (0 to 1) to a stored suggested question gets the stored
    # answer without a call to the AI provider. Higher is stricter; above 1 turns reuse off.
    # 0.95 means "the same question, worded the same way" (clicking a suggestion). Measured with
    # the real search model: "when does the bus leave" and "when does the bus return" score 0.94,
    # more than many true rewordings (0.68 to 0.93), so a lower value would give wrong answers.
    SUGGESTION_REUSE_MIN_SIMILARITY: float = 0.95

    @field_validator("JWT_SECRET")
    @classmethod
    def _jwt_secret_must_be_strong(cls, value: str) -> str:
        if value.strip().lower() in _PLACEHOLDER_SECRETS or len(value) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET is a placeholder or shorter than {MIN_JWT_SECRET_LENGTH} characters. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return value

    @field_validator("SETUP_TOKEN")
    @classmethod
    def _setup_token_must_be_long_enough(cls, value: str) -> str:
        if len(value) < MIN_SETUP_TOKEN_LENGTH:
            raise ValueError(
                f"SETUP_TOKEN must be at least {MIN_SETUP_TOKEN_LENGTH} characters. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(24))"'
            )
        return value


settings = Settings()
