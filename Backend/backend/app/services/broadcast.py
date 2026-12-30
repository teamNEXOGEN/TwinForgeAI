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
        self._clients: dict[WebSocket, tuple[str, str]] = {}

    @property
    def count(self) -> int:
        return len(self._clients)

    def session_count(self, session_id: str) -> int:
        return sum(1 for _, sid in self._clients.values() if sid == session_id)

    async def connect(
        self,
        ws: WebSocket,
        version: str = "1",
        session_id: str = "default",
    ) -> None:
        await ws.accept()
        ver = "2" if str(version).lstrip("v") == "2" else "1"
        self._clients[ws] = (ver, session_id)
        log.info("ws v%s client connected (session=%s, %d total)", ver, session_id, self.count)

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
        session_id: str | None = None,
    ) -> None:
        if not self._clients:
            return
        targets = [
            (ws, ver)
            for ws, (ver, sid) in list(self._clients.items())
            if session_id is None or sid == session_id
        ]
        if not targets:
            return
        text_v1 = json.dumps(message)
        text_v2 = json.dumps(message_v2) if message_v2 is not None else text_v1
        results = await asyncio.gather(
            *(self._send(c, text_v2 if ver == "2" else text_v1) for c, ver in targets)
        )
        for (c, _), ok in zip(targets, results):
            if not ok:
                self._clients.pop(c, None)
