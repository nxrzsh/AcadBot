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
