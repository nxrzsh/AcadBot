import httpx

from app.main import create_app


def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_frontend_enabled_serves_index():
    async with client_for(create_app(frontend_enabled=True)) as client:
        response = await client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


async def test_frontend_disabled_404_but_api_up():
    async with client_for(create_app(frontend_enabled=False)) as client:
        assert (await client.get("/")).status_code == 404
        assert (await client.get("/api/health")).json() == {"status": "ok"}


async def test_api_docs_live_under_api():
    async with client_for(create_app(frontend_enabled=False)) as client:
        assert (await client.get("/api/docs")).status_code == 200
        assert (await client.get("/api/openapi.json")).status_code == 200


async def preflight(client, origin):
    return await client.options(
        "/api/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )


async def test_cors_allows_configured_origin_only():
    app = create_app(frontend_enabled=False, cors_origins="https://school.example, https://portal.example")
    async with client_for(app) as client:
        allowed = await preflight(client, "https://portal.example")
        denied = await preflight(client, "https://evil.example")
    assert allowed.headers["access-control-allow-origin"] == "https://portal.example"
    assert "access-control-allow-origin" not in denied.headers


async def test_cors_never_allows_credentials():
    app = create_app(frontend_enabled=False, cors_origins="https://school.example")
    async with client_for(app) as client:
        response = await preflight(client, "https://school.example")
    assert "access-control-allow-credentials" not in response.headers
