import subprocess
import sys


def test_migrations_match_models(migrated_db):
    """A model change without a migration (or the reverse) fails here."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
