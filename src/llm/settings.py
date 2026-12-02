import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    api_key: str | None = None
    base_url: str = "https://api.groq.com/openai/v1"
    model: str = "openai/gpt-oss-120b"
    stub: bool = False
    enabled: bool = True
    quarantine: Path = ROOT / "logs" / "quarantine.jsonl"


def load_settings() -> Settings:
    file_values = dotenv_values(ROOT / ".env")
    defaults = Settings()

    def value(name: str) -> str:
        return (os.environ.get(name, file_values.get(name)) or "").strip()

    return Settings(
        api_key=value("OPENAI_API_KEY") or None,
        base_url=value("LLM_BASE_URL") or defaults.base_url,
        model=value("LLM_MODEL") or defaults.model,
        stub=value("LLM_STUB") == "1",
        enabled=value("LLM_ENABLED").lower() != "false",
    )
