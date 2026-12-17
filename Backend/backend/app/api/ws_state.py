"""WebSocket /ws/state: pushes {"type": "state", "data": <TwinState>} every tick.

The current state is sent immediately on connect. Clients may send "ping" and get {"type": "pong"}.
"""
from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..dependencies import ws_engine, ws_manager

router = APIRouter()


@router.websocket("/ws/state")
async def ws_state(ws: WebSocket):
    manager, engine = ws_manager(ws), ws_engine(ws)
    await manager.connect(ws)
    try:
        await ws.send_json({"type": "state", "data": engine.current()})
        while True:
            msg = await ws.receive_text()
            if msg.strip().lower() == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:  # network error: treat as disconnect
        pass
    finally:
        manager.disconnect(ws)
