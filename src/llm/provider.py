from openai import AsyncOpenAI

from src.llm.settings import Settings

ATTEMPT_TIMEOUT = 30.0


def make_client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=ATTEMPT_TIMEOUT,
        max_retries=0,
    )


async def complete(client, settings, messages):
    response = await client.chat.completions.create(
        model=settings.model,
        messages=messages,
        temperature=0,
        max_completion_tokens=512,
        response_format={"type": "json_object"},
    )
    return (response.choices[0].message.content or "") if response.choices else ""
