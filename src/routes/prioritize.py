from fastapi import APIRouter, Depends, HTTPException, Response

from src.llm.decision import InvalidModelOutput, classify
from src.llm.provider import ProviderFailure
from src.llm.schema import PriorityInput, PriorityResult
from src.llm.settings import Settings, load_settings

router = APIRouter()


@router.post(
    "/prioritize",
    response_model=PriorityResult,
    description="Suggest a priority for one task. X-LLM-Mode identifies live and fallback results.",
    responses={
        400: {"description": "Invalid input"},
        422: {"description": "Model output failed validation after repair"},
        502: {"description": "Provider credentials, request, or connection error"},
        503: {"description": "Provider unavailable or missing key"},
        504: {"description": "Provider timed out"},
    },
)
async def prioritize(
    body: PriorityInput, response: Response, settings: Settings = Depends(load_settings)
):
    if not settings.enabled or settings.stub:
        response.headers["X-LLM-Mode"] = "stub" if settings.enabled else "disabled"
        return PriorityResult(priority="review", confidence=0.0)
    if not settings.api_key:
        raise HTTPException(status_code=503, detail="Set OPENAI_API_KEY to use live mode.")
    try:
        result = await classify(body.text, settings)
    except InvalidModelOutput:
        raise HTTPException(status_code=422, detail="Model output failed validation after one repair.") from None
    except ProviderFailure as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from None
    response.headers["X-LLM-Mode"] = "live"
    return result
