from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends

from ..dependencies import get_engine, get_session_lock
from ..schemas.whatif import WhatIfRequest, WhatIfResponse
from ..services.engine_service import EngineService

router = APIRouter(tags=["what-if"])


@router.post("/whatif", response_model=WhatIfResponse, summary="Simulate a change in load, ambient temperature or maintenance timing",
             description="Zero change reproduces the baseline exactly. Cost and downtime are expected values: (1-risk)*planned + risk*failure.")
async def whatif(
    req: WhatIfRequest,
    engine: EngineService = Depends(get_engine),
    lock: asyncio.Lock = Depends(get_session_lock),
):
    async with lock:
        return await asyncio.to_thread(engine.whatif, req.model_dump())
