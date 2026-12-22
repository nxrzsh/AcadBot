import httpx

from app.main import app, create_app


def client_for(a):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=a), base_url="http://test")


async def chunks(total, size=64 * 1024):
    sent = 0
    while sent < total:
        piece = min(size, total - sent)
        sent += piece
        yield b"0" * piece


async def test_oversized_body_with_content_length_is_refused_before_auth():
    async with client_for(create_app(frontend_enabled=False, max_request_bytes=1000)) as client:
        response = await client.post("/api/auth/login", content=b"x" * 2000)
    assert response.status_code == 413


async def test_oversized_chunked_body_is_refused():
    async with client_for(create_app(frontend_enabled=False, max_request_bytes=1000)) as client:
        response = await client.post("/api/auth/login", content=chunks(5000))
    assert response.status_code == 413


async def test_small_bodies_still_work():
    async with client_for(create_app(frontend_enabled=False, max_request_bytes=1000)) as client:
        response = await client.post("/api/auth/login", json={"login_id": "a", "password": "b"})
    assert response.status_code != 413


async def test_unauthenticated_huge_logo_upload_never_reaches_the_form_parser():
    big = {"file": ("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * (6 * 1024 * 1024), "image/png")}
    async with client_for(app) as client:
        response = await client.put("/api/admin/institute/logo", files=big)
    assert response.status_code == 413


