from fastapi import APIRouter, Depends, HTTPException

from src.llm.decision import request_messages
from src.llm.provider import complete, make_client
from src.llm.schema import PriorityInput, PriorityResult
from src.llm.settings import Settings, load_settings

router = APIRouter()


@router.post("/prioritize")
async def prioritize(body: PriorityInput, settings: Settings = Depends(load_settings)):
    if settings.stub:
        return PriorityResult(priority="review", confidence=0.0)
    if not settings.api_key:
        raise HTTPException(status_code=503, detail="Set OPENAI_API_KEY to use live mode.")
    async with make_client(settings) as client:
        return {"preview": await complete(client, settings, request_messages(body.text))}
