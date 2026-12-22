"""Guards for the files that decide what the database and the image contain."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path: str) -> str:
    return (ROOT / path).read_text()


def test_every_database_runs_the_pgvector_image():
    # Document search stores vectors in Postgres; plain postgres:16 has no vector type.
    for path in ("docker-compose.yml", ".github/workflows/ci.yml"):
        text = read(path)
        assert "image: pgvector/pgvector:pg16" in text, f"{path} does not use the pgvector image"
        assert not re.search(r"image:\s*postgres", text), f"{path} still has a plain postgres image"
    assert "pgvector/pgvector:pg16" in read("README.md")
    assert "postgres:16\n" not in read("README.md")


def test_the_image_ships_the_embedding_model_so_it_runs_offline():
    dockerfile = read("Dockerfile")
    assert "BAAI/bge-small-en-v1.5" in dockerfile
    assert "EMBED_CACHE_DIR" in dockerfile


def test_search_dependencies_are_pinned_exactly():
    requirements = read("requirements.txt")
    for name in ("fastembed", "python-docx", "pgvector"):
        assert re.search(rf"^{re.escape(name)}==\d+(\.\d+)+$", requirements, re.M), f"{name} is not pinned"
