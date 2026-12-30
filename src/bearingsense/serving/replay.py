"""Accelerated replay of a bearing's life over a WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Final, Literal

import anyio
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from bearingsense.serving.store import Asset

FRAMES_PER_SECOND: Final = 40
MAX_SPEED: Final = 20_000


class Command(BaseModel):
    """Message sent by the console."""

    type: Literal["play", "pause", "seek", "speed"]
    value: float = Field(default=0, ge=0, le=1e6)


class Player:
    """Replay clock. ``speed`` is how many times faster than real time the life runs."""

    def __init__(self, length: int, period_s: int, start: int = 0, speed: float = 600) -> None:
        """Place the pen at ``start``, paused."""
        self.length, self.period_s = length, period_s
        self.position = float(min(max(start, 0), length - 1))
        self.speed = float(speed)
        self.playing = False

    @property
    def window(self) -> int:
        """Current window."""
        return int(self.position)

    @property
    def finished(self) -> bool:
        """Whether the recording has ended."""
        return self.window >= self.length - 1

    def apply(self, command: Command) -> None:
        """Execute one command."""
        if command.type == "seek":
            self.position = float(min(int(command.value), self.length - 1))
        elif command.type == "speed":
            self.speed = min(max(command.value, 1.0), MAX_SPEED)
        else:
            self.playing = command.type == "play"

    def advance(self, seconds: float) -> None:
        """Move the pen by a duration of real time."""
        if self.playing:
            moved = self.position + seconds * self.speed / self.period_s
            self.position = min(moved, self.length - 1.0)
            if self.finished:
                self.playing = False


def frame(asset: Asset, window: int, playing: bool) -> dict[str, object]:
    """Build the message for one moment."""
    return {
        "window": window,
        "playing": playing,
        "low": asset.signals.low[window].round(2).tolist(),
        "high": asset.signals.high[window].round(2).tolist(),
    }


async def stream(socket: WebSocket, asset: Asset, start: int, speed: float) -> None:
    """Send frames at a steady rate and obey the console's commands."""
    await socket.accept()
    player = Player(asset.timeline.length, asset.timeline.period_s, start, speed)
    changed = asyncio.Event()
    changed.set()

    async def listen() -> None:
        while True:
            text = await socket.receive_text()
            try:
                player.apply(Command.model_validate_json(text))
            except ValidationError:
                await socket.send_json({"error": "Unknown command"})
            changed.set()

    async def send() -> None:
        loop = asyncio.get_running_loop()
        due = previous = loop.time()
        while True:
            if not player.playing:
                await changed.wait()
                due = previous = loop.time()
            changed.clear()
            now = loop.time()
            player.advance(now - previous)
            previous = now
            await socket.send_json(frame(asset, player.window, player.playing))
            due = max(due + 1 / FRAMES_PER_SECOND, now)
            await asyncio.sleep(due - now)

    async with anyio.create_task_group() as tasks:

        async def until_gone(work: Callable[[], Awaitable[None]]) -> None:
            # Starlette raises RuntimeError when a frame meets a socket that just closed.
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                await work()
            tasks.cancel_scope.cancel()

        tasks.start_soon(until_gone, listen)
        tasks.start_soon(until_gone, send)
