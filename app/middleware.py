from fastapi import HTTPException, status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodySizeLimit:
    """Refuse request bodies above a size cap, whatever the route and whoever is asking.

    FastAPI reads a multipart body before it checks who sent it, so without this anyone on the
    network could make the server spool a huge upload to disk. Checks the declared Content-Length
    first, then counts the bytes actually received (chunked bodies declare nothing).
    """

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        for name, value in scope["headers"]:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > self.max_bytes:
                    await self._refuse(scope, receive, send)
                    return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # An HTTPException is passed through by FastAPI's body parsing and rendered as 413.
                    raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=self._detail())
            return message

        await self.app(scope, limited_receive, send)

    def _detail(self) -> str:
        return f"Request body is larger than {self.max_bytes} bytes"

    async def _refuse(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            {"detail": self._detail()}, status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
        )
        await response(scope, receive, send)


PAGE_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


class SecurityHeaders:
    """Adds browser-protection headers to every response, including refusals and 404s.

    The page policy (no scripts or styles from anywhere but this server, no framing) goes on
    everything except /api, because the interactive API docs page loads its own assets. Existing
    headers are never overwritten, so a route that sets its own keeps it.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_page = not scope["path"].startswith("/api")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = {name.lower() for name, _ in message.get("headers", [])}
                extra = {b"x-content-type-options": b"nosniff", b"referrer-policy": b"no-referrer"}
                if is_page:
                    extra.update(
                        {
                            b"content-security-policy": PAGE_POLICY.encode(),
                            b"x-frame-options": b"DENY",
                            b"cache-control": b"no-cache",
                        }
                    )
                message["headers"] = [*message.get("headers", []), *((k, v) for k, v in extra.items() if k not in existing)]
            await send(message)

        await self.app(scope, receive, send_with_headers)
