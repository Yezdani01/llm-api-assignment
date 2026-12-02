import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from src.llm.provider import complete, make_client
from src.llm.schema import PriorityResult
from src.llm.settings import ROOT, Settings

PROMPT_VERSION = "prioritize-v1"


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return (ROOT / "prompts" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")


def request_messages(text: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": json.dumps({"text": text}, ensure_ascii=False)},
    ]


def parse_output(raw: str) -> PriorityResult:
    value = raw.strip()
    if value.startswith("```"):
        _, separator, body = value.partition("\n")
        if separator and body.rstrip().endswith("```"):
            value = body.rstrip()[:-3].strip()
    try:
        json.loads(value)
    except json.JSONDecodeError:
        opening = value.find("{")
        if opening >= 0:
            try:
                _, end = json.JSONDecoder().raw_decode(value, opening)
                value = value[opening:end]
            except json.JSONDecodeError:
                pass
    return PriorityResult.model_validate_json(value)


def validation_error(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'output'}: {error['msg']}"
        for error in exc.errors(include_url=False, include_input=False)
    )


def quarantine_failure(path: Path, text: str, attempts: list[dict[str, str]]) -> None:
    record = {"prompt_version": PROMPT_VERSION, "text": text, "attempts": attempts}
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        logging.getLogger(__name__).error("Could not write LLM output to quarantine.")


class InvalidModelOutput(Exception):
    pass


async def classify(text: str, settings: Settings) -> PriorityResult:
    messages = request_messages(text)
    rejected = []
    async with make_client(settings) as client:
        for attempt in range(2):
            raw = await complete(
                client, settings, messages, prompt_version=PROMPT_VERSION, repair_count=attempt
            )
            try:
                return parse_output(raw)
            except ValidationError as exc:
                error = validation_error(exc)
                rejected.append({"output": raw, "error": error})
                if attempt == 0:
                    messages.append({
                        "role": "user",
                        "content": json.dumps({
                            "previous_output": raw,
                            "validation_error": error,
                            "instruction": "Return only corrected JSON matching the schema.",
                        }),
                    })
    quarantine_failure(settings.quarantine, text, rejected)
    raise InvalidModelOutput
