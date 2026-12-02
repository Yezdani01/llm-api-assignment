import json
from functools import lru_cache

from src.llm.settings import ROOT

PROMPT_VERSION = "prioritize-v1"


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return (ROOT / "prompts" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")


def request_messages(text: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": json.dumps({"text": text}, ensure_ascii=False)},
    ]
