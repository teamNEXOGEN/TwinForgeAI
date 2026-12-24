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
        self._clients: dict[WebSocket, str] = {}

    @property
    def count(self) -> int:
        return len(self._clients)

    async def connect(self, ws: WebSocket, version: str = "1") -> None:
        await ws.accept()
        self._clients[ws] = "2" if str(version).lstrip("v") == "2" else "1"
        log.info("ws v%s client connected (%d total)", self._clients[ws], self.count)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.pop(ws, None)
        log.info("ws client disconnected (%d total)", self.count)

    async def _send(self, ws: WebSocket, text: str) -> bool:
        try:
            await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
            return True
        except Exception:  # closed, errored or too slow: drop it
            return False

    async def broadcast(
        self,
        message: dict[str, Any],
        message_v2: dict[str, Any] | None = None,
    ) -> None:
        if not self._clients:
            return
        text_v1 = json.dumps(message)
        text_v2 = json.dumps(message_v2) if message_v2 is not None else text_v1
        clients = list(self._clients.items())
        results = await asyncio.gather(
            *(self._send(c, text_v2 if ver == "2" else text_v1) for c, ver in clients)
        )
        for (c, _), ok in zip(clients, results):
            if not ok:
                self._clients.pop(c, None)
