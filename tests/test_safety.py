import os
import subprocess
import sys


def run_pytest_against(url: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "TEST_DATABASE_URL": url, "DATABASE_URL": url}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_models.py::test_invalid_role_rejected", "-q"],
        env=env, capture_output=True, text=True,
    )


def test_suite_refuses_a_database_not_named_for_testing():
    """The suite truncates tables and downgrades the schema: it must never touch a real database."""
    result = run_pytest_against("postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_realish")
    assert result.returncode != 0
    assert "refusing" in (result.stdout + result.stderr).lower()


def test_exported_database_url_never_overrides_the_test_url():
    result = subprocess.run(
        [sys.executable, "-c", "import tests.conftest, os; print(os.environ['DATABASE_URL'])"],
        env={**os.environ, "DATABASE_URL": "postgresql+asyncpg://u:p@somewhere/realdb",
             "TEST_DATABASE_URL": "postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test"},
        capture_output=True, text=True,
    )
    assert result.stdout.strip().endswith("/acadbot_test")
