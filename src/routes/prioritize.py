from fastapi import APIRouter, Depends, HTTPException

from src.llm.schema import PriorityInput, PriorityResult
from src.llm.settings import Settings, load_settings

router = APIRouter()


@router.post("/prioritize", response_model=PriorityResult)
async def prioritize(body: PriorityInput, settings: Settings = Depends(load_settings)):
    if settings.stub:
        return PriorityResult(priority="review", confidence=0.0)
    raise HTTPException(status_code=503, detail="Model integration is not ready.")
