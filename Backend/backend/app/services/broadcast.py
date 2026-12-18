"""WebSocket fan-out: pushes every new twin state to all connected dashboards."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket

from ..core.logging import get_logger

log = get_logger("broadcast")
SEND_TIMEOUT_S = 1.0  # a slow client must never stall the live loop


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    @property
    def count(self) -> int:
        return len(self._clients)

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)
        log.info("ws client connected (%d total)", self.count)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)
        log.info("ws client disconnected (%d total)", self.count)

    async def _send(self, ws: WebSocket, text: str) -> bool:
        try:
            await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
            return True
        except Exception:  # closed, errored or too slow: drop it
            return False

    async def broadcast(self, message: dict[str, Any]) -> None:
        if not self._clients:
            return
        text = json.dumps(message)
        clients = list(self._clients)
        results = await asyncio.gather(*(self._send(c, text) for c in clients))
        for c, ok in zip(clients, results):
            if not ok:
                self._clients.discard(c)
