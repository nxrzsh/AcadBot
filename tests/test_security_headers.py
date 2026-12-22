import httpx
import pytest

from app.main import create_app


def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client():
    async with client_for(create_app(frontend_enabled=True)) as c:
        yield c


async def test_pages_carry_a_strict_content_security_policy(client):
    response = await client.get("/")
    policy = response.headers["content-security-policy"]
    for directive in (
        "default-src 'self'", "script-src 'self'", "style-src 'self'", "img-src 'self' data:",
        "font-src 'self'", "connect-src 'self'", "object-src 'none'", "base-uri 'none'",
        "form-action 'self'", "frame-ancestors 'none'",
    ):
        assert directive in policy, directive
    assert "unsafe" not in policy and "http" not in policy


async def test_pages_cannot_be_framed_sniffed_or_leak_the_address(client):
    headers = (await client.get("/")).headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"


async def test_pages_are_revalidated_so_an_update_reaches_everyone(client):
    assert (await client.get("/")).headers["cache-control"] == "no-cache"


async def test_a_missing_file_gets_the_same_protection(client):
    response = await client.get("/no-such-file.js")
    assert response.status_code == 404 and "content-security-policy" in response.headers


async def test_the_api_gets_no_page_policy_because_its_docs_page_uses_its_own_assets(client):
    response = await client.get("/api/health")
    assert "content-security-policy" not in response.headers
    assert "x-frame-options" not in response.headers
    docs = await client.get("/api/docs")
    assert docs.status_code == 200 and "content-security-policy" not in docs.headers


async def test_the_api_still_gets_the_basics(client):
    headers = (await client.get("/api/health")).headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"


async def test_the_logo_keeps_its_own_nosniff_without_a_duplicate(session, client):
    from tests.helpers import make_institute

    institute = await make_institute(session)
    institute.logo_bytes, institute.logo_type = b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png"
    await session.commit()
    response = await client.get("/api/institute/logo")
    assert response.status_code == 200
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]


async def test_errors_from_the_api_are_covered_too(client):
    response = await client.get("/api/me")  # 401
    assert response.status_code == 401 and response.headers["x-content-type-options"] == "nosniff"


async def test_a_body_that_is_too_large_is_still_refused_with_the_headers():
    app = create_app(frontend_enabled=False, max_request_bytes=10)
    async with client_for(app) as c:
        response = await c.post("/api/auth/login", content=b"x" * 100)
    assert response.status_code == 413 and response.headers["x-content-type-options"] == "nosniff"
