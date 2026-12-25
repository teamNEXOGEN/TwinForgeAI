"""WebSocket /ws/state and /ws/v2/state: pushes state frames every tick.

- v1 (/ws/state): pushes {"type": "state", "data": <TwinState>} on connect and each tick.
- v2 (/ws/v2/state or /ws/state?version=2): pushes {"type": "state_v2", "data": <TwinStateV2>}.
Clients may also send "ping" -> {"type": "pong"} or "v2" -> {"type": "state_v2", "data": <TwinStateV2>}.
"""
from __future__ import annotations

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from ..dependencies import ws_session

router = APIRouter()


async def _serve_ws(ws: WebSocket, ver: str) -> None:
    sid, engine, manager = await ws_session(ws)
    is_v2 = str(ver).lstrip("v") == "2"
    await manager.connect(ws, version="2" if is_v2 else "1", session_id=sid)
    try:
        if is_v2:
            await ws.send_json({"type": "state_v2", "data": engine.current_v2()})
        else:
            await ws.send_json({"type": "state", "data": engine.current()})
        while True:
            msg = await ws.receive_text()
            cmd = msg.strip().lower()
            if cmd == "ping":
                await ws.send_json({"type": "pong"})
            elif cmd in ("v2", "get_v2"):
                await ws.send_json({"type": "state_v2", "data": engine.current_v2()})
    except WebSocketDisconnect:
        pass
    except Exception:  # network error: treat as disconnect
        pass
    finally:
        manager.disconnect(ws)


@router.websocket("/ws/state")
async def ws_state(ws: WebSocket, version: str = Query("1")):
    await _serve_ws(ws, version)


@router.websocket("/ws/v2/state")
async def ws_state_v2(ws: WebSocket):
    await _serve_ws(ws, "2")
