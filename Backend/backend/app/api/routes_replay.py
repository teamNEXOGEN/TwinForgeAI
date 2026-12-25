from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends

from ..core.errors import ValidationFailure
from ..dependencies import get_replay, require_operator
from ..schemas.scenario import ReplayStatus, SpeedRequest
from ..services.replay_service import ReplayService

router = APIRouter(prefix="/replay", tags=["replay"])


@router.get("/status", response_model=ReplayStatus, summary="Playback status")
def status(replay: ReplayService = Depends(get_replay)):
    return replay.status()


@router.post("/{action}", summary="Playback control: play, pause, speed, reset, step (requires operator or judge token)")
async def control(
    action: Literal["play", "pause", "speed", "reset", "step"],
    body: Optional[SpeedRequest] = None,
    replay: ReplayService = Depends(get_replay),
    _role: str = Depends(require_operator),
):
    if action == "play":
        return await replay.play()
    if action == "pause":
        return await replay.pause()
    if action == "speed":
        return await replay.set_speed(body.speed if body else None)
    if action == "reset":
        return await replay.reset()
    n = int(body.speed) if body and body.speed is not None else 1  # for "step", `speed` carries the tick count
    if n < 1:
        raise ValidationFailure("step count must be >= 1")
    return await replay.step(n)
