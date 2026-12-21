import os

# Must be set before any app module is imported (config.Settings() runs at import).
os.environ.setdefault("GROQ_API_KEY", "test-key-not-real")
os.environ.setdefault("JWT_SECRET", "x" * 48)
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
