import asyncio
import json
import logging
import math
import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import monotonic

from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from src.llm.settings import Settings

ATTEMPT_TIMEOUT = 30.0
CALL_BUDGET = 60.0
BACKOFF = (1, 2, 4)
logger = logging.getLogger("uvicorn.error")


class ProviderFailure(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def make_client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=ATTEMPT_TIMEOUT,
        max_retries=0,
    )


def retry_after(header: str | None) -> float | None:
    if header is None:
        return None
    try:
        seconds = float(header)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(header)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


async def complete(client, settings, messages, *, prompt_version, repair_count):
    deadline = monotonic() + CALL_BUDGET
    failure = ProviderFailure(504, "The model provider timed out.")
    for attempt in range(len(BACKOFF) + 1):
        started = monotonic()
        remaining = deadline - started
        if remaining <= 0:
            raise failure
        usage = None
        status = "ok"
        retry_delay = None
        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=settings.model,
                    messages=messages,
                    temperature=0,
                    max_completion_tokens=512,
                    response_format={"type": "json_object"},
                ),
                timeout=min(remaining, ATTEMPT_TIMEOUT),
            )
            usage = response.usage
            return (response.choices[0].message.content or "") if response.choices else ""
        except (APITimeoutError, asyncio.TimeoutError):
            status = "timeout"
            failure = ProviderFailure(504, "The model provider timed out.")
        except APIStatusError as exc:
            status = exc.status_code
            if status in (401, 403):
                raise ProviderFailure(502, "The model provider rejected its credentials.") from None
            if status != 429 and not 500 <= status <= 599:
                raise ProviderFailure(502, "The model provider rejected the request.") from None
            if status == 429:
                retry_delay = retry_after(exc.response.headers.get("Retry-After"))
            failure = ProviderFailure(503, "The model provider is temporarily unavailable.")
        except APIConnectionError:
            status = "connection_error"
            raise ProviderFailure(502, "Could not reach the model provider.") from None
        finally:
            logger.info(json.dumps({
                "event": "llm_call",
                "prompt_version": prompt_version,
                "model": settings.model,
                "input_tokens": usage.prompt_tokens if usage else None,
                "output_tokens": usage.completion_tokens if usage else None,
                "duration_ms": round((monotonic() - started) * 1000),
                "repair_count": repair_count,
                "attempt": attempt + 1,
                "status": status,
            }))
        if attempt == len(BACKOFF):
            raise failure
        if retry_delay is None:
            retry_delay = BACKOFF[attempt] + random.uniform(0, 0.25)
        if retry_delay >= deadline - monotonic():
            raise failure
        await asyncio.sleep(retry_delay)
