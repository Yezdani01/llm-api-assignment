from fastapi import APIRouter, Depends, HTTPException

from src.llm.decision import InvalidModelOutput, classify
from src.llm.schema import PriorityInput, PriorityResult
from src.llm.settings import Settings, load_settings

router = APIRouter()


@router.post("/prioritize", response_model=PriorityResult)
async def prioritize(body: PriorityInput, settings: Settings = Depends(load_settings)):
    if settings.stub:
        return PriorityResult(priority="review", confidence=0.0)
    if not settings.api_key:
        raise HTTPException(status_code=503, detail="Set OPENAI_API_KEY to use live mode.")
    try:
        return await classify(body.text, settings)
    except InvalidModelOutput:
        raise HTTPException(status_code=422, detail="Model output failed validation after one repair.") from None
