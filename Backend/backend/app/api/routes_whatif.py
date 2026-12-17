from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.whatif import WhatIfRequest, WhatIfResponse
from ..services.engine_service import EngineService

router = APIRouter(tags=["what-if"])


@router.post("/whatif", response_model=WhatIfResponse, summary="Simulate a change in load, ambient temperature or maintenance timing",
             description="Zero change reproduces the baseline exactly. Cost and downtime are expected values: (1-risk)*planned + risk*failure.")
def whatif(req: WhatIfRequest, engine: EngineService = Depends(get_engine)):
    return engine.whatif(req.model_dump())
