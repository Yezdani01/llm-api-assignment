import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CASES = Path(__file__).with_name("cases.json")


def evaluate(url: str, cases: list[dict]) -> list[str]:
    failures = []
    for case in cases:
        request = Request(
            url,
            data=json.dumps({"text": case["text"]}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=125) as response:
                mode = response.headers.get("X-LLM-Mode")
                if mode != "live":
                    raise SystemExit(f"Evaluation requires live mode. Endpoint reported {mode!r}.")
                actual = json.load(response)["priority"]
        except HTTPError as exc:
            actual = f"HTTP {exc.code}"
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            actual = type(exc).__name__
        expected = case["expected_priority"]
        if actual != expected:
            failures.append(f"{case['id']}: expected {expected}, got {actual}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Score task priorities through a running live endpoint.")
    parser.add_argument("--url", default="http://127.0.0.1:8000/prioritize")
    args = parser.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    failures = evaluate(args.url, cases)
    matched = len(cases) - len(failures)
    print(f"Priority accuracy: {matched}/{len(cases)} ({matched / len(cases):.1%})")
    for failure in failures:
        print(f"- {failure}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
