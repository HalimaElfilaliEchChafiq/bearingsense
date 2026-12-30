"""Refuse requests that would fill the memory."""

from __future__ import annotations

import asyncio
from http import HTTPStatus

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyLimit:
    """Stop reading a request body once it is larger than allowed."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        """Wrap an application."""
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check the announced size first, then the size really received."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        announced = dict(scope["headers"]).get(b"content-length", b"0")
        if announced.isdigit() and int(announced) > self.max_bytes:
            answer = JSONResponse(
                {"detail": "The request is too large"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE
            )
            await answer(scope, receive, send)
            return
        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                raise HTTPException(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "The request is too large")
            return message

        await self.app(scope, counted, send)


class OneAtATime:
    """Let one request through at a time on a path whose requests are large.

    Others wait before their body is read. After the wait they are asked to come back.
    """

    def __init__(self, app: ASGIApp, path: str, wait_s: float) -> None:
        """Wrap an application."""
        self.app, self.path, self.wait_s = app, path, wait_s
        self.turn = asyncio.Lock()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Take a turn, or answer that the service is busy."""
        if scope["type"] != "http" or scope["path"] != self.path:
            await self.app(scope, receive, send)
            return
        try:
            await asyncio.wait_for(self.turn.acquire(), self.wait_s)
        except TimeoutError:
            answer = JSONResponse(
                {"detail": "Another prediction is running. Try again in a moment."},
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"Retry-After": "5"},
            )
            await answer(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            self.turn.release()
