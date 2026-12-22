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
