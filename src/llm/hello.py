from openai import OpenAI, OpenAIError

from src.llm.settings import load_settings


def main() -> None:
    settings = load_settings()
    if not settings.api_key:
        raise SystemExit("Set OPENAI_API_KEY in .env before running the Groq smoke check.")
    try:
        with OpenAI(
            base_url=settings.base_url, api_key=settings.api_key, timeout=30.0, max_retries=0
        ) as client:
            response = client.chat.completions.create(
                model=settings.model,
                messages=[{"role": "user", "content": "Reply with exactly the word: ready"}],
                temperature=0,
            )
    except OpenAIError as exc:
        raise SystemExit(f"Provider smoke check failed ({type(exc).__name__}).") from None
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
