from fastapi import FastAPI

from app.config import settings
from app.ratelimit import LoginThrottle
from app.routers import auth, institute, setup, titles, users


def make_login_throttle() -> LoginThrottle:
    return LoginThrottle(
        window=settings.LOGIN_WINDOW_SECONDS,
        max_per_user=settings.LOGIN_MAX_FAILS_PER_USER,
        max_per_ip=settings.LOGIN_MAX_FAILS_PER_IP,
    )


app = FastAPI(title="AcadBot", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.state.login_throttle = make_login_throttle()
app.include_router(auth.router)
app.include_router(titles.router)
app.include_router(setup.router)
app.include_router(institute.router)
app.include_router(users.router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
